from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Exists, OuterRef
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView
from django_ratelimit.decorators import ratelimit

from auditlog.utils import log_action
from notifications.models import Notification
from users.mixins import VerifiedStudentMixin

from . import school
from .calendar import event_to_ics
from .forms import ClubForm, EventForm
from .models import Attendance, Club, Event, Membership, leads


def can_publish_events(user):
    if not user.is_authenticated:
        return False
    if user.has_perm('campus.add_event'):
        return True
    return user.clubs_led.filter(lead__profile__is_verified=True).exists()


def notify(users, content, link):
    Notification.objects.bulk_create(
        [Notification(user=user, type='alert', content=content, link=link) for user in users])


class EventListView(ListView):
    template_name = 'campus/event_list.html'
    context_object_name = 'events'
    paginate_by = 20

    def get_queryset(self):
        self.show = self.request.GET.get('show', '')
        self.kind = self.request.GET.get('kind', '')
        events = Event.objects.past() if self.show == 'past' else Event.objects.upcoming()
        if self.show == 'going' and self.request.user.is_authenticated:
            events = events.filter(attendances__user=self.request.user)
        if self.kind in dict(Event.KIND_CHOICES):
            events = events.filter(kind=self.kind)
        going = Attendance.objects.none()
        if self.request.user.is_authenticated:
            going = Attendance.objects.filter(event=OuterRef('pk'), user=self.request.user)
        return events.select_related('club').annotate(
            going_count=Count('attendees', distinct=True), is_going=Exists(going))

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            show=self.show, kind=self.kind, kinds=Event.KIND_CHOICES,
            can_publish=can_publish_events(self.request.user), **kwargs)


class EventDetailView(DetailView):
    queryset = Event.objects.select_related('club')
    template_name = 'campus/event_detail.html'
    context_object_name = 'event'

    def get_context_data(self, **kwargs):
        event, user = self.object, self.request.user
        going_count = event.attendances.count()
        context = {
            'going_count': going_count,
            'is_going': user.is_authenticated and event.attendances.filter(user=user).exists(),
            'places_left': None if event.capacity is None else max(event.capacity - going_count, 0),
            'can_manage': event.can_be_managed_by(user),
        }
        # Who is going is for signed-in students, not for anonymous visitors.
        if user.is_authenticated:
            context['attendances'] = event.attendances.select_related('user__profile')[:12]
        return super().get_context_data(**context, **kwargs)


class EventCalendarView(View):
    def get(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        url = request.build_absolute_uri(reverse('campus:event', args=[pk]))
        return HttpResponse(
            event_to_ics(event, url, request.get_host()),
            content_type='text/calendar; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="epiconnect-event-{pk}.ics"'},
        )


class EventFormMixin(LoginRequiredMixin):
    model = Event
    form_class = EventForm
    template_name = 'campus/event_form.html'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}


@method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True), name='post')
class EventCreateView(EventFormMixin, CreateView):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_publish_events(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        return {'club': self.request.GET.get('club')}

    @transaction.atomic
    def form_valid(self, form):
        form.instance.created_by = self.request.user
        event = form.save()
        log_action(self.request, 'event_create', details=f'Event #{event.pk}: {event.title}')
        if event.club:
            notify(event.club.members.exclude(pk=self.request.user.pk),
                   f'{event.club.name} announced "{event.title}"', reverse('campus:event', args=[event.pk]))
        messages.success(self.request, 'Event published.')
        return redirect('campus:event', event.pk)


class EventUpdateView(EventFormMixin, UpdateView):
    def get_object(self, queryset=None):
        event = super().get_object(queryset)
        if not event.can_be_managed_by(self.request.user):
            raise PermissionDenied
        return event

    @transaction.atomic
    def form_valid(self, form):
        event = form.save()
        log_action(self.request, 'event_update', details=f'Event #{event.pk}: {event.title}')
        if {'starts_at', 'ends_at', 'location'} & set(form.changed_data):
            notify(event.attendees.exclude(pk=self.request.user.pk),
                   f'The time or place of "{event.title}" has changed', reverse('campus:event', args=[event.pk]))
        messages.success(self.request, 'Event saved.')
        return redirect('campus:event', event.pk)


class EventDeleteView(LoginRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        event = get_object_or_404(Event.objects.select_related('club'), pk=pk)
        if not event.can_be_managed_by(request.user):
            raise PermissionDenied
        if not event.is_over:
            notify(event.attendees.exclude(pk=request.user.pk),
                   f'"{event.title}" has been cancelled', reverse('campus:events'))
        log_action(request, 'event_delete', details=f'Event #{event.pk}: {event.title}')
        event.delete()
        messages.success(request, 'Event cancelled.')
        return redirect('campus:events')


@method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True), name='post')
class AttendView(VerifiedStudentMixin, View):
    """Take or give back a place. ``going`` states the wanted result, so a
    repeated request never flips the answer."""

    @transaction.atomic
    def post(self, request, pk):
        # Locking the event serialises requests for its last place.
        event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
        if event.is_over:
            messages.error(request, 'This event is over.')
        elif request.POST.get('going') != 'true':
            event.attendances.filter(user=request.user).delete()
            messages.success(request, 'You are no longer on the list.')
        elif event.attendances.filter(user=request.user).exists():
            messages.info(request, 'You are already on the list.')
        elif event.capacity is not None and event.attendances.count() >= event.capacity:
            messages.error(request, 'The last place has been taken.')
        else:
            event.attendances.create(user=request.user)
            messages.success(request, 'You are on the list.')
        return redirect('campus:event', pk)


class ClubListView(ListView):
    template_name = 'campus/club_list.html'
    context_object_name = 'clubs'

    def get_queryset(self):
        self.field = self.request.GET.get('field', '')
        clubs = Club.objects.annotate(member_count=Count('members')).order_by('name')
        if self.field in dict(Club.FIELD_CHOICES):
            clubs = clubs.filter(field=self.field)
        return clubs

    def get_context_data(self, **kwargs):
        user = self.request.user
        mine = set(user.club_memberships.values_list('club_id', flat=True)) if user.is_authenticated else set()
        return super().get_context_data(
            field=self.field, club_fields=Club.FIELD_CHOICES, my_clubs=mine, **kwargs)


class ClubDetailView(DetailView):
    queryset = Club.objects.select_related('lead__profile')
    template_name = 'campus/club_detail.html'
    context_object_name = 'club'

    def get_context_data(self, **kwargs):
        club, user = self.object, self.request.user
        context = {
            'member_count': club.memberships.count(),
            'is_member': user.is_authenticated and club.memberships.filter(user=user).exists(),
            'can_manage': club.can_be_managed_by(user),
            'can_publish': user.is_authenticated and (user.has_perm('campus.add_event') or leads(user, club)),
            'upcoming': club.events.upcoming().annotate(going_count=Count('attendees')),
            'past': club.events.past()[:5],
        }
        if user.is_authenticated:
            context['memberships'] = club.memberships.select_related('user__profile')[:12]
        return super().get_context_data(**context, **kwargs)


class ClubFormMixin:
    model = Club
    form_class = ClubForm
    template_name = 'campus/club_form.html'
    log_as = message = ''

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'can_choose_lead': self.request.user.has_perm('campus.change_club')}

    @transaction.atomic
    def form_valid(self, form):
        club = form.save()
        if club.lead:
            Membership.objects.get_or_create(club=club, user=club.lead)
        log_action(self.request, self.log_as, details=f'Club #{club.pk}: {club.name}')
        messages.success(self.request, self.message)
        return redirect('campus:club', club.pk)


class ClubCreateView(PermissionRequiredMixin, ClubFormMixin, CreateView):
    permission_required = ('campus.add_club', 'campus.change_club')
    log_as, message = 'club_create', 'Club created.'


class ClubUpdateView(LoginRequiredMixin, ClubFormMixin, UpdateView):
    log_as, message = 'club_update', 'Club saved.'

    def get_object(self, queryset=None):
        club = super().get_object(queryset)
        if not club.can_be_managed_by(self.request.user):
            raise PermissionDenied
        return club


@method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True), name='post')
class MembershipView(VerifiedStudentMixin, View):
    def post(self, request, pk):
        club = get_object_or_404(Club, pk=pk)
        if request.POST.get('member') == 'true':
            Membership.objects.get_or_create(club=club, user=request.user)
            messages.success(request, f'You joined {club.name}. New events will show up in your notifications.')
        elif club.lead_id == request.user.pk:
            messages.error(request, 'You lead this club. Ask an administrator to name someone else first.')
        else:
            club.memberships.filter(user=request.user).delete()
            messages.success(request, f'You left {club.name}.')
        return redirect('campus:club', pk)


class SchoolView(TemplateView):
    template_name = 'campus/school.html'
    extra_context = {'schools': school.SCHOOLS, 'services': school.SERVICES}

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from users.mixins import VerifiedStudentMixin
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, DetailView, CreateView
from django.contrib import messages
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from auditlog.utils import log_action
from .models import Item, ItemHistory
from .forms import ItemForm, ItemFilterForm


class ItemListView(ListView):
    model = Item
    template_name = 'lostfound/item_list.html'
    context_object_name = 'items'
    paginate_by = 12

    def get_queryset(self):
        qs = Item.objects.select_related('owner', 'finder')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()

        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(location__icontains=q))
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['filter_form'] = ItemFilterForm(self.request.GET)
        ctx['total'] = self.get_queryset().count()
        counts = dict(Item.objects.order_by().values_list('status').annotate(n=Count('pk')))
        ctx['status_tabs'] = [
            {'value': value, 'label': label, 'count': counts.get(value, 0)} for value, label in Item.STATUS_CHOICES
        ]
        ctx['all_count'] = sum(counts.values())
        return ctx


class ItemDetailView(DetailView):
    model = Item
    template_name = 'lostfound/item_detail.html'
    context_object_name = 'item'

    def get_queryset(self):
        return Item.objects.select_related('owner__profile', 'finder__profile')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['timeline'] = self.object.history.select_related('user').order_by('timestamp')
        ctx['can_edit'] = self._can_edit()
        return ctx

    def _can_edit(self):
        user = self.request.user
        if not user.is_authenticated:
            return False
        item = self.object
        return user == item.owner or user == item.finder


@method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True), name='post')
class ItemCreateView(VerifiedStudentMixin, CreateView):
    model = Item
    form_class = ItemForm
    template_name = 'lostfound/item_form.html'

    def form_valid(self, form):
        item = form.save(commit=False)
        item_type = form.cleaned_data['item_type']

        if item_type == 'lost':
            item.status = 'lost'
            item.owner = self.request.user
        else:
            item.status = 'found'
            item.finder = self.request.user
            item.owner = self.request.user

        item.save()
        log_action(self.request, 'item_create', details=f'Item #{item.pk}: {item.title}')

        ItemHistory.objects.create(
            item=item,
            action='created',
            details=f"Item reported as {item.get_status_display().lower()} by {self.request.user.username}",
            user=self.request.user,
        )

        from wallet.utils import award_points
        award_points(self.request.user, 5, f'Reported a {item_type} item: {item.title}')

        messages.success(self.request, 'Item reported. You earned 5 points.')
        return redirect(reverse('lostfound:detail', kwargs={'pk': item.pk}))


class ItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(Item, pk=pk)
        if request.user != item.owner and request.user != item.finder:
            raise PermissionDenied
        log_action(request, 'item_delete', details=f'Item #{item.pk}: {item.title}')
        item.delete()
        messages.success(request, 'Item deleted.')
        return redirect(reverse('lostfound:list'))


class ItemStatusUpdateView(LoginRequiredMixin, View):
    VALID_TRANSITIONS = {
        'lost': ['found', 'archived'],
        'found': ['claimed', 'archived'],
        'claimed': ['found', 'lost', 'archived'],
        'archived': ['lost', 'found'],
    }

    def post(self, request, pk):
        item = get_object_or_404(Item, pk=pk)

        if request.user != item.owner and request.user != item.finder:
            raise PermissionDenied

        new_status = request.POST.get('status')
        allowed = self.VALID_TRANSITIONS.get(item.status, [])
        if new_status not in allowed:
            messages.error(request, f"Cannot change status from {item.get_status_display()} to {new_status}.")
            return redirect(reverse('lostfound:detail', kwargs={'pk': pk}))

        old_status = item.get_status_display()
        item.status = new_status
        item.save(update_fields=['status', 'updated_at'])
        log_action(request, 'item_update', details=f'Item #{item.pk}: {old_status} -> {item.get_status_display()}')

        ItemHistory.objects.create(
            item=item,
            action='status_changed',
            details=f"Status changed from {old_status} to {item.get_status_display()} by {request.user.username}",
            user=request.user,
        )

        # Notify owner/finder about the status change
        from notifications.models import Notification
        notify_users = set()
        if item.owner and item.owner != request.user:
            notify_users.add(item.owner)
        if item.finder and item.finder != request.user:
            notify_users.add(item.finder)
        for recipient in notify_users:
            Notification.objects.create(
                user=recipient,
                type='alert',
                content=f'"{item.title}" has been marked as {item.get_status_display().lower()}',
                link=f"/lostfound/{item.pk}/",
            )

        # Award points and badges for resolving an item
        from wallet.utils import award_points, award_badge
        # One award per item per status: flipping lost -> found -> lost -> found
        # repeatedly must not farm points.
        if new_status == 'claimed':
            award_points(request.user, 15, f'Item "{item.title}" marked as claimed',
                         reference=f'item:{item.pk}:claimed')
            award_badge(request.user, 'good_samaritan')
        elif new_status == 'found':
            award_points(request.user, 10, f'Item "{item.title}" marked as found',
                         reference=f'item:{item.pk}:found')
            award_badge(request.user, 'good_samaritan')

        messages.success(request, f"Item marked as {item.get_status_display()}.")
        return redirect(reverse('lostfound:detail', kwargs={'pk': pk}))

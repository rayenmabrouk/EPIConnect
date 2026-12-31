from django.db.models import Count, Q
from django.http import HttpResponsePermanentRedirect, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.formats import date_format
from django.utils.text import Truncator
from django.utils.timezone import localtime
from django.views import View
from django.views.generic import TemplateView
from django_ratelimit.decorators import ratelimit

from . import engineering
from .search import MIN_LENGTH, search


def wants_json(request):
    return bool(request.headers.get('X-CSRFToken')) or request.headers.get('Accept', '').startswith('application/json')


def ratelimited(request, exception=None):
    """Returned by django-ratelimit (RatelimitMiddleware) when a limit is hit."""
    if wants_json(request):
        return JsonResponse(
            {'error': 'Too many requests. Please slow down and try again in a minute.'}, status=429)
    return render(request, '429.html', status=429)


def favicon(request):
    """Browsers request /favicon.ico on every page (including the admin)."""
    return HttpResponsePermanentRedirect(static('favicon.svg'))


class HomeView(View):
    """Public front page for visitors, personal overview for signed-in students."""

    def get(self, request):
        from campus.models import Event
        from lostfound.models import Item
        from marketplace.models import Listing
        from social.models import Post

        open_items = Item.objects.filter(status__in=['lost', 'found'])
        posts = (
            Post.objects.select_related('author__profile')
            .annotate(comments_count=Count('comments')).order_by('-created_at')
        )
        context = {
            'latest_items': open_items.select_related('owner')[:6],
            'latest_listings': Listing.objects.select_related('seller')[:4],
            'upcoming_events': Event.objects.upcoming().select_related('club')[:3],
        }
        if not request.user.is_authenticated:
            context['latest_posts'] = posts[:4]
            context['tag_items'] = list(open_items[:2])
            return render(request, 'core/landing.html', context)

        user = request.user
        context.update({
            'my_open_items': open_items.filter(Q(owner=user) | Q(finder=user)).distinct()[:5],
            'unread_notifications': user.notifications.filter(is_read=False)[:5],
            'unanswered_posts': posts.filter(comments_count=0).exclude(author=user)[:5],
        })
        return render(request, 'core/home.html', context)


@method_decorator(ratelimit(key='user_or_ip', rate='60/m', method='GET', block=True), name='get')
class SearchView(View):
    """Full results as a page; a short list as JSON for the search dialog."""

    def get(self, request):
        query = request.GET.get('q', '').strip()[:100]
        if wants_json(request):
            return JsonResponse({'query': query, 'groups': self.as_groups(search(query, limit=5, include_people=request.user.is_authenticated))})
        results = search(query, limit=25, include_people=request.user.is_authenticated)
        return render(request, 'core/search.html', {
            'query': query,
            'results': results,
            'total': sum(len(group) for group in results.values()),
            'too_short': len(query) < MIN_LENGTH,
        })

    @staticmethod
    def as_groups(results):
        def entry(title, detail, name, pk):
            return {'title': title, 'detail': detail, 'url': reverse(name, args=[pk])}

        groups = [
            ('Lost & found', [
                entry(i.title, f'{i.get_status_display()}, {i.location}', 'lostfound:detail', i.pk)
                for i in results['items']]),
            ('Marketplace', [
                entry(x.title, f'{x.price} TND', 'marketplace:detail', x.pk) for x in results['listings']]),
            ('Help Wall', [
                entry(Truncator(p.content).chars(80), 'Anonymous' if p.is_anonymous else p.author.username,
                      'social:detail', p.pk)
                for p in results['posts']]),
            ('Events', [
                entry(e.title, f'{date_format(localtime(e.starts_at), "j M")}, {e.location}', 'campus:event', e.pk)
                for e in results['events']]),
            ('Clubs', [entry(c.name, c.get_field_display(), 'campus:club', c.pk) for c in results['clubs']]),
            ('People', [
                entry(u.get_full_name() or u.username, f'@{u.username}', 'users:profile', u.pk)
                for u in results['people']]),
        ]
        return [{'label': label, 'results': rows} for label, rows in groups if rows]


class EngineeringView(TemplateView):
    """How the platform is built and shipped (facts from docs/ARCHITECTURE.md)."""

    template_name = 'core/engineering.html'
    extra_context = {
        'stages': engineering.PIPELINE,
        'controls': engineering.CONTROLS,
        'findings': engineering.FINDINGS,
        'decisions': engineering.DECISIONS,
        'costs': engineering.COSTS,
        'alarms': engineering.ALARMS,
        'repository': engineering.REPOSITORY,
    }

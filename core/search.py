"""Search across everything a visitor may already browse."""
from django.db.models import Q

from campus.models import Club, Event
from lostfound.models import Item
from marketplace.models import Listing
from social.models import Post
from users.models import User

MIN_LENGTH = 2


def search(query, limit, include_people=False):
    """Return matching objects grouped by type; empty groups for short queries.

    People are only searchable by signed-in users: the directory of students
    is not something an anonymous visitor should be able to enumerate.
    """
    if len(query) < MIN_LENGTH:
        return {'items': [], 'listings': [], 'posts': [], 'events': [], 'clubs': [], 'people': []}
    text = Q(title__icontains=query) | Q(description__icontains=query)
    return {
        'items': list(Item.objects.filter(text | Q(location__icontains=query)).select_related('owner')[:limit]),
        'listings': list(Listing.objects.filter(text).select_related('seller')[:limit]),
        # Post text only: matching on author names would unmask anonymous posts.
        'posts': list(Post.objects.filter(content__icontains=query).select_related('author')[:limit]),
        'events': list(Event.objects.filter(text | Q(location__icontains=query)).order_by('-starts_at')[:limit]),
        'clubs': list(Club.objects.filter(Q(name__icontains=query) | Q(description__icontains=query))[:limit]),
        'people': list(
            User.objects.filter(is_active=True)
            .filter(Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query))
            .select_related('profile').order_by('username')[:limit]
        ) if include_people else [],
    }

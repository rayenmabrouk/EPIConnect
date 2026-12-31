"""Template components shared by every page.

The markup lives in templates/ui/; the tags here only prepare the context.
"""
from django import template
from django.utils import timezone

register = template.Library()

REFERENCE_PREFIX = {'item': 'LF', 'listing': 'MK', 'post': 'HW'}


@register.inclusion_tag('ui/icon.html')
def icon(name, cls=''):
    return {'name': name, 'cls': cls}


@register.inclusion_tag('ui/avatar.html')
def avatar(user, size='md'):
    """Profile picture, or the user's initials. ``user=None`` is anonymous."""
    picture, initials = None, ''
    if user is not None:
        profile = getattr(user, 'profile', None)
        picture = profile.profile_picture if profile and profile.profile_picture else None
        initials = (user.first_name[:1] + user.last_name[:1]) or user.username[:2]
    return {'picture': picture, 'initials': initials.upper(), 'size': size, 'anonymous': user is None}


@register.inclusion_tag('ui/field.html')
def field(bound_field, label='', hint='', optional=False):
    """Label, control, help text and error for one form field."""
    return {
        'field': bound_field,
        'label': label or bound_field.label,
        'hint': hint or bound_field.help_text,
        'optional': optional,
    }


@register.inclusion_tag('ui/pagination.html', takes_context=True)
def pagination(context, page_obj, noun='results'):
    return {'page_obj': page_obj, 'noun': noun, 'request': context.get('request')}


@register.inclusion_tag('ui/time.html')
def ago(value):
    """Relative time with the exact timestamp on hover."""
    seconds = (timezone.now() - value).total_seconds() if value else 0
    if seconds < 60:
        text = 'just now'
    elif seconds < 3600:
        text = f'{int(seconds // 60)} min ago'
    elif seconds < 86400:
        text = f'{int(seconds // 3600)} h ago'
    elif seconds < 7 * 86400:
        days = int(seconds // 86400)
        text = 'yesterday' if days == 1 else f'{days} days ago'
    else:
        local = timezone.localtime(value)
        fmt = '%d %b' if local.year == timezone.localdate().year else '%d %b %Y'
        text = local.strftime(fmt).lstrip('0')
    return {'value': value, 'text': text}


@register.filter
def ref(obj):
    """Human-readable reference built from the primary key, e.g. LF-0042."""
    prefix = REFERENCE_PREFIX.get(obj._meta.model_name, 'ID')
    return f'{prefix}-{obj.pk:04d}'


@register.filter
def display_name(user):
    return user.get_full_name() or user.username


@register.simple_tag(takes_context=True)
def nav_current(context, *namespaces):
    """aria-current attribute value for a navigation link."""
    match = getattr(context.get('request'), 'resolver_match', None)
    if match and (match.namespace in namespaces or match.view_name in namespaces):
        return 'page'
    return 'false'

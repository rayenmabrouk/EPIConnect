from datetime import timedelta

from axes.models import AccessAttempt
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from .models import AuditLog
from .system import system_report

CHART_DAYS = 14


def superuser_required(view):
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


def daily_sign_ins(now):
    """Successful and failed sign-ins per day, oldest first, with bar heights in %."""
    first_day = timezone.localdate(now) - timedelta(days=CHART_DAYS - 1)
    rows = (
        AuditLog.objects.order_by()
        .filter(action__in=['login', 'login_failed'], timestamp__date__gte=first_day)
        .annotate(day=TruncDate('timestamp')).values('day')
        .annotate(ok=Count('id', filter=Q(action='login')), failed=Count('id', filter=Q(action='login_failed')))
    )
    by_day = {row['day']: row for row in rows}
    days = []
    for offset in range(CHART_DAYS):
        day = first_day + timedelta(days=offset)
        row = by_day.get(day, {})
        days.append({'day': day, 'ok': row.get('ok', 0), 'failed': row.get('failed', 0)})
    peak = max(max(d['ok'], d['failed']) for d in days)
    for d in days:
        d['ok_height'] = round(100 * d['ok'] / peak) if peak else 0
        d['failed_height'] = round(100 * d['failed'] / peak) if peak else 0
    return {'days': days, 'peak': peak}


@superuser_required
def security_dashboard(request):
    now = timezone.now()
    last_24h = now - timedelta(hours=24)
    last_7d = now - timedelta(days=7)

    action = request.GET.get('action', '')
    query = request.GET.get('q', '').strip()
    logs = AuditLog.objects.select_related('user')
    if action in dict(AuditLog.ACTION_CHOICES):
        logs = logs.filter(action=action)
    if query:
        match = Q(user__username__icontains=query) | Q(details__icontains=query)
        logs = logs.filter(match | Q(ip_address__startswith=query))

    # Only the actions that happened this week, most frequent first
    labels = dict(AuditLog.ACTION_CHOICES)
    week = (
        AuditLog.objects.order_by().filter(timestamp__gte=last_7d)
        .values('action').annotate(n=Count('id')).order_by('-n')
    )

    failure_limit = settings.AXES_FAILURE_LIMIT
    cooloff_start = now - timedelta(hours=settings.AXES_COOLOFF_TIME)
    return render(request, 'auditlog/dashboard.html', {
        'page_obj': Paginator(logs, 25).get_page(request.GET.get('page')),
        'action': action,
        'query': query,
        'action_choices': AuditLog.ACTION_CHOICES,
        'week': [{'action': row['action'], 'label': labels.get(row['action'], row['action']), 'n': row['n']}
                 for row in week],
        'chart': daily_sign_ins(now),
        'total_logins': AuditLog.objects.filter(action='login', timestamp__gte=last_24h).count(),
        'failed_logins': AuditLog.objects.filter(action='login_failed', timestamp__gte=last_24h).count(),
        'new_registers': AuditLog.objects.filter(action='register', timestamp__gte=last_7d).count(),
        # A lock expires after the cool-off period, so older attempts are history, not active locks.
        'locked_accounts': AccessAttempt.objects.filter(
            failures_since_start__gte=failure_limit, attempt_time__gte=cooloff_start).count(),
        'access_attempts': AccessAttempt.objects.order_by('-attempt_time')[:10],
        'failure_limit': failure_limit,
        'cooloff_start': cooloff_start,
    })


@superuser_required
def system_status(request):
    return render(request, 'auditlog/system.html', system_report())

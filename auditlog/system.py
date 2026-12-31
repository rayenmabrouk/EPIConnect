"""Live checks and configuration facts for the superuser system page.

Everything here is measured or read from settings when the page is opened.
Secrets, host names and bucket names are deliberately never included.
"""
import platform
import time
import uuid

import django
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

PROJECT_MODELS = [
    'users.User', 'lostfound.Item', 'marketplace.Listing', 'social.Post', 'social.Comment',
    'messaging.Conversation', 'messaging.Message', 'notifications.Notification',
    'wallet.Transaction', 'wallet.Redemption', 'auditlog.AuditLog',
]


def _timed(check):
    """Run a check; return its result with the elapsed time, or the kind of failure."""
    started = time.perf_counter()
    try:
        ok, detail = check()
    except Exception as exc:  # noqa: BLE001 - a failing dependency is the result being reported
        ok, detail = False, f'{type(exc).__name__}. See the application log.'
    return {'ok': ok, 'detail': detail, 'ms': round((time.perf_counter() - started) * 1000, 1)}


def _database():
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
        cursor.fetchone()
    return True, f'{connection.display_name} answered a query'


def _migrations():
    executor = MigrationExecutor(connection)
    pending = len(executor.migration_plan(executor.loader.graph.leaf_nodes()))
    return pending == 0, 'All migrations applied' if not pending else f'{pending} migrations not applied'


def _cache():
    key = f'system-check-{uuid.uuid4().hex}'
    cache.set(key, 'ok', 30)
    ok = cache.get(key) == 'ok'
    cache.delete(key)
    return ok, 'Write, read and delete succeeded' if ok else 'A written value could not be read back'


def _checks():
    return [
        {'name': name, 'purpose': purpose, **_timed(check)}
        for name, purpose, check in [
            ('Database', 'Accounts, content and sessions', _database),
            ('Migrations', 'Schema matches this version of the code', _migrations),
            ('Rate-limit cache', 'Counters shared by every worker', _cache),
        ]
    ]


def _protections():
    hsts_days = settings.SECURE_HSTS_SECONDS // 86400
    return [
        ('Debug mode off', not settings.DEBUG, 'Error pages do not reveal code or settings'),
        ('HTTPS redirect', settings.SECURE_SSL_REDIRECT, 'Plain HTTP requests are redirected'),
        ('Secure cookies', settings.SESSION_COOKIE_SECURE, 'Session cookies are only sent over HTTPS'),
        ('HSTS', hsts_days > 0, f'{hsts_days} days' if hsts_days else 'Browsers are not told to require HTTPS'),
        ('Content Security Policy', bool(settings.SECURE_CSP), 'Scripts need a per-request nonce'),
        ('Trusted proxy', settings.TRUSTED_PROXY_COUNT > 0,
         f'{settings.TRUSTED_PROXY_COUNT} trusted hop(s) for client addresses' if settings.TRUSTED_PROXY_COUNT
         else 'X-Forwarded-For is ignored; correct when no proxy is in front'),
        ('Private upload storage', bool(settings.AWS_STORAGE_BUCKET_NAME),
         'S3 with pre-signed URLs' if settings.AWS_STORAGE_BUCKET_NAME else 'Files are stored on the local disk'),
    ]


def system_report():
    checks = _checks()
    return {
        'checks': checks,
        'healthy': all(check['ok'] for check in checks),
        'protections': [{'name': n, 'on': on, 'detail': detail} for n, on, detail in _protections()],
        'runtime': [
            ('Django', django.get_version()),
            ('Python', platform.python_version()),
            ('Database', connection.display_name),
            ('Upload limit', f'{settings.MAX_UPLOAD_SIZE // (1024 * 1024)} MB per image'),
            ('Account lockout', f'{settings.AXES_FAILURE_LIMIT} failures, {settings.AXES_COOLOFF_TIME} h'),
            ('Session lifetime', f'{settings.SESSION_COOKIE_AGE // 86400} days'),
        ],
        'records': [
            (str(apps.get_model(label)._meta.verbose_name_plural).capitalize(), apps.get_model(label).objects.count())
            for label in PROJECT_MODELS
        ],
    }

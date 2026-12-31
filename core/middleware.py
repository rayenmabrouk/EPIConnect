"""Infrastructure-facing middleware.

Both classes sit at the very top of MIDDLEWARE so that everything below them
(SecurityMiddleware, axes, django-ratelimit, the audit log) sees a correct,
non-spoofable client address and so that load-balancer health checks never
reach host validation.
"""
from ipaddress import ip_address

from django.conf import settings
from django.db import connection
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseRedirect, JsonResponse
from django.utils.crypto import constant_time_compare


class HealthCheckMiddleware:
    """Answer /healthz/ and /readyz/ before ALLOWED_HOSTS validation.

    The ALB health checker connects to the task's private IP, so its Host
    header is an IP address that is not (and should not be) in ALLOWED_HOSTS.
    Short-circuiting here keeps ALLOWED_HOSTS strict for real traffic.

    /healthz/  liveness: the Python process is serving requests (no I/O).
    /readyz/   readiness: the database answers a trivial query.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/healthz/':
            return HttpResponse('ok', content_type='text/plain')
        if request.path == '/readyz/':
            try:
                with connection.cursor() as cursor:
                    cursor.execute('SELECT 1')
                    cursor.fetchone()
            except Exception:  # noqa: BLE001 - any DB failure means "not ready"
                return JsonResponse({'status': 'unavailable', 'database': 'error'}, status=503)
            return JsonResponse({'status': 'ok', 'database': 'ok'})
        return self.get_response(request)


class TrustedProxyMiddleware:
    """Replace REMOTE_ADDR with the real client IP taken from X-Forwarded-For.

    Only the right-most TRUSTED_PROXY_COUNT hops are trusted. Each trusted
    proxy appends the address it received the connection from, so behind one
    ALB (count = 1) the last entry is the client as the ALB saw it; with two
    proxies (e.g. CloudFront -> ALB, count = 2) it is the second from the
    right. Anything to the left was supplied by the client and is ignored,
    which is what makes the value non-spoofable.

    With TRUSTED_PROXY_COUNT = 0 (local development) the header is ignored.

    When PUBLIC_HOST is set, visitors come through the HTTPS edge proxy (edge/),
    which proves itself with EDGE_SECRET and passes the client address on.
    Requests sent straight to the load balancer are redirected to the public
    address, so X-Edge-Client-IP cannot be forged by going around the proxy.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.count = int(getattr(settings, 'TRUSTED_PROXY_COUNT', 0))

    def __call__(self, request):
        if settings.PUBLIC_HOST:
            secret = request.META.pop('HTTP_X_EDGE_SECRET', '')
            if not (settings.EDGE_SECRET and constant_time_compare(secret, settings.EDGE_SECRET)):
                return HttpResponseRedirect(f'https://{settings.PUBLIC_HOST}{request.get_full_path()}')
            try:
                request.META['REMOTE_ADDR'] = str(ip_address(request.META.get('HTTP_X_EDGE_CLIENT_IP', '')))
            except ValueError:
                return HttpResponseBadRequest('Missing client address')
            request.META['HTTP_HOST'] = settings.PUBLIC_HOST
            request.META['HTTP_X_FORWARDED_PROTO'] = 'https'  # the ALB only sees the proxy's HTTP request
            return self.get_response(request)
        if self.count > 0:
            forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
            hops = [h.strip() for h in forwarded.split(',') if h.strip()]
            if len(hops) >= self.count:
                request.META['REMOTE_ADDR'] = hops[-self.count]
        return self.get_response(request)

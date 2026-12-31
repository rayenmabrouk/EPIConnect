from django.test import TestCase, override_settings
from django.urls import reverse

from core.testutils import make_user


class HealthCheckTests(TestCase):
    def test_healthz_bypasses_allowed_hosts(self):
        # The ALB health checker uses the task's private IP as Host header.
        response = self.client.get('/healthz/', HTTP_HOST='10.0.1.23')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')

    def test_readyz_checks_database(self):
        response = self.client.get('/readyz/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['database'], 'ok')

    def test_unknown_host_still_rejected_for_normal_pages(self):
        response = self.client.get('/', HTTP_HOST='evil.example.com')
        self.assertEqual(response.status_code, 400)


class TrustedProxyTests(TestCase):
    def _ip_seen_by_audit_log(self, **headers):
        from auditlog.models import AuditLog
        self.client.post(reverse('users:login'), {'username': 'nobody', 'password': 'x'}, **headers)
        return AuditLog.objects.filter(action='login_failed').latest('timestamp').ip_address

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_spoofed_left_most_entry_is_ignored(self):
        # Client sends a fake XFF; the ALB appends the address it really saw.
        ip = self._ip_seen_by_audit_log(
            HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.7', REMOTE_ADDR='10.0.1.5'
        )
        self.assertEqual(ip, '203.0.113.7')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies(self):
        # e.g. CloudFront -> ALB: client is second from the right
        ip = self._ip_seen_by_audit_log(
            HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.7, 130.176.0.10', REMOTE_ADDR='10.0.1.5'
        )
        self.assertEqual(ip, '203.0.113.7')

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_header_ignored_without_trusted_proxies(self):
        ip = self._ip_seen_by_audit_log(HTTP_X_FORWARDED_FOR='6.6.6.6', REMOTE_ADDR='198.51.100.1')
        self.assertEqual(ip, '198.51.100.1')


@override_settings(PUBLIC_HOST='public.example', EDGE_SECRET='edge-test-value', ALLOWED_HOSTS=['public.example'],
                   TRUSTED_PROXY_COUNT=1, SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO', 'https'),
                   SECURE_SSL_REDIRECT=True, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
                   CSRF_TRUSTED_ORIGINS=['https://public.example'])
class EdgeProxyTests(TestCase):
    """Requests as they arrive from the edge proxy through the load balancer."""
    edge = {'HTTP_HOST': 'alb.example', 'HTTP_X_EDGE_SECRET': 'edge-test-value',
            'HTTP_X_EDGE_CLIENT_IP': '203.0.113.9', 'HTTP_X_FORWARDED_FOR': '172.64.0.1',
            'HTTP_X_FORWARDED_PROTO': 'http'}

    def test_edge_request_is_https_on_the_public_host(self):
        response = self.client.get(reverse('users:login'), **self.edge)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.wsgi_request.is_secure())
        self.assertEqual(response.wsgi_request.get_host(), 'public.example')
        self.assertTrue(response.cookies['csrftoken']['secure'])

    def test_client_address_comes_from_the_edge(self):
        from auditlog.models import AuditLog
        self.client.post(reverse('users:login'), {'username': 'nobody', 'password': 'x'}, **self.edge)
        self.assertEqual(AuditLog.objects.get(action='login_failed').ip_address, '203.0.113.9')

    def test_direct_requests_are_sent_to_the_public_address(self):
        for secret in ('', 'wrong'):
            with self.subTest(secret=secret):
                response = self.client.get('/events/?show=past', **{**self.edge, 'HTTP_X_EDGE_SECRET': secret})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response['Location'], 'https://public.example/events/?show=past')

    @override_settings(EDGE_SECRET='')
    def test_missing_secret_setting_trusts_nobody(self):
        self.assertEqual(self.client.get('/', **{**self.edge, 'HTTP_X_EDGE_SECRET': ''}).status_code, 302)

    def test_invalid_client_address_is_rejected(self):
        self.assertEqual(self.client.get('/', **{**self.edge, 'HTTP_X_EDGE_CLIENT_IP': 'x'}).status_code, 400)

    def test_csrf_accepts_the_public_origin_only(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.get(reverse('users:login'), **self.edge)
        data = {'username': 'a', 'password': 'b', 'csrfmiddlewaretoken': client.cookies['csrftoken'].value}
        for origin, status in (('https://public.example', 200), ('https://evil.example', 403)):
            with self.subTest(origin=origin):
                response = client.post(reverse('users:login'), data, HTTP_ORIGIN=origin, **self.edge)
                self.assertEqual(response.status_code, status)


class SecurityHeaderTests(TestCase):
    def test_csp_with_nonce_and_no_third_party_script(self):
        response = self.client.get('/')
        csp = response.headers['Content-Security-Policy']
        self.assertIn("script-src 'self' 'nonce-", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn('cdn.tailwindcss.com', response.content.decode())
        nonce = csp.split("'nonce-")[1].split("'")[0]
        self.assertIn(f'nonce="{nonce}"', response.content.decode())

    def test_no_inline_event_handlers_in_rendered_pages(self):
        user = make_user('alice')
        self.client.force_login(user)
        for url in ['/', '/social/', '/lostfound/', '/marketplace/', '/wallet/perks/', '/users/profile/edit/']:
            html = self.client.get(url).content.decode()
            for attr in (' onclick=', ' onsubmit=', ' onchange='):
                self.assertNotIn(attr, html, f'{attr} found on {url}')

    def test_standard_headers(self):
        response = self.client.get('/')
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response.headers['Referrer-Policy'], 'same-origin')


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for name in ['core:home', 'social:feed', 'lostfound:list', 'marketplace:list',
                     'wallet:leaderboard', 'users:login', 'users:register']:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_private_pages_require_login(self):
        for name in ['users:dashboard', 'messaging:inbox', 'notifications:list', 'wallet:wallet']:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn('/users/login/', response['Location'])


class SearchTests(TestCase):
    def setUp(self):
        from social.models import Post
        self.author = make_user('zorro')
        Post.objects.create(author=self.author, content='A secret worry', is_anonymous=True)

    def groups(self, query):
        response = self.client.get(reverse('core:search'), {'q': query}, HTTP_ACCEPT='application/json')
        return {group['label']: group['results'] for group in response.json()['groups']}

    def test_people_are_only_found_by_signed_in_users(self):
        self.assertEqual(self.groups('zorro'), {})
        self.client.force_login(make_user('reader'))
        self.assertIn('People', self.groups('zorro'))

    def test_search_never_reveals_an_anonymous_author(self):
        self.client.force_login(make_user('reader'))
        self.assertNotIn('Help Wall', self.groups('zorro'))
        self.assertEqual(self.groups('secret')['Help Wall'][0]['detail'], 'Anonymous')

    def test_results_page_and_short_query(self):
        self.assertContains(self.client.get(reverse('core:search'), {'q': 'secret'}), 'A secret worry')
        self.assertContains(self.client.get(reverse('core:search'), {'q': 'a'}), 'at least two characters')


class HomeTests(TestCase):
    def test_public_pages_do_not_link_to_the_source_code(self):
        for url in ['/', reverse('users:login'), reverse('campus:school')]:
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'github.com')
        self.assertEqual(self.client.get('/engineering/').status_code, 404)

    def test_visitors_and_students_get_different_pages(self):
        self.assertTemplateUsed(self.client.get('/'), 'core/landing.html')
        self.client.force_login(make_user('alice'))
        self.assertTemplateUsed(self.client.get('/'), 'core/home.html')

    def test_information_pages_are_public(self):
        for name in ['campus:school', 'campus:events', 'campus:clubs']:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

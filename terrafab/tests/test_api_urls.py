from django.test import Client, SimpleTestCase
from django.urls import resolve, reverse

from terrafab.api_urls import get_api_version_mounts, get_billing_api_mounts


class TerrafabApiRoutingTest(SimpleTestCase):
    def test_legacy_mapit_routes_keep_named_urls(self):
        match = resolve('/generations.json')
        self.assertEqual(match.url_name, 'terrafab_generations')

        self.assertEqual(reverse('terrafab_generations'), '/generations')

    def test_versioned_mapit_routes_are_mounted(self):
        for mount_prefix in get_api_version_mounts():
            path = '/%sgenerations.json' % mount_prefix
            with self.subTest(path=path):
                match = resolve(path)
                self.assertEqual(match.func.__name__, 'generations')

    def test_versioned_mapit_aliases_match_boundaries_prefix(self):
        match = resolve('/v1/boundaries/point/latlon/51.5,-0.1.json')
        self.assertEqual(match.func.__name__, 'areas_by_point_latlon')

        match = resolve('/v1/area/123.json')
        self.assertEqual(match.func.__name__, 'area')

    def test_legacy_mapit_prefix_redirects_to_versioned_path(self):
        client = Client()
        response = client.get('/v1/mapit/area/123.json')
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.url, '/v1/area/123.json')

        response = client.get('/api/v1/mapit/postcode/SW1A1AA.json')
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.url, '/api/v1/postcode/SW1A1AA.json')

    def test_versioned_billing_routes_use_billing_subsystem(self):
        for mount_prefix in get_billing_api_mounts():
            checkout_path = '/%scheckout/' % mount_prefix
            portal_path = '/%sportal/' % mount_prefix
            with self.subTest(checkout_path=checkout_path):
                checkout = resolve(checkout_path)
                self.assertEqual(checkout.func.__name__, 'create_billing_checkout_session')
            with self.subTest(portal_path=portal_path):
                portal = resolve(portal_path)
                self.assertEqual(portal.func.__name__, 'create_billing_portal_session')

    def test_legacy_billing_routes_remain_available(self):
        checkout = resolve('/accounts/checkout/')
        portal = resolve('/accounts/portal/')
        webhook = resolve('/accounts/stripe/webhook/')

        self.assertEqual(checkout.func.__name__, 'create_billing_checkout_session')
        self.assertEqual(portal.func.__name__, 'create_billing_portal_session')
        self.assertEqual(webhook.func.__name__, 'stripe_webhook')

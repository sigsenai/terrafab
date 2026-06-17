import json

from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings

from accounts.middleware import GeoApiAccessMiddleware, extract_api_key, is_quota_path
from accounts.models import (
    ApiEndpointPattern,
    ApiKey,
    ApiKeyVersionAccess,
    ApiProduct,
    ApiUsageEvent,
    ApiVersion,
    Organization,
    Plan,
    PlanFeature,
    PlanLimit,
    Subscription,
)
from project.middleware import RequestIDMiddleware
from terrafab.shortcuts import output_json


@override_settings(MAPIT_API_ACCESS_ENABLED=True)
class ApiQuotaTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.organization = Organization.objects.create(
            name='Acme Maps',
            slug='acme-maps',
        )
        self.plan = Plan.objects.create(code='pro', name='Pro', price_usd='23.00')
        self.product = ApiProduct.objects.get(code='mapit_boundaries')
        PlanFeature.objects.create(plan=self.plan, product=self.product)
        PlanLimit.objects.update_or_create(
            plan=self.plan,
            metric=PlanLimit.MAPIT_BOUNDARY_REQUESTS,
            defaults={
                'limit_per_window': 5,
                'window_seconds': 180,
                'limit_per_minute': None,
            },
        )
        Subscription.objects.create(
            organization=self.organization,
            plan=self.plan,
            status=Subscription.ACTIVE,
        )
        self.api_version = ApiVersion.objects.get(slug='v1')
        self.endpoint = ApiEndpointPattern.objects.get(path_pattern='/postcode/{postcode}')
        self.api_key, self.raw_key = ApiKey.issue_key(
            organization=self.organization,
            name='Production',
        )
        ApiKeyVersionAccess.objects.create(
            api_key=self.api_key,
            api_version=self.api_version,
            endpoint=self.endpoint,
        )

    def test_extract_api_key_from_query_string(self):
        request = self.factory.get('/postcode/SW1A1AA?api_key=test-key-value')

        self.assertEqual(extract_api_key(request), 'test-key-value')

    def test_success_response_includes_quota_headers(self):
        response = self.middleware_response('/postcode/SW1A1AA', raw_key=self.raw_key)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['X-Quota-Current'], '1')
        self.assertEqual(response['X-Quota-Limit'], '5')

    def test_rate_limit_error_uses_mapit_error_shape(self):
        for _ in range(5):
            self.middleware_response('/postcode/SW1A1AA', raw_key=self.raw_key)

        response = self.middleware_response('/postcode/SW1A2AA', raw_key=self.raw_key)

        self.assertEqual(response.status_code, 429)
        payload = json.loads(response.content)
        self.assertEqual(payload['error'], 'Usage limit reached.')
        self.assertEqual(payload['code'], 429)
        self.assertEqual(response['X-Quota-Current'], '5')
        self.assertEqual(response['X-Quota-Limit'], '5')

    def test_quota_endpoint_returns_usage_without_incrementing(self):
        self.middleware_response('/postcode/SW1A1AA', raw_key=self.raw_key)

        response = self.middleware_response('/quota', raw_key=self.raw_key)
        payload = json.loads(response.content)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload, {'current': 1, 'limit': 5})
        self.assertEqual(response['X-Quota-Current'], '1')
        self.assertEqual(response['X-Quota-Limit'], '5')
        self.assertEqual(ApiUsageEvent.objects.count(), 1)

        second = self.middleware_response('/quota', raw_key=self.raw_key)
        second_payload = json.loads(second.content)

        self.assertEqual(second_payload['current'], 1)
        self.assertEqual(ApiUsageEvent.objects.count(), 1)

    def test_quota_endpoint_accepts_api_key_query_parameter(self):
        response = self.middleware_response(
            '/quota?api_key=%s' % self.raw_key,
        )
        payload = json.loads(response.content)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload['current'], 0)
        self.assertEqual(payload['limit'], 5)

    def middleware_response(self, path, raw_key=None):
        headers = {}
        if raw_key and 'api_key=' not in path:
            headers['HTTP_AUTHORIZATION'] = 'Bearer %s' % raw_key

        request = self.factory.get(path, **headers)

        def view(inner_request):
            if is_quota_path(inner_request.path_info):
                return output_json(inner_request.quota_status.as_dict())
            return HttpResponse(status=204)

        middleware = RequestIDMiddleware(GeoApiAccessMiddleware(view))
        return middleware(request)


@override_settings(MAPIT_API_ACCESS_ENABLED=True)
class AnonymousQuotaEndpointTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.free_plan = Plan.objects.create(
            code='sandbox',
            name='Sandbox',
            price_usd='0',
            order=1,
        )
        product = ApiProduct.objects.get(code='mapit_boundaries')
        PlanFeature.objects.create(plan=self.free_plan, product=product)
        PlanLimit.objects.update_or_create(
            plan=self.free_plan,
            metric=PlanLimit.MAPIT_BOUNDARY_REQUESTS,
            defaults={
                'limit_per_window': 2,
                'window_seconds': 180,
                'limit_per_minute': None,
            },
        )

    def test_anonymous_quota_tracks_client_usage(self):
        response = self.middleware_response('/quota', remote_addr='203.0.113.10')
        payload = json.loads(response.content)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload, {'current': 0, 'limit': 2})

        self.middleware_response('/postcode/SW1A1AA', remote_addr='203.0.113.10')
        response = self.middleware_response('/quota', remote_addr='203.0.113.10')
        payload = json.loads(response.content)

        self.assertEqual(payload['current'], 1)

    def middleware_response(self, path, remote_addr='203.0.113.10'):
        request = self.factory.get(path, REMOTE_ADDR=remote_addr)

        def view(inner_request):
            if is_quota_path(inner_request.path_info):
                return output_json(inner_request.quota_status.as_dict())
            return HttpResponse(status=204)

        middleware = RequestIDMiddleware(GeoApiAccessMiddleware(view))
        return middleware(request)

import logging
import re
from urllib.parse import urlparse

from django.conf import settings
from django.http import JsonResponse

from accounts.models import (
    ApiEndpointPattern,
    ApiKey,
    ApiKeyVersionAccess,
    ApiUsageEvent,
    ApiVersion,
    PlanLimit,
    Subscription,
)
from accounts.public_api import (
    anonymous_api_access_enabled,
    get_anonymous_client_key,
    get_public_access_organization,
)
from accounts.quota import (
    add_quota_headers,
    consume_rate_limits,
    get_quota_status,
)
from accounts.rate_limits import PRODUCT_RATE_LIMIT_METRICS
from project.middleware import get_current_request_id


LEGACY_API_PREFIXES = (
    '/generations',
    '/types',
    '/postcode',
    '/area',
    '/point',
    '/nearest',
    '/areas',
    '/code',
    '/quota',
)

BROWSER_FORM_PATHS = frozenset({
    '/postcode',
    '/point',
})

BILLING_API_PREFIX = re.compile(r'^/(?:api/)?v[0-9][^/]*/billing(?:/|$)')

KNOWN_FORMAT_SUFFIXES = (
    '.map.html',
    '.geojson',
    '.json',
    '.html',
    '.kml',
    '.wkt',
)

PRODUCT_METRICS = PRODUCT_RATE_LIMIT_METRICS

logger = logging.getLogger('mapit.api_access')


class GeoApiAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, 'MAPIT_API_ACCESS_ENABLED', True):
            return self.get_response(request)

        if not self.is_protected_path(request.path_info):
            return self.get_response(request)

        if self.is_browser_form_submission(request):
            return self.get_response(request)

        context, response = self.authorize(request)
        if response is not None:
            return response

        request.api_key = context['api_key']
        request.organization = context['organization']
        request.api_endpoint = context['endpoint']
        request.quota_status = context.get('quota')
        if context.get('client_key'):
            request.api_client_key = context['client_key']
        response = self.get_response(request)
        add_api_version_headers(response, context['api_version'])
        add_quota_headers(response, context.get('quota'))
        if not context.get('skip_usage_logging'):
            self.log_usage(context, request, response)
        return response

    def is_browser_form_submission(self, request):
        if request.method != 'POST':
            return False
        normalized_path = normalize_api_path(request.path_info)
        return normalized_path in BROWSER_FORM_PATHS

    def is_protected_path(self, path):
        normalized_path = normalize_api_path(path)
        if BILLING_API_PREFIX.match(normalized_path):
            return False
        if re.match(r'^/v[0-9][^/]*/', normalized_path):
            return True
        return any(
            normalized_path == prefix or normalized_path.startswith('%s/' % prefix)
            for prefix in LEGACY_API_PREFIXES
        )

    def authorize(self, request):
        if is_quota_path(request.path_info):
            return self.authorize_quota(request)
        raw_key = extract_api_key(request)
        if not raw_key:
            return self.authorize_anonymous(request)
        return self.authorize_with_key(request, raw_key)

    def authorize_quota(self, request):
        raw_key = extract_api_key(request)
        if raw_key:
            context, error = self.authorize_with_key(
                request,
                raw_key,
                skip_endpoint_access=True,
                skip_rate_limit=True,
            )
        else:
            context, error = self.authorize_anonymous(
                request,
                skip_endpoint_access=True,
                skip_rate_limit=True,
            )
        if error is not None:
            return None, error
        if context is None:
            return None, api_error('Quota is unavailable.', 500)

        metric = PlanLimit.MAPIT_BOUNDARY_REQUESTS
        subscription = get_active_subscription(context['organization'])
        quota = get_quota_status(
            context['organization'],
            context['api_key'],
            subscription.plan,
            metric,
            client_key=context.get('client_key', ''),
        )
        context['quota'] = quota
        context['metric'] = None
        context['skip_usage_logging'] = True
        return context, None

    def authorize_anonymous(
        self,
        request,
        skip_endpoint_access=False,
        skip_rate_limit=False,
    ):
        if not anonymous_api_access_enabled():
            return None, api_error('Missing API key.', 401)

        organization = get_public_access_organization()
        if not organization.active:
            return None, api_error('Organization is inactive.', 403)

        subscription = get_active_subscription(organization)
        if subscription is None:
            return None, api_error('Active subscription required.', 403)

        resolved, error = self.resolve_request(request)
        if error is not None:
            return None, error
        api_version, endpoint, metric = resolved

        if not plan_allows_product(subscription.plan, endpoint.product):
            return None, api_error('Plan does not include this product.', 403)

        client_key = get_anonymous_client_key(request)
        quota = None
        if metric and not skip_rate_limit:
            allowed, retry_after, quota = consume_rate_limits(
                organization,
                None,
                subscription.plan,
                metric,
                client_key=client_key,
            )
            if not allowed:
                return None, api_error(
                    'Usage limit reached.',
                    429,
                    headers={'Retry-After': str(retry_after)},
                    quota=quota,
                )

        if metric and not skip_rate_limit:
            quota = quota or get_quota_status(
                organization,
                None,
                subscription.plan,
                metric,
                client_key=client_key,
            )

        return {
            'api_key': None,
            'api_version': api_version,
            'endpoint': endpoint,
            'metric': metric if not skip_rate_limit else None,
            'organization': organization,
            'client_key': client_key,
            'quota': quota,
            'skip_usage_logging': skip_rate_limit,
        }, None

    def authorize_with_key(
        self,
        request,
        raw_key,
        skip_endpoint_access=False,
        skip_rate_limit=False,
    ):
        api_key = get_api_key(raw_key)
        if api_key is None:
            return None, api_error('Invalid API key.', 401)

        if not api_key.active:
            return None, api_error('API key is inactive.', 403)

        organization = api_key.organization
        if not organization.active:
            return None, api_error('Organization is inactive.', 403)

        request_host = get_request_source_host(request)
        if not is_allowed_host(api_key, request_host):
            return None, api_error('API key is not allowed for this host.', 403)

        subscription = get_active_subscription(organization)
        if subscription is None:
            return None, api_error('Active subscription required.', 403)

        api_version = get_api_version(request.path_info)
        if api_version is None:
            return None, api_error('API version is not active.', 404)

        endpoint = match_endpoint(request.method, request.path_info)
        if endpoint is None:
            return None, api_error('Endpoint is not available for API keys.', 403)

        if not skip_endpoint_access:
            key_access = get_key_access(api_key, api_version, endpoint)
            if key_access is None:
                return None, api_error('API key cannot access this endpoint.', 403)

            if is_zoom_limited(key_access, endpoint, request.path_info):
                return None, api_error('API key cannot access this zoom level.', 403)
        else:
            key_access = None

        if not plan_allows_product(subscription.plan, endpoint.product):
            return None, api_error('Plan does not include this product.', 403)

        metric = PRODUCT_METRICS.get(endpoint.product.code)
        quota = None
        if metric and not skip_rate_limit:
            allowed, retry_after, quota = consume_rate_limits(
                organization,
                api_key,
                subscription.plan,
                metric,
            )
            if not allowed:
                return None, api_error(
                    'Usage limit reached.',
                    429,
                    headers={'Retry-After': str(retry_after)},
                    quota=quota,
                )

        if metric and not skip_rate_limit:
            quota = quota or get_quota_status(
                organization,
                api_key,
                subscription.plan,
                metric,
            )

        if not skip_rate_limit:
            api_key.mark_used()
        return {
            'api_key': api_key,
            'api_version': api_version,
            'endpoint': endpoint,
            'metric': metric if not skip_rate_limit else None,
            'organization': organization,
            'quota': quota,
            'skip_usage_logging': skip_rate_limit,
        }, None

    def resolve_request(self, request):
        api_version = get_api_version(request.path_info)
        if api_version is None:
            return None, api_error('API version is not active.', 404)

        endpoint = match_endpoint(request.method, request.path_info)
        if endpoint is None:
            return None, api_error('Endpoint is not available for API keys.', 403)

        metric = PRODUCT_METRICS.get(endpoint.product.code)
        return (api_version, endpoint, metric), None

    def log_usage(self, context, request, response):
        if not context['metric']:
            return

        request_id = get_current_request_id()
        status_code = getattr(response, 'status_code', None)
        ApiUsageEvent.objects.create(
            organization=context['organization'],
            api_key=context['api_key'],
            product=context['endpoint'].product,
            api_version=context['api_version'],
            endpoint=context['endpoint'],
            metric=context['metric'],
            method=request.method,
            path=request.path_info,
            status_code=status_code,
            request_id=request_id,
        )
        logger.info(
            (
                'api_usage organization_id=%s api_key_prefix=%s client_key=%s product=%s '
                'api_version=%s method=%s path=%s status_code=%s metric=%s'
            ),
            context['organization'].pk,
            context['api_key'].prefix if context['api_key'] else 'anonymous',
            (context.get('client_key') or '')[:12] or '-',
            context['endpoint'].product.code,
            context['api_version'].slug,
            request.method,
            request.path_info,
            status_code,
            context['metric'],
        )


def api_error(message, status, headers=None, quota=None):
    body = {'error': message}
    if status != 200:
        body['code'] = status
    response = JsonResponse(body, status=status)
    for header, value in (headers or {}).items():
        response[header] = value
    add_quota_headers(response, quota)
    return response


def add_api_version_headers(response, api_version):
    response['X-API-Version'] = api_version.slug
    if api_version.deprecated:
        response['Deprecation'] = 'true'
        response['X-API-Version-Deprecated'] = 'true'


def extract_api_key(request):
    authorization = request.headers.get('Authorization', '')
    scheme, _, value = authorization.partition(' ')
    if scheme.lower() == 'bearer' and value:
        return value.strip()
    header_key = request.headers.get('X-API-Key', '').strip()
    if header_key:
        return header_key
    return request.GET.get('api_key', '').strip()


def is_quota_path(path):
    return normalize_api_path(path) == '/quota'


def get_api_key(raw_key):
    prefix = raw_key[:32]
    key_hash = ApiKey.hash_key(raw_key)
    try:
        return ApiKey.objects.select_related('organization').prefetch_related(
            'allowed_hosts'
        ).get(prefix=prefix, key_hash=key_hash)
    except ApiKey.DoesNotExist:
        return None


def get_key_access(api_key, api_version, endpoint):
    try:
        return ApiKeyVersionAccess.objects.get(
            api_key=api_key,
            api_version=api_version,
            endpoint=endpoint,
            allowed=True,
        )
    except ApiKeyVersionAccess.DoesNotExist:
        return None


def normalize_api_path(path):
    normalized_path = '/' + path.strip('/')
    normalized_path = re.sub(
        r'^/api/(v[0-9][^/]*)(?:/|$)',
        r'/\1/',
        normalized_path,
    ).rstrip('/')
    normalized_path = re.sub(
        r'^/(v[0-9][^/]*)/(?:mapit|boundaries)(?=/|$)',
        r'/\1',
        normalized_path,
    ).rstrip('/') or '/'
    for suffix in KNOWN_FORMAT_SUFFIXES:
        if normalized_path.endswith(suffix):
            return normalized_path[:-len(suffix)] or '/'
    return normalized_path


def get_api_version(path):
    normalized_path = normalize_api_path(path)
    match = re.match(r'^/(v[0-9][^/]*)(?:/|$)', normalized_path)
    if match:
        return ApiVersion.objects.get_by_slug(match.group(1))
    return ApiVersion.objects.current()


def match_endpoint(method, path):
    normalized_path = normalize_api_path(path)
    endpoint_qs = ApiEndpointPattern.objects.select_related('product').filter(
        active=True,
        product__active=True,
        method__in=(method.upper(), ApiEndpointPattern.ANY),
    )

    for endpoint in endpoint_qs:
        if pattern_matches(endpoint.path_pattern, normalized_path):
            return endpoint

    unversioned_path = strip_version_prefix(normalized_path)
    if unversioned_path != normalized_path:
        for endpoint in endpoint_qs:
            if pattern_matches(endpoint.path_pattern, unversioned_path):
                return endpoint
    return None


def strip_version_prefix(path):
    return re.sub(r'^/v[0-9][^/]*(?:/|$)', '/', path).rstrip('/') or '/'


def pattern_matches(path_pattern, path):
    normalized_pattern = normalize_api_path(path_pattern)
    pattern = re.escape(normalized_pattern)
    pattern = re.sub(r'\\\{[^/]+\\\}', r'[^/]+', pattern)
    return re.match(r'^%s$' % pattern, path) is not None


def extract_path_params(path_pattern, path):
    normalized_pattern = normalize_api_path(path_pattern)
    normalized_path = normalize_api_path(path)
    param_names = re.findall(r'\{([^/]+)\}', normalized_pattern)
    pattern = re.escape(normalized_pattern)
    pattern = re.sub(r'\\\{[^/]+\\\}', r'([^/]+)', pattern)
    match = re.match(r'^%s$' % pattern, normalized_path)
    if match is None:
        return {}
    return dict(zip(param_names, match.groups()))


def is_zoom_limited(key_access, endpoint, path):
    if key_access.max_zoom is None:
        return False

    path_params = extract_path_params(endpoint.path_pattern, path)
    zoom = path_params.get('z')
    if zoom is None:
        return False

    try:
        return int(zoom) > key_access.max_zoom
    except ValueError:
        return True


def get_request_source_host(request):
    origin = request.headers.get('Origin')
    if origin:
        parsed_origin = urlparse(origin)
        if parsed_origin.hostname:
            return parsed_origin.hostname.lower()

    referer = request.headers.get('Referer')
    if referer:
        parsed_referer = urlparse(referer)
        if parsed_referer.hostname:
            return parsed_referer.hostname.lower()

    return request.get_host().split(':', 1)[0].lower()


def is_allowed_host(api_key, hostname):
    allowed_hosts = [host for host in api_key.allowed_hosts.all() if host.active]
    if not allowed_hosts:
        return True

    for allowed_host in allowed_hosts:
        pattern = allowed_host.hostname.lower()
        if pattern == '*':
            return True
        if pattern.startswith('*.') and hostname.endswith(pattern[1:]):
            return True
        if pattern == hostname:
            return True
    return False


def get_active_subscription(organization):
    try:
        subscription = organization.subscription
    except Subscription.DoesNotExist:
        return None

    if subscription.status in (Subscription.ACTIVE, Subscription.TRIALING):
        if (
            getattr(settings, 'MAPIT_REQUIRE_STRIPE_SUBSCRIPTION', False)
            and not subscription.stripe_subscription_id
            and not subscription.plan.is_free
        ):
            return None
        return subscription
    return None


def plan_allows_product(plan, product):
    return plan.features.filter(product=product, enabled=True).exists()

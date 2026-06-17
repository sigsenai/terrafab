from django.conf import settings

from accounts.billing import assign_free_subscription, get_default_free_plan
from accounts.login_security import get_client_ip, hash_identifier
from accounts.models import Organization


PUBLIC_ACCESS_ORGANIZATION_SLUG = 'public-api-access'


def anonymous_api_access_enabled():
    return getattr(settings, 'MAPIT_ANONYMOUS_API_ACCESS_ENABLED', True)


def get_anonymous_client_key(request):
    ip_address = get_client_ip(request) or 'unknown'
    return hash_identifier('anonymous-api:%s' % ip_address)


def get_public_access_organization():
    organization, _created = Organization.objects.get_or_create(
        slug=PUBLIC_ACCESS_ORGANIZATION_SLUG,
        defaults={'name': 'Public API access'},
    )
    free_plan = get_default_free_plan()
    if free_plan is not None:
        assign_free_subscription(organization, free_plan)
    return organization

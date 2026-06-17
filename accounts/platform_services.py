from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

from accounts.models import ExternalServiceConnection


@dataclass(frozen=True)
class PeliasSettings:
    enabled: bool
    base_url: str
    api_key: str
    timeout_seconds: int


@dataclass(frozen=True)
class MartinSettings:
    enabled: bool
    base_url: str
    api_key: str
    public_prefix: str
    default_tile_source: str
    max_zoom: int
    timeout_seconds: int


def get_pelias_settings():
    connection = _get_connection(ExternalServiceConnection.PELIAS)
    if connection is not None and connection.base_url:
        return PeliasSettings(
            enabled=connection.enabled,
            base_url=connection.base_url.rstrip('/'),
            api_key=connection.api_key,
            timeout_seconds=connection.timeout_seconds,
        )
    return PeliasSettings(
        enabled=False,
        base_url='',
        api_key='',
        timeout_seconds=30,
    )


def get_martin_settings():
    connection = _get_connection(ExternalServiceConnection.MARTIN)
    if connection is not None and connection.base_url:
        return MartinSettings(
            enabled=connection.enabled,
            base_url=connection.base_url.rstrip('/'),
            api_key=connection.api_key,
            public_prefix=connection.public_prefix or settings.MAPIT_MARTIN_PUBLIC_PREFIX,
            default_tile_source=(
                connection.default_tile_source or settings.MAPIT_MARTIN_TILE_SOURCE
            ),
            max_zoom=connection.max_zoom or settings.MAPIT_MARTIN_MAX_ZOOM,
            timeout_seconds=connection.timeout_seconds,
        )
    return MartinSettings(
        enabled=settings.MAPIT_MARTIN_ENABLED,
        base_url='',
        api_key='',
        public_prefix=settings.MAPIT_MARTIN_PUBLIC_PREFIX,
        default_tile_source=settings.MAPIT_MARTIN_TILE_SOURCE,
        max_zoom=settings.MAPIT_MARTIN_MAX_ZOOM,
        timeout_seconds=30,
    )


def probe_service_connection(connection):
    if not connection.base_url:
        return False, 'Base URL is not configured.'

    request = Request(
        connection.base_url.rstrip('/') + '/',
        method='GET',
        headers=_auth_headers(connection.api_key),
    )
    try:
        with urlopen(request, timeout=connection.timeout_seconds) as response:
            if response.status >= 500:
                return False, 'Server returned HTTP %s.' % response.status
            return True, 'Connected (HTTP %s).' % response.status
    except HTTPError as error:
        if error.code < 500:
            return True, 'Reachable (HTTP %s).' % error.code
        return False, 'Server returned HTTP %s.' % error.code
    except URLError as error:
        return False, str(error.reason)
    except TimeoutError:
        return False, 'Connection timed out after %ss.' % connection.timeout_seconds


def _get_connection(service):
    try:
        return ExternalServiceConnection.objects.get(service=service)
    except ExternalServiceConnection.DoesNotExist:
        return None


def _auth_headers(api_key):
    if not api_key:
        return {}
    return {'Authorization': 'Bearer %s' % api_key}

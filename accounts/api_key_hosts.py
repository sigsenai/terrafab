import re
from urllib.parse import urlparse

from accounts.models import ApiKeyAllowedHost

HOSTNAME_PATTERN = re.compile(
    r'^(\*|(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*)$'
)


def normalize_hostname(value):
    value = (value or '').strip().lower()
    if not value:
        return ''

    if '://' in value:
        parsed = urlparse(value)
        value = (parsed.hostname or '').lower()

    if value.endswith('/'):
        value = value.rstrip('/')

    return value


def parse_allowed_hostnames(raw):
    hostnames = []
    errors = []
    seen = set()

    for line in (raw or '').replace(',', '\n').split('\n'):
        hostname = normalize_hostname(line)
        if not hostname:
            continue
        if hostname in seen:
            continue
        seen.add(hostname)
        if not is_valid_hostname(hostname):
            errors.append('Invalid hostname: %s' % line.strip())
            continue
        hostnames.append(hostname)

    return hostnames, errors


def is_valid_hostname(hostname):
    return bool(HOSTNAME_PATTERN.match(hostname))


def attach_allowed_hosts(api_key, hostnames):
    created = []
    for hostname in hostnames:
        allowed_host, created_flag = ApiKeyAllowedHost.objects.get_or_create(
            api_key=api_key,
            hostname=hostname,
            defaults={'active': True},
        )
        if not created_flag and not allowed_host.active:
            allowed_host.active = True
            allowed_host.save(update_fields=['active'])
        created.append(allowed_host)
    return created


def active_hostnames(api_key):
    return list(
        api_key.allowed_hosts.filter(active=True)
        .order_by('hostname')
        .values_list('hostname', flat=True)
    )

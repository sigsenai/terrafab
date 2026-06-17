from django.conf import settings
from django.core.checks import Error, Tags, register


INSECURE_SECRET_KEYS = {
    '',
    'change-me-in-coolify',
    'gu^&xc)hoibh3x&s+9009jbn4d$!nq0lz+syx-^x8%z24!kfs4',
}


@register(Tags.security)
def production_security_check(app_configs, **kwargs):
    if not getattr(settings, 'MAPIT_PRODUCTION', False):
        return []

    errors = []
    if settings.DEBUG:
        errors.append(
            Error(
                'DEBUG must be False when MAPIT_PRODUCTION is true.',
                id='accounts.E001',
            )
        )

    if settings.SECRET_KEY in INSECURE_SECRET_KEYS:
        errors.append(
            Error(
                'DJANGO_SECRET_KEY must be set to a unique production secret.',
                id='accounts.E002',
            )
        )

    allowed_hosts = set(getattr(settings, 'ALLOWED_HOSTS', []))
    if not allowed_hosts or '*' in allowed_hosts:
        errors.append(
            Error(
                'ALLOWED_HOSTS must list explicit production hostnames.',
                id='accounts.E003',
            )
        )

    if not settings.SESSION_COOKIE_SECURE:
        errors.append(
            Error(
                'SESSION_COOKIE_SECURE must be True in production.',
                id='accounts.E004',
            )
        )

    if not settings.CSRF_COOKIE_SECURE:
        errors.append(
            Error(
                'CSRF_COOKIE_SECURE must be True in production.',
                id='accounts.E005',
            )
        )

    if not settings.SECURE_SSL_REDIRECT:
        errors.append(
            Error(
                'SECURE_SSL_REDIRECT must be True in production.',
                id='accounts.E006',
            )
        )

    if settings.SECURE_HSTS_SECONDS <= 0:
        errors.append(
            Error(
                'SECURE_HSTS_SECONDS must be greater than 0 in production.',
                id='accounts.E007',
            )
        )

    if getattr(settings, 'ACCOUNT_EMAIL_VERIFICATION', '') != 'mandatory':
        errors.append(
            Error(
                'ACCOUNT_EMAIL_VERIFICATION must be mandatory in production.',
                id='accounts.E008',
            )
        )

    if getattr(settings, 'EMAIL_DELIVERY', '') not in ('live', 'smtp'):
        errors.append(
            Error(
                'EMAIL_DELIVERY must be live or smtp in production.',
                id='accounts.E009',
            )
        )

    if not getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED', False):
        errors.append(
            Error(
                'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED must be True in production.',
                id='accounts.E015',
            )
        )

    if not getattr(settings, 'STAFF_MFA_REQUIRED', False):
        errors.append(
            Error(
                'STAFF_MFA_REQUIRED must be True in production.',
                id='accounts.E016',
            )
        )

    if getattr(settings, 'MAPIT_REQUIRE_STRIPE_SUBSCRIPTION', False):
        if not getattr(settings, 'DJSTRIPE_ENABLED', False):
            errors.append(
                Error(
                    'DJSTRIPE_ENABLED must be True when Stripe subscriptions are required.',
                    id='accounts.E010',
                )
            )

        if not getattr(settings, 'STRIPE_LIVE_MODE', False):
            errors.append(
                Error(
                    'STRIPE_LIVE_MODE must be True when Stripe subscriptions are required in production.',
                    id='accounts.E011',
                )
            )

        if not getattr(settings, 'STRIPE_SECRET_KEY', ''):
            errors.append(
                Error(
                    'STRIPE_SECRET_KEY must be configured when Stripe subscriptions are required.',
                    id='accounts.E012',
                )
            )

        if not getattr(settings, 'STRIPE_PUBLISHABLE_KEY', ''):
            errors.append(
                Error(
                    'STRIPE_PUBLISHABLE_KEY must be configured when Stripe subscriptions are required.',
                    id='accounts.E013',
                )
            )

        if not getattr(settings, 'DJSTRIPE_WEBHOOK_SECRET', ''):
            errors.append(
                Error(
                    'DJSTRIPE_WEBHOOK_SECRET must be configured when Stripe subscriptions are required.',
                    id='accounts.E014',
                )
            )

    return errors

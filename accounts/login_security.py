import hashlib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from accounts.models import LoginAttempt, User


DEFAULT_LOGIN_PATHS = ('/accounts/login/',)


class LoginRateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if should_check_request(request):
            blocked, retry_after = is_login_blocked(request)
            if blocked:
                response = HttpResponse(
                    'Too many failed login attempts. Try again later.',
                    status=429,
                    content_type='text/plain',
                )
                response['Retry-After'] = str(retry_after)
                return response

        return self.get_response(request)


class StaffMFARequiredMiddleware:
    allowed_prefixes = (
        '/accounts/2fa/',
        '/accounts/email/',
        '/accounts/logout/',
        '/accounts/password/',
        '/health',
        '/ready',
        '/static/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self.should_require_mfa(request):
            return redirect(reverse('mfa_activate_totp'))
        return self.get_response(request)

    def should_require_mfa(self, request):
        if not getattr(settings, 'STAFF_MFA_REQUIRED', False):
            return False
        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return False
        if not (user.is_staff or user.is_superuser):
            return False
        if request.path.startswith(self.allowed_prefixes):
            return False

        from allauth.mfa.models import Authenticator
        from allauth.mfa.utils import is_mfa_enabled

        return not is_mfa_enabled(
            user,
            [Authenticator.Type.TOTP, Authenticator.Type.WEBAUTHN],
        )


def should_check_request(request):
    if not getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED', True):
        return False
    if request.method != 'POST':
        return False
    return request.path in getattr(
        settings,
        'ACCOUNT_LOGIN_RATE_LIMIT_PATHS',
        DEFAULT_LOGIN_PATHS,
    )


def is_login_blocked(request):
    now = timezone.now()
    retry_after_values = []
    for scope, identifier in get_request_identifiers(request):
        try:
            attempt = LoginAttempt.objects.get(
                scope=scope,
                identifier_hash=hash_identifier(identifier),
            )
        except LoginAttempt.DoesNotExist:
            continue
        if attempt.blocked_until and attempt.blocked_until > now:
            retry_after_values.append(
                max(1, int((attempt.blocked_until - now).total_seconds()))
            )
    if retry_after_values:
        return True, max(retry_after_values)
    return False, None


def register_login_signal_handlers():
    user_login_failed.connect(record_login_failure, dispatch_uid='accounts.login_failed')
    user_logged_in.connect(clear_login_failures, dispatch_uid='accounts.login_success')


def record_login_failure(sender, credentials, request=None, **kwargs):
    if not getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED', True):
        return

    identifiers = get_failure_identifiers(credentials, request)
    for scope, identifier in identifiers:
        record_failure(scope, identifier)


def clear_login_failures(sender, request, user, **kwargs):
    if not getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_ENABLED', True):
        return

    identifiers = [(LoginAttempt.EMAIL, user.email)]
    if request is not None:
        identifiers.append((LoginAttempt.IP, get_client_ip(request)))

    for scope, identifier in identifiers:
        LoginAttempt.objects.filter(
            scope=scope,
            identifier_hash=hash_identifier(identifier),
        ).delete()


def get_failure_identifiers(credentials, request):
    identifiers = []
    login = ''
    if credentials:
        login = (
            credentials.get('email')
            or credentials.get('login')
            or credentials.get('username')
            or ''
        )
    if not login and request is not None:
        login = request.POST.get('email') or request.POST.get('login') or ''

    login = normalize_login(login)
    if login:
        identifiers.append((LoginAttempt.EMAIL, login))
    if request is not None:
        identifiers.append((LoginAttempt.IP, get_client_ip(request)))
    return identifiers


def get_request_identifiers(request):
    identifiers = []
    login = normalize_login(
        request.POST.get('email') or request.POST.get('login') or ''
    )
    if login:
        identifiers.append((LoginAttempt.EMAIL, login))
    identifiers.append((LoginAttempt.IP, get_client_ip(request)))
    return identifiers


def record_failure(scope, identifier):
    now = timezone.now()
    window_seconds = getattr(
        settings,
        'ACCOUNT_LOGIN_RATE_LIMIT_WINDOW_SECONDS',
        900,
    )
    failure_limit = getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_FAILURE_LIMIT', 5)
    block_seconds = getattr(settings, 'ACCOUNT_LOGIN_RATE_LIMIT_BLOCK_SECONDS', 900)
    window_start = now - timedelta(seconds=window_seconds)

    with transaction.atomic():
        attempt, _created = LoginAttempt.objects.select_for_update().get_or_create(
            scope=scope,
            identifier_hash=hash_identifier(identifier),
            defaults={
                'failures': 0,
                'first_attempt_at': now,
                'last_failure_at': now,
            },
        )
        if attempt.first_attempt_at < window_start:
            attempt.failures = 0
            attempt.first_attempt_at = now
            attempt.blocked_until = None

        attempt.failures += 1
        attempt.last_failure_at = now
        if attempt.failures >= failure_limit:
            attempt.blocked_until = now + timedelta(seconds=block_seconds)
        attempt.save(
            update_fields=[
                'failures',
                'first_attempt_at',
                'last_failure_at',
                'blocked_until',
            ]
        )


def normalize_login(login):
    login = str(login or '').strip()
    if '@' in login:
        return User.objects.normalize_email(login)
    return login.lower()


def get_client_ip(request):
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded_for:
        return forwarded_for.split(',', 1)[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def hash_identifier(identifier):
    return hashlib.sha256(str(identifier).encode('utf-8')).hexdigest()

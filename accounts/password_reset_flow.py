import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone

from accounts.login_security import get_client_ip, hash_identifier, normalize_login
from accounts.models import PasswordResetVerification


logger = logging.getLogger('accounts.password_reset')

PASSWORD_RESET_VERIFICATION_SESSION_KEY = 'password_reset_verification_id'
PASSWORD_RESET_EMAIL_SESSION_KEY = 'password_reset_email'
PASSWORD_RESET_ATTEMPTS_SESSION_KEY = 'password_reset_attempts'


class PasswordResetError(Exception):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


def get_verification_ttl():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_CODE_TTL_SECONDS', 900))


def get_send_limit_per_email():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_SEND_LIMIT_PER_EMAIL', 3))


def get_send_limit_per_ip():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_SEND_LIMIT_PER_IP', 10))


def get_resend_cooldown():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_RESEND_COOLDOWN_SECONDS', 60))


def get_max_verification_attempts():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_MAX_ATTEMPTS', 5))


def get_send_window():
    return int(getattr(settings, 'SIGNUP_VERIFICATION_SEND_WINDOW_SECONDS', 3600))


def generate_verification_code():
    length = int(getattr(settings, 'SIGNUP_VERIFICATION_CODE_LENGTH', 6))
    upper = 10 ** length
    return str(secrets.randbelow(upper)).zfill(length)


def check_send_rate_limits(email, ip_address):
    window_start = timezone.now() - timedelta(seconds=get_send_window())
    email_count = PasswordResetVerification.objects.filter(
        email=email,
        created_at__gte=window_start,
    ).count()
    if email_count >= get_send_limit_per_email():
        raise PasswordResetError(
            'Too many password reset codes sent to this email address. Try again later.',
            retry_after=get_send_window(),
        )

    if ip_address:
        ip_count = PasswordResetVerification.objects.filter(
            ip_address=ip_address,
            created_at__gte=window_start,
        ).count()
        if ip_count >= get_send_limit_per_ip():
            raise PasswordResetError(
                'Too many password reset codes sent from this network. Try again later.',
                retry_after=get_send_window(),
            )


def check_resend_cooldown(verification):
    elapsed = (timezone.now() - verification.last_sent_at).total_seconds()
    cooldown = get_resend_cooldown()
    if elapsed < cooldown:
        raise PasswordResetError(
            'Please wait before requesting another code.',
            retry_after=int(cooldown - elapsed),
        )


def send_verification_email(verification, code):
    subject = getattr(
        settings,
        'PASSWORD_RESET_VERIFICATION_EMAIL_SUBJECT',
        'Your Terrafab password reset code',
    )
    message = (
        'Your Terrafab password reset code is: %s\n\n'
        'This code expires in %s minutes.\n\n'
        'If you did not request a password reset, you can ignore this email.'
    ) % (
        code,
        max(1, get_verification_ttl() // 60),
    )
    from_email = getattr(
        settings,
        'DEFAULT_FROM_EMAIL',
        'noreply@example.com',
    )
    send_mail(subject, message, from_email, [verification.email], fail_silently=False)


def create_password_reset_request(request, email):
    User = get_user_model()
    email = normalize_login(email)
    user = User.objects.filter(email=email, is_active=True).first()
    ip_address = get_client_ip(request) or None

    request.session[PASSWORD_RESET_EMAIL_SESSION_KEY] = email
    request.session.pop(PASSWORD_RESET_VERIFICATION_SESSION_KEY, None)
    request.session.pop(PASSWORD_RESET_ATTEMPTS_SESSION_KEY, None)
    request.session.modified = True

    if user is None:
        logger.info('password_reset_unknown_email email_hash=%s', hash_identifier(email))
        return None

    check_send_rate_limits(email, ip_address)

    code = generate_verification_code()
    now = timezone.now()
    verification = PasswordResetVerification.objects.create(
        email=email,
        user=user,
        code_hash=PasswordResetVerification.hash_code(code),
        ip_address=ip_address,
        last_sent_at=now,
        expires_at=now + timedelta(seconds=get_verification_ttl()),
    )
    send_verification_email(verification, code)
    logger.info('password_reset_verification_sent email_hash=%s', hash_identifier(email))
    return verification


def resend_verification_code(request, verification):
    if verification.is_completed:
        raise PasswordResetError('This password reset has already been completed.')
    if verification.is_expired:
        raise PasswordResetError(
            'This verification code has expired. Request a new password reset.',
        )

    check_send_rate_limits(verification.email, verification.ip_address)
    check_resend_cooldown(verification)

    code = generate_verification_code()
    now = timezone.now()
    verification.code_hash = PasswordResetVerification.hash_code(code)
    verification.send_count += 1
    verification.last_sent_at = now
    verification.expires_at = now + timedelta(seconds=get_verification_ttl())
    verification.verification_attempts = 0
    verification.save(update_fields=[
        'code_hash',
        'send_count',
        'last_sent_at',
        'expires_at',
        'verification_attempts',
    ])
    send_verification_email(verification, code)
    logger.info(
        'password_reset_verification_resent email_hash=%s',
        hash_identifier(verification.email),
    )
    return verification


def verify_code(request, verification, code):
    if verification.is_completed:
        raise PasswordResetError('This password reset has already been completed.')
    if verification.is_expired:
        raise PasswordResetError(
            'This verification code has expired. Request a new password reset.',
        )

    verification.verification_attempts += 1
    verification.save(update_fields=['verification_attempts'])

    if verification.verification_attempts > get_max_verification_attempts():
        raise PasswordResetError(
            'Too many incorrect codes. Request a new password reset.',
        )

    if not verification.matches_code(code):
        raise PasswordResetError('Incorrect verification code.')

    verification.code_verified_at = timezone.now()
    verification.save(update_fields=['code_verified_at'])
    return verification


def record_unknown_email_attempt(request):
    attempts = int(request.session.get(PASSWORD_RESET_ATTEMPTS_SESSION_KEY, 0)) + 1
    request.session[PASSWORD_RESET_ATTEMPTS_SESSION_KEY] = attempts
    request.session.modified = True
    if attempts > get_max_verification_attempts():
        raise PasswordResetError(
            'Too many incorrect codes. Request a new password reset.',
        )
    raise PasswordResetError('Incorrect verification code.')


def complete_password_reset(verification, password):
    if verification.is_completed:
        raise PasswordResetError('This password reset has already been completed.')
    if not verification.is_code_verified:
        raise PasswordResetError('Verify your email code before setting a new password.')
    if verification.is_expired:
        raise PasswordResetError(
            'This verification code has expired. Request a new password reset.',
        )

    user = verification.user
    user.set_password(password)
    user.save(update_fields=['password'])

    verification.completed_at = timezone.now()
    verification.save(update_fields=['completed_at'])
    return user


def clear_password_reset_session(request):
    request.session.pop(PASSWORD_RESET_VERIFICATION_SESSION_KEY, None)
    request.session.pop(PASSWORD_RESET_EMAIL_SESSION_KEY, None)
    request.session.pop(PASSWORD_RESET_ATTEMPTS_SESSION_KEY, None)
    request.session.modified = True

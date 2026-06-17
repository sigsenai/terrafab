import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.billing import assign_free_subscription
from accounts.login_security import get_client_ip, hash_identifier, normalize_login
from accounts.models import (
    AuditLog,
    Organization,
    OrganizationMembership,
    Plan,
    SignupVerification,
    Subscription,
)


logger = logging.getLogger('accounts.signup')

SIGNUP_WIZARD_SESSION_KEY = 'signup_wizard'
SIGNUP_VERIFICATION_SESSION_KEY = 'signup_verification_id'


class SignupWizardError(Exception):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


def get_wizard_data(request):
    return request.session.get(SIGNUP_WIZARD_SESSION_KEY, {})


def set_wizard_data(request, data):
    request.session[SIGNUP_WIZARD_SESSION_KEY] = data
    request.session.modified = True


def clear_wizard_session(request):
    request.session.pop(SIGNUP_WIZARD_SESSION_KEY, None)
    request.session.pop(SIGNUP_VERIFICATION_SESSION_KEY, None)
    request.session.modified = True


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
    email_count = SignupVerification.objects.filter(
        email=email,
        created_at__gte=window_start,
    ).count()
    if email_count >= get_send_limit_per_email():
        raise SignupWizardError(
            'Too many verification codes sent to this email address. Try again later.',
            retry_after=get_send_window(),
        )

    if ip_address:
        ip_count = SignupVerification.objects.filter(
            ip_address=ip_address,
            created_at__gte=window_start,
        ).count()
        if ip_count >= get_send_limit_per_ip():
            raise SignupWizardError(
                'Too many verification codes sent from this network. Try again later.',
                retry_after=get_send_window(),
            )


def check_resend_cooldown(verification):
    elapsed = (timezone.now() - verification.last_sent_at).total_seconds()
    cooldown = get_resend_cooldown()
    if elapsed < cooldown:
        raise SignupWizardError(
            'Please wait before requesting another code.',
            retry_after=int(cooldown - elapsed),
        )


def send_verification_email(verification, code):
    subject = getattr(
        settings,
        'SIGNUP_VERIFICATION_EMAIL_SUBJECT',
        'Your Terrafab verification code',
    )
    message = (
        'Your Terrafab verification code is: %s\n\n'
        'This code expires in %s minutes.'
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


def create_verification_request(request, wizard_data):
    User = get_user_model()
    email = normalize_login(wizard_data['email'])
    if User.objects.filter(email=email).exists():
        raise SignupWizardError('An account with this email already exists.')

    plan = Plan.objects.filter(code=wizard_data['plan_code'], active=True).first()
    if plan is None:
        raise SignupWizardError('Choose a valid plan.')

    ip_address = get_client_ip(request) or None
    check_send_rate_limits(email, ip_address)

    code = generate_verification_code()
    now = timezone.now()
    verification = SignupVerification.objects.create(
        email=email,
        password=make_password(wizard_data['password']),
        plan=plan,
        discount_code=wizard_data.get('discount_code', '').strip(),
        organization_name=wizard_data.get('organization_name', '').strip(),
        accepts_marketing=bool(wizard_data.get('accepts_marketing')),
        code_hash=SignupVerification.hash_code(code),
        ip_address=ip_address,
        last_sent_at=now,
        expires_at=now + timedelta(seconds=get_verification_ttl()),
    )
    send_verification_email(verification, code)
    logger.info('signup_verification_sent email_hash=%s', hash_identifier(email))
    return verification


def resend_verification_code(request, verification):
    if verification.is_completed:
        raise SignupWizardError('This signup has already been completed.')
    if verification.is_expired:
        raise SignupWizardError('This verification code has expired. Start signup again.')

    check_send_rate_limits(verification.email, verification.ip_address)
    check_resend_cooldown(verification)

    code = generate_verification_code()
    now = timezone.now()
    verification.code_hash = SignupVerification.hash_code(code)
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
    logger.info('signup_verification_resent email_hash=%s', hash_identifier(verification.email))
    return verification


def verify_code_and_complete_signup(request, verification, code):
    if verification.is_completed:
        raise SignupWizardError('This signup has already been completed.')
    if verification.is_expired:
        raise SignupWizardError('This verification code has expired. Start signup again.')

    verification.verification_attempts += 1
    verification.save(update_fields=['verification_attempts'])

    if verification.verification_attempts > get_max_verification_attempts():
        raise SignupWizardError(
            'Too many incorrect codes. Start signup again or request a new code.',
        )

    if not verification.matches_code(code):
        raise SignupWizardError('Incorrect verification code.')

    return complete_verified_signup(request, verification)


def default_organization_name(email, organization_name):
    if organization_name:
        return organization_name
    local_part = email.split('@', 1)[0]
    cleaned = local_part.replace('.', ' ').replace('_', ' ').replace('-', ' ').strip()
    return cleaned.title() or 'My organization'


def unique_organization_slug(base_slug):
    slug = slugify(base_slug) or 'organization'
    slug = slug[:50]
    candidate = slug
    suffix = 2
    while Organization.objects.filter(slug=candidate).exists():
        suffix_text = '-%d' % suffix
        candidate = '%s%s' % (slug[:50 - len(suffix_text)], suffix_text)
        suffix += 1
    return candidate


@transaction.atomic
def complete_verified_signup(request, verification):
    User = get_user_model()
    if User.objects.filter(email=verification.email).exists():
        raise SignupWizardError('An account with this email already exists.')

    user = User(
        email=verification.email,
        password=verification.password,
        accepts_marketing=verification.accepts_marketing,
        is_active=True,
    )
    user.save()

    try:
        from allauth.account.models import EmailAddress

        EmailAddress.objects.create(
            user=user,
            email=verification.email,
            verified=True,
            primary=True,
        )
    except Exception:
        logger.exception('signup_email_address_create_failed email=%s', verification.email)

    org_name = default_organization_name(
        verification.email,
        verification.organization_name,
    )
    organization = Organization.objects.create(
        name=org_name,
        slug=unique_organization_slug(org_name),
        signup_discount_code=verification.discount_code,
    )
    membership = OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.OWNER,
    )

    plan = verification.plan
    if plan.is_free:
        assign_free_subscription(organization, plan)
    else:
        Subscription.objects.update_or_create(
            organization=organization,
            defaults={
                'plan': plan,
                'status': Subscription.INCOMPLETE,
                'stripe_subscription_id': None,
            },
        )

    verification.completed_at = timezone.now()
    verification.save(update_fields=['completed_at'])

    AuditLog.record(
        action=AuditLog.ORGANIZATION_CREATED,
        actor=user,
        organization=organization,
        target=organization,
        request=request,
        metadata={
            'owner_membership_id': membership.pk,
            'signup_plan_code': plan.code,
            'signup_discount_code': verification.discount_code,
        },
    )

    return user, organization, plan

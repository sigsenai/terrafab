import datetime
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.models import BillingAccount, Organization, Plan, Subscription


logger = logging.getLogger('mapit.billing')

STRIPE_API_VERSION = '2026-02-25.clover'

ACTIVE_API_STATUSES = (Subscription.ACTIVE, Subscription.TRIALING)
MANAGE_BILLING_ROLES = (
    'owner',
    'admin',
    'billing',
)

STRIPE_STATUS_MAP = {
    'active': Subscription.ACTIVE,
    'trialing': Subscription.TRIALING,
    'past_due': Subscription.PAST_DUE,
    'canceled': Subscription.CANCELED,
    'cancelled': Subscription.CANCELED,
    'incomplete': Subscription.INCOMPLETE,
    'incomplete_expired': Subscription.CANCELED,
    'unpaid': Subscription.UNPAID,
}


class BillingError(Exception):
    pass


def get_stripe():
    try:
        import stripe
    except ImportError as error:
        raise BillingError(
            'The stripe package is not installed. Rebuild the image after '
            'enabling dj-stripe dependencies.'
        ) from error

    stripe.api_key = settings.STRIPE_SECRET_KEY
    stripe.api_version = getattr(settings, 'STRIPE_API_VERSION', STRIPE_API_VERSION)
    return stripe


def user_can_manage_billing(user, organization):
    if not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    return organization.memberships.filter(
        user=user,
        active=True,
        role__in=MANAGE_BILLING_ROLES,
    ).exists()


def get_billing_account(organization, user=None):
    billing_account, _created = BillingAccount.objects.get_or_create(
        organization=organization,
        defaults={
            'billing_email': getattr(user, 'email', '') or '',
        },
    )
    if user is not None and user.email and not billing_account.billing_email:
        billing_account.billing_email = user.email
        billing_account.save(update_fields=['billing_email', 'updated_at'])
    return billing_account


def get_default_free_plan():
    return Plan.objects.filter(active=True, price_usd=0).order_by('order', 'code').first()


def assign_free_subscription(organization, plan):
    if not plan.active:
        raise BillingError('This plan is not active.')
    if not plan.is_free:
        raise BillingError('This plan requires paid checkout.')

    now = timezone.now()
    return Subscription.objects.update_or_create(
        organization=organization,
        defaults={
            'plan': plan,
            'status': Subscription.ACTIVE,
            'stripe_subscription_id': None,
            'current_period_start': now,
            'current_period_end': None,
            'cancel_at_period_end': False,
        },
    )[0]


def create_checkout_session(organization, plan, user, success_url, cancel_url):
    if not plan.active:
        raise BillingError('This plan is not active.')
    if plan.is_free:
        raise BillingError('This plan is free. Use free plan enrollment instead.')
    if not plan.stripe_price_id:
        raise BillingError('This plan is not mapped to a Stripe price.')

    stripe = get_stripe()
    billing_account = get_billing_account(organization, user=user)
    customer_id = ensure_stripe_customer(stripe, billing_account, user)

    session = stripe.checkout.Session.create(
        mode='subscription',
        customer=customer_id,
        line_items=[{'price': plan.stripe_price_id, 'quantity': 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=str(organization.pk),
        metadata={
            'organization_id': str(organization.pk),
            'organization_slug': organization.slug,
            'plan_code': plan.code,
        },
        subscription_data={
            'metadata': {
                'organization_id': str(organization.pk),
                'organization_slug': organization.slug,
                'plan_code': plan.code,
            },
        },
    )
    return session


def create_portal_session(organization, return_url):
    stripe = get_stripe()
    billing_account = get_billing_account(organization)
    if not billing_account.stripe_customer_id:
        raise BillingError('This organization does not have a Stripe customer.')

    return stripe.billing_portal.Session.create(
        customer=billing_account.stripe_customer_id,
        return_url=return_url,
    )


def ensure_stripe_customer(stripe, billing_account, user):
    if billing_account.stripe_customer_id:
        return billing_account.stripe_customer_id

    customer = stripe.Customer.create(
        email=billing_account.billing_email or getattr(user, 'email', '') or None,
        name=billing_account.organization.name,
        metadata={
            'organization_id': str(billing_account.organization_id),
            'organization_slug': billing_account.organization.slug,
        },
    )
    customer_id = get_value(customer, 'id')
    billing_account.stripe_customer_id = customer_id
    billing_account.save(update_fields=['stripe_customer_id', 'updated_at'])
    return customer_id


def construct_webhook_event(payload, signature):
    stripe = get_stripe()
    webhook_secret = getattr(settings, 'DJSTRIPE_WEBHOOK_SECRET', '')
    if not webhook_secret:
        raise BillingError('DJSTRIPE_WEBHOOK_SECRET is not configured.')
    return stripe.Webhook.construct_event(payload, signature, webhook_secret)


def handle_stripe_event(event):
    event_type = get_value(event, 'type')
    data_object = get_value(get_value(event, 'data', {}), 'object', {})

    if event_type == 'checkout.session.completed':
        return handle_checkout_completed(data_object)
    if event_type in (
        'customer.subscription.created',
        'customer.subscription.updated',
        'customer.subscription.deleted',
    ):
        return sync_subscription_from_stripe(data_object)
    if event_type == 'invoice.payment_failed':
        return handle_invoice_payment_failed(data_object)

    logger.info('ignored_stripe_event type=%s', event_type)
    return None


@transaction.atomic
def handle_checkout_completed(session):
    organization = find_organization_from_metadata(session)
    if organization is None:
        logger.warning(
            'checkout_completed_without_organization session_id=%s',
            get_value(session, 'id'),
        )
        return None

    billing_account = get_billing_account(organization)
    customer_id = get_value(session, 'customer')
    if customer_id and billing_account.stripe_customer_id != customer_id:
        billing_account.stripe_customer_id = customer_id
        billing_account.save(update_fields=['stripe_customer_id', 'updated_at'])

    subscription_id = get_value(session, 'subscription')
    if subscription_id:
        try:
            stripe_subscription = get_stripe().Subscription.retrieve(subscription_id)
        except Exception:
            logger.exception(
                'stripe_subscription_retrieve_failed subscription_id=%s',
                subscription_id,
            )
        else:
            return sync_subscription_from_stripe(stripe_subscription)

    plan = find_plan_from_metadata_or_price(session)
    if plan is None:
        logger.info(
            'checkout_completed_without_plan session_id=%s',
            get_value(session, 'id'),
        )
        return billing_account

    return Subscription.objects.update_or_create(
        organization=organization,
        defaults={
            'plan': plan,
            'status': Subscription.INCOMPLETE,
            'stripe_subscription_id': subscription_id or None,
        },
    )[0]


@transaction.atomic
def sync_subscription_from_stripe(stripe_subscription):
    organization = find_organization_from_metadata(stripe_subscription)
    customer_id = get_value(stripe_subscription, 'customer')
    if organization is None and customer_id:
        try:
            organization = BillingAccount.objects.get(
                stripe_customer_id=customer_id
            ).organization
        except BillingAccount.DoesNotExist:
            organization = None
    if organization is None:
        logger.warning(
            'stripe_subscription_without_organization subscription_id=%s',
            get_value(stripe_subscription, 'id'),
        )
        return None

    billing_account = get_billing_account(organization)
    if customer_id and billing_account.stripe_customer_id != customer_id:
        billing_account.stripe_customer_id = customer_id
        billing_account.save(update_fields=['stripe_customer_id', 'updated_at'])

    plan = find_plan_from_metadata_or_price(stripe_subscription)
    if plan is None:
        logger.warning(
            'stripe_subscription_without_plan subscription_id=%s',
            get_value(stripe_subscription, 'id'),
        )
        return None

    stripe_status = get_value(stripe_subscription, 'status') or Subscription.INCOMPLETE
    status = STRIPE_STATUS_MAP.get(stripe_status, Subscription.INCOMPLETE)
    if get_value(stripe_subscription, 'canceled_at') and status != Subscription.UNPAID:
        status = Subscription.CANCELED

    subscription, _created = Subscription.objects.update_or_create(
        organization=organization,
        defaults={
            'plan': plan,
            'status': status,
            'stripe_subscription_id': get_value(stripe_subscription, 'id') or None,
            'current_period_start': timestamp_to_datetime(
                get_value(stripe_subscription, 'current_period_start')
            ),
            'current_period_end': timestamp_to_datetime(
                get_value(stripe_subscription, 'current_period_end')
            ),
            'cancel_at_period_end': bool(
                get_value(stripe_subscription, 'cancel_at_period_end')
            ),
        },
    )
    return subscription


@transaction.atomic
def handle_invoice_payment_failed(invoice):
    customer_id = get_value(invoice, 'customer')
    subscription_id = get_value(invoice, 'subscription')

    billing_account = None
    if customer_id:
        try:
            billing_account = BillingAccount.objects.select_related(
                'organization'
            ).get(stripe_customer_id=customer_id)
        except BillingAccount.DoesNotExist:
            billing_account = None

    subscription = None
    if subscription_id:
        subscription = Subscription.objects.filter(
            stripe_subscription_id=subscription_id
        ).select_related('organization').first()
    if subscription is None and billing_account is not None:
        try:
            subscription = billing_account.organization.subscription
        except Subscription.DoesNotExist:
            subscription = None

    if subscription is not None and subscription.status != Subscription.CANCELED:
        subscription.status = Subscription.PAST_DUE
        subscription.save(update_fields=['status', 'updated_at'])

    if billing_account is not None:
        send_invoice_payment_failed_email(billing_account, invoice)

    return subscription or billing_account


def send_invoice_payment_failed_email(billing_account, invoice):
    recipient = billing_account.billing_email
    if not recipient:
        owner = billing_account.organization.memberships.filter(
            active=True,
            role='owner',
            user__email__isnull=False,
        ).select_related('user').first()
        recipient = owner.user.email if owner is not None else ''
    if not recipient:
        logger.warning(
            'invoice_payment_failed_without_recipient organization_id=%s',
            billing_account.organization_id,
        )
        return 0

    hosted_invoice_url = get_value(invoice, 'hosted_invoice_url') or ''
    body = (
        'We could not process the latest payment for %s.\n\n'
        'Please update your billing details to avoid interruption to API '
        'access.'
    ) % billing_account.organization.name
    if hosted_invoice_url:
        body += '\n\nInvoice: %s' % hosted_invoice_url

    return send_mail(
        'Payment failed for %s' % billing_account.organization.name,
        body,
        None,
        [recipient],
        fail_silently=False,
    )


def find_organization_from_metadata(stripe_object):
    metadata = get_value(stripe_object, 'metadata') or {}
    organization_id = get_value(metadata, 'organization_id')
    organization_slug = get_value(metadata, 'organization_slug')
    client_reference_id = get_value(stripe_object, 'client_reference_id')

    if organization_id or client_reference_id:
        organization = Organization.objects.filter(
            pk=organization_id or client_reference_id
        ).first()
        if organization is not None:
            return organization
    if organization_slug:
        return Organization.objects.filter(slug=organization_slug).first()
    return None


def find_plan_from_metadata_or_price(stripe_object):
    metadata = get_value(stripe_object, 'metadata') or {}
    plan_code = get_value(metadata, 'plan_code')
    if plan_code:
        plan = Plan.objects.filter(code=plan_code, active=True).first()
        if plan is not None:
            return plan

    price_id = get_price_id(stripe_object)
    if price_id:
        return Plan.objects.filter(stripe_price_id=price_id, active=True).first()
    return None


def get_price_id(stripe_object):
    line_items = get_value(stripe_object, 'items')
    line_data = get_value(line_items, 'data') or []
    if line_data:
        price = get_value(line_data[0], 'price') or {}
        price_id = get_value(price, 'id')
        if price_id:
            return price_id

    display_items = get_value(stripe_object, 'display_items') or []
    if display_items:
        price = get_value(display_items[0], 'price') or {}
        price_id = get_value(price, 'id')
        if price_id:
            return price_id

    return get_value(stripe_object, 'price')


def timestamp_to_datetime(timestamp):
    if not timestamp:
        return None
    value = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc)
    if timezone.is_naive(value):
        return value
    if settings.USE_TZ:
        return value
    return timezone.make_naive(value, datetime.timezone.utc)


def get_value(data, key, default=None):
    if data is None:
        return default
    if isinstance(data, dict):
        return data.get(key, default)
    return getattr(data, key, default)

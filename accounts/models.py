import hashlib
import hmac
import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('The Email must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    accepts_marketing = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []


class PlatformAccess(models.Model):
    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ('access_platform_admin', 'Can access platform admin'),
            ('manage_platform_settings', 'Can manage platform settings'),
            ('view_support_dashboard', 'Can view support dashboard'),
            ('manage_organizations', 'Can manage organizations'),
            ('impersonate_users', 'Can impersonate users'),
            ('read_audit_logs', 'Can read audit logs'),
        ]


class Organization(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    signup_discount_code = models.CharField(max_length=64, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class OrganizationMembership(models.Model):
    OWNER = 'owner'
    ADMIN = 'admin'
    DEVELOPER = 'developer'
    BILLING = 'billing'
    VIEWER = 'viewer'

    ROLE_CHOICES = [
        (OWNER, 'Owner'),
        (ADMIN, 'Admin'),
        (DEVELOPER, 'Developer'),
        (BILLING, 'Billing'),
        (VIEWER, 'Viewer'),
    ]

    organization = models.ForeignKey(
        Organization,
        related_name='memberships',
        on_delete=models.CASCADE,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='organization_memberships',
        on_delete=models.CASCADE,
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('organization', 'user')]
        ordering = ('organization__name', 'user__email')

    def __str__(self):
        return '%s: %s' % (self.organization, self.get_role_display())


class OrganizationInvitation(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='invitations',
        on_delete=models.CASCADE,
    )
    email = models.EmailField()
    role = models.CharField(
        max_length=32,
        choices=OrganizationMembership.ROLE_CHOICES,
        default=OrganizationMembership.DEVELOPER,
    )
    token = models.CharField(max_length=128, unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='sent_organization_invitations',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='accepted_organization_invitations',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(
                fields=['organization', 'email', 'accepted_at'],
                name='accounts_oi_org_ema_0f9ec6_idx',
            ),
            models.Index(
                fields=['token'],
                name='accounts_oi_token_21f34b_idx',
            ),
        ]

    def __str__(self):
        return '%s -> %s' % (self.organization, self.email)

    @classmethod
    def issue(cls, organization, email, role, invited_by=None, days_valid=14):
        return cls.objects.create(
            organization=organization,
            email=User.objects.normalize_email(email),
            role=role,
            token=secrets.token_urlsafe(48),
            invited_by=invited_by,
            expires_at=timezone.now() + timedelta(days=days_valid),
        )

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()

    @property
    def is_pending(self):
        return self.accepted_at is None and not self.is_expired


class LoginAttempt(models.Model):
    EMAIL = 'email'
    IP = 'ip'

    SCOPE_CHOICES = [
        (EMAIL, 'Email'),
        (IP, 'IP address'),
    ]

    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES)
    identifier_hash = models.CharField(max_length=64)
    failures = models.PositiveIntegerField(default=0)
    first_attempt_at = models.DateTimeField()
    last_failure_at = models.DateTimeField()
    blocked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [('scope', 'identifier_hash')]
        ordering = ('-last_failure_at',)
        indexes = [
            models.Index(
                fields=['scope', 'identifier_hash'],
                name='accounts_la_scope__fd0d3c_idx',
            ),
            models.Index(
                fields=['blocked_until'],
                name='accounts_la_blocked_3b6e72_idx',
            ),
        ]

    def __str__(self):
        return '%s:%s' % (self.scope, self.identifier_hash[:12])


class SignupVerification(models.Model):
    email = models.EmailField(db_index=True)
    password = models.CharField(max_length=128)
    plan = models.ForeignKey(
        'Plan',
        related_name='signup_verifications',
        on_delete=models.PROTECT,
    )
    discount_code = models.CharField(max_length=64, blank=True)
    organization_name = models.CharField(max_length=255, blank=True)
    accepts_marketing = models.BooleanField(default=False)
    code_hash = models.CharField(max_length=64)
    send_count = models.PositiveIntegerField(default=1)
    verification_attempts = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    last_sent_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=['email', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self):
        return 'Signup verification for %s' % self.email

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_completed(self):
        return self.completed_at is not None

    @classmethod
    def hash_code(cls, code):
        return hashlib.sha256(code.encode('utf-8')).hexdigest()

    def matches_code(self, code):
        return hmac.compare_digest(self.code_hash, self.hash_code(code.strip()))


class PasswordResetVerification(models.Model):
    email = models.EmailField(db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='password_reset_verifications',
        on_delete=models.CASCADE,
    )
    code_hash = models.CharField(max_length=64)
    send_count = models.PositiveIntegerField(default=1)
    verification_attempts = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    last_sent_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    code_verified_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=['email', 'created_at']),
            models.Index(fields=['ip_address', 'created_at']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self):
        return 'Password reset verification for %s' % self.email

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_completed(self):
        return self.completed_at is not None

    @property
    def is_code_verified(self):
        return self.code_verified_at is not None

    @classmethod
    def hash_code(cls, code):
        return hashlib.sha256(code.encode('utf-8')).hexdigest()

    def matches_code(self, code):
        return hmac.compare_digest(self.code_hash, self.hash_code(code.strip()))


class ApiProduct(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ('code',)

    def __str__(self):
        return self.name


class ApiEndpointPattern(models.Model):
    ANY = 'ANY'
    GET = 'GET'
    POST = 'POST'
    PUT = 'PUT'
    PATCH = 'PATCH'
    DELETE = 'DELETE'

    METHOD_CHOICES = [
        (ANY, 'Any'),
        (GET, 'GET'),
        (POST, 'POST'),
        (PUT, 'PUT'),
        (PATCH, 'PATCH'),
        (DELETE, 'DELETE'),
    ]

    product = models.ForeignKey(
        ApiProduct,
        related_name='endpoint_patterns',
        on_delete=models.CASCADE,
    )
    method = models.CharField(max_length=16, choices=METHOD_CHOICES, default=GET)
    path_pattern = models.CharField(max_length=255)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = [('product', 'method', 'path_pattern')]
        ordering = ('product__code', 'method', 'path_pattern')

    def __str__(self):
        return '%s %s' % (self.method, self.path_pattern)


class ApiVersionManager(models.Manager):
    def current(self):
        return (
            self.get_queryset()
            .filter(active=True, default=True, retired=False)
            .order_by('-major', '-minor', '-id')
            .first()
        )

    def active_versions(self):
        return (
            self.get_queryset()
            .filter(active=True, retired=False)
            .order_by('major', 'minor')
        )

    def get_by_slug(self, slug):
        return (
            self.get_queryset()
            .filter(slug=slug, active=True, retired=False)
            .first()
        )


class ApiVersion(models.Model):
    slug = models.SlugField(max_length=20, unique=True)
    major = models.PositiveIntegerField(default=1)
    minor = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    default = models.BooleanField(default=False)
    deprecated = models.BooleanField(default=False)
    retired = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    deprecated_at = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)
    description = models.CharField(max_length=255, blank=True)
    default_generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='api_versions',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    objects = ApiVersionManager()

    class Meta:
        ordering = ('major', 'minor')
        constraints = [
            models.UniqueConstraint(
                fields=['default'],
                condition=Q(default=True),
                name='only_one_default_api_version',
            ),
        ]

    def __str__(self):
        status = 'active' if self.active else 'inactive'
        if self.deprecated:
            status = 'deprecated'
        if self.retired:
            status = 'retired'
        return '%s (%s)' % (self.slug, status)

    def as_dict(self):
        return {
            'slug': self.slug,
            'major': self.major,
            'minor': self.minor,
            'active': self.active,
            'default': self.default,
            'deprecated': self.deprecated,
            'retired': self.retired,
            'created': self.created,
            'activated_at': self.activated_at,
            'deprecated_at': self.deprecated_at,
            'retired_at': self.retired_at,
            'description': self.description,
            'default_generation': self.default_generation_id,
        }


class ApiKey(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='api_keys',
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    prefix = models.CharField(max_length=32, unique=True)
    key_hash = models.CharField(max_length=64, unique=True)
    key_suffix = models.CharField(
        max_length=8,
        blank=True,
        help_text='Last characters of the issued key, used for masked display.',
    )
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='created_api_keys',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('organization__name', 'name')

    def __str__(self):
        return '%s: %s' % (self.organization, self.name)

    @property
    def masked_key(self):
        if self.key_suffix:
            return '••••••••••••%s' % self.key_suffix
        if self.prefix:
            return '%s…' % self.prefix
        return '••••••••••••'

    @staticmethod
    def key_suffix_for(raw_key):
        return raw_key[-4:] if raw_key else ''

    @staticmethod
    def hash_key(raw_key):
        return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()

    @classmethod
    def generate_raw_key(cls, key_prefix='sk_live'):
        return '%s_%s' % (key_prefix, secrets.token_urlsafe(32))

    @classmethod
    def issue_key(cls, organization, name, created_by=None, key_prefix='sk_live', **extra_fields):
        raw_key = cls.generate_raw_key(key_prefix)
        api_key = cls.objects.create(
            organization=organization,
            name=name,
            prefix=raw_key[:32],
            key_hash=cls.hash_key(raw_key),
            key_suffix=cls.key_suffix_for(raw_key),
            created_by=created_by,
            **extra_fields
        )
        AuditLog.record(
            action=AuditLog.API_KEY_ISSUED,
            actor=created_by,
            organization=organization,
            api_key=api_key,
            target=api_key,
            metadata={
                'name': name,
                'prefix': api_key.prefix,
            },
        )
        return api_key, raw_key

    def rotate(self, actor=None, key_prefix='sk_live', request=None):
        old_prefix = self.prefix
        raw_key = self.generate_raw_key(key_prefix)
        self.prefix = raw_key[:32]
        self.key_hash = self.hash_key(raw_key)
        self.key_suffix = self.key_suffix_for(raw_key)
        self.active = True
        self.revoked_at = None
        self.save(update_fields=['prefix', 'key_hash', 'key_suffix', 'active', 'revoked_at'])
        AuditLog.record(
            action=AuditLog.API_KEY_ROTATED,
            actor=actor,
            organization=self.organization,
            api_key=self,
            target=self,
            request=request,
            metadata={
                'old_prefix': old_prefix,
                'new_prefix': self.prefix,
            },
        )
        return raw_key

    def revoke(self, actor=None, request=None, reason=''):
        was_active = self.active
        self.active = False
        self.revoked_at = timezone.now()
        self.save(update_fields=['active', 'revoked_at'])
        AuditLog.record(
            action=AuditLog.API_KEY_REVOKED,
            actor=actor,
            organization=self.organization,
            api_key=self,
            target=self,
            request=request,
            metadata={
                'was_active': was_active,
                'reason': reason,
            },
        )

    def check_key(self, raw_key):
        return hmac.compare_digest(self.key_hash, self.hash_key(raw_key))

    def mark_used(self):
        self.last_used_at = timezone.now()
        self.save(update_fields=['last_used_at'])

    def active_allowed_hostnames(self):
        return [
            host.hostname
            for host in self.allowed_hosts.all()
            if host.active
        ]

    @property
    def has_host_restrictions(self):
        return any(host.active for host in self.allowed_hosts.all())


class ApiKeyAllowedHost(models.Model):
    api_key = models.ForeignKey(
        ApiKey,
        related_name='allowed_hosts',
        on_delete=models.CASCADE,
    )
    hostname = models.CharField(max_length=255)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = [('api_key', 'hostname')]
        ordering = ('api_key__organization__name', 'hostname')

    def __str__(self):
        return '%s: %s' % (self.api_key, self.hostname)


class ApiKeyVersionAccess(models.Model):
    api_key = models.ForeignKey(
        ApiKey,
        related_name='version_access',
        on_delete=models.CASCADE,
    )
    api_version = models.ForeignKey(
        ApiVersion,
        related_name='key_access',
        on_delete=models.CASCADE,
    )
    endpoint = models.ForeignKey(
        ApiEndpointPattern,
        related_name='key_access',
        on_delete=models.CASCADE,
    )
    allowed = models.BooleanField(default=True)
    max_zoom = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        unique_together = [('api_key', 'api_version', 'endpoint')]
        ordering = (
            'api_key__organization__name',
            'api_key__name',
            'api_version__slug',
        )

    def __str__(self):
        return '%s %s %s' % (self.api_key, self.api_version, self.endpoint)


class Plan(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    price_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0'),
        help_text='Monthly price in US dollars. Set to 0 for a free tier.',
    )
    price_label = models.CharField(
        max_length=64,
        blank=True,
        help_text='Optional display override on the pricing page. Leave blank to format from price USD.',
    )
    stripe_price_id = models.CharField(max_length=255, blank=True)
    active = models.BooleanField(default=True)
    is_popular = models.BooleanField(
        default=False,
        help_text='Highlight this plan as the recommended option in the customer dashboard.',
    )
    order = models.PositiveIntegerField(
        default=10,
        help_text='Display order in the customer dashboard (lower numbers appear first).',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('order', 'code')

    def save(self, *args, **kwargs):
        if self.is_popular:
            Plan.objects.filter(is_popular=True).exclude(pk=self.pk).update(is_popular=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def is_free(self):
        return Decimal(self.price_usd) == 0

    @property
    def display_price(self):
        if self.price_label:
            return self.price_label
        price = Decimal(self.price_usd)
        if price == 0:
            return 'Free'
        amount = price.quantize(Decimal('0.01'))
        if amount == amount.to_integral_value():
            return '$%s/mo' % int(amount)
        return '$%s/mo' % amount

    def pricing_bullets(self):
        from accounts.plans import plan_pricing_bullets
        return plan_pricing_bullets(self)

    def pricing_cta(self, user):
        from accounts.plans import plan_pricing_cta
        return plan_pricing_cta(self, user)


class PlanFeature(models.Model):
    plan = models.ForeignKey(
        Plan,
        related_name='features',
        on_delete=models.CASCADE,
    )
    product = models.ForeignKey(
        ApiProduct,
        related_name='plan_features',
        on_delete=models.CASCADE,
    )
    description = models.TextField(
        blank=True,
        help_text='One bullet per line for pricing and entitlements display.',
    )
    enabled = models.BooleanField(default=True)

    class Meta:
        unique_together = [('plan', 'product')]
        ordering = ('plan__code', 'product__code')

    def __str__(self):
        return '%s: %s' % (self.plan, self.product)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.enabled:
            from accounts.rate_limits import ensure_default_limit_for_product

            ensure_default_limit_for_product(self.plan, self.product)

    @property
    def description_lines(self):
        return [
            line.strip()
            for line in self.description.splitlines()
            if line.strip()
        ]


class PlanLimit(models.Model):
    TILE_REQUESTS = 'tile_requests'
    AUTOCOMPLETE_REQUESTS = 'autocomplete_requests'
    GEOCODING_REQUESTS = 'geocoding_requests'
    REVERSE_GEOCODING_REQUESTS = 'reverse_geocoding_requests'
    MAPIT_BOUNDARY_REQUESTS = 'mapit_boundary_requests'
    BULK_EXPORTS = 'bulk_exports'
    STORED_PROJECTS = 'stored_projects'
    API_KEYS = 'api_keys'

    METRIC_CHOICES = [
        (TILE_REQUESTS, 'Tile requests'),
        (AUTOCOMPLETE_REQUESTS, 'Autocomplete requests'),
        (GEOCODING_REQUESTS, 'Geocoding requests'),
        (REVERSE_GEOCODING_REQUESTS, 'Reverse geocoding requests'),
        (MAPIT_BOUNDARY_REQUESTS, 'MapIt boundary requests'),
        (BULK_EXPORTS, 'Bulk exports'),
        (STORED_PROJECTS, 'Stored projects'),
        (API_KEYS, 'API keys'),
    ]

    plan = models.ForeignKey(
        Plan,
        related_name='limits',
        on_delete=models.CASCADE,
    )
    metric = models.CharField(max_length=64, choices=METRIC_CHOICES)
    window_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Rolling window length in seconds (e.g. 180 for three minutes).',
    )
    limit_per_window = models.IntegerField(
        null=True,
        blank=True,
        help_text='Maximum requests allowed in each window (e.g. 180 for one per second).',
    )
    limit_per_minute = models.IntegerField(null=True, blank=True)
    limit_per_day = models.IntegerField(null=True, blank=True)
    limit_per_month = models.IntegerField(null=True, blank=True)

    class Meta:
        unique_together = [('plan', 'metric')]
        ordering = ('plan__code', 'metric')

    def __str__(self):
        return '%s: %s' % (self.plan, self.get_metric_display())

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.limit_per_window is not None and not self.window_seconds:
            raise ValidationError({
                'window_seconds': 'Set the window length when using limit per window.',
            })
        if self.window_seconds and self.limit_per_window is None:
            raise ValidationError({
                'limit_per_window': 'Set the request limit when using a custom window.',
            })


class BillingAccount(models.Model):
    organization = models.OneToOneField(
        Organization,
        related_name='billing_account',
        on_delete=models.CASCADE,
    )
    billing_email = models.EmailField(blank=True)
    stripe_customer_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('organization__name',)

    def __str__(self):
        return '%s billing' % self.organization


class Subscription(models.Model):
    ACTIVE = 'active'
    TRIALING = 'trialing'
    PAST_DUE = 'past_due'
    CANCELED = 'canceled'
    INCOMPLETE = 'incomplete'
    UNPAID = 'unpaid'

    STATUS_CHOICES = [
        (ACTIVE, 'Active'),
        (TRIALING, 'Trialing'),
        (PAST_DUE, 'Past due'),
        (CANCELED, 'Canceled'),
        (INCOMPLETE, 'Incomplete'),
        (UNPAID, 'Unpaid'),
    ]

    organization = models.OneToOneField(
        Organization,
        related_name='subscription',
        on_delete=models.CASCADE,
    )
    plan = models.ForeignKey(
        Plan,
        related_name='subscriptions',
        on_delete=models.PROTECT,
    )
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=INCOMPLETE)
    stripe_subscription_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('organization__name',)

    def __str__(self):
        return '%s subscription' % self.organization


class ApiUsageEvent(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='api_usage_events',
        on_delete=models.CASCADE,
    )
    api_key = models.ForeignKey(
        ApiKey,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    product = models.ForeignKey(
        ApiProduct,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    api_version = models.ForeignKey(
        ApiVersion,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    endpoint = models.ForeignKey(
        ApiEndpointPattern,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    metric = models.CharField(max_length=64, choices=PlanLimit.METRIC_CHOICES)
    method = models.CharField(max_length=16, default=ApiEndpointPattern.GET)
    path = models.CharField(max_length=255)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    request_id = models.CharField(max_length=128, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-occurred_at',)
        indexes = [
            models.Index(
                fields=['organization', 'occurred_at'],
                name='accounts_us_organiz_710582_idx',
            ),
            models.Index(
                fields=['api_key', 'occurred_at'],
                name='accounts_us_api_key_450171_idx',
            ),
            models.Index(
                fields=['product', 'occurred_at'],
                name='accounts_us_product_2da9b3_idx',
            ),
            models.Index(
                fields=['metric', 'occurred_at'],
                name='accounts_us_metric_f4991c_idx',
            ),
            models.Index(
                fields=['request_id'],
                name='accounts_us_request_2cfdb9_idx',
            ),
        ]

    def __str__(self):
        return '%s %s' % (self.method, self.path)


class RateLimitBucket(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='rate_limit_buckets',
        on_delete=models.CASCADE,
    )
    api_key = models.ForeignKey(
        ApiKey,
        related_name='rate_limit_buckets',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    client_key = models.CharField(
        max_length=64,
        blank=True,
        default='',
        help_text='Hashed client identifier for anonymous requests (empty for API keys).',
    )
    metric = models.CharField(max_length=64, choices=PlanLimit.METRIC_CHOICES)
    window_start = models.DateTimeField()
    window_seconds = models.PositiveIntegerField()
    count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [
            ('organization', 'api_key', 'client_key', 'metric', 'window_start', 'window_seconds'),
        ]
        ordering = ('-window_start', 'organization__name', 'metric')
        indexes = [
            models.Index(
                fields=['organization', 'metric', 'window_start'],
                name='accounts_rl_org_met_f9874d_idx',
            ),
            models.Index(
                fields=['api_key', 'metric', 'window_start'],
                name='accounts_rl_key_met_34e7bc_idx',
            ),
        ]

    def __str__(self):
        return '%s %s %s' % (self.organization, self.metric, self.window_start)


class AuditLog(models.Model):
    ADMIN_CREATE = 'admin.create'
    ADMIN_UPDATE = 'admin.update'
    ADMIN_DELETE = 'admin.delete'
    ADMIN_BULK_DELETE = 'admin.bulk_delete'
    API_KEY_ISSUED = 'api_key.issued'
    API_KEY_ROTATED = 'api_key.rotated'
    API_KEY_REVOKED = 'api_key.revoked'
    ORGANIZATION_CREATED = 'organization.created'
    ORGANIZATION_INVITED = 'organization.invited'
    ORGANIZATION_INVITE_ACCEPTED = 'organization.invite_accepted'
    ORGANIZATION_MEMBER_UPDATED = 'organization.member_updated'
    ORGANIZATION_MEMBER_REMOVED = 'organization.member_removed'
    ORGANIZATION_OWNER_TRANSFERRED = 'organization.owner_transferred'

    ACTION_CHOICES = [
        (ADMIN_CREATE, 'Admin create'),
        (ADMIN_UPDATE, 'Admin update'),
        (ADMIN_DELETE, 'Admin delete'),
        (ADMIN_BULK_DELETE, 'Admin bulk delete'),
        (API_KEY_ISSUED, 'API key issued'),
        (API_KEY_ROTATED, 'API key rotated'),
        (API_KEY_REVOKED, 'API key revoked'),
        (ORGANIZATION_CREATED, 'Organization created'),
        (ORGANIZATION_INVITED, 'Organization invited'),
        (ORGANIZATION_INVITE_ACCEPTED, 'Organization invite accepted'),
        (ORGANIZATION_MEMBER_UPDATED, 'Organization member updated'),
        (ORGANIZATION_MEMBER_REMOVED, 'Organization member removed'),
        (ORGANIZATION_OWNER_TRANSFERRED, 'Organization owner transferred'),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='audit_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    organization = models.ForeignKey(
        Organization,
        related_name='audit_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    api_key = models.ForeignKey(
        ApiKey,
        related_name='audit_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    action = models.CharField(max_length=64, choices=ACTION_CHOICES)
    target_model = models.CharField(max_length=128)
    target_pk = models.CharField(max_length=128, blank=True)
    target_repr = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-occurred_at',)
        indexes = [
            models.Index(
                fields=['action', 'occurred_at'],
                name='accounts_au_action_0e2cb0_idx',
            ),
            models.Index(
                fields=['target_model', 'target_pk'],
                name='accounts_au_target__b99cc3_idx',
            ),
            models.Index(
                fields=['organization', 'occurred_at'],
                name='accounts_au_organiz_89a48b_idx',
            ),
            models.Index(
                fields=['api_key', 'occurred_at'],
                name='accounts_au_api_key_1c7fd8_idx',
            ),
        ]

    def __str__(self):
        return '%s %s %s' % (
            self.occurred_at,
            self.action,
            self.target_repr or self.target_model,
        )

    @classmethod
    def record(
        cls,
        *,
        action,
        actor=None,
        organization=None,
        api_key=None,
        target=None,
        target_model='',
        target_pk='',
        target_repr='',
        metadata=None,
        request=None,
    ):
        if target is not None:
            target_model = target._meta.label
            target_pk = str(target.pk or '')
            target_repr = str(target)[:255]
            organization = organization or get_target_organization(target)
            api_key = api_key or get_target_api_key(target)

        ip_address = None
        user_agent = ''
        if request is not None:
            actor = actor or request.user if request.user.is_authenticated else actor
            ip_address = get_request_ip(request)
            user_agent = request.headers.get('User-Agent', '')

        return cls.objects.create(
            actor=actor,
            organization=organization,
            api_key=api_key,
            action=action,
            target_model=target_model,
            target_pk=target_pk,
            target_repr=target_repr,
            metadata=metadata or {},
            ip_address=ip_address,
            user_agent=user_agent,
        )


class ExternalServiceConnection(models.Model):
    PELIAS = 'pelias'
    MARTIN = 'martin'

    SERVICE_CHOICES = [
        (PELIAS, 'Pelias'),
        (MARTIN, 'Martin'),
    ]

    service = models.CharField(max_length=16, choices=SERVICE_CHOICES, unique=True)
    enabled = models.BooleanField(default=False)
    base_url = models.URLField(blank=True)
    api_key = models.CharField(max_length=255, blank=True)
    public_prefix = models.CharField(
        max_length=255,
        blank=True,
        help_text='Martin only: public URL prefix exposed to clients.',
    )
    default_tile_source = models.CharField(
        max_length=255,
        blank=True,
        help_text='Martin only: default tile source identifier.',
    )
    max_zoom = models.PositiveSmallIntegerField(
        default=18,
        help_text='Martin only: maximum zoom level.',
    )
    timeout_seconds = models.PositiveSmallIntegerField(default=30)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='updated_service_connections',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        ordering = ('service',)
        verbose_name = 'external service connection'

    def __str__(self):
        return self.get_service_display()

    @classmethod
    def get_for_service(cls, service):
        connection, _created = cls.objects.get_or_create(
            service=service,
            defaults=cls.default_values(service),
        )
        return connection

    @classmethod
    def default_values(cls, service):
        from django.conf import settings as django_settings

        if service == cls.MARTIN:
            return {
                'enabled': django_settings.MAPIT_MARTIN_ENABLED,
                'public_prefix': django_settings.MAPIT_MARTIN_PUBLIC_PREFIX,
                'default_tile_source': django_settings.MAPIT_MARTIN_TILE_SOURCE,
                'max_zoom': django_settings.MAPIT_MARTIN_MAX_ZOOM,
            }
        return {'enabled': False}


def get_target_organization(target):
    if isinstance(target, Organization):
        return target
    organization = getattr(target, 'organization', None)
    if isinstance(organization, Organization):
        return organization
    api_key = get_target_api_key(target)
    if api_key is not None:
        return api_key.organization
    return None


def get_target_api_key(target):
    if isinstance(target, ApiKey):
        return target
    api_key = getattr(target, 'api_key', None)
    if isinstance(api_key, ApiKey):
        return api_key
    return None


def get_request_ip(request):
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded_for:
        return forwarded_for.split(',', 1)[0].strip() or None
    return request.META.get('REMOTE_ADDR') or None

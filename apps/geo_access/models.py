from django.conf import settings
from django.db import models


class Organization(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_organization'
        ordering = ('name',)

    def __str__(self):
        return self.name


class ApiVersion(models.Model):
    slug = models.SlugField(max_length=20, unique=True)
    major = models.PositiveIntegerField(default=1)
    minor = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    default = models.BooleanField(default=False)
    deprecated = models.BooleanField(default=False)
    retired = models.BooleanField(default=False)
    description = models.CharField(max_length=255, blank=True)
    default_generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_api_versions',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_api_version'
        ordering = ('major', 'minor')

    def __str__(self):
        return self.slug


class ApiEndpoint(models.Model):
    api_version = models.ForeignKey(
        ApiVersion,
        related_name='endpoints',
        on_delete=models.CASCADE,
    )
    product_code = models.CharField(max_length=64)
    method = models.CharField(max_length=16, default='GET')
    path_pattern = models.CharField(max_length=255)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = 'geo_api_endpoint'
        unique_together = [('api_version', 'method', 'path_pattern')]
        ordering = ('api_version__slug', 'method', 'path_pattern')

    def __str__(self):
        return '%s %s' % (self.method, self.path_pattern)


class Plan(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    stripe_price_id = models.CharField(max_length=255, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_plan'
        ordering = ('code',)

    def __str__(self):
        return self.name


class ApiKey(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='api_keys',
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=255)
    prefix = models.CharField(max_length=32, unique=True)
    key_hash = models.CharField(max_length=64, unique=True)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='geo_api_keys',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'geo_api_key'
        ordering = ('organization__name', 'name')

    def __str__(self):
        return '%s: %s' % (self.organization, self.name)


class ApiKeyEndpointAccess(models.Model):
    api_key = models.ForeignKey(
        ApiKey,
        related_name='endpoint_access',
        on_delete=models.CASCADE,
    )
    endpoint = models.ForeignKey(
        ApiEndpoint,
        related_name='key_access',
        on_delete=models.CASCADE,
    )
    allowed = models.BooleanField(default=True)
    max_zoom = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'geo_api_key_endpoint_access'
        unique_together = [('api_key', 'endpoint')]
        ordering = ('api_key__prefix', 'endpoint__path_pattern')

    def __str__(self):
        return '%s -> %s' % (self.api_key, self.endpoint)


class ApiUsageEvent(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='usage_events',
        on_delete=models.CASCADE,
    )
    api_key = models.ForeignKey(
        ApiKey,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    endpoint = models.ForeignKey(
        ApiEndpoint,
        related_name='usage_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    metric = models.CharField(max_length=64)
    method = models.CharField(max_length=16, default='GET')
    path = models.CharField(max_length=255)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    request_id = models.CharField(max_length=128, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_api_usage_event'
        ordering = ('-occurred_at',)
        indexes = [
            models.Index(fields=['organization', 'occurred_at']),
            models.Index(fields=['metric', 'occurred_at']),
        ]

    def __str__(self):
        return '%s %s' % (self.method, self.path)


class ApiUsageRollup(models.Model):
    organization = models.ForeignKey(
        Organization,
        related_name='usage_rollups',
        on_delete=models.CASCADE,
    )
    metric = models.CharField(max_length=64)
    window_start = models.DateTimeField()
    window_seconds = models.PositiveIntegerField()
    count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_api_usage_rollup'
        unique_together = [('organization', 'metric', 'window_start', 'window_seconds')]
        ordering = ('-window_start', 'organization__name', 'metric')

    def __str__(self):
        return '%s %s @ %s' % (self.organization, self.metric, self.window_start)


class PlanEntitlement(models.Model):
    plan = models.ForeignKey(
        Plan,
        related_name='entitlements',
        on_delete=models.CASCADE,
    )
    feature_code = models.CharField(max_length=64)
    enabled = models.BooleanField(default=True)
    limit_per_minute = models.IntegerField(null=True, blank=True)
    limit_per_day = models.IntegerField(null=True, blank=True)
    limit_per_month = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = 'geo_plan_entitlement'
        unique_together = [('plan', 'feature_code')]
        ordering = ('plan__code', 'feature_code')

    def __str__(self):
        return '%s: %s' % (self.plan, self.feature_code)


class OrganizationSubscription(models.Model):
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
        db_table = 'geo_organization_subscription'
        ordering = ('organization__name',)

    def __str__(self):
        return '%s subscription' % self.organization

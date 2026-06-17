from django.contrib import admin
from django.contrib import messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils import timezone
from reversion.admin import VersionAdmin

from accounts.models import (
    ApiEndpointPattern,
    ApiKey,
    ApiKeyAllowedHost,
    ApiKeyVersionAccess,
    ApiProduct,
    ApiUsageEvent,
    ApiVersion,
    AuditLog,
    BillingAccount,
    LoginAttempt,
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    Plan,
    PlanFeature,
    PlanLimit,
    RateLimitBucket,
    PasswordResetVerification,
    SignupVerification,
    Subscription,
    User,
)


class AuditAdminMixin:
    audit_enabled = True

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not self.audit_enabled:
            return
        AuditLog.record(
            action=AuditLog.ADMIN_UPDATE if change else AuditLog.ADMIN_CREATE,
            request=request,
            target=obj,
            metadata={
                'changed_fields': list(form.changed_data) if form else [],
            },
        )

    def delete_model(self, request, obj):
        AuditLog.record(
            action=AuditLog.ADMIN_DELETE,
            request=request,
            target=obj,
        )
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        targets = [
            {
                'target_model': obj._meta.label,
                'target_pk': str(obj.pk or ''),
                'target_repr': str(obj)[:255],
            }
            for obj in queryset
        ]
        super().delete_queryset(request, queryset)
        for target in targets:
            AuditLog.record(
                action=AuditLog.ADMIN_BULK_DELETE,
                request=request,
                metadata={'bulk_delete': True},
                **target,
            )


class VersionedAuditedModelAdmin(AuditAdminMixin, VersionAdmin):
    pass


class AuditedModelAdmin(AuditAdminMixin, admin.ModelAdmin):
    pass


class OrganizationMembershipInline(admin.TabularInline):
    model = OrganizationMembership
    extra = 0
    autocomplete_fields = ('organization',)


class UserAdmin(AuditAdminMixin, VersionAdmin, BaseUserAdmin):
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Permissions', {
            'fields': (
                'is_active',
                'is_staff',
                'is_superuser',
                'groups',
                'user_permissions',
            ),
        }),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'usable_password', 'password1', 'password2'),
        }),
    )
    list_display = ('email', 'first_name', 'last_name', 'is_staff')
    ordering = ('email',)
    search_fields = ('email', 'first_name', 'last_name')
    inlines = (OrganizationMembershipInline,)


admin.site.register(User, UserAdmin)


class OrganizationAdmin(VersionedAuditedModelAdmin):
    list_display = ('name', 'slug', 'active', 'created_at', 'updated_at')
    list_filter = ('active',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'slug')


class OrganizationMembershipAdmin(VersionedAuditedModelAdmin):
    list_display = ('organization', 'user', 'role', 'active', 'created_at')
    list_filter = ('role', 'active')
    autocomplete_fields = ('organization', 'user')
    search_fields = ('organization__name', 'organization__slug', 'user__email')


class OrganizationInvitationAdmin(VersionedAuditedModelAdmin):
    list_display = (
        'organization',
        'email',
        'role',
        'invited_by',
        'accepted_by',
        'created_at',
        'expires_at',
        'accepted_at',
    )
    list_filter = ('role', 'created_at', 'accepted_at')
    autocomplete_fields = ('organization', 'invited_by', 'accepted_by')
    readonly_fields = ('created_at', 'accepted_at')
    search_fields = ('organization__name', 'organization__slug', 'email', 'token')


class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = (
        'scope',
        'failures',
        'first_attempt_at',
        'last_failure_at',
        'blocked_until',
    )
    list_filter = ('scope', 'blocked_until')
    readonly_fields = (
        'scope',
        'identifier_hash',
        'failures',
        'first_attempt_at',
        'last_failure_at',
        'blocked_until',
    )
    search_fields = ('identifier_hash',)

    def has_add_permission(self, request):
        return False


class SignupVerificationAdmin(admin.ModelAdmin):
    list_display = (
        'email',
        'plan',
        'send_count',
        'verification_attempts',
        'last_sent_at',
        'expires_at',
        'completed_at',
    )
    list_filter = ('completed_at', 'plan')
    search_fields = ('email', 'organization_name', 'discount_code')
    readonly_fields = (
        'email',
        'password',
        'code_hash',
        'send_count',
        'verification_attempts',
        'ip_address',
        'last_sent_at',
        'expires_at',
        'completed_at',
        'created_at',
    )

    def has_add_permission(self, request):
        return False


class PasswordResetVerificationAdmin(admin.ModelAdmin):
    list_display = (
        'email',
        'user',
        'send_count',
        'verification_attempts',
        'last_sent_at',
        'expires_at',
        'code_verified_at',
        'completed_at',
    )
    list_filter = ('completed_at', 'code_verified_at')
    search_fields = ('email', 'user__email')
    readonly_fields = (
        'email',
        'user',
        'code_hash',
        'send_count',
        'verification_attempts',
        'ip_address',
        'last_sent_at',
        'expires_at',
        'code_verified_at',
        'completed_at',
        'created_at',
    )

    def has_add_permission(self, request):
        return False


class ApiProductAdmin(VersionedAuditedModelAdmin):
    list_display = ('code', 'name', 'active')
    list_filter = ('active',)
    search_fields = ('code', 'name')


class ApiEndpointPatternAdmin(VersionedAuditedModelAdmin):
    list_display = ('method', 'path_pattern', 'product', 'active')
    list_filter = ('method', 'active', 'product')
    autocomplete_fields = ('product',)
    search_fields = ('path_pattern', 'product__code', 'product__name')


class ApiVersionAdmin(VersionedAuditedModelAdmin):
    list_display = (
        'slug',
        'major',
        'minor',
        'active',
        'default',
        'deprecated',
        'retired',
        'default_generation',
    )
    list_filter = ('active', 'default', 'deprecated', 'retired')
    raw_id_fields = ('default_generation',)
    search_fields = ('slug', 'description')
    actions = (
        'activate_versions',
        'deprecate_versions',
        'retire_versions',
        'set_default_version',
    )

    @admin.action(description='Activate selected API versions')
    def activate_versions(self, request, queryset):
        count = 0
        now = timezone.now()
        for api_version in queryset:
            changed_fields = []
            if not api_version.active:
                api_version.active = True
                changed_fields.append('active')
            if api_version.retired:
                api_version.retired = False
                api_version.retired_at = None
                changed_fields.extend(['retired', 'retired_at'])
            if api_version.activated_at is None:
                api_version.activated_at = now
                changed_fields.append('activated_at')
            if changed_fields:
                api_version.save(update_fields=changed_fields)
                self.record_api_version_action(
                    request,
                    api_version,
                    'activate_api_version',
                    changed_fields,
                )
                count += 1
        self.message_user(request, 'Activated %d API version(s).' % count)

    @admin.action(description='Deprecate selected API versions')
    def deprecate_versions(self, request, queryset):
        count = 0
        now = timezone.now()
        for api_version in queryset:
            changed_fields = []
            if not api_version.deprecated:
                api_version.deprecated = True
                changed_fields.append('deprecated')
            if api_version.deprecated_at is None:
                api_version.deprecated_at = now
                changed_fields.append('deprecated_at')
            if changed_fields:
                api_version.save(update_fields=changed_fields)
                self.record_api_version_action(
                    request,
                    api_version,
                    'deprecate_api_version',
                    changed_fields,
                )
                count += 1
        self.message_user(request, 'Deprecated %d API version(s).' % count)

    @admin.action(description='Retire selected API versions')
    def retire_versions(self, request, queryset):
        count = 0
        now = timezone.now()
        for api_version in queryset:
            changed_fields = []
            if api_version.active:
                api_version.active = False
                changed_fields.append('active')
            if api_version.default:
                api_version.default = False
                changed_fields.append('default')
            if not api_version.retired:
                api_version.retired = True
                changed_fields.append('retired')
            if api_version.retired_at is None:
                api_version.retired_at = now
                changed_fields.append('retired_at')
            if changed_fields:
                api_version.save(update_fields=changed_fields)
                self.record_api_version_action(
                    request,
                    api_version,
                    'retire_api_version',
                    changed_fields,
                )
                count += 1
        self.message_user(request, 'Retired %d API version(s).' % count)

    @admin.action(description='Set selected API version as default')
    def set_default_version(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(
                request,
                'Select exactly one API version to make default.',
                level=messages.ERROR,
            )
            return

        api_version = queryset.first()
        ApiVersion.objects.exclude(pk=api_version.pk).filter(default=True).update(
            default=False
        )
        changed_fields = []
        if not api_version.default:
            api_version.default = True
            changed_fields.append('default')
        if not api_version.active:
            api_version.active = True
            changed_fields.append('active')
        if api_version.retired:
            api_version.retired = False
            api_version.retired_at = None
            changed_fields.extend(['retired', 'retired_at'])
        if api_version.activated_at is None:
            api_version.activated_at = timezone.now()
            changed_fields.append('activated_at')
        if changed_fields:
            api_version.save(update_fields=changed_fields)
        self.record_api_version_action(
            request,
            api_version,
            'set_default_api_version',
            changed_fields,
        )
        self.message_user(
            request,
            'Set %s as the default API version.' % api_version.slug,
        )

    def record_api_version_action(
        self,
        request,
        api_version,
        admin_action,
        changed_fields,
    ):
        AuditLog.record(
            action=AuditLog.ADMIN_UPDATE,
            request=request,
            target=api_version,
            metadata={
                'admin_action': admin_action,
                'changed_fields': changed_fields,
            },
        )


class ApiKeyAdmin(VersionedAuditedModelAdmin):
    list_display = (
        'name',
        'organization',
        'prefix',
        'active',
        'created_by',
        'created_at',
        'last_used_at',
        'expires_at',
    )
    list_filter = ('active', 'created_at', 'expires_at')
    autocomplete_fields = ('organization', 'created_by')
    readonly_fields = ('created_at', 'last_used_at')
    search_fields = ('name', 'prefix', 'organization__name', 'organization__slug')
    actions = ('rotate_api_keys', 'revoke_api_keys')

    @admin.action(description='Rotate selected API keys')
    def rotate_api_keys(self, request, queryset):
        rotated = []
        for api_key in queryset.select_related('organization'):
            raw_key = api_key.rotate(actor=request.user, request=request)
            rotated.append('%s: %s' % (api_key, raw_key))
        if rotated:
            self.message_user(
                request,
                (
                    'Rotated API keys. Copy these now; they will not be shown'
                    ' again:\n%s'
                ) % '\n'.join(rotated),
                level=messages.WARNING,
            )

    @admin.action(description='Revoke selected API keys')
    def revoke_api_keys(self, request, queryset):
        count = 0
        for api_key in queryset.select_related('organization'):
            api_key.revoke(
                actor=request.user,
                request=request,
                reason='Revoked from Django admin action.',
            )
            count += 1
        self.message_user(request, 'Revoked %d API key(s).' % count)


class ApiKeyAllowedHostAdmin(VersionedAuditedModelAdmin):
    list_display = ('api_key', 'hostname', 'active')
    list_filter = ('active',)
    autocomplete_fields = ('api_key',)
    search_fields = ('api_key__name', 'api_key__prefix', 'hostname')


class ApiKeyVersionAccessAdmin(VersionedAuditedModelAdmin):
    list_display = ('api_key', 'api_version', 'endpoint', 'allowed', 'max_zoom')
    list_filter = ('allowed', 'api_version', 'endpoint__product')
    autocomplete_fields = ('api_key', 'api_version', 'endpoint')
    search_fields = (
        'api_key__name',
        'api_key__prefix',
        'api_key__organization__name',
        'api_version__slug',
        'endpoint__path_pattern',
    )


class PlanFeatureInline(admin.TabularInline):
    model = PlanFeature
    extra = 0
    autocomplete_fields = ('product',)
    fields = ('product', 'description', 'enabled')


class PlanLimitInline(admin.TabularInline):
    model = PlanLimit
    extra = 0
    fields = (
        'metric',
        'window_seconds',
        'limit_per_window',
        'limit_per_minute',
        'limit_per_day',
        'limit_per_month',
    )


class PlanAdmin(VersionedAuditedModelAdmin):
    list_display = ('code', 'name', 'price_usd', 'order', 'is_popular', 'active', 'updated_at')
    list_filter = ('active', 'is_popular')
    search_fields = ('code', 'name', 'description', 'stripe_price_id')
    fields = ('code', 'name', 'description', 'price_usd', 'price_label', 'stripe_price_id', 'active', 'order', 'is_popular')
    inlines = (PlanFeatureInline, PlanLimitInline)


class PlanFeatureAdmin(VersionedAuditedModelAdmin):
    list_display = ('plan', 'product', 'description', 'enabled')
    list_filter = ('enabled', 'product')
    autocomplete_fields = ('plan', 'product')
    search_fields = ('plan__code', 'plan__name', 'product__code', 'product__name', 'description')


class PlanLimitAdmin(VersionedAuditedModelAdmin):
    list_display = (
        'plan',
        'metric',
        'window_seconds',
        'limit_per_window',
        'limit_per_minute',
        'limit_per_day',
        'limit_per_month',
    )
    list_filter = ('metric',)
    autocomplete_fields = ('plan',)
    search_fields = ('plan__code', 'plan__name', 'metric')


class BillingAccountAdmin(VersionedAuditedModelAdmin):
    list_display = ('organization', 'billing_email', 'stripe_customer_id', 'updated_at')
    autocomplete_fields = ('organization',)
    search_fields = ('organization__name', 'organization__slug', 'billing_email', 'stripe_customer_id')


class SubscriptionAdmin(VersionedAuditedModelAdmin):
    list_display = ('organization', 'plan', 'status', 'stripe_subscription_id', 'current_period_end')
    list_filter = ('status', 'cancel_at_period_end', 'plan')
    autocomplete_fields = ('organization', 'plan')
    search_fields = ('organization__name', 'organization__slug', 'plan__code', 'stripe_subscription_id')


class ApiUsageEventAdmin(admin.ModelAdmin):
    list_display = ('organization', 'api_key', 'metric', 'method', 'path', 'status_code', 'quantity', 'occurred_at')
    list_filter = ('metric', 'method', 'status_code', 'occurred_at')
    autocomplete_fields = ('organization', 'api_key', 'product', 'api_version', 'endpoint')
    readonly_fields = ('occurred_at',)
    search_fields = ('organization__name', 'api_key__prefix', 'path', 'request_id')


class RateLimitBucketAdmin(admin.ModelAdmin):
    list_display = (
        'organization',
        'api_key',
        'client_key',
        'metric',
        'window_start',
        'window_seconds',
        'count',
        'updated_at',
    )
    list_filter = ('metric', 'window_seconds')
    autocomplete_fields = ('organization', 'api_key')
    readonly_fields = ('updated_at',)
    search_fields = ('organization__name', 'api_key__prefix', 'metric')


class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        'occurred_at',
        'action',
        'actor',
        'organization',
        'api_key',
        'target_model',
        'target_pk',
    )
    list_filter = ('action', 'target_model', 'occurred_at')
    readonly_fields = (
        'occurred_at',
        'actor',
        'organization',
        'api_key',
        'action',
        'target_model',
        'target_pk',
        'target_repr',
        'metadata',
        'ip_address',
        'user_agent',
    )
    search_fields = (
        'actor__email',
        'organization__name',
        'organization__slug',
        'api_key__prefix',
        'target_model',
        'target_pk',
        'target_repr',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return (
            request.user.is_superuser
            or request.user.has_perm('accounts.read_audit_logs')
        )


admin.site.register(Organization, OrganizationAdmin)
admin.site.register(OrganizationMembership, OrganizationMembershipAdmin)
admin.site.register(OrganizationInvitation, OrganizationInvitationAdmin)
admin.site.register(ApiProduct, ApiProductAdmin)
admin.site.register(ApiEndpointPattern, ApiEndpointPatternAdmin)
admin.site.register(ApiVersion, ApiVersionAdmin)
admin.site.register(ApiKey, ApiKeyAdmin)
admin.site.register(ApiKeyAllowedHost, ApiKeyAllowedHostAdmin)
admin.site.register(ApiKeyVersionAccess, ApiKeyVersionAccessAdmin)
admin.site.register(Plan, PlanAdmin)
admin.site.register(PlanFeature, PlanFeatureAdmin)
admin.site.register(PlanLimit, PlanLimitAdmin)
admin.site.register(BillingAccount, BillingAccountAdmin)
admin.site.register(LoginAttempt, LoginAttemptAdmin)
admin.site.register(SignupVerification, SignupVerificationAdmin)
admin.site.register(PasswordResetVerification, PasswordResetVerificationAdmin)
admin.site.register(Subscription, SubscriptionAdmin)
admin.site.register(ApiUsageEvent, ApiUsageEventAdmin)
admin.site.register(RateLimitBucket, RateLimitBucketAdmin)
admin.site.register(AuditLog, AuditLogAdmin)

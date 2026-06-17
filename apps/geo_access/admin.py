from django.contrib import admin

from apps.geo_access import models


@admin.register(models.Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'active', 'updated_at')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(models.ApiVersion)
class ApiVersionAdmin(admin.ModelAdmin):
    list_display = ('slug', 'major', 'minor', 'active', 'default', 'deprecated', 'retired')
    search_fields = ('slug', 'description')
    autocomplete_fields = ('default_generation',)


@admin.register(models.ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'prefix', 'active', 'created_at', 'last_used_at')
    search_fields = ('name', 'prefix', 'organization__name', 'organization__slug')
    autocomplete_fields = ('organization', 'created_by')


for model in (
    models.ApiEndpoint,
    models.ApiKeyEndpointAccess,
    models.ApiUsageEvent,
    models.ApiUsageRollup,
    models.Plan,
    models.PlanEntitlement,
    models.OrganizationSubscription,
):
    admin.site.register(model)

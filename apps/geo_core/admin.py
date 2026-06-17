from django.contrib import admin

from apps.geo_core import models


@admin.register(models.CountryProfile)
class CountryProfileAdmin(admin.ModelAdmin):
    list_display = ('country', 'public_name', 'commercial_status', 'region', 'updated_at')
    search_fields = ('country__name', 'country__code', 'public_name', 'iso_alpha_2')
    autocomplete_fields = ('country',)


@admin.register(models.GenerationProfile)
class GenerationProfileAdmin(admin.ModelAdmin):
    list_display = ('generation', 'source_name', 'is_public', 'published_at', 'updated_at')
    search_fields = ('source_name', 'release_notes', 'generation__description')
    autocomplete_fields = ('generation', 'published_by')


for model in (
    models.CountryAlias,
    models.CountryExternalId,
    models.CountryLocale,
    models.CountryApiConfig,
    models.CountryDataPolicy,
    models.AreaProfile,
    models.AreaAlias,
    models.AreaExternalId,
    models.AreaTypeProfile,
    models.GenerationValidationIssue,
    models.AreaGeometryProfile,
    models.AreaSimplifiedGeometry,
    models.AreaHierarchy,
    models.AreaAdjacency,
    models.PostcodeProfile,
    models.CodeScheme,
    models.AreaCodeValue,
    models.DataSource,
    models.AreaSourceLink,
):
    admin.site.register(model)

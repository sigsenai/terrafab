from django.contrib import admin

from apps.geo_tiles import models


@admin.register(models.TileSource)
class TileSourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'source_type', 'base_url', 'active', 'updated_at')
    list_filter = ('source_type', 'active')
    search_fields = ('name', 'base_url')


@admin.register(models.TileLayer)
class TileLayerAdmin(admin.ModelAdmin):
    list_display = (
        'slug',
        'source',
        'layer_id',
        'min_zoom',
        'max_zoom',
        'active',
        'updated_at',
    )
    list_filter = ('active', 'source')
    search_fields = ('slug', 'layer_id', 'attribution')
    autocomplete_fields = ('source',)


@admin.register(models.TileLayerCountry)
class TileLayerCountryAdmin(admin.ModelAdmin):
    list_display = ('layer', 'country', 'active')
    list_filter = ('active',)
    search_fields = ('layer__slug', 'country__name', 'country__code')
    autocomplete_fields = ('layer', 'country')

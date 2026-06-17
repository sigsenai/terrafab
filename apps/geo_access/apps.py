from django.apps import AppConfig


class GeoAccessConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.geo_access'
    verbose_name = 'Geo access'

    # API keys, plans, billing, and usage remain in the accounts app.
    # This app holds geo-specific service catalog and country availability only.

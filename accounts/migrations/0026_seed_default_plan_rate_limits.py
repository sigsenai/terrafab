from django.db import migrations


DEFAULT_WINDOW_SECONDS = 180
DEFAULT_LIMIT_PER_WINDOW = 180

PRODUCT_RATE_LIMIT_METRICS = {
    'tiles': 'tile_requests',
    'martin_tiles': 'tile_requests',
    'autocomplete': 'autocomplete_requests',
    'geocoding': 'geocoding_requests',
    'pelias_search': 'geocoding_requests',
    'reverse_geocoding': 'reverse_geocoding_requests',
    'mapit_boundaries': 'mapit_boundary_requests',
    'bulk_exports': 'bulk_exports',
}


def seed_default_plan_limits(apps, schema_editor):
    PlanFeature = apps.get_model('accounts', 'PlanFeature')
    PlanLimit = apps.get_model('accounts', 'PlanLimit')

    for feature in PlanFeature.objects.filter(enabled=True).select_related('plan', 'product'):
        metric = PRODUCT_RATE_LIMIT_METRICS.get(feature.product.code)
        if metric is None:
            continue
        PlanLimit.objects.get_or_create(
            plan=feature.plan,
            metric=metric,
            defaults={
                'limit_per_window': DEFAULT_LIMIT_PER_WINDOW,
                'window_seconds': DEFAULT_WINDOW_SECONDS,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0025_plan_limit_window_fields'),
    ]

    operations = [
        migrations.RunPython(seed_default_plan_limits, migrations.RunPython.noop),
    ]

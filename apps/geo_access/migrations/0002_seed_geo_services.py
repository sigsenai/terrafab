from django.db import migrations


GEO_SERVICE_PRODUCTS = [
    ('mapit', 'mapit_boundaries', 'MapIt boundary lookup'),
    ('pelias', 'pelias_search', 'Pelias search and autocomplete'),
    ('martin', 'martin_tiles', 'Martin vector tiles'),
    ('nominatim', 'geocoding', 'Nominatim geocoding (forward/reverse)'),
]


def seed_geo_services(apps, schema_editor):
    ApiProduct = apps.get_model('accounts', 'ApiProduct')
    GeoService = apps.get_model('geo_access', 'GeoService')

    for surface, product_code, description in GEO_SERVICE_PRODUCTS:
        product = ApiProduct.objects.filter(code=product_code).first()
        if product is None:
            continue
        GeoService.objects.get_or_create(
            surface=surface,
            defaults={
                'api_product': product,
                'description': description,
                'active': True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_seed_identity_groups_and_api_catalog'),
        ('geo_access', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_geo_services, migrations.RunPython.noop),
    ]

from django.db import migrations

from accounts.api_catalog import LEGACY_MAPIT_ENDPOINTS


def ensure_legacy_mapit_endpoints(apps, schema_editor):
    ApiEndpointPattern = apps.get_model('accounts', 'ApiEndpointPattern')
    ApiProduct = apps.get_model('accounts', 'ApiProduct')

    products = {
        product.code: product
        for product in ApiProduct.objects.filter(
            code__in={product_code for product_code, _method, _path in LEGACY_MAPIT_ENDPOINTS}
        )
    }

    for product_code, method, path_pattern in LEGACY_MAPIT_ENDPOINTS:
        product = products.get(product_code)
        if product is None:
            continue
        ApiEndpointPattern.objects.get_or_create(
            product=product,
            method=method,
            path_pattern=path_pattern,
            defaults={'active': True},
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0027_rate_limit_client_key'),
    ]

    operations = [
        migrations.RunPython(ensure_legacy_mapit_endpoints, migrations.RunPython.noop),
    ]

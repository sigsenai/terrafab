from django.db import migrations


def ensure_quota_endpoint(apps, schema_editor):
    ApiEndpointPattern = apps.get_model('accounts', 'ApiEndpointPattern')
    ApiProduct = apps.get_model('accounts', 'ApiProduct')

    try:
        product = ApiProduct.objects.get(code='mapit_boundaries')
    except ApiProduct.DoesNotExist:
        return

    ApiEndpointPattern.objects.get_or_create(
        product=product,
        method='GET',
        path_pattern='/quota',
        defaults={'active': True},
    )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0029_remove_mapit_url_prefixes'),
    ]

    operations = [
        migrations.RunPython(ensure_quota_endpoint, migrations.RunPython.noop),
    ]

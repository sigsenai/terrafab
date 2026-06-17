from django.db import migrations


PATH_REPLACEMENTS = (
    ('/v1/mapit/{path}', '/v1/{path}'),
    ('/v1/mapit/areas/{id}', '/v1/areas/{id}'),
    ('/v1/mapit/areas/{id}/geometry', '/v1/areas/{id}/geometry'),
)


def remove_mapit_url_prefixes(apps, schema_editor):
    ApiEndpointPattern = apps.get_model('accounts', 'ApiEndpointPattern')

    for old_pattern, new_pattern in PATH_REPLACEMENTS:
        ApiEndpointPattern.objects.filter(path_pattern=old_pattern).update(
            path_pattern=new_pattern,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0028_ensure_legacy_mapit_endpoints'),
    ]

    operations = [
        migrations.RunPython(remove_mapit_url_prefixes, migrations.RunPython.noop),
    ]

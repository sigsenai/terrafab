import re

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def populate_api_version_fields(apps, schema_editor):
    ApiVersion = apps.get_model('accounts', 'ApiVersion')

    for api_version in ApiVersion.objects.order_by():
        match = re.match(r'^v(?P<major>\d+)(?:\.(?P<minor>\d+))?', api_version.slug)
        api_version.major = int(match.group('major')) if match else 1
        api_version.minor = int(match.group('minor') or 0) if match else 0
        api_version.default = api_version.slug == 'v1'
        if api_version.active and api_version.activated_at is None:
            api_version.activated_at = api_version.created
        if api_version.deprecated and api_version.deprecated_at is None:
            api_version.deprecated_at = api_version.created
        api_version.save(
            update_fields=[
                'major',
                'minor',
                'default',
                'activated_at',
                'deprecated_at',
            ]
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_apikeyversionaccess_max_zoom'),
        ('terrafab', '0007_alter_codetype_options_alter_nametype_options_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='apiversion',
            old_name='version',
            new_name='slug',
        ),
        migrations.AddField(
            model_name='apiversion',
            name='major',
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='minor',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='default',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='retired',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='created',
            field=models.DateTimeField(
                auto_now_add=True,
                default=django.utils.timezone.now,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='apiversion',
            name='activated_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='deprecated_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='retired_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='description',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='apiversion',
            name='default_generation',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='api_versions',
                to='terrafab.generation',
            ),
        ),
        migrations.RunPython(
            populate_api_version_fields,
            migrations.RunPython.noop,
        ),
        migrations.AlterModelOptions(
            name='apiversion',
            options={'ordering': ('major', 'minor')},
        ),
        migrations.AddConstraint(
            model_name='apiversion',
            constraint=models.UniqueConstraint(
                condition=models.Q(('default', True)),
                fields=('default',),
                name='only_one_default_api_version',
            ),
        ),
    ]

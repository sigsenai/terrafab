from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0013_loginattempt'),
    ]

    operations = [
        migrations.CreateModel(
            name='ExternalServiceConnection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('service', models.CharField(choices=[('pelias', 'Pelias'), ('martin', 'Martin')], max_length=16, unique=True)),
                ('enabled', models.BooleanField(default=False)),
                ('base_url', models.URLField(blank=True)),
                ('api_key', models.CharField(blank=True, max_length=255)),
                ('public_prefix', models.CharField(blank=True, help_text='Martin only: public URL prefix exposed to clients.', max_length=255)),
                ('default_tile_source', models.CharField(blank=True, help_text='Martin only: default tile source identifier.', max_length=255)),
                ('max_zoom', models.PositiveSmallIntegerField(default=18, help_text='Martin only: maximum zoom level.')),
                ('timeout_seconds', models.PositiveSmallIntegerField(default=30)),
                ('notes', models.TextField(blank=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='updated_service_connections', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'external service connection',
                'ordering': ('service',),
            },
        ),
    ]

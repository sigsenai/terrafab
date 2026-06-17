from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0014_externalserviceconnection'),
    ]

    operations = [
        migrations.AddField(
            model_name='apikey',
            name='description',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='apikey',
            name='key_suffix',
            field=models.CharField(
                blank=True,
                help_text='Last characters of the issued key, used for masked display.',
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name='apikey',
            name='revoked_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]

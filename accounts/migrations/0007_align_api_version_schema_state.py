from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_manage_api_versions'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='apikeyversionaccess',
            options={
                'ordering': (
                    'api_key__organization__name',
                    'api_key__name',
                    'api_version__slug',
                ),
            },
        ),
        migrations.AlterField(
            model_name='apiversion',
            name='slug',
            field=models.SlugField(max_length=20, unique=True),
        ),
    ]

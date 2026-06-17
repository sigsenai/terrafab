from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0009_auditlog_api_key_lifecycle_actions'),
    ]

    operations = [
        migrations.AlterField(
            model_name='subscription',
            name='status',
            field=models.CharField(
                choices=[
                    ('active', 'Active'),
                    ('trialing', 'Trialing'),
                    ('past_due', 'Past due'),
                    ('canceled', 'Canceled'),
                    ('incomplete', 'Incomplete'),
                    ('unpaid', 'Unpaid'),
                ],
                default='incomplete',
                max_length=32,
            ),
        ),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('terrafab', '0008_remove_geometry_polygon_geometry_geom_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='postcode',
            name='source',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]

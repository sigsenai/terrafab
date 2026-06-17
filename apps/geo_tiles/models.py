from django.db import models


class TileSource(models.Model):
    name = models.CharField(max_length=255, unique=True)
    source_type = models.CharField(max_length=16, default='martin')
    base_url = models.URLField()
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_tile_source'
        ordering = ('name',)

    def __str__(self):
        return self.name


class TileLayer(models.Model):
    source = models.ForeignKey(
        TileSource,
        related_name='layers',
        on_delete=models.CASCADE,
    )
    slug = models.SlugField(max_length=64)
    layer_id = models.CharField(max_length=255)
    min_zoom = models.PositiveSmallIntegerField(default=0)
    max_zoom = models.PositiveSmallIntegerField(default=14)
    attribution = models.CharField(max_length=500, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_tile_layer'
        unique_together = [('source', 'slug')]
        ordering = ('source__name', 'slug')

    def __str__(self):
        return '%s:%s' % (self.source, self.slug)


class TileLayerCountry(models.Model):
    layer = models.ForeignKey(
        TileLayer,
        related_name='country_coverage',
        on_delete=models.CASCADE,
    )
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_tile_layer_countries',
        on_delete=models.CASCADE,
    )
    active = models.BooleanField(default=True)

    class Meta:
        db_table = 'geo_tile_layer_country'
        unique_together = [('layer', 'country')]
        ordering = ('layer__slug', 'country__name')
        verbose_name_plural = 'tile layer countries'

    def __str__(self):
        return '%s -> %s' % (self.layer, self.country)

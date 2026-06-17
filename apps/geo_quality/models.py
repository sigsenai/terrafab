from django.contrib.gis.db import models


class CoverageArea(models.Model):
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_coverage_areas',
        on_delete=models.CASCADE,
    )
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_coverage_areas',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    name = models.CharField(max_length=255)
    coverage_geom = models.GeometryField(null=True, blank=True)
    coverage_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    assessed_at = models.DateTimeField()
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'geo_coverage_area'
        ordering = ('country__name', 'name')

    def __str__(self):
        return '%s: %s' % (self.country, self.name)


class AreaQualityScore(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_quality_scores',
        on_delete=models.CASCADE,
    )
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_quality_scores',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    score = models.DecimalField(max_digits=5, decimal_places=2)
    dimensions = models.JSONField(default=dict, blank=True)
    assessed_at = models.DateTimeField()
    notes = models.TextField(blank=True)

    class Meta:
        db_table = 'geo_area_quality_score'
        ordering = ('-assessed_at', 'area_id')
        indexes = [
            models.Index(fields=['area', 'assessed_at']),
        ]

    def __str__(self):
        return 'Area %s score %s' % (self.area_id, self.score)


class BoundaryVariant(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_boundary_variants',
        on_delete=models.CASCADE,
    )
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_boundary_variants',
        on_delete=models.CASCADE,
    )
    variant_type = models.CharField(max_length=64)
    label = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = 'geo_boundary_variant'
        unique_together = [('area', 'generation', 'variant_type')]
        ordering = ('area_id', 'variant_type')

    def __str__(self):
        return '%s %s' % (self.area_id, self.variant_type)


class CustomArea(models.Model):
    organization = models.ForeignKey(
        'geo_access.Organization',
        related_name='custom_areas',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=255)
    geom = models.GeometryField()
    metadata = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_custom_area'
        ordering = ('name',)

    def __str__(self):
        return self.name

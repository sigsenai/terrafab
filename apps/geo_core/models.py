from django.conf import settings
from django.contrib.gis.db import models


class CountryProfile(models.Model):
    country = models.OneToOneField(
        'terrafab.Country',
        related_name='geo_country_profile',
        on_delete=models.CASCADE,
    )
    iso_alpha_2 = models.CharField(max_length=2, blank=True)
    region = models.CharField(max_length=32, blank=True)
    commercial_status = models.CharField(max_length=16, default='draft')
    default_srid = models.PositiveIntegerField(null=True, blank=True)
    default_bbox = models.JSONField(default=dict, blank=True)
    public_name = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_country_profile'
        ordering = ('country__name',)

    def __str__(self):
        return self.public_name or str(self.country)


class CountryAlias(models.Model):
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_aliases',
        on_delete=models.CASCADE,
    )
    alias = models.CharField(max_length=255)
    alias_type = models.CharField(max_length=64, blank=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        db_table = 'geo_country_alias'
        unique_together = [('country', 'alias', 'alias_type')]
        ordering = ('country__name', 'alias')

    def __str__(self):
        return '%s: %s' % (self.country, self.alias)


class CountryExternalId(models.Model):
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_external_ids',
        on_delete=models.CASCADE,
    )
    scheme = models.CharField(max_length=64)
    external_id = models.CharField(max_length=255)

    class Meta:
        db_table = 'geo_country_external_id'
        unique_together = [('scheme', 'external_id')]
        ordering = ('country__name', 'scheme')

    def __str__(self):
        return '%s %s=%s' % (self.country, self.scheme, self.external_id)


class CountryLocale(models.Model):
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_locales',
        on_delete=models.CASCADE,
    )
    locale_code = models.CharField(max_length=16)
    name = models.CharField(max_length=255)
    is_default = models.BooleanField(default=False)

    class Meta:
        db_table = 'geo_country_locale'
        unique_together = [('country', 'locale_code')]
        ordering = ('country__name', 'locale_code')

    def __str__(self):
        return '%s (%s)' % (self.name, self.locale_code)


class CountryApiConfig(models.Model):
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_api_configs',
        on_delete=models.CASCADE,
    )
    service_type = models.CharField(max_length=64)
    config = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_country_api_config'
        unique_together = [('country', 'service_type')]
        ordering = ('country__name', 'service_type')

    def __str__(self):
        return '%s: %s' % (self.country, self.service_type)


class CountryDataPolicy(models.Model):
    country = models.OneToOneField(
        'terrafab.Country',
        related_name='geo_data_policy',
        on_delete=models.CASCADE,
    )
    retention_days = models.PositiveIntegerField(null=True, blank=True)
    allow_public_export = models.BooleanField(default=False)
    policy = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_country_data_policy'

    def __str__(self):
        return 'Data policy for %s' % self.country


class AreaProfile(models.Model):
    area = models.OneToOneField(
        'terrafab.Area',
        related_name='geo_area_profile',
        on_delete=models.CASCADE,
    )
    display_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=32, default='active')
    metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_area_profile'

    def __str__(self):
        return self.display_name or str(self.area)


class AreaAlias(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_aliases',
        on_delete=models.CASCADE,
    )
    alias = models.CharField(max_length=255)
    alias_type = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = 'geo_area_alias'
        unique_together = [('area', 'alias', 'alias_type')]
        ordering = ('area_id', 'alias')

    def __str__(self):
        return '%s: %s' % (self.area_id, self.alias)


class AreaExternalId(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_external_ids',
        on_delete=models.CASCADE,
    )
    scheme = models.CharField(max_length=64)
    external_id = models.CharField(max_length=255)

    class Meta:
        db_table = 'geo_area_external_id'
        unique_together = [('scheme', 'external_id')]
        ordering = ('area_id', 'scheme')

    def __str__(self):
        return '%s %s=%s' % (self.area_id, self.scheme, self.external_id)


class AreaTypeProfile(models.Model):
    area_type = models.OneToOneField(
        'terrafab.Type',
        related_name='geo_type_profile',
        on_delete=models.CASCADE,
    )
    display_name = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'geo_area_type_profile'

    def __str__(self):
        return self.display_name or str(self.area_type)


class GenerationProfile(models.Model):
    generation = models.OneToOneField(
        'terrafab.Generation',
        related_name='geo_generation_profile',
        on_delete=models.CASCADE,
    )
    source_name = models.CharField(max_length=255, blank=True)
    source_url = models.URLField(blank=True)
    is_public = models.BooleanField(default=False)
    release_notes = models.TextField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='geo_generation_profiles',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_generation_profile'

    def __str__(self):
        return 'Generation profile %s' % (self.generation_id or '?')


class GenerationValidationIssue(models.Model):
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_validation_issues',
        on_delete=models.CASCADE,
    )
    severity = models.CharField(max_length=16, default='warning')
    code = models.CharField(max_length=64, blank=True)
    message = models.TextField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_generation_validation_issue'
        ordering = ('-created_at',)

    def __str__(self):
        return '%s: %s' % (self.severity, self.message[:80])


class AreaGeometryProfile(models.Model):
    geometry = models.OneToOneField(
        'terrafab.Geometry',
        related_name='geo_geometry_profile',
        on_delete=models.CASCADE,
    )
    geometry_kind = models.CharField(max_length=32, blank=True)
    source_quality = models.CharField(max_length=32, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_area_geometry_profile'

    def __str__(self):
        return 'Geometry profile %s' % self.geometry_id


class AreaSimplifiedGeometry(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_simplified_geometries',
        on_delete=models.CASCADE,
    )
    geom = models.GeometryField()
    tolerance = models.FloatField(default=0)
    srid = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_area_simplified_geometry'
        ordering = ('area_id', 'tolerance')

    def __str__(self):
        return 'Simplified geometry for area %s' % self.area_id


class AreaHierarchy(models.Model):
    parent_area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_child_links',
        on_delete=models.CASCADE,
    )
    child_area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_parent_links',
        on_delete=models.CASCADE,
    )
    relationship_type = models.CharField(max_length=64, default='contains')
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_hierarchy_links',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = 'geo_area_hierarchy'
        unique_together = [('parent_area', 'child_area', 'relationship_type')]
        ordering = ('parent_area_id', 'child_area_id')

    def __str__(self):
        return '%s -> %s' % (self.parent_area_id, self.child_area_id)


class AreaAdjacency(models.Model):
    area_a = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_adjacency_a',
        on_delete=models.CASCADE,
    )
    area_b = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_adjacency_b',
        on_delete=models.CASCADE,
    )
    touches = models.BooleanField(default=True)
    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_adjacencies',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = 'geo_area_adjacency'
        unique_together = [('area_a', 'area_b', 'generation')]
        ordering = ('area_a_id', 'area_b_id')

    def __str__(self):
        return '%s <-> %s' % (self.area_a_id, self.area_b_id)


class PostcodeProfile(models.Model):
    postcode = models.OneToOneField(
        'terrafab.Postcode',
        related_name='geo_postcode_profile',
        on_delete=models.CASCADE,
    )
    normalized_postcode = models.CharField(max_length=16, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_postcode_profile'

    def __str__(self):
        return str(self.postcode)


class CodeScheme(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = 'geo_code_scheme'
        ordering = ('code',)

    def __str__(self):
        return self.name


class AreaCodeValue(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_code_values',
        on_delete=models.CASCADE,
    )
    scheme = models.ForeignKey(
        CodeScheme,
        related_name='area_values',
        on_delete=models.CASCADE,
    )
    value = models.CharField(max_length=255)

    class Meta:
        db_table = 'geo_area_code_value'
        unique_together = [('area', 'scheme')]
        ordering = ('area_id', 'scheme__code')

    def __str__(self):
        return '%s=%s' % (self.scheme.code, self.value)


class DataSource(models.Model):
    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    source_type = models.CharField(max_length=64)
    uri = models.URLField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_data_source'
        ordering = ('name',)

    def __str__(self):
        return self.name


class AreaSourceLink(models.Model):
    area = models.ForeignKey(
        'terrafab.Area',
        related_name='geo_source_links',
        on_delete=models.CASCADE,
    )
    data_source = models.ForeignKey(
        DataSource,
        related_name='area_links',
        on_delete=models.CASCADE,
    )
    attribution = models.CharField(max_length=500, blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'geo_area_source_link'
        unique_together = [('area', 'data_source')]
        ordering = ('area_id', 'data_source__slug')

    def __str__(self):
        return '%s <- %s' % (self.area_id, self.data_source)

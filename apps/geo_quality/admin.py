from django.contrib import admin

from apps.geo_quality import models

admin.site.register(models.CoverageArea)
admin.site.register(models.AreaQualityScore)
admin.site.register(models.BoundaryVariant)
admin.site.register(models.CustomArea)

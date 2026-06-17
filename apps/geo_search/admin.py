from django.contrib import admin

from apps.geo_search import models

admin.site.register(models.SearchDocument)
admin.site.register(models.SearchClickLog)

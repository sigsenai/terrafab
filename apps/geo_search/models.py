from django.db import models


class SearchDocument(models.Model):
    index_slug = models.SlugField(max_length=64)
    document_id = models.CharField(max_length=255)
    country_code = models.CharField(max_length=3, blank=True)
    title = models.CharField(max_length=500, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    indexed_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_search_document'
        unique_together = [('index_slug', 'document_id')]
        ordering = ('index_slug', 'document_id')
        indexes = [
            models.Index(fields=['index_slug', 'country_code']),
        ]

    def __str__(self):
        return '%s:%s' % (self.index_slug, self.document_id)


class SearchClickLog(models.Model):
    document = models.ForeignKey(
        SearchDocument,
        related_name='click_logs',
        on_delete=models.CASCADE,
    )
    query = models.CharField(max_length=500)
    rank = models.PositiveSmallIntegerField(null=True, blank=True)
    api_key_prefix = models.CharField(max_length=32, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_search_click_log'
        ordering = ('-occurred_at',)
        indexes = [
            models.Index(fields=['document', 'occurred_at']),
        ]

    def __str__(self):
        return '%s @ %s' % (self.query[:80], self.occurred_at)

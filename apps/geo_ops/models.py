from django.conf import settings
from django.db import models
from django.utils import timezone


class ImportJob(models.Model):
    PENDING = 'pending'
    RUNNING = 'running'
    SUCCEEDED = 'succeeded'
    FAILED = 'failed'
    CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (RUNNING, 'Running'),
        (SUCCEEDED, 'Succeeded'),
        (FAILED, 'Failed'),
        (CANCELLED, 'Cancelled'),
    ]

    generation = models.ForeignKey(
        'terrafab.Generation',
        related_name='geo_import_jobs',
        on_delete=models.CASCADE,
    )
    country = models.ForeignKey(
        'terrafab.Country',
        related_name='geo_import_jobs',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    pipeline_slug = models.SlugField(max_length=64, blank=True)
    management_command = models.CharField(max_length=128, blank=True)
    command_kwargs = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=PENDING)
    celery_task_id = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='geo_import_jobs',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    error_message = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_import_job'
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['generation', 'created_at']),
        ]

    def __str__(self):
        return 'Import job %s (%s)' % (self.pk or '?', self.status)

    def log_event(self, level, message, metadata=None):
        events = list(self.metadata.get('events', []))
        events.append({
            'level': level,
            'message': message,
            'metadata': metadata or {},
            'occurred_at': timezone.now().isoformat(),
        })
        self.metadata['events'] = events
        self.save(update_fields=['metadata', 'updated_at'])
        return events[-1]

    def mark_running(self, celery_task_id=''):
        self.status = self.RUNNING
        self.started_at = timezone.now()
        self.finished_at = None
        self.error_message = ''
        if celery_task_id:
            self.celery_task_id = celery_task_id
        self.save(update_fields=[
            'status',
            'started_at',
            'finished_at',
            'error_message',
            'celery_task_id',
            'updated_at',
        ])
        self.log_event('info', 'Import job started.')
        return self

    def mark_succeeded(self, metadata=None):
        self.status = self.SUCCEEDED
        self.finished_at = timezone.now()
        self.save(update_fields=['status', 'finished_at', 'updated_at'])
        self.log_event('info', 'Import job completed successfully.', metadata=metadata)
        return self

    def mark_failed(self, error_message, metadata=None):
        self.status = self.FAILED
        self.finished_at = timezone.now()
        self.error_message = error_message
        self.save(update_fields=[
            'status',
            'finished_at',
            'error_message',
            'updated_at',
        ])
        self.log_event('error', error_message, metadata=metadata)
        return self

    def queue(self):
        from apps.geo_ops.tasks import run_import_job

        async_result = run_import_job.delay(self.pk)
        self.celery_task_id = async_result.id
        self.save(update_fields=['celery_task_id', 'updated_at'])
        return async_result


class AdminAuditEvent(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='geo_admin_audit_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    organization = models.ForeignKey(
        'geo_access.Organization',
        related_name='admin_audit_events',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    action = models.CharField(max_length=64)
    target_model = models.CharField(max_length=128)
    target_pk = models.CharField(max_length=128, blank=True)
    target_repr = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'geo_admin_audit_event'
        ordering = ('-occurred_at',)
        indexes = [
            models.Index(fields=['action', 'occurred_at']),
            models.Index(fields=['target_model', 'target_pk']),
        ]

    def __str__(self):
        return '%s %s' % (self.action, self.target_repr or self.target_model)


class CachePolicy(models.Model):
    cache_key_pattern = models.CharField(max_length=255, unique=True)
    ttl_seconds = models.PositiveIntegerField(default=3600)
    active = models.BooleanField(default=True)
    description = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_cache_policy'
        ordering = ('cache_key_pattern',)

    def __str__(self):
        return self.cache_key_pattern


class EndpointDocumentation(models.Model):
    endpoint = models.OneToOneField(
        'geo_access.ApiEndpoint',
        related_name='documentation',
        on_delete=models.CASCADE,
    )
    summary = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    examples = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'geo_endpoint_documentation'

    def __str__(self):
        return 'Docs for %s' % self.endpoint

from django.contrib import admin, messages

from apps.geo_ops.models import AdminAuditEvent, CachePolicy, EndpointDocumentation, ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'pipeline_slug',
        'generation',
        'country',
        'status',
        'started_at',
        'finished_at',
        'created_by',
        'created_at',
    )
    list_filter = ('status',)
    search_fields = (
        'pipeline_slug',
        'management_command',
        'celery_task_id',
        'error_message',
        'country__name',
        'generation__description',
    )
    autocomplete_fields = ('generation', 'country', 'created_by')
    readonly_fields = ('created_at', 'updated_at', 'celery_task_id')
    actions = ('queue_import_jobs',)

    @admin.action(description='Queue selected import jobs')
    def queue_import_jobs(self, request, queryset):
        queued = 0
        skipped = 0
        for job in queryset:
            if job.status not in (ImportJob.PENDING, ImportJob.FAILED, ImportJob.CANCELLED):
                skipped += 1
                continue
            job.status = ImportJob.PENDING
            job.save(update_fields=['status', 'updated_at'])
            job.queue()
            queued += 1
        message = 'Queued %d import job(s).' % queued
        if skipped:
            message += ' Skipped %d job(s) that were already running or succeeded.' % skipped
        self.message_user(request, message, level=messages.SUCCESS)


admin.site.register(AdminAuditEvent)
admin.site.register(CachePolicy)
admin.site.register(EndpointDocumentation)

from django.core.management import call_command
from django.core.management.base import CommandError

from apps.geo_ops.models import ImportJob


class ImportJobError(Exception):
    pass


def execute_import_job(job_id, celery_task_id=None):
    job = (
        ImportJob.objects.select_related('generation', 'country')
        .get(pk=job_id)
    )

    if job.status not in (ImportJob.PENDING, ImportJob.RUNNING):
        raise ImportJobError(
            'Import job %s is not runnable (status=%s).' % (job.pk, job.status)
        )

    job.mark_running(celery_task_id=celery_task_id or job.celery_task_id)

    if not job.management_command:
        job.mark_succeeded(metadata={'handler': 'noop'})
        return job

    command_kwargs = dict(job.command_kwargs or {})
    if job.country_id and 'country_id' not in command_kwargs:
        command_kwargs['country_id'] = job.country_id
    if job.generation_id and 'generation_id' not in command_kwargs:
        command_kwargs['generation_id'] = job.generation_id

    job.log_event(
        'info',
        'Running management command %s.' % job.management_command,
        metadata={'command_kwargs': command_kwargs},
    )

    try:
        call_command(job.management_command, **command_kwargs)
    except CommandError as exc:
        job.mark_failed(str(exc))
        raise ImportJobError(str(exc)) from exc

    job.mark_succeeded(metadata={'command': job.management_command})
    return job


def create_import_job(
    *,
    generation,
    pipeline_slug='',
    management_command='',
    command_kwargs=None,
    country=None,
    created_by=None,
    metadata=None,
    queue_task=True,
):
    job = ImportJob.objects.create(
        generation=generation,
        country=country,
        pipeline_slug=pipeline_slug,
        management_command=management_command,
        command_kwargs=command_kwargs or {},
        created_by=created_by,
        metadata=metadata or {},
        status=ImportJob.PENDING,
    )
    job.log_event('info', 'Import job created.')
    if queue_task:
        job.queue()
    return job

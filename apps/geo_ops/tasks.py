from celery import shared_task

from apps.geo_ops.services import ImportJobError, execute_import_job


@shared_task(bind=True, name='geo_ops.run_import_job')
def run_import_job(self, job_id):
    try:
        execute_import_job(job_id, celery_task_id=self.request.id)
    except ImportJobError:
        raise
    except Exception as exc:
        from apps.geo_ops.models import ImportJob

        job = ImportJob.objects.filter(pk=job_id).first()
        if job is not None and job.status == ImportJob.RUNNING:
            job.mark_failed(str(exc))
        raise

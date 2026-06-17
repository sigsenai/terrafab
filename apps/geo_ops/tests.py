from django.test import TestCase, override_settings

from apps.geo_ops.models import ImportJob
from apps.geo_ops.services import create_import_job, execute_import_job
from terrafab.models import Generation


class ImportJobServiceTest(TestCase):
    def setUp(self):
        self.generation = Generation.objects.create(
            active=False,
            description='Test generation',
        )

    def test_execute_import_job_without_command_succeeds(self):
        job = ImportJob.objects.create(generation=self.generation)

        execute_import_job(job.pk, celery_task_id='test-task')

        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.SUCCEEDED)
        self.assertIsNotNone(job.started_at)
        self.assertIsNotNone(job.finished_at)
        self.assertTrue(job.metadata.get('events'))

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True)
    def test_create_import_job_queues_task(self):
        from project.celery import app as celery_app

        celery_app.conf.task_always_eager = True
        celery_app.conf.task_eager_propagates = True

        job = create_import_job(generation=self.generation, queue_task=True)

        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.SUCCEEDED)
        self.assertTrue(job.celery_task_id)

    def test_execute_import_job_rejects_completed_job(self):
        job = ImportJob.objects.create(
            generation=self.generation,
            status=ImportJob.SUCCEEDED,
        )

        with self.assertRaises(Exception):
            execute_import_job(job.pk)

from django.conf import settings
from django.core.checks import ERROR, run_checks
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.test import Client

from accounts.models import ApiVersion, Plan


class Command(BaseCommand):
    help = 'Run deploy-time production smoke checks.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--email',
            help='Optional recipient for a live password/email delivery smoke test.',
        )

    def handle(self, *args, **options):
        failures = []

        self.check_django_settings(failures)
        self.check_database(failures)
        self.check_migrations(failures)
        self.check_http_probes(failures)
        self.check_api_catalog(failures)
        self.check_billing_catalog(failures)

        if options['email']:
            self.check_email_delivery(options['email'], failures)

        if failures:
            raise CommandError(
                'Production smoke check failed:\n- %s' % '\n- '.join(failures)
            )

        self.stdout.write(self.style.SUCCESS('Production smoke check passed.'))

    def check_django_settings(self, failures):
        errors = [
            message
            for message in run_checks(include_deployment_checks=True)
            if message.level >= ERROR
        ]
        failures.extend('%s: %s' % (error.id, error.msg) for error in errors)

    def check_database(self, failures):
        try:
            with connections[DEFAULT_DB_ALIAS].cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
        except Exception as error:
            failures.append('Database check failed: %s' % error.__class__.__name__)

    def check_migrations(self, failures):
        connection = connections[DEFAULT_DB_ALIAS]
        executor = MigrationExecutor(connection)
        targets = executor.loader.graph.leaf_nodes()
        migration_plan = executor.migration_plan(targets)
        if migration_plan:
            unapplied = [
                '%s.%s' % (migration.app_label, migration.name)
                for migration, backwards in migration_plan
                if not backwards
            ]
            failures.append(
                'Unapplied migrations: %s' % ', '.join(unapplied[:10])
            )

    def check_http_probes(self, failures):
        host = self.get_probe_host()
        client = Client(HTTP_HOST=host)

        health = client.get('/health')
        if health.status_code != 200:
            failures.append('/health returned HTTP %s' % health.status_code)

        readiness = client.get('/ready')
        if readiness.status_code != 200:
            failures.append('/ready returned HTTP %s' % readiness.status_code)

    def get_probe_host(self):
        for host in getattr(settings, 'ALLOWED_HOSTS', []):
            if host and host != '*':
                return host
        return 'localhost'

    def check_api_catalog(self, failures):
        if ApiVersion.objects.current() is None:
            failures.append('No active default API version is configured.')

    def check_billing_catalog(self, failures):
        if not getattr(settings, 'MAPIT_REQUIRE_STRIPE_SUBSCRIPTION', False):
            return

        launch_plans = Plan.objects.filter(active=True).exclude(stripe_price_id='')
        if not launch_plans.exists():
            failures.append('No active Stripe-mapped launch plans are configured.')
            return

        for plan in launch_plans:
            if not plan.features.filter(enabled=True).exists():
                failures.append('Plan %s has no enabled product features.' % plan.code)
            if not plan.limits.exists():
                failures.append('Plan %s has no rate limits configured.' % plan.code)

    def check_email_delivery(self, recipient, failures):
        try:
            sent_count = send_mail(
                'MapIt production smoke test',
                'This confirms production email delivery is configured.',
                settings.DEFAULT_FROM_EMAIL,
                [recipient],
                fail_silently=False,
            )
        except Exception as error:
            failures.append('Email delivery failed: %s' % error.__class__.__name__)
            return

        if sent_count != 1:
            failures.append('Email delivery returned sent count %s.' % sent_count)

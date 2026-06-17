from django.core.management.base import BaseCommand, CommandError

from accounts.models import Plan


class Command(BaseCommand):
    help = 'Map a local billing plan to a Stripe Price ID.'

    def add_arguments(self, parser):
        parser.add_argument('plan_code')
        parser.add_argument('stripe_price_id')
        parser.add_argument(
            '--name',
            help='Optional display name to update on the local plan.',
        )
        parser.add_argument(
            '--create',
            action='store_true',
            help='Create the local plan if it does not exist.',
        )

    def handle(self, *args, **options):
        plan_code = options['plan_code']
        stripe_price_id = options['stripe_price_id']

        if options['create']:
            plan, created = Plan.objects.get_or_create(
                code=plan_code,
                defaults={
                    'name': options['name'] or plan_code,
                },
            )
        else:
            try:
                plan = Plan.objects.get(code=plan_code)
            except Plan.DoesNotExist as error:
                raise CommandError(
                    'Plan %s does not exist. Use --create to create it.'
                    % plan_code
                ) from error
            created = False

        plan.stripe_price_id = stripe_price_id
        if options['name']:
            plan.name = options['name']
        plan.save()

        action = 'Created' if created else 'Updated'
        self.stdout.write(
            self.style.SUCCESS(
                '%s plan %s -> %s' % (action, plan.code, plan.stripe_price_id)
            )
        )

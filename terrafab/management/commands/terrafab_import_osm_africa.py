from django.core.management.base import BaseCommand, CommandError

from terrafab.models import Generation
from terrafab.osm_import import core
from terrafab.osm_import.validation import format_staging_summary, fetch_staging_summary


class _StdoutLogger:
    def __init__(self, stdout):
        self.stdout = stdout

    def info(self, message):
        self.stdout.write(str(message))


class Command(BaseCommand):
    help = 'Import OSM administrative areas from staging.mapit_import_areas'

    def add_arguments(self, parser):
        parser.add_argument(
            '--commit',
            action='store_true',
            help='Save imported areas (default is trial run)',
        )
        parser.add_argument(
            '--generation-id',
            type=int,
            required=True,
            help='Inactive generation ID to import into',
        )
        parser.add_argument(
            '--country-code',
            dest='country_code',
            default='',
            help='Optional ISO country filter, e.g. KE',
        )
        parser.add_argument(
            '--min-admin-level',
            type=int,
            default=None,
            help='Optional minimum OSM admin level',
        )
        parser.add_argument(
            '--max-admin-level',
            type=int,
            default=None,
            help='Optional maximum OSM admin level',
        )
        parser.add_argument(
            '--activate-generation',
            action='store_true',
            help='Activate the generation after a successful committed import',
        )
        parser.add_argument(
            '--no-replace-geometry',
            action='store_true',
            help='Keep existing geometry for matched areas',
        )
        parser.add_argument(
            '--validate-only',
            action='store_true',
            help='Only report staging summary',
        )

    def handle(self, *args, **options):
        if options['validate_only']:
            summary = fetch_staging_summary(
                country_code=options['country_code'].strip().upper() or None,
                min_admin_level=options['min_admin_level'],
                max_admin_level=options['max_admin_level'],
            )
            self.stdout.write(format_staging_summary(summary))
            return

        try:
            generation = Generation.objects.get(pk=options['generation_id'])
        except Generation.DoesNotExist as exc:
            raise CommandError('Generation %s does not exist' % options['generation_id']) from exc

        parameters = core.Parameters(
            commit=options['commit'],
            generation=generation,
            country_code=options['country_code'].strip().upper() or None,
            min_admin_level=options['min_admin_level'],
            max_admin_level=options['max_admin_level'],
            activate_generation=options['activate_generation'],
            replace_geometry=not options['no_replace_geometry'],
        )

        try:
            core.run(parameters, logger=_StdoutLogger(self.stdout))
        except core.Error as exc:
            raise CommandError(str(exc)) from exc

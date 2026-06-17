from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from terrafab.osm_import.validation import (
    _table_exists,
    build_ogr2ogr_command,
    fetch_staging_status,
    staging_not_ready_message,
)


def _split_sql_statements(sql):
    statements = []
    buffer = []
    for line in sql.splitlines():
        if line.strip().startswith('--'):
            continue
        buffer.append(line)
        if line.rstrip().endswith(';'):
            statement = '\n'.join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
    if buffer:
        statement = '\n'.join(buffer).strip()
        if statement:
            statements.append(statement)
    return statements


def _ensure_staging_schema(cursor):
    cursor.execute('CREATE SCHEMA IF NOT EXISTS staging')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS postgis')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS hstore')


class Command(BaseCommand):
    help = 'Apply scripts/osm/build_hierarchy.sql to the configured database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--sql-file',
            default='',
            help='Optional path to build_hierarchy.sql',
        )
        parser.add_argument(
            '--init-schema',
            action='store_true',
            help='Create the staging schema and PostGIS extensions only.',
        )

    def handle(self, *args, **options):
        if options['init_schema']:
            with connection.cursor() as cursor:
                _ensure_staging_schema(cursor)
            self.stdout.write(self.style.SUCCESS('Staging schema ready for ogr2ogr.'))
            return

        sql_path = options['sql_file']
        if not sql_path:
            sql_path = Path(settings.BASE_DIR) / 'scripts' / 'osm' / 'build_hierarchy.sql'
        else:
            sql_path = Path(sql_path)

        if not sql_path.exists():
            raise CommandError('SQL file not found: %s' % sql_path)

        if not _table_exists('staging', 'osm_admin_boundaries_raw'):
            raise CommandError(
                'staging.osm_admin_boundaries_raw does not exist.\n'
                'Run python manage.py terrafab_setup_osm_staging --init-schema first, '
                'then load OSM polygons, for example:\n%s'
                % build_ogr2ogr_command('kenya-latest.osm.pbf')
            )

        sql = sql_path.read_text()
        self.stdout.write('Applying %s' % sql_path)
        with connection.cursor() as cursor:
            _ensure_staging_schema(cursor)
            for statement in _split_sql_statements(sql):
                cursor.execute(statement)

        message = staging_not_ready_message()
        if message:
            raise CommandError('Staging SQL ran but import view is not ready: %s' % message)

        status = fetch_staging_status()
        self.stdout.write(
            self.style.SUCCESS(
                'Staging hierarchy SQL applied (%s import row(s)).'
                % status['import_row_count']
            )
        )

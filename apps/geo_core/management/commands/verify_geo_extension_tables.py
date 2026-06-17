from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.geo_core.tables import REQUIRED_GEO_EXTENSION_TABLES


class Command(BaseCommand):
    help = 'Verify that all required geo extension tables exist in the database.'

    def handle(self, *args, **options):
        missing = self.get_missing_tables()
        if missing:
            raise CommandError(
                'Missing %d geo extension table(s): %s'
                % (len(missing), ', '.join(missing))
            )
        self.stdout.write(
            self.style.SUCCESS(
                'All %d required geo extension tables exist.'
                % len(REQUIRED_GEO_EXTENSION_TABLES)
            )
        )

    def get_missing_tables(self):
        existing = self.get_existing_geo_tables()
        return [
            table
            for table in REQUIRED_GEO_EXTENSION_TABLES
            if table not in existing
        ]

    def get_existing_geo_tables(self):
        with connection.cursor() as cursor:
            if connection.vendor == 'postgresql':
                cursor.execute(
                    '''
                    SELECT tablename
                    FROM pg_tables
                    WHERE schemaname = current_schema()
                      AND tablename LIKE 'geo_%'
                    '''
                )
            else:
                table_names = connection.introspection.table_names(cursor)
                return {name for name in table_names if name.startswith('geo_')}
            return {row[0] for row in cursor.fetchall()}

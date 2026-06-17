from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.geo_core.tables import REQUIRED_GEO_EXTENSION_TABLES


class VerifyGeoExtensionTablesTest(TestCase):
    def test_all_required_tables_exist(self):
        call_command('verify_geo_extension_tables')

    def test_required_table_list_has_expected_count(self):
        self.assertEqual(len(REQUIRED_GEO_EXTENSION_TABLES), 43)

    def test_command_fails_when_table_missing(self):
        from django.db import connection

        table_name = REQUIRED_GEO_EXTENSION_TABLES[0]
        with connection.cursor() as cursor:
            cursor.execute('DROP TABLE IF EXISTS %s CASCADE' % table_name)

        with self.assertRaises(CommandError) as ctx:
            call_command('verify_geo_extension_tables')

        self.assertIn(table_name, str(ctx.exception))

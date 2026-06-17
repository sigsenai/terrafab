# Import Kenya postcodes from a GeoNames postal code file (tab-separated).
# https://download.geonames.org/export/zip/KE.zip
#
# Expected columns:
#   1 country, 2 postcode, 3 place name, 4-9 admin fields,
#   10 latitude, 11 longitude, 12 accuracy

import csv

from terrafab.ke_postcode_import import (
    GEONAMES_POSTCODE_SOURCE,
    ensure_ke_catalog,
    link_postcode_centre_area,
)
from terrafab.management.commands.terrafab_import_postal_codes import Command as BaseCommand

FIELD_POSTCODE = 1
FIELD_NAME = 2
FIELD_ACCURACY = 11


class Command(BaseCommand):
    help = 'Import Kenya postcodes and link PostCode centre (ADD) areas from GeoNames KE.txt'
    label = '<GeoNames KE.txt file>'
    option_defaults = {
        'tabs': True,
        'code-field': 2,
        'coord-field-lat': 10,
        'coord-field-lon': 11,
        'source': GEONAMES_POSTCODE_SOURCE,
    }

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            '--skip-postcodes',
            action='store_true',
            dest='skip-postcodes',
            help='Only link ADD areas; do not import postcode coordinates',
        )
        parser.add_argument(
            '--skip-areas',
            action='store_true',
            dest='skip-areas',
            help='Only import postcode coordinates; do not create ADD areas',
        )

    def handle_label(self, file, **options):
        self.area_stats = {'total': 0, 'linked': 0, 'missing_postcode': 0}
        self.process(file, options)

    def process(self, file, options):
        options.update(self.option_defaults)
        self.current_import_options = options
        reader = csv.reader(open(file), dialect='excel-tab')
        if options.get('header-row') or options.get('header_row'):
            next(reader)

        rows = []
        rows_by_postcode = {}
        for row in reader:
            if len(row) <= FIELD_POSTCODE:
                continue
            postcode = row[FIELD_POSTCODE].strip()
            if not postcode:
                continue
            rows.append(row)
            accuracy = int(row[FIELD_ACCURACY]) if len(row) > FIELD_ACCURACY and row[FIELD_ACCURACY] else 0
            existing = rows_by_postcode.get(postcode)
            if existing is None or accuracy > existing[0]:
                rows_by_postcode[postcode] = (accuracy, row)

        if not options.get('skip-postcodes') and not options.get('skip_postcodes'):
            for _accuracy, row in rows_by_postcode.values():
                self._process_row(row, options)
            self.print_stats()

        if not options.get('skip-areas') and not options.get('skip_areas'):
            catalog = ensure_ke_catalog()
            for row in rows:
                postcode = row[FIELD_POSTCODE].strip()
                name = row[FIELD_NAME].strip() if len(row) > FIELD_NAME else ''
                if not name:
                    continue
                area, linked = link_postcode_centre_area(catalog, postcode, name)
                self.area_stats['total'] += 1
                if area is None:
                    self.area_stats['missing_postcode'] += 1
                elif linked:
                    self.area_stats['linked'] += 1
            self.print_area_stats()

    def print_area_stats(self):
        self.stdout.write(
            'ADD areas processed %d (%d newly linked, %d missing postcodes)' % (
                self.area_stats['total'],
                self.area_stats['linked'],
                self.area_stats['missing_postcode'],
            )
        )

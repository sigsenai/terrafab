from django.test import TestCase

from terrafab.ke_postcode_import import (
    GEONAMES_POSTCODE_SOURCE,
    centre_area_code,
    ensure_ke_catalog,
    get_or_create_postcode_centre_area,
    link_postcode_centre_area,
)
from terrafab.models import Area, Postcode, Type
from django.contrib.gis.geos import Point


class KenyaPostcodeCentreAreaTest(TestCase):
    def setUp(self):
        self.catalog = ensure_ke_catalog()
        self.postcode = Postcode.objects.create(
            postcode='00100',
            location=Point(36.7903, -1.2615, srid=4326),
        )

    def test_centre_area_code_uses_postcode_and_name(self):
        self.assertEqual(centre_area_code('00100', 'Nairobi Gpo'), '00100|Nairobi Gpo')

    def test_import_sets_geonames_source(self):
        from django.contrib.gis.geos import Point

        from terrafab.management.commands.terrafab_KE_import_postcodes import Command

        command = Command()
        command.count = {'total': 0, 'updated': 0, 'unchanged': 0, 'created': 0}
        command.current_import_options = command.option_defaults
        command.code = '00200'
        command.do_postcode(Point(36.6506, -1.595, srid=4326), 4326)

        postcode = Postcode.objects.get(postcode='00200')
        self.assertEqual(postcode.source, GEONAMES_POSTCODE_SOURCE)

    def test_creates_add_area_with_both_codes(self):
        area = get_or_create_postcode_centre_area(self.catalog, '00100', 'Nairobi Gpo')
        self.assertEqual(area.type.code, 'ADD')
        self.assertEqual(area.type.description, 'PostCode centre')
        self.assertEqual(area.name, 'Nairobi Gpo')
        self.assertEqual(area.codes.get(type__code='ke_pc_centre').code, '00100|Nairobi Gpo')
        self.assertEqual(area.codes.get(type__code='postcode').code, '00100')

    def test_links_area_to_postcode(self):
        area, linked = link_postcode_centre_area(self.catalog, '00100', 'Nairobi Gpo')
        self.assertTrue(linked)
        self.assertIn(area, self.postcode.areas.all())

    def test_duplicate_postcode_names_create_distinct_areas(self):
        Postcode.objects.create(postcode='30705', location=Point(35.5745, 0.8943, srid=4326))
        link_postcode_centre_area(self.catalog, '30705', 'Sisiya')
        link_postcode_centre_area(self.catalog, '30705', 'Kapsumai')
        areas = Area.objects.filter(
            type__code='ADD',
            codes__type__code='postcode',
            codes__code='30705',
        ).distinct()
        self.assertEqual(areas.count(), 2)

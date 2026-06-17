from django.contrib.auth import get_user_model
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.test import TestCase

from terrafab.management.command_utils import save_polygons
from terrafab.models import Area, Generation, Type
from terrafab.osm_import import core
from terrafab.osm_import.admin_flow import Form


class OsmImportParametersTest(TestCase):
    def test_validate_requires_inactive_generation(self):
        generation = Generation.objects.create(description='Active', active=True)
        parameters = core.Parameters(
            commit=False,
            generation=generation,
            country_code='KE',
            min_admin_level=None,
            max_admin_level=None,
            activate_generation=False,
            replace_geometry=True,
        )
        self.assertEqual(parameters.validate(), 'Choose an inactive generation for imports.')

    def test_validate_activate_requires_commit(self):
        generation = Generation.objects.create(description='Pending', active=False)
        parameters = core.Parameters(
            commit=False,
            generation=generation,
            country_code=None,
            min_admin_level=None,
            max_admin_level=None,
            activate_generation=True,
            replace_geometry=True,
        )
        self.assertEqual(
            parameters.validate(),
            'Activate generation is only available when commit is enabled.',
        )


class OsmImportCatalogTest(TestCase):
    def test_ensure_import_catalog_creates_code_and_area_types(self):
        catalog = core.ensure_import_catalog()
        self.assertEqual(catalog['code_types']['osm_rel'].code, 'osm_rel')
        self.assertEqual(catalog['area_types']['CTY'].code, 'CTY')


class OsmImportAdminPageTest(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser(
            email='admin@example.com',
            password='admin-password-123',
        )
        self.client.force_login(user)

    def test_admin_import_page_loads(self):
        response = self.client.get('/admin/import-osm-africa/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Import OSM Africa boundaries')
        self.assertContains(response, 'Staging status')

    def test_admin_import_page_lists_generations(self):
        generation = Generation.objects.create(description='Kenya initial', active=True)
        response = self.client.get('/admin/import-osm-africa/')
        self.assertContains(response, 'Kenya initial')
        self.assertContains(response, 'Generation %s' % generation.pk)


class OsmImportAdminFormTest(TestCase):
    def test_form_lists_active_generations(self):
        generation = Generation.objects.create(description='Active only', active=True)
        form = Form()
        self.assertIn(generation, form.fields['generation'].queryset)

    def test_form_creates_inactive_generation_from_description(self):
        form = Form(
            {
                'commit': '',
                'generation': '',
                'new_generation_description': 'OSM Africa import',
                'country_code': '',
                'min_admin_level': '',
                'max_admin_level': '',
                'activate_generation': '',
                'replace_geometry': 'on',
                'validate_only': 'on',
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['generation'].description, 'OSM Africa import')
        self.assertFalse(form.cleaned_data['generation'].active)


class SavePolygonsTest(TestCase):
    def test_save_multipolygon_geometry(self):
        area_type = Type.objects.create(code='TST', description='Test')
        area = Area.objects.create(name='Test area', type=area_type)
        polygon = Polygon(((0, 0), (0, 1), (1, 1), (1, 0), (0, 0)), srid=4326)
        multipolygon = MultiPolygon(polygon, srid=4326)

        save_polygons({area.id: (area, [multipolygon])}, write_to_stdout=False)

        self.assertEqual(area.polygons.count(), 1)
        self.assertTrue(area.polygons.first().is_polygonal)

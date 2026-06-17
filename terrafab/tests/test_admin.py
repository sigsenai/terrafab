from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Polygon
from django.test import TestCase
from django.urls import reverse

from terrafab.models import Area, Geometry, Type

User = get_user_model()


class AdminViewsTest(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(email='superuser@example.com', password='password')
        self.client.login(email=self.superuser.email, password='password')

    def tearDown(self):
        self.client.logout()

    def test_admin_homepage(self):
        admin_url = reverse("admin:index")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_area_admin_page(self):
        admin_url = reverse("admin:terrafab_area_add")
        resp = self.client.get(admin_url)
        self.assertRegex(resp.content.decode('utf-8'), '<input([^>]*(id="id_name"|name="name"|type="text")){3}')
        self.assertEqual(resp.status_code, 200)

    def test_type_admin_page(self):
        admin_url = reverse("admin:terrafab_type_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_nametype_admin_page(self):
        admin_url = reverse("admin:terrafab_nametype_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_codetype_admin_page(self):
        admin_url = reverse("admin:terrafab_codetype_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_generation_admin_page(self):
        admin_url = reverse("admin:terrafab_generation_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_country_admin_page(self):
        admin_url = reverse("admin:terrafab_country_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_postcode_admin_page(self):
        admin_url = reverse("admin:terrafab_postcode_add")
        resp = self.client.get(admin_url)
        self.assertEqual(resp.status_code, 200)

    def test_geometry_admin_page_filters_by_area_type(self):
        county_type = Type.objects.create(code='CTY', description='County')
        ward_type = Type.objects.create(code='WRD', description='Ward')
        county = Area.objects.create(name='Nairobi County', type=county_type)
        ward = Area.objects.create(name='Kilimani Ward', type=ward_type)
        polygon = Polygon(((0, 0), (0, 1), (1, 1), (1, 0), (0, 0)), srid=4326)
        county_geometry = Geometry.objects.create(area=county, geom=polygon)
        Geometry.objects.create(area=ward, geom=polygon)

        admin_url = reverse('admin:terrafab_geometry_changelist')
        response = self.client.get(admin_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'By type')

        filtered = self.client.get(
            admin_url,
            {'area__type__id__exact': county_type.id},
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertContains(filtered, str(county_geometry.id))
        self.assertNotContains(filtered, 'Kilimani Ward')

    def test_playground_page_loads(self):
        response = self.client.get(reverse('terrafab_playground'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'API Playground')
        self.assertContains(response, 'playground-endpoint-select')
        self.assertContains(response, 'playground.js')

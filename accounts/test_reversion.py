import reversion
from django.test import TestCase
from reversion.models import Version
from reversion.revisions import is_registered

from accounts.models import Organization, Plan
from project.reversion_registry import register_versioned_models
from terrafab.models import Area, Code, Name, Postcode, Type, NameType, CodeType


class ModelReversionRegistrationTest(TestCase):
    def test_register_versioned_models_is_idempotent(self):
        register_versioned_models()
        register_versioned_models()
        self.assertTrue(is_registered(Organization))
        self.assertTrue(is_registered(Plan))
        self.assertTrue(is_registered(Postcode))
        self.assertTrue(is_registered(Area))
        self.assertTrue(is_registered(Name))
        self.assertTrue(is_registered(Code))

    def test_create_revision_records_model_state(self):
        organization = Organization.objects.create(name='Revision Org', slug='revision-org')
        with reversion.create_revision():
            organization.name = 'Revision Org Updated'
            organization.save()
        versions = Version.objects.get_for_object(organization)
        self.assertEqual(versions.count(), 1)
        self.assertIn('Revision Org Updated', versions[0].serialized_data)

    def test_area_revision_can_follow_names_and_codes(self):
        area_type = Type.objects.create(code='TST', description='Test type')
        name_type = NameType.objects.create(code='osm', description='OSM')
        code_type = CodeType.objects.create(code='osm_rel', description='OSM relation')
        area = Area.objects.create(name='Nairobi', type=area_type)
        with reversion.create_revision():
            area.names.update_or_create(
                type=name_type,
                defaults={'name': 'Nairobi County'},
            )
            area.codes.update_or_create(
                type=code_type,
                defaults={'code': '12345'},
            )
            area.save()
        versions = Version.objects.get_for_object(area)
        self.assertEqual(versions.count(), 1)

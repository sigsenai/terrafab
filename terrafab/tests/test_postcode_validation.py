from django.test import SimpleTestCase, TestCase, override_settings

from terrafab.postcode_validation import (
    canonical_postcode,
    is_valid_partial_postcode,
    is_valid_postcode,
)
from terrafab.utils import (
    country_postcode_validation_enabled,
    is_valid_postcode as utils_is_valid_postcode,
)


class GenericPostcodeValidationTest(SimpleTestCase):
    def test_accepts_numeric_codes(self):
        self.assertTrue(is_valid_postcode('15'))
        self.assertTrue(is_valid_postcode('00100'))

    def test_accepts_alphanumeric_codes(self):
        self.assertTrue(is_valid_postcode('SW1A1AA'))

    def test_rejects_empty_or_invalid_characters(self):
        self.assertFalse(is_valid_postcode(''))
        self.assertFalse(is_valid_postcode('   '))
        self.assertFalse(is_valid_postcode('AB-CD'))

    def test_canonical_postcode_normalizes_whitespace_and_case(self):
        self.assertEqual(canonical_postcode(' sw1a 1aa '), 'SW1A1AA')

    def test_partial_postcode_accepts_prefixes(self):
        self.assertTrue(is_valid_partial_postcode('15'))
        self.assertTrue(is_valid_partial_postcode('SW1A'))


@override_settings(MAPIT_COUNTRY_POSTCODE_VALIDATION=False)
class PostcodeLookupValidationTest(TestCase):
    def test_short_numeric_postcode_is_not_rejected_as_invalid_format(self):
        response = self.client.get('/postcode/15.json')

        self.assertNotEqual(response.status_code, 400)
        content = response.json()
        self.assertNotIn('is not valid', content.get('error', ''))

    def test_country_validation_disabled_by_default(self):
        self.assertFalse(country_postcode_validation_enabled())
        self.assertTrue(utils_is_valid_postcode('15'))

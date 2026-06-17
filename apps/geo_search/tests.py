from django.test import TestCase

from apps.geo_search.models import SearchDocument


class SearchDocumentTest(TestCase):
    def test_create_search_document(self):
        document = SearchDocument.objects.create(
            index_slug='africa-places',
            document_id='ke-nairobi',
            country_code='KE',
            title='Nairobi',
            payload={'type': 'city'},
        )

        self.assertEqual(str(document), 'africa-places:ke-nairobi')

"""Model pages must describe samples without claiming unsupported product offers."""
from html.parser import HTMLParser
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://pamyatniki34.ru'


class StructuredData(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.documents = []
        self.buffer = None
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.buffer = []

    def handle_data(self, data):
        if self.buffer is not None:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.buffer is not None:
            value = json.loads(''.join(self.buffer))
            self.documents.extend(value if isinstance(value, list) else [value])
            self.buffer = None


def schema_nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from schema_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from schema_nodes(child)


class ModelSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = [page for page in json.loads((ROOT / 'content/pages.json').read_text())
                     if page['published']]

    def read_page(self, page):
        source = (ROOT / 'dist' / page['path'].strip('/') / 'index.html').read_text()
        return source, StructuredData(source).documents

    def test_model_samples_use_webpage_and_confirmed_identity(self):
        models = [page for page in self.pages if page['kind'] == 'product']
        self.assertEqual({page['model'] for page in models}, {'F62', 'F151'})
        for page in models:
            with self.subTest(path=page['path']):
                source, data = self.read_page(page)
                types = [node.get('@type') for node in schema_nodes(data)]
                self.assertNotIn('Product', types)
                document = next(node for node in data if node.get('@type') == 'WebPage')
                url = ORIGIN + page['path']
                self.assertEqual(document['name'], page['h1'])
                self.assertEqual(document['url'], url)
                self.assertEqual(document['description'], page['description'])
                self.assertEqual(document['about'], {
                    '@type': 'Thing',
                    'name': page['h1'],
                    'identifier': page['model'],
                    'image': ORIGIN + '/images/' + page['image'],
                    'url': url,
                })
                self.assertNotIn('offers', document)
                self.assertNotIn('aggregateRating', document)
                self.assertNotIn('review', document)
                self.assertIn('data-product-id="' + page['model'] + '"', source)

    def test_service_and_article_schema_are_preserved(self):
        for page in self.pages:
            if page['kind'] not in {'service', 'article', 'case'}:
                continue
            with self.subTest(path=page['path']):
                _, data = self.read_page(page)
                expected = 'Service' if page['kind'] == 'service' else 'Article'
                document = next(node for node in data if node.get('@type') == expected)
                self.assertTrue(any(node.get('@type') == 'BreadcrumbList' for node in data))
                if page['kind'] == 'service':
                    self.assertEqual(document['provider']['@id'], ORIGIN + '/#workshop')
                    self.assertEqual(document['url'], ORIGIN + page['path'])
                else:
                    self.assertEqual(document['headline'], page['h1'])
                    self.assertEqual(document['mainEntityOfPage'], ORIGIN + page['path'])
                    self.assertTrue(document['articleBody'])
                    self.assertEqual(document['author']['@id'], ORIGIN + '/#workshop')
                    self.assertEqual(document.get('datePublished'), page.get('date'))
                    self.assertEqual(document.get('image'),
                                     ORIGIN + '/images/' + page['image'] if page.get('image') else None)


if __name__ == '__main__':
    unittest.main()

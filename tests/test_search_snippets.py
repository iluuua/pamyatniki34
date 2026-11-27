"""Regression checks for metadata propagation and the consent text seen in search."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())


class SearchPage(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.meta = {}
        self.title = []
        self.google = []
        self.yandex = []
        self.forms = []
        self.nav = []
        self.noindex_open = 0
        self.noindex_close = 0
        self.nested_noindex = False
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        google = any(item[1] for item in self.stack) or (
            tag in {'div', 'span', 'section'} and 'data-nosnippet' in attrs)
        yandex = any(item[2] for item in self.stack) or tag == 'noindex'
        if tag == 'noindex':
            self.noindex_open += 1
            self.nested_noindex |= any(item[0] == 'noindex' for item in self.stack)
        if tag == 'form':
            self.forms.append((attrs.get('id'), google, yandex))
        if tag == 'meta':
            self.meta[attrs.get('name') or attrs.get('property')] = attrs.get('content')
        if tag == 'a' and any(item[3] == 'navigation' for item in self.stack):
            self.nav.append(attrs.get('href'))
        if tag not in VOID:
            self.stack.append((tag, google, yandex, attrs.get('id')))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'noindex':
            self.noindex_close += 1
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, text):
        tags = {item[0] for item in self.stack}
        if 'title' in tags:
            self.title.append(text)
        if 'body' not in tags or tags & {'script', 'style'}:
            return
        if not any(item[1] for item in self.stack):
            self.google.append(text)
        if not any(item[2] for item in self.stack):
            self.yandex.append(text)


class SearchSnippetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {'/': SearchPage((ROOT / 'dist/index.html').read_text())}
        for page in json.loads((ROOT / 'content/pages.json').read_text()):
            if page['published']:
                cls.pages[page['path']] = SearchPage((ROOT / 'dist' / page['path'].strip('/') / 'index.html').read_text())

    def test_unique_metadata_and_share_descriptions(self):
        sitemap = ElementTree.parse(ROOT / 'dist/sitemap.xml')
        sitemap_paths = [urlsplit(node.text).path for node in sitemap.findall('.//{*}url/{*}loc')]
        self.assertCountEqual(sitemap_paths, self.pages.keys())
        titles, descriptions = [], []
        for path, page in self.pages.items():
            with self.subTest(path=path):
                title = ''.join(page.title)
                description = page.meta['description']
                self.assertTrue(title and description and title != description)
                self.assertEqual(page.meta['og:title'], title)
                self.assertEqual(page.meta['twitter:title'], title)
                self.assertEqual(page.meta['og:description'], description)
                self.assertEqual(page.meta['twitter:description'], description)
                self.assertNotRegex(description, r'\d\s*(?:₽|руб\.|рублей)|скидка|в наличии|гарантия \d')
                titles.append(title)
                descriptions.append(description)
        self.assertEqual(len(set(titles)), len(self.pages))
        self.assertEqual(len(set(descriptions)), len(self.pages))

    def test_forms_removed_without_excluding_main_content(self):
        for path, page in self.pages.items():
            with self.subTest(path=path):
                self.assertEqual(page.forms, [])
                self.assertEqual(page.noindex_open, page.noindex_close)
                self.assertFalse(page.nested_noindex)
                for text in [page.google, page.yandex]:
                    eligible = re.sub(r'\s+', ' ', ' '.join(text))
                    self.assertNotIn('имени для публикации, оценки и текста', eligible)
                    self.assertNotIn('согласие на обработку данных заявки', eligible)
                    self.assertNotIn('Разрешаете Яндекс.Метрике', eligible)
                    self.assertIn('памятник', eligible.lower())

    def test_real_reviews_preserved_without_submission_form(self):
        source = (ROOT / 'dist/index.html').read_text()
        self.assertNotIn('id="review-form"', source)
        self.assertNotIn('Оставить отзыв на сайте', source)
        for eligible in [self.pages['/'].google, self.pages['/'].yandex]:
            self.assertIn('Евгений Суров', ' '.join(eligible))

    def test_main_navigation_uses_real_canonical_pages(self):
        expected = {'/katalog/', '/uslugi/', '/raboty/', '/#reviews', '/informaciya/kontakty/'}
        for path, page in self.pages.items():
            with self.subTest(path=path):
                self.assertEqual(set(page.nav), expected)
                self.assertEqual(len(page.nav), len(expected))
                self.assertTrue({urlsplit(url).path for url in page.nav} <= set(self.pages))


if __name__ == '__main__':
    unittest.main()

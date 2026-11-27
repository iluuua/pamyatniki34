"""Check topic navigation from commercial pages to useful detail and real work."""
from html.parser import HTMLParser
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RelatedLinks(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.in_related = False
        self.links = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'section' and 'content-related' in attrs.get('class', '').split():
            self.in_related = True
        if self.in_related and tag == 'a':
            self.links.append(attrs['href'])

    def handle_endtag(self, tag):
        if tag == 'section':
            self.in_related = False


class RelatedContentTests(unittest.TestCase):
    def test_commercial_pages_have_explicit_relevant_navigation(self):
        pages = {p['path']: p for p in json.loads((ROOT / 'content/pages.json').read_text()) if p['published']}
        for path, page in pages.items():
            if page['kind'] not in {'service', 'category'}:
                continue
            with self.subTest(path=path):
                related = page.get('related', [])
                self.assertGreaterEqual(len(related), 2, 'Must not fall back to the first general articles')
                self.assertEqual(len(related), len(set(related)))
                self.assertNotIn(path, related)
                self.assertTrue(set(related) <= pages.keys())
                rendered = RelatedLinks((ROOT / 'dist' / path.strip('/') / 'index.html').read_text()).links
                self.assertTrue(set(related[:3]) <= set(rendered))

    def test_specialist_services_are_linked_from_their_parent_topic(self):
        source = (ROOT / 'dist/uslugi/portrety/index.html').read_text()
        for service in ['fotokeramika', 'metallokeramika', 'foto-na-stekle', 'ruchnaya-gravirovka', 'mashinnaya-gravirovka']:
            with self.subTest(service=service):
                self.assertIn(f'href="/uslugi/{service}/"', source)
        for page, relevant in {
            'uslugi/gravirovka': '/raboty/gravirovka-vertikalnyh-stel/',
            'uslugi/remont-osnovaniya': '/stati/pamyatnik-naklonilsya/',
            'katalog/semeynye-pamyatniki': '/raboty/semeynyy-kompleks/',
        }.items():
            with self.subTest(page=page):
                links = RelatedLinks((ROOT / 'dist' / page / 'index.html').read_text()).links
                self.assertIn(relevant, links)

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "generate-markdown.py"
SPEC = importlib.util.spec_from_file_location("generate_markdown", SCRIPT)
markdown = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = markdown
SPEC.loader.exec_module(markdown)


def page(body, path="/"):
    return (f'<html lang="ru"><head><title>Мастерская &amp; памятники</title>'
            f'<meta name="description" content="Текст &quot;описания&quot;"/>'
            f'<link rel="canonical" href="{markdown.ORIGIN}{path}"/></head>'
            f'<body><header>НЕ ОСНОВНОЙ ТЕКСТ</header><main>{body}</main><footer>НЕ ОСНОВНОЙ ТЕКСТ</footer></body></html>')


class GenerateMarkdownTest(unittest.TestCase):
    def test_only_public_content_survives_interactive_and_hidden_sections(self):
        source = page('''<h1>Мастерская</h1><p>Открытый текст</p>
          <section id="request"><h2>Секрет заявки</h2><p>Текст формы</p></section>
          <form><label>Личное имя<input value="ЗАЯВИТЕЛЬ"/></label><textarea>ЧАСТНЫЙ ТЕКСТ</textarea></form>
          <script>API_SECRET</script><style>STYLE_SECRET</style><nav>NAV_SECRET</nav>
          <button>BUTTON_SECRET</button><aside>ASIDE_SECRET</aside><dialog>DIALOG_SECRET</dialog>
          <iframe>IFRAME_SECRET</iframe><svg><text>SVG_SECRET</text></svg>
          <p hidden>HIDDEN_SECRET</p><div aria-hidden="true">ARIA_SECRET</div>
          <p style="display: none !important">DISPLAY_SECRET</p>
          <p style="visibility:hidden">VISIBILITY_SECRET</p><span class="sr-only">SR_SECRET</span>
          <p><a href="/api/leads">Служебная ссылка</a><a href="https://www.pamyatniki34.ru:443/%61pi/leads">Вторая служебная ссылка</a><a href="javascript:alert(1)">Небезопасная ссылка</a></p>
          <form><script type="application/ld+json">{"private":"PRIVATE_SCHEMA_SECRET"}</script></form>
          <address><a href="tel:+70000000000">Публичный телефон</a></address>''')
        source = source.replace("</head>", '''<meta property="og:image" content="/images/public.webp"/>
          <script type="application/ld+json">{"@context":"https://schema.org","@type":"LocalBusiness","telephone":"+70000000000"}</script>
          <script type="application/ld+json">INVALID_SCHEMA_SECRET</script>
          <script hidden type="application/ld+json">{"private":"HIDDEN_SCHEMA_SECRET"}</script>
          <script type="text/javascript">TRACKING_SECRET</script></head>''')
        output = markdown.markdown_from_html(source, markdown.ORIGIN + "/")
        self.assertIn("# Мастерская", output)
        self.assertIn("Открытый текст", output)
        self.assertIn("tel:+70000000000", output)
        self.assertIn('image: "https://pamyatniki34.ru/images/public.webp"', output)
        self.assertIn('```json\n{\n  "@context": "https://schema.org"', output)
        self.assertIn('"@type": "LocalBusiness"', output)
        self.assertIn('"telephone": "+70000000000"', output)
        for forbidden in ("НЕ ОСНОВНОЙ ТЕКСТ", "Секрет заявки", "Текст формы", "Личное имя", "ЗАЯВИТЕЛЬ", "ЧАСТНЫЙ ТЕКСТ", "SECRET", "/api/", "javascript:"):
            self.assertNotIn(forbidden, output)

    def test_entities_links_images_and_nested_lists_keep_public_meaning(self):
        source = page('''<h1>Гранит &amp; мрамор<br/>в области</h1>
          <p>Цена &lt;пример&gt; — <a href="../pamyatniki/?a=1&amp;b=2#works">условия</a>.</p>
          <h2>Порядок</h2><ol start="2"><li>Первый шаг<ul><li>Уточнение</li></ul></li><li>Второй шаг</li></ol>
          <figure><img src="../../images/example.webp" alt="Камень &amp; ограда"/><figcaption>Работа мастерской</figcaption></figure>
          <p><a href="mailto:work@example.invalid">Почта</a><a href="data:text/html,private">Обычный текст</a></p>''', "/uslugi/pamyatniki/")
        output = markdown.markdown_from_html(source, markdown.ORIGIN + "/uslugi/pamyatniki/")
        self.assertIn("# Гранит & мрамор в области", output)
        self.assertIn("## Порядок", output)
        self.assertIn("https://pamyatniki34.ru/uslugi/pamyatniki/?a=1&b=2#works", output)
        self.assertIn("2. Первый шаг", output)
        self.assertIn("  - Уточнение", output)
        self.assertIn("3. Второй шаг", output)
        self.assertIn("![Камень & ограда](<https://pamyatniki34.ru/images/example.webp>)", output)
        self.assertIn("mailto:work@example.invalid", output)
        self.assertNotIn("data:text", output)
        self.assertIn('title: "Мастерская & памятники"', output)
        self.assertIn('content_signal: "search=yes, ai-input=yes, ai-train=yes"', output)

    def test_allowlist_rejects_traversal_private_paths_and_symlink_escape(self):
        for path in ("/../outside/", "/stati/../../outside/", "/api/leads/", "/privacy.html", "/stati/%2e%2e/", "/stati/x/?token=secret", "https://other.example/stati/x/"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                markdown.published_paths([{"path": path, "published": True}])
        self.assertEqual(markdown.published_paths([{"path": "/private/", "published": False}]), ("/",))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "dist"
            root.mkdir()
            outside = Path(temp) / "outside"
            outside.mkdir()
            (root / "stati").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                markdown.page_file(root, "/stati/", "index.md")

    def test_build_is_idempotent_and_does_not_convert_unpublished_or_legal_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "index.html").write_text(page("<h1>Главная</h1><p>Контакты</p>"), encoding="utf-8")
            service = root / "uslugi" / "pamyatniki"
            service.mkdir(parents=True)
            (service / "index.html").write_text(page("<h1>Услуга</h1><p>Камень</p>", "/uslugi/pamyatniki/"), encoding="utf-8")
            legal = root / "privacy.html"
            legal.write_text("Политика без преобразования", encoding="utf-8")
            manifest = [{"path": "/uslugi/pamyatniki/", "published": True}, {"path": "/stati/draft/", "published": False}]
            self.assertEqual(markdown.build(root, manifest), ["index.md", "uslugi/pamyatniki/index.md"])
            before = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
            markdown.build(root, manifest)
            after = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
            self.assertEqual(before, after)
            self.assertEqual(after["privacy.html"], "Политика без преобразования".encode())
            self.assertFalse((root / "stati" / "draft" / "index.md").exists())
            self.assertFalse((root / "privacy.md").exists())
            self.assertEqual(after["index.html"].count(b'type="text/markdown"'), 1)
            self.assertIn(b'href="https://pamyatniki34.ru/uslugi/pamyatniki/index.md"', after["uslugi/pamyatniki/index.html"])


if __name__ == "__main__":
    unittest.main()

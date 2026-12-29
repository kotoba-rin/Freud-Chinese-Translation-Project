"""Publishing rules for mdBook resources and reader links."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_book import Page


class ReaderURLs(unittest.TestCase):
    def parse(self, html):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chapter.html"
            path.write_text(html, encoding="utf-8")
            return Page(path)

    def test_local_assets_and_external_references(self):
        for base in ("/freud-gw/", "/Freud-Chinese-Translation-Project/"):
            page = self.parse(f'<base href="{base}"><script src="../vendor/math.js"></script>'
                              '<a href="https://example.org/">source</a>')
            self.assertEqual(page.links, ["../vendor/math.js", "https://example.org/"])

    def test_unexpected_resources_are_rejected(self):
        for html in (
            '<script src="https://example.org/x.js"></script>',
            '<base href="//example.org/">',
            '<iframe srcdoc="document"></iframe>',
            '<a href="data:text/plain,text">link</a>',
            '<a href="java&#9;script:void(0)">link</a>',
            '<img src="image.png" onload="void(0)">',
            r'<script src="\\example.org\x.js"></script>',
        ):
            with self.subTest(html=html), self.assertRaises(ValueError):
                self.parse(html)

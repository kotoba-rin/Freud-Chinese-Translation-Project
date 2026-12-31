"""Check the public Nachtragsband without the local scans or collation tables."""

import re
import unittest
from pathlib import Path
from unicodedata import normalize
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
BOOK = ROOT / "supplement/19_GW-Nachtragsband_1885-1938"


class SupplementTests(unittest.TestCase):
    def test_paired_sources_and_witnesses(self):
        catalogue = (BOOK.parent / "README.md").read_text(encoding="utf-8")
        links = {normalize("NFC", unquote(p)) for p in re.findall(r"\]\(([^)]+\.md)\)", catalogue)}
        originals = {p.name for p in (BOOK / "original").glob("*.md")}
        self.assertEqual(originals, {p.name for p in (BOOK / "translation").glob("*.md")})
        self.assertGreaterEqual(len(originals), 64)
        for name in sorted(originals):
            with self.subTest(work=name):
                pair = []
                for folder in ("original", "translation"):
                    p = BOOK / folder / name
                    self.assertIn(normalize("NFC", p.relative_to(BOOK.parent).as_posix()), links)
                    text = p.read_text(encoding="utf-8")
                    self.assertNotIn("../../../sources/", text)
                    head = text.partition("<!-- id: ")[0]
                    if "<!-- text-status: original-unverified -->" in head:
                        self.assertIn("<!-- gw-scan: pending -->", head)
                        self.assertIn("待校订", head)
                    marker = re.findall(r"^> \*\*底本与校订\*\*.*$", head, re.M)
                    self.assertEqual(len(marker), 1)
                    self.assertIn("](https://", marker[0])
                    units = re.split(r"<!-- id: (freud-nb-\d\d-\d{4}) -->", text)
                    self.assertGreater(len(units), 1)
                    images = []
                    for key, block in zip(units[1::2], units[2::2]):
                        self.assertTrue(key.startswith("freud-nb-" + name[:2] + "-"))
                        urls = re.findall(r"\[↗\]\(([^)]+)\)", block)
                        self.assertTrue(all(url.startswith("https://") for url in urls))
                        images.append((key, urls))
                    self.assertTrue(any(urls for _, urls in images))
                    pair.append((marker, images))
                self.assertEqual(*pair)

"""Check knowledge-card links in the bilingual reading edition."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge as kb


class KnowledgeTests(unittest.TestCase):
    def test_stale_search_data_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "检索.html"
            card = Path(folder) / "知识卡.md"
            card.write_text("初稿", encoding="utf-8")
            page.write_text(kb.render({"cards": []}, kb.fingerprint([card])), encoding="utf-8")
            with patch.object(kb, "SEARCH", page):
                self.assertEqual(kb.load_export({page, card})[0], {"cards": []})
                card.write_text("修订稿", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "生成检索页"):
                    kb.load_export({page, card})

    def test_reject_missing_chapters_or_paragraphs(self):
        key = "freud-14-02-0003"
        path = Path("texts/14/original/02.md")
        href = f"../{path}#{key}"
        with self.assertRaisesRegex(ValueError, "Missing published chapter"):
            kb.target(href, key, {})
        with self.assertRaisesRegex(ValueError, "Missing paragraph"):
            kb.target(href, key, {path: "chapter"})
        with self.assertRaisesRegex(ValueError, "Missing paragraph"):
            kb.target(href, key, {path: f'<a id="{key}"></a>'})
        for marker in (f"<!-- id: {key} -->", f"> <!-- id: {key} -->", f"<!-- gw-alias: {key} -->"):
            self.assertEqual(kb.target(href, key, {path: marker}), href)

    def test_supplement_links_to_both_entries(self):
        key = "freud-nb-33-0026"
        zh = Path("supplement/19/translation/33.md")
        original = Path("supplement/19/original/33.md")
        path = kb.KB / "记忆与 Bahnung.md"
        pages = {zh: f'<!-- id: {key} -->'}
        data = {
            "cards": [{"title": path.stem, "group": "记忆", "status": "已核实", "date": "2026-12-29",
                       "tags": ["GW/Nachtragsband"], "aliases": [], "body": "正文", "peers": [],
                       "href": "记忆与%20Bahnung.md",
                       "refs": [{"key": key, "pages": "补遗初稿，页码待核", "note": "说明", "zh": True}]}],
            "sources": {key: {"path": f"../{original}#{key}",
                              "original": "节选", "zhPath": f"../{zh}#{key}"}},
        }
        with patch.object(kb, "load_export", return_value=(data, "test")):
            with self.assertRaisesRegex(ValueError, "Missing published chapter"):
                kb.prepare_knowledge({path}, pages)
            pages[original] = pages[zh]
            cards, backlinks, search = kb.prepare_knowledge({path}, pages)
        self.assertEqual(cards[path]["sources"], [key])
        self.assertEqual(backlinks[key], {path: path.stem})
        self.assertIn("记忆与%20Bahnung.md", pages[kb.INDEX])
        self.assertIn(f"[译稿](../{zh}#{key})", pages[path])
        self.assertIn("页码待核", pages[path])
        self.assertIn(f"[原文](../{original}#{key})", pages[path])
        online = kb.search_data(search)
        self.assertEqual(online["cards"][0]["href"], "记忆与 Bahnung.html")
        self.assertEqual(online["sources"][key]["original"], "节选")
        self.assertEqual(online["sources"][key]["path"], f"../{original.with_suffix('.html')}#{key}")
        self.assertEqual(online["sources"][key]["zhPath"], f"../{zh.with_suffix('.html')}#{key}")

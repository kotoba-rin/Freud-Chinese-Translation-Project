"""Exercise the card, backlink and index workflow outside the working tree."""
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
TOOL = SKILL / "scripts/freud_kb.py"
TRANSLATOR = SKILL.parent / "translate-freud-texts/scripts/freud_text.py"
KEY = "freud-12-07-0003"


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.kb = self.root / "知识库"
        path = next(ROOT.glob("texts/12_*/original/07-*.md"))
        self.src = self.root / path.relative_to(ROOT)
        self.src.parent.mkdir(parents=True)
        shutil.copyfile(path, self.src)
        self.original = self.src.read_bytes()
        spec = (SKILL / "references/card-spec.md").read_text(encoding="utf-8")
        example = re.search(r"```markdown\n(---\n.*?)```", spec, re.S)[1]
        self.example = example.replace("YYYY-MM-DD", datetime.date.today().isoformat())

    def tearDown(self):
        self.assertEqual(self.original, self.src.read_bytes())

    def invoke(self, *args, code=0, tool=TOOL, root=None):
        cmd = [sys.executable, "-B", str(tool), "--repo-root", str(root or self.root), *args]
        res = subprocess.run(cmd, text=True, capture_output=True)
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        return res.stdout

    def card(self, name, text):
        self.kb.mkdir(exist_ok=True)
        path = self.kb / f"{name}.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_uninitialized_library_search_never_creates_files(self):
        info = json.loads(self.invoke("search", "--segment", KEY))
        self.assertFalse(info["card_directory"])
        self.assertEqual(info["cards"]["total"], 0)
        match = info["segments"]["items"][0]
        self.assertIn(match["source_link"], self.example)
        self.assertIsNone(match["translation_link"])
        self.invoke("index", "--check")
        self.invoke("index", "--write", code=2)
        self.assertFalse(self.kb.exists())

    def test_alias_tag_segment_and_truncation(self):
        self.card("甲", self.example.replace("Das Unheimliche", "别译甲", 1))
        self.invoke("check")
        info = json.loads(self.invoke("search", "--query", "别译甲", "--scope", "cards"))
        self.assertIn("别名 别译甲", info["cards"]["items"][0]["reasons"])
        info = json.loads(self.invoke("search", "--tag", "GW/X"))
        self.assertEqual(info["cards"]["total"], 0)
        info = json.loads(self.invoke("search", "--segment", KEY))
        self.assertEqual(info["cards"]["items"][0]["path"], "知识库/甲.md")
        info = json.loads(self.invoke("search", "--query", "unheimliche", "--limit", "1"))
        self.assertTrue(info["segments"]["truncated"])
        self.assertEqual(len(info["segments"]["items"]), 1)

    def test_wrong_citation_volume_path_duplicate_and_date(self):
        for old, new in [("229–230", "227"), ("GW/XII", "GW/XI"), ("07-Das-", "08-Das-"),
                         ("0003", "9999"), ("type: knowledge-card", "type: z\ntype: knowledge-card"),
                         ("verified_at: ", "verified_at: 99"), ("概念/诡异", "GW/XII")]:
            with self.subTest(old=old):
                self.card("甲", self.example.replace(old, new))
                self.invoke("check", code=1)
                self.invoke("index", "--write", code=1)
                self.assertFalse((self.kb / "README.md").exists())

    def test_comparison_links_are_separate_from_project_evidence(self):
        source = next(line for line in self.example.splitlines() if line.startswith("- [["))
        extra = "- 对读 · [原典（第 3 行，德文）](https://example.org/text#3)"
        self.card("甲", self.example.replace(source, source + "\n" + extra))
        self.invoke("check")
        data = json.loads(self.invoke("search", "--segment", KEY))
        self.assertEqual(data["cards"]["items"][0]["source_ids"], [KEY])
        for replacement in (extra, source + "\n" + extra.replace(" · ", " "),
                            source + "\n" + extra.replace("https://", "file:///"),
                            source + " " + source.replace("0003", "0004")):
            with self.subTest(replacement=replacement):
                self.card("甲", self.example.replace(source, replacement))
                self.invoke("check", code=1)

    def test_translation_link_requires_real_content(self):
        path = self.src.parent.parent / "translation" / self.src.name
        link = f"[[{path.relative_to(self.root)}#{KEY}|{KEY}]]"
        self.card("甲", self.example + "\n" + link + "\n")
        self.invoke("check", code=1)
        self.invoke("init", KEY, tool=TRANSLATOR)
        self.invoke("check", code=1)
        old = path.read_text(encoding="utf-8")
        marker = "<!-- untranslated -->"
        prefix, suffix = old.split(f"<!-- id: {KEY} -->")
        path.write_text(prefix + f"<!-- id: {KEY} -->" + suffix.replace(marker, "译稿测试句。", 1),
                        encoding="utf-8")
        self.invoke("check")
        info = json.loads(self.invoke("search", "--segment", KEY))
        self.assertEqual(link, info["segments"]["items"][0]["translation_link"])
        self.assertEqual(info["cards"]["items"][0]["translation_ids"], [KEY])

    def test_broken_draft_does_not_hide_the_original(self):
        broken = self.src.parent.parent / "translation" / self.src.name
        broken.parent.mkdir()
        broken.write_text("草稿缺失对应段号", encoding="utf-8")
        data = json.loads(self.invoke("search", "--segment", KEY, code=1))
        self.assertIn(str(broken.relative_to(self.root)), data["unreadable_drafts"])
        item = data["segments"]["items"][0]
        self.assertIn(item["source_link"], self.example)
        self.assertIsNone(item["translation_link"])
        info = json.loads(self.invoke("show", KEY, tool=TRANSLATOR))
        self.assertTrue(info["translation_exists"])
        self.assertTrue(info["translation_error"])
        self.assertEqual(info["segments"][0]["id"], KEY)
        self.assertEqual(broken.read_text(encoding="utf-8"), "草稿缺失对应段号")

    def test_reciprocal_links_and_depth(self):
        title = re.search(r"^title: (.*)$", self.example, re.M)[1]
        self.card("甲", self.example + "\n[[知识库/乙.md|乙卡]]\n")
        other = self.example.replace(title, "乙卡")
        self.card("乙", other)
        self.invoke("check", code=1)
        self.card("乙", other + f"\n[[知识库/甲.md|{title}]]\n")
        self.invoke("check", "知识库/甲.md", "知识库/乙.md")
        data = json.loads(self.invoke("search", "--card", "乙卡", "--depth", "1"))
        self.assertEqual(data["cards"]["total"], 2)
        self.invoke("index", "--write")
        self.assertIn("1 组双向链接", (self.kb / "README.md").read_text(encoding="utf-8"))

    def test_index_is_idempotent_and_preserves_manual_sections(self):
        self.card("甲", self.example)
        index = self.kb / "README.md"
        self.invoke("index", "--check", code=1)
        self.assertFalse(index.exists())
        self.invoke("index", "--write")
        initial = index.read_bytes()
        self.invoke("index", "--check")
        self.invoke("index", "--write")
        self.assertEqual(initial, index.read_bytes())
        index.write_bytes(b"KEEP\r\n" + initial + b"\r\nEND")
        self.card("甲", self.example.replace("概念/诡异", "作品/诡异"))
        self.invoke("index", "--write")
        self.assertTrue(index.read_bytes().startswith(b"KEEP\r\n"))
        self.assertTrue(index.read_bytes().endswith(b"\r\nEND"))
        index.write_bytes(b"manual only")
        self.invoke("index", "--write", code=2)
        self.assertEqual(index.read_bytes(), b"manual only")

    def test_nonconsecutive_pages_and_supplement(self):
        data = json.loads(self.invoke("search", "--segment", "freud-02-01-0905", root=ROOT))
        self.assertIn("372,374", data["segments"]["items"][0]["source_link"])
        info = json.loads(self.invoke("search", "--segment", "freud-nb-06-0001", root=ROOT))
        item = info["segments"]["items"][0]
        self.assertIn("页码待核", item["source_link"])
        self.assertIn("/original/06-", item["source_link"])
        self.assertIn("/translation/06-", item["translation_link"])

    def test_supplement_notes_keep_both_languages_and_exact_targets(self):
        def find(segment, kind):
            result = json.loads(self.invoke("notes", "--segment", segment, "--kind", kind,
                                            "--volume", "Nachtragsband", root=ROOT))
            return result["notes"]["items"][0]

        inline = find("freud-nb-13-0001", "编号原注")
        self.assertEqual(inline["inline"], "nb-13-rubric-1")
        self.assertEqual(inline["pages"], ["pending"])
        self.assertIn("Moritz Perles", inline["original"])
        self.assertNotIn("Der Hypnotismus", inline["original"])
        self.assertIn("原刊本栏星号注", inline["zh"])
        self.assertNotIn("《催眠术", inline["zh"])
        continued = find("freud-nb-01-0013", "编者说明")
        self.assertEqual(continued["matched_at"], ["续段"])
        self.assertEqual(continued["ids"], ["freud-nb-01-0012", "freud-nb-01-0013"])
        self.assertIn("Darkschewitsch", continued["original"])
        self.assertIn("达尔克舍维奇", continued["zh"])


if __name__ == "__main__":
    unittest.main()

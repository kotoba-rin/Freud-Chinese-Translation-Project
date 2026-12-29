"""Query an exported snapshot without local texts, card files or PyYAML."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts/freud_kb.py"
WORK = "freud-01-05"
HEAD, CONT, ANCHOR = (WORK + "-" + suffix for suffix in ("0922", "0923", "0217"))
NB = "freud-nb-13-0001"


class NoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.page = self.root / "知识库/检索.html"
        self.page.parent.mkdir()
        data = {
            "works": {WORK: dict(volume="I", name="癔症研究"),
                      "freud-nb-13": dict(volume="Nachtragsband", name="补遗")},
            "cards": [dict(title="关联卡", refs=[dict(key=HEAD), dict(key=CONT)])],
            "notes": [
                dict(work=WORK, kind="编号原注", number="24", ids=[HEAD, CONT], pages=["121", "121,122"],
                     anchor=ANCHOR, zh="参见《暗示》和《暗示研究》。", original="Straße"),
                dict(work=WORK, kind="编者说明", ids=[ANCHOR], pages=["120"], anchor=WORK + "-title",
                     zh="篇题说明", original="Titel"),
                dict(work=WORK, kind="项目编者注", ids=[], pages=[], onOriginal=True, zh="项目说明"),
                dict(work=WORK, kind="篇名译注", ids=[], pages=[], onOriginal=False, zh="标题说明"),
                dict(work="freud-nb-13", kind="编号原注", ids=[NB], pages=["pending"], anchor=NB,
                     number="1", zh="〔星号注〕《暗示》"),
            ],
        }
        self.page.write_text('<script id="data" type="application/json">' +
                             json.dumps(data) + '</script>', encoding="utf-8")

    def invoke(self, *args, code=0):
        before = self.page.read_bytes() if self.page.exists() else None
        result = subprocess.run([sys.executable, "-BS", str(TOOL), "--repo-root", str(self.root),
                                 "notes", *args], text=True, capture_output=True)
        self.assertEqual(before, self.page.read_bytes() if self.page.exists() else None)
        self.assertEqual(result.returncode, code, result.stderr)
        if not code:
            data = json.loads(result.stdout)
            self.assertEqual(data["snapshot"], "知识库/检索.html")
            self.assertEqual(data["notes_read"], 5)
            return data["notes"]
        self.assertNotIn("Traceback", result.stderr)

    def test_continuation_and_citation_are_distinct(self):
        row = self.invoke("--segment", CONT)["items"][0]
        self.assertEqual(row["matched_at"], ["续段"])
        self.assertEqual(row["ids"], [HEAD, CONT])
        self.assertEqual(row["anchor"], ANCHOR)
        self.assertEqual(row["cards"], ["关联卡"])
        rows = self.invoke("--segment", ANCHOR)["items"]
        self.assertEqual([r["matched_at"] for r in rows], [["引注处"], ["注首"]])
        self.assertEqual(self.invoke("--segment", WORK + "-title")["items"][0]["kind"], "编者说明")

    def test_filter_intersection_and_full_titles(self):
        self.assertEqual(self.invoke("--title", "暗")["total"], 0)
        result = self.invoke("--title", "《暗示》", "--limit", "1")
        self.assertEqual(result["total"], 2)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["items"]), 1)
        rows = self.invoke("--title", "暗示", "--kind", "编号原注", "--volume", "I",
                           "--query", "无匹配", "--query", "STRASSE")["items"]
        self.assertEqual([n["titles"] for n in rows], [["暗示", "暗示研究"]])
        self.assertEqual(self.invoke("--title", "暗示", "--kind", "译注")["total"], 0)

    def test_front_matter_and_unpublished_original(self):
        rows = self.invoke("--query", "篇首")["items"]
        self.assertEqual([r["location"] for r in rows], ["原文篇首", "译稿篇首"])
        self.assertTrue(all(not r["ids"] and not r["pages"] for r in rows))
        nb = self.invoke("--segment", NB)["items"][0]
        self.assertEqual(nb["matched_at"], ["注首", "引注处"])
        self.assertEqual(nb["pages"], ["pending"])
        self.assertIsNone(nb["original"])

    def test_invalid_parameters_and_absent_or_old_export(self):
        for args in [("--segment", "17"), ("--title", "《》"), ("--limit", "0"), ("--query", " ")]:
            self.invoke(*args, code=2)
        self.page.write_text('<script id="data" type="application/json">{"cards":[]}</script>', encoding="utf-8")
        self.invoke(code=2)
        self.page.unlink()
        self.invoke(code=2)

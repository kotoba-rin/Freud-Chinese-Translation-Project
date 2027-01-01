"""The three exports must give the same terms and point to the same passages."""
import csv
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
sys.path.insert(0, str(SKILL / "scripts"))
from freud_glossary import FIELDS, TITLE, collect, parse_row, render, sortkey


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        volume = self.root / "supplement" / "19_GW-Nachtragsband"
        key = "freud-nb-01-0001"
        self.start = f'<!-- id: {key} -->\n\n'
        self.anchor = f'<a id="{key}"></a>\n\n'
        self.src = volume / "original/01-Test.md"
        self.dst = volume / "translation/01-Test.md"
        for path, example in [(self.src, "Das Ich"), (self.dst, "自我")]:
            path.parent.mkdir(parents=True)
            path.write_text(self.start + example, encoding="utf-8")
        (volume / "glossary.md").write_text(
            "| 外文 | 统一中文译名 | 备注 |\n| --- | --- | --- |\n"
            f"| Ich | 自我 | 名词用法。<br>[{key}](translation/01-Test.md#{key}) |\n",
            encoding="utf-8")

    def test_heading_requires_exact_pair_and_has_no_synthetic_anchor(self):
        self.src.write_text("# Ein Buch[¹](#note)\n" + self.src.read_text())
        self.dst.write_text('# 一本书<a href="#note">[注1]</a>\n' + self.dst.read_text())
        table = self.src.parents[1] / "glossary.md"
        table.write_text(table.read_text() +
                         "| Ein Buch | 《一本书》 | 篇名。按原题。<br>[freud-nb-01 · 篇首](translation/01-Test.md) |\n")
        entry = collect(self.root)[1]["Ein Buch"][0]
        self.assertTrue(entry[-1].endswith("/01-Test.md"))
        self.dst.write_text("# 另一题名\n" + self.dst.read_text())
        with self.assertRaisesRegex(ValueError, "篇首"):
            collect(self.root)

    def test_example_must_resolve_uniquely(self):
        self.assertEqual(collect(self.root, True)[1]["Ich"][0][0], "自我")
        block = self.start + "自我"
        for broken in ["自我", block + self.anchor, block + "\n" + block,
                       block + " ^freud-nb-01-0001", block + "\n^freud-nb-01-0001",
                       block + "<!-- gw-alias: freud-nb-01-0001 -->"]:
            with self.subTest(broken=broken):
                self.dst.write_text(broken, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "段号"):
                    collect(self.root)

    def test_emphasis_within_a_term_does_not_break_its_evidence(self):
        table = self.src.parents[1] / "glossary.md"
        table.write_text(table.read_text().replace("| Ich | 自我 |", "| Das Ich | 自我 |"))
        self.src.write_text(self.start + "*Das* Ich")
        self.dst.write_text(self.start + "自**我**")
        self.assertIn("Das Ich", collect(self.root, True)[1])
        for bad in ("*Das* Ichideal", "Das *Ich*-Bewußtsein", "Das [无](Ich)"):
            self.src.write_text(self.start + bad)
            with self.assertRaisesRegex(ValueError, "原段未见"):
                collect(self.root, True)

    def test_only_evidence_in_the_segment_counts(self):
        for source in ["Ichideal", "Ideal-Ich", "Ich-Bewußtsein", "![图](../Ich.png)"]:
            self.src.write_text(self.start + source, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "原段未见"):
                collect(self.root)
        self.src.unlink()
        self.assertEqual(collect(self.root)[2], {self.src})
        with self.assertRaises(ValueError):
            collect(self.root, require_original=True)
        for note in ["> [注] 自我", "> <!-- 笔记 -->\n> 自我"]:
            self.dst.write_text(self.start + "别的词。\n\n" + note, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "译段未见"):
                collect(self.root)


class GlossaryTests(unittest.TestCase):
    def test_live_exports_and_multiple_senses(self):
        tables, groups, _ = collect(ROOT)
        content = render(tables, groups)
        for suffix, data in content.items():
            self.assertEqual(data, (ROOT / "术语表" / f"{TITLE}.{suffix}").read_bytes())
        csv_rows = list(csv.reader(io.StringIO(content["csv"].decode("utf-8-sig"))))
        self.assertEqual(tuple(csv_rows[0]), FIELDS)
        embedded = re.search(r'<script id="glossary" type="application/json">(.+?)</script>',
                             content["html"].decode(), re.S)
        self.assertEqual(json.loads(embedded[1]), csv_rows[1:])
        self.assertEqual(len(csv_rows), len(groups)+1)
        terms = {row[0]: row for row in csv_rows[1:]}
        self.assertIn("freud-16-07-0003", terms["der Mann Moses"][7])
        md = content["md"].decode()
        # Check every example under its own sense, even when an earlier one is added.
        transfer = next(line for line in md.splitlines() if line.startswith("| Übertragung<br>"))
        parts = transfer.split("|")[2].strip().split("<br>")
        self.assertEqual(len(parts) % 2, 0)
        senses = {label.split("（辞典译名")[0]: re.findall(r"#(freud-[^)]+)\)", links)
                  for label, links in zip(parts[::2], parts[1::2])}
        self.assertEqual(set(senses), set(terms["Übertragung"][1].split("；")))
        self.assertIn("移情（辞典译名　转移）", parts)
        for sense in senses:
            expected = [entry[4] for entry in groups["Übertragung"] if entry[0] == sense]
            self.assertEqual(senses[sense], expected)
        for sense, key in [("移情", "freud-01-05-0875"), ("移交", "freud-01-05-0231"),
                           ("移交", "freud-16-02-0008"), ("转译", "freud-02-01-0676"),
                           ("转移", "freud-02-01-1405"), ("改述", "freud-06-01-0028"),
                           ("传递", "freud-09-01-0097"), ("应用", "freud-nb-34-0017")]:
            self.assertIn(key, senses[sense])
        self.assertIn("[【GW02-01·1410】]", md)
        for examples in groups.values():
            for _, _, _, _, key, _ in examples:
                if key.count("-") == 3:
                    self.assertIn("#"+key+")", md)
        self.assertIn("·篇首】]", md)

    def test_mislinked_example_rejected(self):
        table = next(ROOT.glob("texts/16_*/glossary.md"))
        row = next(x for x in table.read_text(encoding="utf-8").splitlines()
                   if x.startswith("| der Mann Moses |"))
        self.assertEqual(parse_row(row)[1], "摩西其人")
        with self.assertRaises(ValueError):
            parse_row(row.replace("#freud-16-07-0003", "#freud-16-07-0004"))

    def test_search_payload_and_spelling(self):
        self.assertEqual(sortkey("Unbewußte"), sortkey("unbewusste"))
        self.assertEqual(sortkey("Übertragung"), sortkey("Ubertragung"))
        rows = {"Trieb": [("驱力", "</script><b>", {}, "GW10-11", "freud-10-11-0009", "#example")]}
        html = render([], rows)["html"].decode()
        self.assertNotIn("</script><b>", html)
        self.assertIn(r"\u003c/script>", html)

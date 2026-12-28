"""The three exports must give the same terms and point to the same passages."""
import csv
import io
import json
import re
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
sys.path.insert(0, str(SKILL / "scripts"))
from freud_glossary import FIELDS, TITLE, collect, parse_row, render, sortkey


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
        self.assertEqual(set(terms["Übertragung"][1].split("；")),
                         {"移情", "转移", "转译", "传递", "移交", "改述", "应用"})
        self.assertIn("freud-16-07-0003", terms["der Mann Moses"][7])
        md = content["md"].decode()
        for sense, ref in [("移情（辞典译名　转移）", "GW01-05"), ("转译", "GW02-01"),
                           ("移交", "GW01-05"), ("应用", "NB-34")]:
            self.assertIn(f"{sense}<br>[【{ref}】]", md)
        transfer = next(line for line in md.splitlines() if line.startswith("| Übertragung<br>"))
        handover = transfer.split("移交<br>", 1)[1].split("<br>", 1)[0]
        self.assertEqual(re.findall(r"#(freud-[^)]+)\)", handover),
                         ["freud-01-05-0231", "freud-16-02-0008"])
        self.assertIn("[【GW02-01·1410】]", md)
        for examples in groups.values():
            for _, _, _, _, key, _ in examples:
                self.assertIn("#"+key+")", md)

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

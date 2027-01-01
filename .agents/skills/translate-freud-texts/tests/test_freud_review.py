"""Exercise the review ledger on isolated copies of Die Verneinung."""
import contextlib
import csv
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
sys.path.insert(0, str(SKILL / "scripts"))
from freud_corpus import resolve
from freud_review import COLUMNS, KEY, inventory, prepare, verify


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        work, _ = resolve(ROOT, "freud-14-02")
        self.src, self.dst = self.root / work.source, self.root / work.translation
        for path in (self.src, self.dst):
            path.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / path.relative_to(self.root), path)
        self.first = work.blocks[0]
        self.translation = work.draft()[1][self.first.id]
        self.path = self.root / "reports/校读.csv"
        self.rows, _ = inventory(self.root)
        prepare(self.path, self.rows)
        with self.path.open(encoding="utf-8-sig", newline="") as stream:
            self.records = list(csv.DictReader(stream))
        self.assertEqual([r[KEY] for r in self.records], [work.prefix + "-title", *work.by_id])
        self.assertTrue(all(not r["校读结果"] and not r["校读要点"] for r in self.records))
        for record in self.records:
            record.update(校读结果="保留", 校读要点=record[KEY] + " 测试用例")

    def save(self, records, fields=COLUMNS):
        with self.path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

    def edit(self, path, block):
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace(block.body, block.body + "…", 1), encoding="utf-8")

    def test_empty_incomplete_and_duplicate_records_fail(self):
        with self.assertRaises(FileExistsError):
            prepare(self.path, self.rows)
        with self.assertRaisesRegex(ValueError, "校读要点"):
            verify(self.path, self.rows)
        for bad in (self.records[1:], self.records[:-1], self.records + self.records[:1]):
            self.save(bad)
            with self.assertRaisesRegex(ValueError, "漏记|重复"):
                verify(self.path, self.rows)

    def test_changes_and_doubt_are_counted_separately(self):
        self.records[0]["校读结果"] = "保留（存疑）"
        self.save(self.records)
        self.edit(self.dst, self.translation)
        current, _ = inventory(self.root)
        with self.assertRaisesRegex(ValueError, "freud-14-02-0001"):
            verify(self.path, current)
        self.records[1]["校读结果"] = "修订（存疑）"
        self.save(self.records)
        with self.assertRaisesRegex(ValueError, "freud-14-02-0001"):
            verify(self.path, self.rows)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            verify(self.path, current)
        self.assertIn("修订篇首 0，修订段 1，存疑 2", output.getvalue())
        self.assertIn("freud-14-02-title", output.getvalue())

    def test_other_vault_drafts_do_not_enter_the_gw_inventory(self):
        other = self.root / "texts/s8-le-transfert/translation/Leçon-01.md"
        other.parent.mkdir(parents=True)
        other.write_text("<!-- id: s8-01-0001 -->", encoding="utf-8")
        self.assertEqual(inventory(self.root)[0], self.rows)
        extra = self.dst.with_name("98-Extra.md")
        extra.write_text("译稿", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "缺少可配对底本"):
            inventory(self.root)

    def test_changed_and_missing_original(self):
        self.save(self.records)
        self.edit(self.src, self.first)
        with self.assertRaisesRegex(ValueError, "freud-14-02-0001.*底本"):
            verify(self.path, inventory(self.root)[0])
        self.src.unlink()
        with self.assertRaisesRegex(ValueError, "缺少可配对底本"):
            inventory(self.root)

    def test_legacy_coverage_requires_explicit_mode_and_correct_link(self):
        fields = [KEY, "译稿位置", "校读结果", "校读要点"]
        self.save(self.records, fields)
        with self.assertRaisesRegex(ValueError, "字段"):
            verify(self.path, self.rows)
        with contextlib.redirect_stdout(io.StringIO()):
            verify(self.path, self.rows, coverage_only=True)
        self.records[1]["译稿位置"] = self.records[0]["译稿位置"]
        self.save(self.records, fields)
        with self.assertRaisesRegex(ValueError, "译稿位置"):
            verify(self.path, self.rows, coverage_only=True)

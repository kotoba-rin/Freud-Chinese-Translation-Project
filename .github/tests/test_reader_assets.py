"""Verify the offline browser dependencies before generating the mdBook."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reader_assets
from prepare_print import omit_unused_math


class ReaderAssetTests(unittest.TestCase):
    def test_runtime_is_complete_and_offline(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(reader_assets, "urlopen",
                                                               side_effect=AssertionError("network")):
            root = Path(tmp)
            reader_assets.install(root)
            for filename in ("tex-mml-chtml.js", "ui/safe.js", "input/tex/extensions/ams.js",
                             "sre/speech-worker.js", "sre/mathmaps/base.json",
                             "mathjax-newcm-font/chtml/woff2/mjx-ncm-n.woff2"):
                self.assertTrue((root / "vendor/mathjax" / filename).is_file(), filename)
            self.assertTrue(any((root / "vendor/mathjax/mathjax-newcm-font/chtml/dynamic").glob("*.js")))
            for license_file in reader_assets.LICENSES:
                self.assertEqual((root / "vendor" / license_file.name).read_bytes(), license_file.read_bytes())

    def test_math_loader_is_kept_only_for_formulas(self):
        loader = (b'<script id="freud-math-config">window.MathJax={};</script>'
                  b'<script defer src="../../../vendor/mathjax/tex-mml-chtml.js"></script>')
        for formula in (rb"\(x\)", rb"\[x\]", b"<math>x</math>"):
            page = loader + b"<main>" + formula + b"</main>"
            self.assertEqual(omit_unused_math(page), page)
        self.assertEqual(omit_unused_math(loader + b"<main>Text</main>"), b"<main>Text</main>")
        with self.assertRaisesRegex(ValueError, "MathJax script"):
            omit_unused_math(loader.split(b"</script>")[0])

    def test_changed_asset_fails_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modified = root / "bad.js"
            modified.write_text("changed", encoding="utf-8")
            with patch.object(reader_assets, "ASSETS", [*reader_assets.ASSETS[:-1], modified]):
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    reader_assets.install(root)
            self.assertFalse((root / "vendor").exists())

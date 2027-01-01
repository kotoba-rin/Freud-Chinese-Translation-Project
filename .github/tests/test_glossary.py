"""Check the glossary used by mdBook and the plugin against the same sources."""
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]


class PublicGlossaryTest(unittest.TestCase):
    def test_published_exports_and_evidence(self):
        script = ROOT / ".agents/skills/translate-freud-texts/scripts/freud_glossary.py"
        subprocess.run([sys.executable, "-B", str(script), "--require-original"],
                       cwd=ROOT, check=True)

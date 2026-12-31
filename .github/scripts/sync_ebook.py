"""Compatibility entry point. Assemble the entire shared theme without a Lacan checkout."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[2] / "frontend/build.py"), run_name="__main__")

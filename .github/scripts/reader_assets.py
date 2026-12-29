"""Install checked-in browser assets offline. Only --refresh contacts npm."""

import argparse
import hashlib
import io
import shutil
import tarfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

VENDOR = Path("theme/vendor")
MATH = VENDOR / "mathjax-4.1.3.zip"
LICENSES = [VENDOR / f"LICENSE-{name}.txt" for name in ("MathJax", "highlight.js", "clipboard.js")]
ASSETS = [MATH, Path("theme/highlight.js"), Path("theme/clipboard.min.js"), *LICENSES]
CHECKSUMS = VENDOR / "SHA256SUMS"
# SHA-256 of the unmodified, versioned npm archives. No npm lifecycle scripts run.
PACKAGES = {
    "mathjax": ("4.1.3", "b7109f516f3d842de62b95d653e35fa0976dc223706a2a77440e7f7723f0c54d"),
    "@mathjax/mathjax-newcm-font": ("4.1.3", "87d7b869c6a2a6169d9a53acc4eab6c846a9cbe11752738226461bb5070c8b88"),
    "@highlightjs/cdn-assets": ("11.13.0", "8e4c711599f5dc4fb4000ab3c3d4fe5ae6d5057405c7e8f99eea7850fa8c3f8c"),
    "clipboard": ("2.0.11", "735f1b1e9ac7266401ed5f72728738007599ce6e1f3b14e490dab8b0fd1b653f"),
}


def package(name):
    version, expected = PACKAGES[name]
    filename = f"{name.split('/')[-1]}-{version}.tgz"
    with urlopen(f"https://registry.npmjs.org/{name}/-/{filename}", timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Incorrect digest for {filename}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        return {entry.name[8:]: archive.extractfile(entry).read() for entry in archive
                if entry.isfile() and entry.name.startswith("package/")}


def checksums():
    return "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.as_posix()}\n" for p in ASSETS)


def refresh():
    """Keep the browser components, accessibility data and the full CHTML font."""
    math = package("mathjax")
    font = package("@mathjax/mathjax-newcm-font")
    highlight = package("@highlightjs/cdn-assets")
    clipboard = package("clipboard")
    files = {k: v for k, v in math.items() if k == "tex-mml-chtml.js" or
             (k.startswith(("a11y/", "input/", "sre/", "ui/")) and k.endswith((".js", ".json")))}
    files.update({"mathjax-newcm-font/" + k: v for k, v in font.items()
                  if k.startswith("chtml/") and k.endswith((".woff2", ".js"))})
    VENDOR.mkdir(exist_ok=True)
    with ZipFile(MATH, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=9)
    for path, source in zip(LICENSES, (math, highlight, clipboard)):
        path.write_bytes(source["LICENSE"])
    Path("theme/highlight.js").write_bytes(highlight["highlight.min.js"])
    Path("theme/clipboard.min.js").write_bytes(clipboard["dist/clipboard.min.js"])
    CHECKSUMS.write_text(checksums(), encoding="utf-8")


def install(build):
    if any(p.is_symlink() for p in ASSETS) or checksums() != CHECKSUMS.read_text(encoding="utf-8"):
        raise ValueError("Reader dependency digest mismatch")
    root = build / "vendor/mathjax"
    root.mkdir(parents=True)
    with ZipFile(MATH) as archive:
        for name in archive.namelist():
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or path.suffix not in (".js", ".json", ".woff2"):
                raise ValueError(f"Unexpected MathJax asset: {name}")
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(archive.read(name))
    for license_file in LICENSES:
        shutil.copyfile(license_file, root.parent / license_file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", required=True,
                        help="Recreate vendored assets from the pinned npm archives")
    parser.parse_args()
    refresh()

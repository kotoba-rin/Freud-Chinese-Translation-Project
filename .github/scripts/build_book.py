"""Prepare the public, Git-tracked reading edition for mdBook."""

import os
import re
import shutil
import subprocess
from html import escape
from pathlib import Path
from urllib.parse import quote

BUILD = Path("build")
# Skip inline aliases retained for older citations. Continuations of notes use "> ".
PARAGRAPH = re.compile(r'^(> )?<a id="((?:freud|gw)-[\w-]+-\d{4})"></a>', re.M)
LOCAL_SCAN = re.compile(
    r"^<!-- gw-navigation -->\n(?:\[↗\]\(\.\./\.\./\.\./sources/nb/[^)\n]+\) *)+\n",
    re.MULTILINE,
)


def public_files():
    # Local checkouts also contain scans, OCR data and unpublished originals.
    paths = subprocess.check_output([
        "git", "ls-files", "-z", "--", "README.md", "CONTRIBUTING.md", "NOTICE.md",
        "LICENSE", "texts", "appendices", "supplement", "assets",
    ])
    for name in paths.decode("utf-8").split("\0"):
        if name:
            path = Path(name)
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {path}")
            yield path


def mathjax(match):
    # Preserve TeX backslashes (including array row breaks) through Markdown.
    block, inline = match.groups()
    tex = escape(block or inline, quote=False).replace("\\", "&#92;")
    return rf"\\[{tex}\\]" if block else rf"\\({tex}\\)"


def prepare(path):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(\]\((?:[\w.-]+/)*)README\.md(?=[#)])", r"\1index.md", text)
    if path.parts[0] == "supplement":
        text = LOCAL_SCAN.sub("", text)
        text = text.replace("译稿内的 ↗ 指向本地影印件，在 GitHub 上无法打开。", "")
    if path.parent.name == "translation":
        # CommonMark misses closing ** after punctuation followed by Chinese text.
        # Leave isolated ** and *** (anonymized names) intact.
        text = re.sub(r"(?<!\*)\*\*(?![\s*])([^*\n]+?)(?<!\s)\*\*(?!\*)", r"<strong>\1</strong>", text)
    if path.parts[0] in ("texts", "appendices", "supplement"):
        text = re.sub(r"\$\$([^$]+)\$\$|\$([^$\n]+)\$", mathjax, text)
    return text


def link_pair(text, path, other, label):
    relative = Path(os.path.relpath(other, path.parent))
    href = quote(relative.with_suffix(".html").as_posix())

    def paired_anchor(match):
        prefix, pid = match.groups("")
        return (f'{prefix}<a id="{pid}" class="parallel" href="{href}#{pid}" '
                f'title="对读{label} · {pid}" aria-label="查看同段{label}">{label[0]}</a>')

    heading, body = PARAGRAPH.sub(paired_anchor, text).split("\n", 1)
    return f"{heading}\n\n[查看{label}]({quote(relative.as_posix())})\n{body}"


def title(text):
    heading = text.split("\n", 1)[0].removeprefix("# ")
    return re.sub(r'<a href="#[^"]+">.*?</a>|\[[^]]+\]\(#[^)]+\)', "", heading)


def make_summary(pages):
    summary = ["# 目录", ""]
    listed = set()

    def chapter(path, label, depth=0):
        path = Path(path)
        if path not in pages or path in listed:
            raise ValueError(f"Missing or duplicate chapter: {path}")
        listed.add(path)
        summary.append(f"{'    ' * depth}- [{label}]({path})")

    def pair(zh, original, depth):
        if PARAGRAPH.findall(pages[zh]) != PARAGRAPH.findall(pages[original]):
            raise ValueError(f"Paragraph IDs differ: {zh}, {original}")
        chapter(zh, title(pages[zh]), depth)
        chapter(original, "原文 · " + title(pages[original]), depth + 1)
        pages[zh] = link_pair(pages[zh], zh, original, "原文")
        pages[original] = link_pair(pages[original], original, zh, "译文")

    chapter("index.md", "项目首页")
    chapter("texts/index.md", "作品目录")
    translations = sorted(p for p in pages if p.parent.name == "translation")
    # Reuse each volume's editorial notes, page numbers and table from the catalogue.
    catalogue = pages[Path("texts/index.md")]
    sections = re.findall(r'^<a id="gw-(\d+)"></a>\s*## ([^\n]+)\n(.*?)(?=^<a id="gw-|\Z)',
                          catalogue, re.M | re.S)
    for number, heading, body in sections:
        path = Path(f"texts/gw-{number}.md")
        pages[path] = f"# {heading}\n" + body.replace("](#volumes)", "](index.md#volumes)")
        chapter(path, heading, 1)
        for zh in translations:
            if zh.parts[0] == "texts" and zh.parts[1].startswith(number + "_"):
                pair(zh, zh.parents[1] / "original" / zh.name, 2)

    chapter("supplement/index.md", "补遗卷")
    for zh in translations:
        if zh.parts[0] == "supplement":
            chapter(zh, f"{zh.name[:2]} · {title(pages[zh])}", 1)

    for folder, label in (("appendices", "卷首与附录"), ("appendices/bibliography", "分卷书目")):
        chapter(Path(folder) / "index.md", label)
        for zh in translations:
            if zh.parents[1] == Path(folder):
                pair(zh, zh.parents[1] / zh.name, 1)

    chapter("CONTRIBUTING.md", "贡献指南")
    chapter("NOTICE.md", "许可与版权说明")
    if pages.keys() - listed:
        raise ValueError(f"Unlisted chapters: {pages.keys() - listed}")
    return "\n".join(summary) + "\n"


def main():
    pages = {}
    assets = []
    for path in public_files():
        if path.suffix == ".md":
            dest = path.with_name("index.md") if path.name == "README.md" else path
            pages[dest] = prepare(path)
        elif path == Path("LICENSE") or (path.parts[0] == "assets" and path.suffix in {".png", ".jpg"}):
            assets.append(path)

    summary = make_summary(pages)
    if BUILD.exists():
        if not (BUILD / "SUMMARY.md").is_file():
            raise SystemExit("Refusing to overwrite an unfamiliar build/ directory")
        shutil.rmtree(BUILD)
    BUILD.mkdir()
    (BUILD / "SUMMARY.md").write_text(summary, encoding="utf-8")
    for path in assets:
        (BUILD / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, BUILD / path)
    for path, text in pages.items():
        (BUILD / path).parent.mkdir(parents=True, exist_ok=True)
        (BUILD / path).write_text(text, encoding="utf-8")
    print(f"Prepared {len(pages)} chapters")


if __name__ == "__main__":
    main()

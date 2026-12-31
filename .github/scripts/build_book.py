"""Prepare the public, Git-tracked reading edition for mdBook."""

import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

from knowledge import INDEX, KB, SEARCH, prepare_knowledge
from lacan import read_lacan
from navigation import write_index
from parallel import article, source_ids, title
from reader_assets import install as install_reader_assets

BUILD = Path("build")
GLOSSARY = Path("术语表/弗洛伊德全集术语表.md")


def public_files():
    # Local checkouts also contain scans and OCR data.
    paths = subprocess.check_output([
        "git", "ls-files", "-z", "--", "README.md", "CONTRIBUTING.md", "NOTICE.md",
        "LICENSE", "texts", "appendices", "supplement", "assets", "术语表", KB,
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
    # Keep the self-contained search page separate from the mdBook chapter.
    text = text.replace(f"{GLOSSARY})", "术语表/index.md)")
    text = re.sub(r"(\]\((?:[\w.-]+/)*)README\.md(?=[#)])", r"\1index.md", text)
    if path == Path("README.md"):
        # Lead with the introduction, not the repository's link back to this site.
        text = re.sub(r"^\*\*Freud Chinese Translation Project\*\*.*\n\n", "", text, flags=re.M)
        text = text.replace("[作品目录](texts/index.md)", "[作品目录](texts/index.md) · [知识库](知识库/index.md)", 1)
        text = re.sub(r"^(\[作品目录\].*)\n\n(本项目以.*)$", r"\2\n\n\1", text, flags=re.M)
    if path.parts[0] == "supplement":
        if re.search(r"\]\((?:\.\./)+sources/nb/", text):
            raise ValueError(f"Use public witness links in {path}")
        # Standalone downloads link to the public catalogue. Stay in the book here.
        text = text.replace("](https://github.com/kotoba-rin/Freud-Chinese-Translation-Project/blob/main/supplement/README.md#nb-",
                            "](../../index.md#nb-")
    if path.parent.name == "translation":
        # CommonMark misses closing ** after punctuation followed by Chinese text.
        # Leave isolated ** and *** (anonymized names) intact.
        text = re.sub(r"(?<!\*)\*\*(?![\s*])([^*\n]+?)(?<!\s)\*\*(?!\*)", r"<strong>\1</strong>", text)
    if path.parts[0] in ("texts", "appendices", "supplement"):
        text = re.sub(r"\$\$([^$]+)\$\$|\$([^$\n]+)\$", mathjax, text)
    return text


def make_summary(pages, knowledge, backlinks, seminars=None):
    summary = ["# 目录", ""]
    listed = set()

    def chapter(path, label, depth=0):
        path = Path(path)
        if path not in pages or path in listed:
            raise ValueError(f"Missing or duplicate chapter: {path}")
        listed.add(path)
        href = path.as_posix().replace(" ", "%20")
        summary.append(f"{'    ' * depth}- [{label}]({href})")

    def pair(zh, original, depth):
        if original not in pages:
            raise ValueError(f"Missing original for {zh}: {original}")
        prefix = f"{zh.name[:2]} · " if zh.parts[0] == "supplement" else ""
        chapter(zh, prefix + title(pages[zh]), depth)
        chapter(original, "原文 · " + title(pages[original]), depth + 1)
        pages[zh], pages[original] = (article(pages, zh, original, backlinks, seminars),
                                      article(pages, original, zh, backlinks, seminars))

    chapter("index.md", "项目首页")
    chapter("texts/index.md", "作品目录")
    translations = sorted(p for p in pages if p.parent.name == "translation")
    destinations = set()
    for zh in translations:
        ids = source_ids(pages[zh])
        duplicates = destinations.intersection(ids)
        if duplicates:
            raise ValueError(f"Duplicate paragraph IDs across chapters: {zh}: {sorted(duplicates)}")
        destinations.update(ids)
    if seminars:
        missing = seminars.keys() - destinations
        if missing:
            raise ValueError(f"Unknown Freud paragraphs in Lacan index: {sorted(missing)}")
    # Reuse each volume's editorial notes, page numbers and table from the catalogue.
    catalogue = pages[Path("texts/index.md")]
    sections = re.findall(r'^<a id="gw-(\d+)"></a>\s*## ([^\n]+)\n(.*?)(?=^<a id="gw-|\Z)',
                          catalogue, re.M | re.S)
    for number, heading, body in sections:
        path = Path(f"texts/gw-{number}.md")
        pages[path] = f"# {heading}\n" + body.replace("](#volumes)", "](index.md#volumes)")
        chapter(path, heading)
        for zh in translations:
            if zh.parts[0] == "texts" and zh.parts[1].startswith(number + "_"):
                pair(zh, zh.parents[1] / "original" / zh.name, 1)

    chapter("supplement/index.md", "补遗卷")
    for zh in translations:
        if zh.parts[0] == "supplement":
            pair(zh, zh.parents[1] / "original" / zh.name, 1)

    for folder, label in (("appendices", "卷首与附录"), ("appendices/bibliography", "分卷书目")):
        chapter(Path(folder) / "index.md", label)
        for zh in translations:
            if zh.parents[1] == Path(folder):
                pair(zh, zh.parents[1] / zh.name, 1)

    chapter(GLOSSARY.with_name("index.md"), "弗洛伊德全集术语表")
    for folder in ("texts", "supplement"):
        for table in sorted(p for p in pages if p.match(f"{folder}/*/glossary.md")):
            chapter(table, title(pages[table]), 1)

    chapter(INDEX, "弗洛伊德知识库")
    for path, card in knowledge.items():
        chapter(path, card["title"], 1)

    chapter("CONTRIBUTING.md", "贡献指南")
    chapter("NOTICE.md", "许可与版权说明")
    if pages.keys() - listed:
        raise ValueError(f"Unlisted chapters: {pages.keys() - listed}")
    return "\n".join(summary) + "\n"


def main():
    frontend = Path(__file__).resolve().parents[2] / "frontend/build.py"
    subprocess.run([sys.executable, str(frontend)], check=True)
    pages = {}
    assets = []
    kb_files = set()
    for path in public_files():
        if path.parent == KB:
            kb_files.add(path)
        elif path.suffix == ".md":
            dest = path.with_name("index.md") if path.name == "README.md" or path == GLOSSARY else path
            pages[dest] = prepare(path)
        elif path in (GLOSSARY.with_suffix(".html"), GLOSSARY.with_suffix(".csv")):
            assets.append(path)
        elif path == Path("LICENSE") or (path.parts[0] == "assets" and path.suffix in {".png", ".jpg"}):
            assets.append(path)

    knowledge, backlinks, search = prepare_knowledge(kb_files, pages)
    summary = make_summary(pages, knowledge, backlinks, read_lacan())
    if BUILD.exists():
        if not (BUILD / "SUMMARY.md").is_file():
            raise SystemExit("Refusing to overwrite an unfamiliar build/ directory")
        shutil.rmtree(BUILD)
    BUILD.mkdir()
    install_reader_assets(BUILD)
    (BUILD / "SUMMARY.md").write_text(summary, encoding="utf-8")
    write_index(pages, summary, BUILD, knowledge)
    (BUILD / KB).mkdir()
    (BUILD / SEARCH).write_text(search, encoding="utf-8")
    for path in assets:
        (BUILD / path).parent.mkdir(parents=True, exist_ok=True)
        if path == GLOSSARY.with_suffix(".html"):
            html = path.read_text(encoding="utf-8").replace(
                f'href="{GLOSSARY.name}">Markdown 版', 'href="index.html">总表')
            (BUILD / path).write_text(html, encoding="utf-8")
        else:
            shutil.copyfile(path, BUILD / path)
    for path, text in pages.items():
        (BUILD / path).parent.mkdir(parents=True, exist_ok=True)
        (BUILD / path).write_text(text, encoding="utf-8")
    print(f"Prepared {len(pages)} chapters")


if __name__ == "__main__":
    main()

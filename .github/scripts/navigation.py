"""Build a compact catalogue with exact paragraph targets, without indexing prose."""

import json
import re
from pathlib import Path
from urllib.parse import unquote

CHAPTER = re.compile(r"^\s*- \[(.+)\]\(<?([^)]+\.md)>?\)$", re.M)
PARAGRAPH = re.compile(r'\sid="((?:freud-(?:\d{2}|nb)|gw-(?:ed|bib))-\d{2})-(\d{4})"')


def ranges(numbers):
    """Keep real gaps and legacy anchors even when the reading order differs."""
    spans = []
    for number in sorted(set(numbers)):
        if spans and number == spans[-1][1] + 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    return spans


def write_index(pages, summary, build, knowledge=None):
    knowledge = knowledge or {}
    headings = {Path(unquote(path)): title for title, path in CHAPTER.findall(summary)}
    if headings.keys() != pages.keys():
        raise ValueError("Navigation index and chapter list differ")

    volumes = {path.stem[3:]: title.split(" · ")[0] for path, title in headings.items()
               if path.match("texts/gw-*.md")}
    # Supplement originals stay local. Their published catalogue supplies the full titles.
    supplement = dict(re.findall(
        r'<a id="nb-(\d+)"></a>\d+ \| ([^|\n]+) \|', pages[Path("supplement/index.md")]
    ))
    entries = []
    titles = {}
    for path, title in headings.items():
        entry = {"title": title.removeprefix("原文 · "), "href": path.with_suffix(".html").as_posix()}
        entries.append(entry)
        if path.match("texts/gw-*.md"):
            entry.update(kind="volume", volume=path.stem[3:])
        elif path in knowledge:
            card = knowledge[path]
            entry.update(kind="card", context=card["group"], aliases=card["aliases"],
                         tags=card["tags"], sources=card["sources"])
        elif path == Path("知识库/index.md"):
            entry.update(kind="page", aliases=["知识库", "知识卡"])
        elif path.name in ("index.md", "glossary.md") or len(path.parts) == 1:
            entry["kind"] = "page"
        else:
            anchors = PARAGRAPH.findall(pages[path])
            prefixes = {prefix for prefix, _ in anchors}
            if len(prefixes) != 1:
                raise ValueError(f"Missing or ambiguous paragraph prefix: {path}")
            prefix = prefixes.pop()
            entry.update(prefix=prefix, ranges=ranges(int(n) for _, n in anchors))
            entry["kind"] = "translation" if path.parent.name == "translation" else "original"
            titles.setdefault(prefix, []).append(entry["title"])
            if prefix.startswith("freud-nb-"):
                entry["context"] = "补遗卷"
                entry["aliases"] = [supplement.get(prefix[-2:], path.stem)]
            else:
                volume = prefix.split("-")[1] if prefix.startswith("freud-") else prefix[-2:]
                part = {"bib": "书目附记", "ed": "编者序"}.get(prefix.split("-")[1], f"第 {prefix[-2:]} 篇")
                entry.update(volume=volume, context=f"{volumes[volume]} · {part}")

    for entry in entries:
        if "prefix" in entry and "aliases" not in entry:
            entry["aliases"] = [t for t in titles[entry["prefix"]] if t != entry["title"]]

    index = {"volumes": volumes, "entries": entries}
    (build / "navigation-index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

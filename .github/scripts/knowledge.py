"""Publish the verified knowledge cards without requiring local supplement originals."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

KB = Path("知识库")
INDEX = KB / "index.md"
SEARCH = KB / "检索.html"

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / KB))
from 生成检索页 import fingerprint, render


def search_data(html):
    payload = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    if not payload:
        raise ValueError(f"Missing search data in {SEARCH}")
    return json.loads(payload[1])


def load_export(files):
    # The offline export already resolves the wiki links, aliases, reading order
    # and quoted passages. Reuse it only if it matches the tracked Markdown.
    if SEARCH not in files:
        raise ValueError(f"Missing {SEARCH}")
    html = SEARCH.read_text(encoding="utf-8")
    signature = fingerprint(p for p in files if p.suffix == ".md")
    if f'<meta name="knowledge-revision" content="{signature}">' not in html:
        raise ValueError("知识卡或阅读顺序已更新，请在有底本的仓库中运行 python3 -B 知识库/生成检索页.py")
    return search_data(html), signature


def target(href, key, pages):
    path, _, anchor = unquote(href).partition("#")
    if not path.startswith("../") or anchor != key:
        raise ValueError(f"Invalid knowledge link: {href}")
    chapter = Path(path[3:])
    if chapter not in pages:
        if chapter.match("supplement/*/original/*.md") and key.startswith("freud-nb-"):
            return None
        raise ValueError(f"Missing published chapter: {href}")
    # This check runs on manuscripts, before the reader creates HTML anchors.
    if not any(f"<!-- {name}: {key} -->" in pages[chapter] for name in ("id", "gw-alias")):
        raise ValueError(f"Missing paragraph: {href}")
    return path.replace(" ", "%20") + "#" + key


def card_page(card, sources, links, group_id):
    title = card["title"]
    group = f'[{card["group"]}](index.md#{group_id})'
    search = f'[展开引文对读](检索.html#{title.replace(" ", "%20")})'
    out = [f"# {title}", '<div class="knowledge-meta">',
           f'{group}　·　{card["status"]} {card["date"]}　·　{search}']
    if card["aliases"]:
        out.append("别名　" + "、".join(card["aliases"]))
    out.extend(["标签　" + "　".join(card["tags"]), "</div>", card["body"], "## 来源"])
    for ref in card["refs"]:
        key = ref["key"]
        source = sources[key]
        actions = []
        if source["path"]:
            actions.append(f'[原文]({source["path"]})')
        if ref["zh"]:
            actions.append(f'[译稿]({source["zhPath"]})')
        if not actions:
            raise ValueError(f"No public destination for {key}")
        note = "  \n  " + ref["note"] if ref["note"] else ""
        out.append(f'- {ref["pages"]} · `{key}`　' + "　".join(actions) + note)
    if card["peers"]:
        out.extend(["## 关联阅读", "\n".join("- " + links[name] for name in card["peers"])])
    return "\n\n".join(out) + "\n"


def prepare_knowledge(files, pages):
    data, signature = load_export(files)
    sources = data["sources"]
    for key, source in sources.items():
        for field in ("path", "zhPath"):
            if field in source:
                source[field] = target(source[field], key, pages)

    groups = defaultdict(list)
    links = {}
    knowledge = {}
    backlinks = defaultdict(dict)
    for card in data["cards"]:
        path = KB / unquote(card["href"])
        if path not in files or path in knowledge or card["title"] in links:
            raise ValueError(f"Missing or duplicate knowledge card: {path}")
        groups[card["group"]].append(card["title"])
        links[card["title"]] = f'[{card["title"]}]({path.name.replace(" ", "%20")})'
        keys = [ref["key"] for ref in card["refs"]]
        knowledge[path] = {**card, "sources": keys}
        for key in keys:
            backlinks[key][path] = card["title"]
        card["href"] = path.with_suffix(".html").name
    if set(knowledge) != {p for p in files if p.suffix == ".md" and p.name != "README.md"}:
        raise ValueError("Knowledge export and tracked cards differ")

    ids = {name: f"kb-{i}" for i, name in enumerate(groups, 1)}
    home = ["# 弗洛伊德知识库",
            f"{len(groups)} 个主题，{len(knowledge)} 张知识卡。按问题连读，或从卡片的来源跳到原文和译稿的同一段。",
            '<nav class="knowledge-topics" aria-label="查阅资料">',
            "[检索知识卡与引文](检索.html) [作品目录](../texts/index.md) [术语总表](../术语表/index.md)", "</nav>",
            "在检索页输入 `Übertragung`，可以比较“移交”“移情”和“转移”三种译法。"
            "输入 `freud-14-02-0003`，可以对读《否定》中讨论智力上接受被压抑物的段落。",
            '<nav class="knowledge-topics" aria-label="按主题阅读">',
            " ".join(f"[{name}](#{anchor})" for name, anchor in ids.items()), "</nav>"]
    for name, titles in groups.items():
        home.extend([f'<a id="{ids[name]}"></a>', f"## {name}", "\n".join("- " + links[t] for t in titles)])
    pages[INDEX] = "\n\n".join(home) + "\n"
    for path, card in knowledge.items():
        pages[path] = card_page(card, sources, links, ids[card["group"]])

    # Only the search companion uses HTML URLs. mdBook rewrites Markdown
    # destinations itself, including the combined print edition.
    data["online"] = True
    for source in sources.values():
        for field in ("path", "zhPath"):
            if source.get(field):
                source[field] = source[field].replace(".md#", ".html#")
    return knowledge, backlinks, render(data, signature)

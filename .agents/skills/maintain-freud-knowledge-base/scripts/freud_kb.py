#!/usr/bin/env python3
"""Search annotations and maintain this project's Freud knowledge cards."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from cards import STATES, audit, citation, fold, read_cards, translated
from freud_corpus import LOCATIONS, PREFIX, SEGMENT, Work, files, nfc, resolve

BEGIN = "<!-- BEGIN FREUD CARD INDEX -->"
END = "<!-- END FREUD CARD INDEX -->"


def snippet(text, query):
    pos = fold(text).find(query)
    return " ".join(text[max(0, pos - 45):pos + len(query) + 80].split())


def segment_info(work, draft, block):
    return dict(work.describe(block), title=work.title, source_link=citation(work, block),
                translation_link=translated(work, draft, block))


def search_texts(root, queries, scopes, draft_errors):
    for path in files(root, scopes):
        work = Work(root, path)
        draft = work.lookup_draft(draft_errors)
        for block in work.blocks:
            items = [("原文", block.body)]
            if draft and translated(work, draft, block):
                items.append(("译稿", draft[1][block.id].body))
            for label, text in items:
                normalized = fold(text)
                hits = [q for q in queries if q in normalized]
                if hits:
                    yield dict(segment_info(work, draft, block), matched=label,
                               terms=hits, excerpt=snippet(text, hits[0]))


def search(root, cards, problems, args):
    queries = [fold(q) for q in args.query or ()]
    if "" in queries:
        raise ValueError("检索词不可为空")
    reasons = defaultdict(list)
    draft_errors = {}
    records = []
    scopes = []
    keys = []
    if args.segment:
        if not SEGMENT.fullmatch(args.segment):
            raise ValueError("请给出完整的段号")
        work, block = resolve(root, args.segment)
        keys = list(dict.fromkeys([args.segment, block.id]))
        draft = work.lookup_draft(draft_errors)
        records.append(dict(segment_info(work, draft, block), requested=args.segment))
    elif queries and args.scope != "cards":
        scopes = list(LOCATIONS) if args.scope == "all" else [args.scope]
        records = list(search_texts(root, queries, scopes, draft_errors))

    for path, card in cards.items():
        if args.card and fold(args.card) in {fold(path), fold(Path(path).stem), fold(card.title)}:
            reasons[path].append("卡名或路径")
        if args.tag in card.tags:
            reasons[path].append(f"标签 {args.tag}")
        for key in keys:
            if key in card.sources or key in card.translations:
                kind = "精确引用" if key == args.segment else "旧锚点所在段"
                reasons[path].append(f"{kind} {key}")
        for q in queries:
            for label, value in (("标题", card.title), ("别名", "\n".join(card.aliases)),
                                 ("标签", "\n".join(card.tags)), ("正文", card.body),
                                 ("其他字段或链接", card.text)):
                if q in fold(value):
                    reasons[path].append(f"{label} {q}")
                    break
    frontier = set(reasons)
    for _ in range(args.depth):
        additions = {}
        for path, card in cards.items():
            if path in reasons:
                continue
            for seed in sorted(frontier):
                if path in cards[seed].peers or seed in card.peers:
                    additions[path] = [f"邻卡 {seed}"]
                    break
        reasons.update(additions)
        frontier = set(additions)
    matches = [dict(path=p, title=cards[p].title, reasons=why, aliases=cards[p].aliases,
                    tags=cards[p].tags, source_ids=list(cards[p].sources),
                    translation_ids=list(cards[p].translations), peers=list(cards[p].peers))
               for p, why in reasons.items()]
    result = {"card_directory": (root / "知识库").is_dir(), "cards_read": len(cards),
              "unreadable_cards": problems, "unreadable_drafts": draft_errors, "query_scopes": scopes}
    for name, rows in (("cards", matches), ("segments", records)):
        result[name] = {"total": len(rows), "truncated": len(rows) > args.limit,
                        "items": rows[:args.limit]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(problems or draft_errors))


def search_notes(root, args):
    """Query only the exported note snapshot, including in a public checkout."""
    queries = [fold(q) for q in args.query or ()]
    title = args.title
    if title and title.startswith("《") and title.endswith("》"):
        title = title[1:-1]
    if "" in queries or any(s is not None and not s.strip() for s in (title, args.kind, args.volume)):
        raise ValueError("检索条件不可为空")
    if args.segment is not None and not re.fullmatch(rf"{PREFIX}-(?:\d{{4}}|title)", args.segment):
        raise ValueError("请给出完整段号或篇题锚点")

    path = Path("知识库/检索.html")
    html = (root / path).read_text(encoding="utf-8")
    payload = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    data = json.loads(payload[1]) if payload else {}
    if not isinstance(data, dict) or not all(isinstance(data.get(key), kind) for key, kind in
                                            (("notes", list), ("works", dict), ("cards", list))):
        raise ValueError(f"{path} 缺少完整的注释检索数据")
    mentions = defaultdict(list)
    for card in data["cards"]:
        for ref in card["refs"]:
            mentions[ref["key"]].append(card["title"])
    matches = []
    for note in data["notes"]:
        work = data["works"][note["work"]]
        if args.volume and fold(args.volume) != fold(work["volume"]):
            continue
        if args.kind and args.kind != note["kind"]:
            continue
        ids, anchor = note["ids"], note.get("anchor")
        if args.segment and args.segment not in ids and args.segment != anchor:
            continue
        titles = list(dict.fromkeys(re.findall(r"《([^《》\n]+)》", note["zh"])))
        if title and title not in titles:
            continue
        if ids:
            location = "译稿段内" if note["kind"] == "译注" else "注释段"
        else:
            location = "原文篇首" if note.get("onOriginal") else "译稿篇首"
        label = "原注 " + note["number"] if note.get("number") else note["kind"]
        text = fold("\n".join([work["name"], note["work"], location, label, note["kind"],
                               anchor or "", *ids, note["zh"], note.get("original") or ""]))
        if queries and not any(q in text for q in queries):
            continue
        related = dict.fromkeys(name for key in ids for name in mentions.get(key, ()))
        item = dict(note, name=work["name"], volume=work["volume"], location=location,
                    number=note.get("number"), anchor=anchor, original=note.get("original"),
                    titles=titles, cards=list(related))
        if args.segment:
            roles = []
            if ids and args.segment == ids[0]:
                roles.append("译注所在段" if note["kind"] == "译注" else "注首")
            elif args.segment in ids:
                roles.append("续段")
            if args.segment == anchor:
                roles.append("引注处")
            item["matched_at"] = roles
        matches.append(item)
    result = dict(snapshot=path.as_posix(), notes_read=len(data["notes"]),
                  notes=dict(total=len(matches), truncated=len(matches) > args.limit, items=matches[:args.limit]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def stats(cards):
    pairs = {tuple(sorted((p, peer))) for p, card in cards.items() for peer in card.peers
             if peer in cards and p in cards[peer].peers}
    return (f"{len(cards)} 张卡，{len(pairs)} 组双向链接，"
            f"{sum(len(c.sources) for c in cards.values())} 条原文引用，"
            f"{sum(len(c.translations) for c in cards.values())} 条译文关联")


def generated(cards):
    groups = defaultdict(list)
    counts = Counter()
    for path, card in cards.items():
        counts[card.meta["verification"]] += 1
        for tag in card.tags:
            groups[tag].append(f"- [[{path}|{card.title}]]")
    lines = [BEGIN, "", "## 知识卡索引", "", stats(cards), "",
             " · ".join(f"{s} {counts[s]}" for s in STATES)]
    for tag in sorted(groups, key=lambda s: (not s.startswith("GW/"), s)):
        lines.extend(["", f"### {tag}（{len(groups[tag])}）", "", *sorted(groups[tag])])
    return "\n".join([*lines, "", END])


def sync(root, cards, write):
    path = root / "知识库" / "README.md"
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("索引或知识库目录为符号链接，请先核实实际位置")
    old = path.read_bytes().decode("utf-8") if path.exists() else ""
    if not cards and not old and not write:
        print("暂无知识卡，未创建索引")
        return 0
    if write and not cards:
        raise ValueError("未找到知识卡，不写入空索引")
    if not old:
        new = "# 弗洛伊德知识库\n\n" + generated(cards) + "\n"
    else:
        if old.count(BEGIN) != 1 or old.count(END) != 1 or old.index(BEGIN) >= old.index(END):
            raise ValueError("索引区边界缺失、重复或顺序有误，保留原文件")
        new = old.split(BEGIN)[0] + generated(cards) + old.split(END)[1]
    if old == new:
        print("索引已同步")
        return 0
    if write:
        if not path.exists():
            with path.open("x", encoding="utf-8") as stream:
                stream.write(new)
        elif path.read_bytes().decode("utf-8") == old:
            path.write_bytes(new.encode("utf-8"))
        else:
            raise ValueError("索引在检查后发生变化，请重读")
        print("已更新 知识库/README.md")
        return 0
    sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                              "知识库/README.md", "索引预览"))
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("search", help="反查段号、关键词、卡名或完整标签")
    selector = find.add_mutually_exclusive_group(required=True)
    selector.add_argument("--segment")
    selector.add_argument("--query", action="append", help="可重复，按任一词命中")
    selector.add_argument("--card")
    selector.add_argument("--tag")
    find.add_argument("--scope", choices=["all", "cards", *LOCATIONS], default="texts",
                      help="关键词除知识卡外还要查找的文本")
    find.add_argument("--limit", type=int, default=6)
    find.add_argument("--depth", type=int, default=0, choices=(0, 1, 2))
    notes = commands.add_parser("notes", help="只读查询知识库/检索.html 中的注释快照，各条件取交集")
    notes.add_argument("--query", action="append", help="搜篇名、注释、段号等，可重复，按任一词命中")
    notes.add_argument("--title", help="注中书名号内的题名，精确匹配，可带《》")
    notes.add_argument("--kind", help="注释类型，如 编号原注、译注、项目编者注")
    notes.add_argument("--volume", help="GW 卷标，如 II-III、XIV、Nachtragsband")
    notes.add_argument("--segment", help="注首、续段、译注所在段或引注处的完整段号或篇题锚点")
    notes.add_argument("--limit", type=int, default=6, help="最多返回的注释条数，默认 6")
    validate = commands.add_parser("check", help="检查卡片属性、段号、卷页和回链")
    validate.add_argument("paths", nargs="*", help="仅报告指定卡，默认全库")
    index = commands.add_parser("index", help="预览或更新知识库 README 的索引区")
    mode = index.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    try:
        if args.command in ("search", "notes") and args.limit < 1:
            raise ValueError("--limit 至少为 1")
        if args.command == "notes":
            return search_notes(root, args)
        if not (root / "texts").is_dir():
            raise ValueError("找不到 texts/，请从项目根目录执行或指定 --repo-root")
        cards, problems = read_cards(root)
        if args.command == "search":
            return search(root, cards, problems, args)
        audit(root, cards, problems)
        if args.command == "check" and args.paths:
            selected = {nfc((root / p).resolve().relative_to(root)) for p in args.paths}
            problems = {p: problems.get(p, ["卡片不存在"]) for p in selected
                        if p in problems or p not in cards}
            print(f"指定检查 {len(selected)} 张卡")
        elif not cards and not problems:
            print("尚无知识卡，未核验任何卡片")
        else:
            print(stats(cards))
        for path, errors in sorted(problems.items()):
            for message in errors:
                print(f"{path} {message}", file=sys.stderr)
        if problems:
            return 1
        if args.command == "index":
            return sync(root, cards, args.write)
        return 0
    except (OSError, KeyError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

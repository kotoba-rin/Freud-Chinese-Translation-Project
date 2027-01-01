#!/usr/bin/env python3
"""Locate, initialize or structurally check a Freud project translation."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from freud_corpus import ANCHOR, PENDING, relative, resolve
from freud_notes import arrange_translator_notes, join_notes

LINK = re.compile(r"\[([^\[\]\n]+)\]\(#([^)]+)\)")
FIGURE = re.compile(r"!\[[^\]\n]*\]\(([^)]+)\)")
MATH = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.S)


def show(root, work, target, context, requested):
    _, marker, note = work.header.partition("> **项目编者注")
    info = {
        "title": work.title, "source": work.source, "header": work.meta,
        "translation": work.translation, "total": len(work.blocks),
        "project_note": (marker + note).strip() or None,
    }
    if work.path.parent.name == "original":
        glossary = work.path.parent.parent / "glossary.md"
        info.update(glossary=relative(root, glossary), glossary_exists=glossary.is_file())
    issues = {}
    draft = work.lookup_draft(issues)
    info["translation_exists"] = bool(work.dst and work.dst.is_file())
    info["translation_error"] = issues.get(work.translation)
    if draft:
        todo = [b.id for b in draft[1].values() if PENDING in b.body]
        info.update(marked_untranslated=len(todo), first_untranslated=todo[0] if todo else None)
    if target:
        info["requested"] = requested
        start = int(target.meta["gw-order"]) - 1
        nearby = work.blocks[max(0, start - context):start + context + 1]
        related = {target.id, target.note_anchor, target.meta.get("gw-note-head")}
        related.update(key for _, key in LINK.findall(target.body))
        # Include all continuations even when several body paragraphs intervene.
        for b in work.blocks:
            if b.note_anchor == target.id:
                related.add(b.id)
        heads = related - {None}
        info["segments"] = []
        for b in work.blocks:
            if b not in nearby and b.id not in heads and b.meta.get("gw-note-head") not in heads:
                continue
            role = "target" if b is target else ("linked" if b.id in heads or
                                                  b.meta.get("gw-note-head") in heads else "context")
            info["segments"].append(dict(
                work.describe(b), role=role, text=b.body,
                review={k: v for k, v in b.meta.items() if k.startswith(("gw-review", "gw-collation"))},
                translation=draft[1][b.id].body if draft else None,
            ))
    print(json.dumps(info, ensure_ascii=False, indent=2))


def template(work):
    # Keep title notes and their anchors. Do not copy project commentary or OCR status.
    title = chinese_calls(work.header.split("<!-- collection:", 1)[0].strip(), work.note_numbers)
    lines = [title, "", f"<!-- source-original: {work.source} -->",
             f"<!-- source-language: {work.language} -->", "<!-- target-language: zh -->",
             f"<!-- gw-volume: {work.volume} -->"]
    for b in work.blocks:
        lines.extend(["", f"<!-- id: {b.id} -->", ""])
        lines.extend(f"<!-- {k}: {v} -->" for k, v in b.mapping().items())
        lines.extend(["", "> " + PENDING if b.meta["gw-type"] == "note" else PENDING])
    return join_notes("\n".join(lines) + "\n")


def initialize(work):
    if work.path.parent.name != "original":
        raise ValueError("编者序与书目仅支持定位和检查，不能新建译稿")
    if not work.dst or work.dst.parent.resolve().parent != work.path.parent.parent.resolve():
        raise ValueError("仅在原篇所属卷的 translation/ 新建同名译稿")
    text = template(work)
    work.dst.parent.mkdir(exist_ok=True)
    with work.dst.open("x", encoding="utf-8") as stream:
        stream.write(text)
    print(f"新建 {work.translation}，{len(work.blocks)} 个未译段")


CALL = re.compile(r'<a (?:id="([^"]+)" )?href="#([^"]+)">\[注([1-9]\d*)\]</a>')
HEAD = re.compile(r'^> \[注([1-9]\d*)\](?:\(#[^)]+\))? ', re.M)
NOTE_SIGN = re.compile(r'\[注\d+\]')
BIB_CALL = re.compile(r'<sup>(<a id="gw-bib-\d+-ref-\d+" href="#[^"]+">)(\d+)</a></sup>')
BIB_HEAD = re.compile(r'^> <a id="(gw-bib-\d+-note-\d+)" href="#([^"]+)">(\d+)\)</a> ')


def chinese_calls(text, numbers):
    """Number only references to real notes. A quoted book's own numbers stay intact."""
    def render(match):
        label, target = match.groups()
        if target in numbers and re.fullmatch(r'[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\d+\)', label):
            return f'<a href="#{target}">[注{numbers[target]}]</a>'
        return match[0]
    return LINK.sub(render, text)


def note_markup(src, numbers):
    """Project source signs onto Chinese labels, using the number itself for the return link."""
    text = src.body
    if src.id.startswith("gw-bib-"):
        # Both links in the source carry IDs. The translated return link is
        # Markdown, with its own target preserved just before the quotation.
        text = BIB_CALL.sub(r'\1[注\2]</a>', text)
        text = BIB_HEAD.sub(r'<a id="\1"></a>\n\n> [注\3](#\2) ', text)
    number = src.meta.get("gw-note-number")
    if number:
        head = re.compile(r'^> (?:\[' + number + r'\)\]\(#([^)]+)\)|' + number + r'\\?\)) (.*)$', re.M)
        def replace(m):
            back = f'(#{m[1]})' if m[1] else ''
            return f'> [注{number}]{back} {m[2]}'
        text = head.sub(replace, text)
    return chinese_calls(text, numbers)


def links(text):
    # Preserve order across Markdown links, inline note calls and return links.
    text = CALL.sub(lambda m: f'[注{m[3]}](#{m[2]})', text)
    return [(label if not re.search(r"[A-Za-z]{2}", label) else "*", key)
            for label, key in LINK.findall(text)]


def additional_notes(text):
    groups = re.findall(r'^>[^\n]*(?:\n>[^\n]*)*', text, re.M)
    notes = []
    for group in groups:
        if "<!-- 笔记 -->" in group:
            if not group.startswith("> <!-- 笔记 -->\n> ") or re.search(r'^> \[注\d*\]', group, re.M):
                yield "笔记须用独立的标记行，与注释分组"
        elif group.startswith("> [注] "):
            notes.append(group)
            if CALL.search(group):
                yield "原注引标误入译注，请对照底本恢复引标位置"
            if not group[6:].strip():
                yield "译注内容为空"
    if "[译注]" in text or text.count("[注]") != 2 * len(notes):
        yield "译注须使用正文 [注] 与段后 > [注] 一一配对"
    if text.count("<!-- 笔记 -->") != len(re.findall(r"^> <!-- 笔记 -->$", text, re.M)):
        yield "笔记标记须写在引用组首行"


def compare_block(src, dst, numbers):
    if dst.id != src.id or dst.meta != src.mapping():
        yield "段号、段序、页码、类型、语种或注释归属改变"
    if dst.body == PENDING:
        if dst.anchors != [src.id]:
            yield "未译段含多余锚点"
        return
    if PENDING in dst.body or not dst.translated_text():
        yield "未译标记与正文混用或缺少译文"
    if src.anchors != dst.anchors:
        yield "遗漏或挪动段内锚点"
    expected = note_markup(src, numbers)
    if (links(expected) != links(dst.body) or CALL.findall(expected) != CALL.findall(dst.body)
            or HEAD.findall(expected) != HEAD.findall(dst.body)
            or NOTE_SIGN.findall(expected) != NOTE_SIGN.findall(dst.body)):
        yield "引注、回链、续注或交叉引用不符"
    if src.meta.get("gw-note-head"):
        if re.match(r"^> (?:注\d*（续）|\[注\d+\])", dst.body):
            yield "续段只写注释内容，不重复注号或标续"
    elif src.meta["gw-type"] == "note" and not src.meta.get("gw-note-number"):
        if not dst.body.startswith("> 注（"):
            yield "无编号原书说明须单独标为注释"
    if src.meta["gw-type"] == "heading" and not dst.body.startswith("## "):
        yield "标题层级不符"
    if src.meta["gw-type"] == "note":
        bibliographic = BIB_HEAD.match(src.body)
        alias = f'<a id="{bibliographic[1]}"></a>\n\n' if bibliographic else ""
        if not dst.body.startswith(alias + "> "):
            yield "原注须保留引用格式"
    if FIGURE.findall(src.body) != FIGURE.findall(dst.body):
        yield "图版路径或顺序不符"
    # In the Rat Man narrative the typeset mixed number is an age in prose.
    # Compare its value in place, without dropping any other math in the block.
    compared = dst.body
    age = r"$1\frac{1}{2}$"
    if f"mein um {age} Jahre jüngerer Bruder" in src.body:
        compared = compared.replace("比我小一岁半的弟弟", f"比我小{age}岁的弟弟")
    if MATH.findall(src.body) != MATH.findall(compared):
        yield "公式或行内数学内容不符"
    for marker in ("gw-figure", "gw-formula", "gw-navigation"):
        if src.body.count(f"<!-- {marker} -->") != dst.body.count(f"<!-- {marker} -->"):
            yield f"{marker} 标记数不符"
    if re.findall(r"\[↗\]\([^)]+\)", src.body) != re.findall(r"\[↗\]\([^)]+\)", dst.body):
        yield "补遗见证链接改变"
    yield from additional_notes(dst.body)


def check(work, candidate=None, partial=False, baseline=None, only=()):
    draft = work.draft(candidate)
    if not draft:
        raise ValueError(f"译文文件不存在 {candidate or work.translation}")
    header, blocks = draft
    errors = []
    raw = (candidate or work.dst).read_text(encoding="utf-8")
    if arrange_translator_notes(raw) != raw:
        errors.append("原注和译注须按正文引标出现的先后混排")
    if not header.startswith("# "):
        errors.append("缺少篇名")
    title = chinese_calls(work.header, work.note_numbers)
    if (ANCHOR.findall(header) != ANCHOR.findall(title) or links(header) != links(title)
            or CALL.findall(header) != CALL.findall(title) or NOTE_SIGN.findall(header) != NOTE_SIGN.findall(title)):
        errors.append("篇名锚点或篇名引注不符")
    if baseline:
        before = work.draft(baseline)
        if not before or not only:
            raise ValueError("请同时提供有效的 --baseline 和 --only")
        allowed = {work.block(key).id for key in only}
        if before[0] != header:
            errors.append("范围外变更：篇头")
        for key, block in blocks.items():
            if key not in allowed and block.raw != before[1][key].raw:
                errors.append(f"范围外变更：{key}")
    elif only:
        raise ValueError("--only 需与 --baseline 配合")
    pending = []
    for b in work.blocks:
        dst = blocks[b.id]
        if dst.body == PENDING:
            pending.append(b.id)
        errors.extend(f"{b.id} {msg}" for msg in compare_block(b, dst, work.note_numbers))
    if pending and not partial:
        errors.append(f"尚有 {len(pending)} 段未译，首段 {pending[0]}")
    return len(pending), errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="action", required=True)
    show_cmd = commands.add_parser("show", help="只读定位，显示目标、邻段与关联原注")
    show_cmd.add_argument("--context", type=int, default=0)
    init_cmd = commands.add_parser("init", help="独占新建全篇未译骨架，已有文件不覆盖")
    check_cmd = commands.add_parser("check", help="核对全篇段号、原注、图式和覆盖数")
    check_cmd.add_argument("--translation", type=Path, help="另查一份译稿副本")
    check_cmd.add_argument("--allow-incomplete", action="store_true")
    check_cmd.add_argument("--baseline", type=Path, help="改前译稿副本")
    check_cmd.add_argument("--only", nargs="+", help="允许修改的段号，逐个列出")
    for cmd in (show_cmd, init_cmd, check_cmd):
        cmd.add_argument("target", help="篇号、段号、原文或译文路径，可附 #段号")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    try:
        work, target = resolve(root, args.target)
        if args.action == "show":
            if args.context < 0:
                parser.error("--context 应为非负整数")
            show(root, work, target, args.context, args.target)
        elif args.action == "init":
            initialize(work)
        else:
            pending, errors = check(work, args.translation, args.allow_incomplete,
                                    args.baseline, args.only)
            print(f"{work.prefix} 总段数 {len(work.blocks)}，未译标记 {pending}，错误 {len(errors)}")
            for msg in errors:
                print(msg, file=sys.stderr)
            return int(bool(errors))
    except (OSError, KeyError, ValueError) as exc:
        print(f"无法完成 {args.action}：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

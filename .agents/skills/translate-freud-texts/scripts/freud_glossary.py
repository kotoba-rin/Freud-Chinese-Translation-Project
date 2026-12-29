#!/usr/bin/env python3
"""Verify volume glossary evidence and regenerate the Markdown, CSV and offline index."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote, unquote

from freud_corpus import ANCHOR, nfc, split_md

TITLE = "弗洛伊德全集术语表"
FIELDS = ("词目", "项目译名", "法语对照及原文异形", "德语", "英语", "其他语言及符号", "辞典译名", "用法说明")
EXAMPLE = re.compile(r"\[(freud-(\d{2}|nb)-(\d{2})-\d{4})\]\((translation/[^/#]+\.md)#\1\)")
TEMPLATE = Path(__file__).resolve().parents[1] / "references/glossary.html"


def sortkey(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def group(text):
    initial = sortkey(text)[0].upper()
    return initial if "A" <= initial <= "Z" else "其他"


def parse_row(line):
    cells = [c.strip() for c in line.strip("|").split("|")]
    if len(cells) != 3 or not all(cells):
        raise ValueError("分卷表须有原词、译名、说明及例证")
    term, zh, detail = cells
    usage, *parts = detail.split("<br>")
    if not usage or not parts:
        raise ValueError("缺少说明或段号")
    link = EXAMPLE.fullmatch(parts.pop())
    if not link:
        raise ValueError("例证应指向同卷译文及其段号")
    extra = {}
    for part in parts:
        name, _, value = part.partition("　")
        if name not in ("词形", "法语", "英语", "其他", "辞典") or name in extra or not value:
            raise ValueError("未知或重复的对照字段 " + part)
        extra[name] = value
    return term, zh, usage, extra, link.groups()


def sources(path):
    # The supplement's German drafts are available in the local research checkout only.
    header, blocks = split_md(path.read_text(encoding="utf-8"))
    anchors = Counter(ANCHOR.findall(header))
    anchors.update(key for block in blocks for key in block.anchors)
    result = {}
    for block in blocks:
        key = block.id
        if (key in result or anchors[key] != 1
                or not block.raw.lstrip().startswith(f'<a id="{key}"></a>')):
            raise ValueError(f"{path} {key} 段号或主锚点缺失、错位或重复")
        # Link destinations and figure filenames are not attestations.
        result[key] = re.sub(r"\]\([^)\n]+\)", "]", block.translated_text())
    return result


def collect(root, require_original=False):
    volumes = sorted(root.glob("texts/*_GW-*")) + sorted(root.glob("supplement/*_GW-*"))
    groups = defaultdict(list)
    checks, seen = {}, set()
    tables, missing = [], set()
    for vol in volumes:
        if not (vol / "translation").is_dir():
            continue
        table = vol / "glossary.md"
        tables.append(table.relative_to(root))
        lines = table.read_text(encoding="utf-8").splitlines()
        start = lines.index("| --- | --- | --- |") + 1
        if not any(line.strip() for line in lines[start:]) or lines[start-2] != "| 外文 | 统一中文译名 | 备注 |":
            raise ValueError(f"{table} 表头不符或缺少词条")
        for number, line in enumerate(lines[start:], start+1):
            if not line.strip():
                continue
            try:
                term, zh, usage, extra, (key, volno, work, path) = parse_row(line)
                dst = vol / unquote(path)
                src = vol / "original" / dst.name
                if dst.parent != vol / "translation" or dst.name[:2] != work or volno != (
                        "nb" if vol.parent.name == "supplement" else vol.name[:2]):
                    raise ValueError("卷篇与例证路径不符")
                if (term, key) in seen:
                    raise ValueError("词目和段号重复")
                seen.add((term, key))
                if dst not in checks:
                    checks[dst] = sources(dst)
                if zh not in checks[dst][key]:
                    raise ValueError(f"译段未见 {zh}")
                if volno == "nb" and not src.is_file() and not require_original:
                    missing.add(src)
                else:
                    if src not in checks:
                        checks[src] = sources(src)
                    form = extra.get("词形", term)
                    # A hyphen between letters also joins compounds (e.g. Ideal-Ich).
                    pattern = (r"(?<!\w)(?<!\w[-‐‑])" + re.escape(nfc(form))
                               + r"(?!\w)(?![-‐‑]\w)")
                    flags = 0 if form in ("Bw", "Ubw", "Vbw", "bw", "ubw", "vbw") else re.I
                    if not re.search(pattern, nfc(checks[src][key]), flags):
                        raise ValueError(f"原段未见 {form}，若为屈折形式请列出词形")
                ref = ("NB" if volno == "nb" else "GW"+volno) + "-" + work
                url = "../" + quote(nfc(dst.relative_to(root))) + "#" + key
                groups[term].append((zh, usage, extra, ref, key, url))
            except (ValueError, KeyError, OSError) as exc:
                raise ValueError(f"{table}:{number} {exc}") from exc
    if not groups:
        raise ValueError("未找到分卷词表")
    return tables, groups, missing


def join(values):
    return "；".join(dict.fromkeys(item for item in values if item))


def render(tables, groups):
    data, entries = [], defaultdict(list)
    for term in sorted(groups, key=lambda x: (group(x), sortkey(x), x)):
        examples = groups[term]
        zh = join(e[0] for e in examples)
        fr, en, other, alt = (join(e[2].get(k) for e in examples)
                              for k in ("法语", "英语", "其他", "辞典"))
        de = "" if term in (fr, en, other) else join([term]+[e[2].get("词形") for e in examples])
        notes, links, variants = [], defaultdict(list), defaultdict(list)
        counts = Counter((e[0], e[3]) for e in examples)
        for label, usage, extra, ref, key, url in examples:
            sense = f"「{label}」" if zh != label else ""
            comparison = extra.get("辞典")
            variant = ""
            if comparison and comparison != label:
                variants[label].append(comparison)
                if sense and comparison not in usage:
                    variant = f"（辞典译名「{comparison}」）"
            notes.append(f"【{ref}】{sense}{usage}{variant}〔{key}〕")
            location = ref if counts[label, ref] == 1 else f"{ref}·{key[-4:]}"
            links[label].append(f"[【{location}】]({url})")
        data.append([term, zh, fr, de, en, other, alt, "\n".join(notes)])
        detail = " · ".join(l + " " + v for l, v in (("法", fr), ("英", en)) if v and v != term)
        left = term + ("<br>" + detail if detail else "")
        senses = []
        for label, refs in links.items():
            variant = join(variants[label])
            comparison = f"（辞典译名　{variant}）" if variant else ""
            senses.append(label + comparison + "<br>" + " ".join(refs))
        right = "<br>".join(senses)
        entries[group(term)].append(f"| {left} | {right} |")
    md = [f"# {TITLE}", "",
          f"[离线检索]({TITLE}.html) · [CSV 表格]({TITLE}.csv) · 共 **{len(data):,}** 个词目", "",
          "按原词首字母排列，变音字母归入基本字母。点击译名下的篇号可读例句。GW10-13 指第 X 卷第 13 篇，NB-01 指补遗卷第 1 项。同一译名在一篇中有多个例证时，篇号后加四位段号。", "",
          "同一原词按译名分列例证。法英对照供检索，译名以各篇底本和用法为据。用法说明及段号见分卷表、离线检索页和 CSV。", "",
          "“辞典”指迪伦·埃文斯著、李新雨译《拉康精神分析介绍性辞典》。本页另列与项目译名有别的辞典用语。“拉康项目”指《研讨班与拉康选集完整术语表》，各期异译及相关义项见用法说明。", "",
          " · ".join(f"[{g}](#{g.lower()})" for g in entries), "", "## 分卷用例", ""]
    def vol_link(path):
        label = "补遗卷" if path.parts[0]=="supplement" else "GW "+path.parent.name.split("_")[1][3:].replace("-", "–")
        return f"[{label}](../{nfc(path)})"
    md.extend([" · ".join(map(vol_link, tables)), ""])
    for g, lines in entries.items():
        md.extend([f"## {g}", "", "| 词目 | 项目译名 |", "| --- | --- |", *lines, ""])
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(data)
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__GLOSSARY_JSON__") != 1:
        raise ValueError("检索模板数据位置不唯一")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return {"md": "\n".join(md).encode(), "csv": stream.getvalue().encode("utf-8-sig"),
            "html": template.replace("__GLOSSARY_JSON__", payload).encode()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="重建三份总表，默认只检查")
    cli.add_argument("--require-original", action="store_true", help="同时要求有本机补遗原稿")
    args = cli.parse_args()
    root = Path.cwd()
    tables, groups, missing = collect(root, args.require_original or args.write)
    for suffix, content in render(tables, groups).items():
        path = root / "术语表" / (TITLE + "." + suffix)
        if args.write:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)
        elif not path.is_file() or path.read_bytes() != content:
            cli.error(f"{path} 与分卷表不一致")
    print(f"{len(tables)} 份分卷表，{len(groups)} 个词目，{sum(map(len, groups.values()))} 条例证，三份总表一致")
    if missing:
        print(f"本机缺少 {len(missing)} 份补遗原稿，相关条目仅核对译段")


if __name__ == "__main__":
    main()

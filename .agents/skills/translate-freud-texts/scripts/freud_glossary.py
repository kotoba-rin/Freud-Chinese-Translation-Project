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
HEADING = re.compile(r"\[(freud-(\d{2}|nb)-(\d{2})) · 篇首\]\((translation/[^/#]+\.md)\)")
TITLE_NOTE = re.compile(r'\[¹\]\(#[^)]*\)|<a href="[^"]+">\[注\d*\]</a>')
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
    raw_link = parts.pop()
    link = EXAMPLE.fullmatch(raw_link) or HEADING.fullmatch(raw_link)
    if not link:
        raise ValueError("例证应指向同卷译文的段号或篇首")
    extra = {}
    for part in parts:
        name, _, value = part.partition("　")
        if name not in ("词形", "法语", "英语", "其他", "辞典") or name in extra or not value:
            raise ValueError("未知或重复的对照字段 " + part)
        extra[name] = value
    return term, zh, usage, extra, link.groups()


def sources(path):
    header, blocks = split_md(path.read_text(encoding="utf-8"))
    anchors = Counter(ANCHOR.findall(header))
    anchors.update(key for block in blocks for key in block.anchors)
    result = {}
    for block in blocks:
        key = block.id
        if key in result or anchors[key] != 1:
            raise ValueError(f"{path} {key} 段号重复或与别名冲突")
        # Link destinations and figure filenames are not attestations.
        text = re.sub(r"\]\([^)\n]+\)", "]", block.translated_text())
        # A printed emphasis can cover just one word of a cited phrase.
        result[key] = re.sub(r"(?<![*\\])(\*{1,2})(\w+)\1(?!\*)", r"\2", text)
    return result


def book_title(title):
    return "《" + title.translate(str.maketrans("《》", "〈〉")) + "》"


def heading(path, prefix):
    with path.open(encoding="utf-8") as f:
        line = f.readline().rstrip()
        if not re.search(r"<!-- (?:id-prefix|id): " + re.escape(prefix) + r"(?:-\d{4})? -->", f.read(8192)):
            raise ValueError(f"篇号不符 {path}")
    if not line.startswith("# "):
        raise ValueError(f"缺少篇首标题 {path}")
    return nfc(TITLE_NOTE.sub("", line[2:]))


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
                is_title = key.count("-") == 2
                if is_title:
                    if (not usage.startswith("篇名。") or heading(src, key) != term
                            or book_title(heading(dst, key)) != zh):
                        raise ValueError("篇首原题或译名不符")
                    if not re.fullmatch(r"\d{2}-.+\.md", dst.name):
                        raise ValueError("篇名文件名不符")
                else:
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
                url = "../" + quote(nfc(dst.relative_to(root))) + ("" if is_title else "#" + key)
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
        forms = [e[2].get("词形") for e in examples if e[2].get("词形")]
        if all(e[1].startswith("人名。") for e in examples):
            # A proper name quoted in a German text need not be German.
            de, other = "", join([other] + forms)
        elif term in (fr, en, other):
            de = ""
            if term == fr:
                fr = join([fr] + forms)
            elif term == en:
                en = join([en] + forms)
            else:
                other = join([other] + forms)
        else:
            de = join([term] + forms)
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
            if key.count("-") == 2:
                location = f"{ref}·篇首"
            else:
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
        explanations = "<br>".join(dict.fromkeys(
            (f"【{ref}】" if len(examples) > 1 else "") + (f"「{label}」" if zh != label else "") + usage
            for label, usage, _, ref, *_ in examples))
        entries[group(term)].append(f"| {left} | {right} | {explanations} |")
    md = [f"# {TITLE}", "",
          f"[离线检索]({TITLE}.html) · [CSV 表格]({TITLE}.csv) · 共 **{len(data):,}** 个词目", "",
          "按原词首字母排列，变音字母归入基本字母。点击译名下的篇号可读例句。GW10-13 指第 X 卷第 13 篇，NB-01 指补遗卷第 1 项。同一译名在一篇中有多个例证时，篇号后加四位段号。", "",
          "同一原词按译名分列例证。“篇首”核对原题与译题，链接直达篇首。其余例证核对原译同段。人名依正文称谓，著作题名加书名号。法英对照供检索。", "",
          "## 译名取舍", "",
          "以弗洛伊德当篇的对举和成文年代为先，再与拉康原语和中译对读。譬如 Trieb 取“驱力”，让它与 Instinkt“本能”有别，也保留法语 pulsion 与 instinct 的区别。Wunsch 在梦论中取“愿望”，拉康讨论 désir 时所说的“欲望”不能替换原句中的每一个 Wunsch。", "",
          "Verneinung“否定”、Verleugnung“否认”、Verwerfung“拒斥”各有语境。读到拉康的 forclusion 时，须辨认他从弗洛伊德的哪些用例展开论证。弗洛伊德说人思考时舍去一种可能，也能用 Verwerfung。", "",
          "原文对读可查 Sigmund Freud Edition 的[《释梦》](https://www.freudedition.net/traumdeutung)、[《驱力及其命运》](https://www.freudedition.net/werke/triebe-und-triebschicksale/druckschrift-3)和[《否定》](https://www.freudedition.net/en/werke/die-verneinung/druckschrift-2)。", "",
          "作为人名与篇名同时出现的词（如 Charcot）分列身份与题名。病例化名沿用原文。补遗卷的纪年、印刷页和见证范围依本项目补遗目录，题名核对不代表手稿已经定校。", "",
          "“辞典”指迪伦·埃文斯著、李新雨译《拉康精神分析介绍性辞典》。本页另列与项目译名有别的辞典用语。“拉康项目”指《研讨班与拉康选集完整术语表》，各期异译及相关义项见用法说明。", "",
          " · ".join(f"[{g}](#{g.lower()})" for g in entries), "", "## 分卷用例", ""]
    def vol_link(path):
        label = "补遗卷" if path.parts[0]=="supplement" else "GW "+path.parent.name.split("_")[1][3:].replace("-", "–")
        return f"[{label}](../{nfc(path)})"
    md.extend([" · ".join(map(vol_link, tables)), ""])
    for g, lines in entries.items():
        md.extend([f"## {g}", "", "| 词目 | 项目译名 | 辨析 |", "| --- | --- | --- |", *lines, ""])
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
    headings = sum(row[4].count("-") == 2 for entries in groups.values() for row in entries)
    print(f"{len(tables)} 份分卷表，{len(groups)} 个词目，{sum(map(len, groups.values()))-headings} 条段落例证，"
          f"{headings} 条篇首例证，三份总表一致")
    if missing:
        print(f"本机缺少 {len(missing)} 份补遗原稿，相关条目仅核对译段")


if __name__ == "__main__":
    main()

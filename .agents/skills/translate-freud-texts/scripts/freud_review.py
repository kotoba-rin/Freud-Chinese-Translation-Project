#!/usr/bin/env python3
"""全库严格配对。可生成空白校读表或核对逐项记录，不能判断译义。"""
import argparse
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

from freud_corpus import LOCATIONS, Work, files, nfc, relative, translation_path
from freud_text import check

KEY = "段号或篇首编号"
COLUMNS = [KEY, "译稿位置", "类型", "篇内标示语种", "底本摘要", "译前摘要", "校读结果", "校读要点"]
STATES = {"保留", "修订", "保留（存疑）", "修订（存疑）"}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def inventory(root):
    # Glob the draft side independently, using the same volume patterns as the originals.
    drafts = {relative(root, p) for patterns in LOCATIONS.values() for pattern in patterns
              for p in root.glob(translation_path(Path(pattern)).as_posix())}
    rows = {}
    counts = Counter()
    for path in files(root):
        work = Work(root, path)
        if work.translation not in drafts:
            raise ValueError(f"缺少对应译稿或配对重复 {work.translation}")
        drafts.remove(work.translation)
        _, errors = check(work)
        if errors:
            raise ValueError(f"{work.translation} {errors[0]}（共 {len(errors)} 项）")
        header, blocks = work.draft()
        counts[work.source.split("/")[0]] += 1

        def add(key, anchor, kind, lang, src, dst):
            if key in rows:
                raise ValueError(f"篇号或段号重复 {key}")
            rows[key] = [key, work.translation + anchor, kind, lang, digest(src), digest(dst)]

        add(work.prefix + "-title", "", "篇首", work.language, work.header, header)
        for block in work.blocks:
            add(block.id, "#" + block.id, block.meta["gw-type"],
                block.meta.get("source-language", work.language), block.raw, blocks[block.id].raw)
    if drafts:
        raise ValueError(f"{len(drafts)} 份译稿缺少可配对底本，含 {min(drafts)}")
    if not rows:
        raise ValueError("未找到可检查的原译稿")
    return rows, counts


def prepare(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in rows.values():
            writer.writerow([*row, "", ""])


def verify(path, rows, coverage_only=False):
    seen, revised, doubtful = set(), set(), []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        required = COLUMNS[:2] + COLUMNS[-2:] if coverage_only else COLUMNS
        if len(set(fields)) != len(fields) or not set(required).issubset(fields):
            raise ValueError(f"校读表字段重复或不全，需 {'、'.join(required)}")
        for record in reader:
            key = record[KEY]
            if None in record or None in record.values() or key not in rows or key in seen:
                raise ValueError(f"第 {reader.line_num} 行格式错误、编号未知或重复 {key}")
            seen.add(key)
            state = record["校读结果"]
            if state not in STATES or not record["校读要点"].strip():
                raise ValueError(f"{key} 缺校读要点或结果无效")
            _, location, kind, lang, src, current = rows[key]
            if nfc(record["译稿位置"]) != location:
                raise ValueError(f"{key} 译稿位置不符")
            if state.startswith("修订"):
                revised.add(key)
            if "存疑" in state:
                doubtful.append(key)
            if coverage_only:
                continue
            if (record["类型"], record["篇内标示语种"], record["底本摘要"]) != (kind, lang, src):
                raise ValueError(f"{key} 底本或类型、语种已变，请重新核对")
            before = record["译前摘要"]
            if len(before) != 64 or any(c not in "0123456789abcdef" for c in before):
                raise ValueError(f"{key} 缺少有效译前摘要")
            if (before != current) != (key in revised):
                raise ValueError(f"{key} 校读结果与译稿改动不符")
    missing = rows.keys() - seen
    if missing:
        raise ValueError(f"漏记 {len(missing)} 项，含 {min(missing)}")
    titles = sum(key.endswith("-title") for key in revised)
    print(f"记录 {len(seen)} 项，修订篇首 {titles}，修订段 {len(revised)-titles}，存疑 {len(doubtful)}")
    for key in doubtful:
        print("存疑", key)
    if coverage_only:
        print("仅核记录覆盖，未对照校读前的底本和译稿摘要。")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo-root", type=Path, default=Path.cwd())
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--prepare", type=Path, metavar="CSV", help="新建校读表，结果和要点留空")
    group.add_argument("--records", type=Path, metavar="CSV", help="核对已填校读表与现稿")
    cli.add_argument("--coverage-only", action="store_true", help="仅复核旧表的编号、位置和填写情况")
    args = cli.parse_args()
    if args.coverage_only and not args.records:
        cli.error("--coverage-only 仅与 --records 合用")
    try:
        rows, counts = inventory(args.repo_root.resolve())
        total = sum(counts.values())
        print(f"严格结构检查通过，{total} 份译稿，篇首 {total}，段号 {len(rows)-total}，"
              f"未译标记 0（正卷 {counts['texts']}，补遗 {counts['supplement']}，附录 {counts['appendices']}）")
        if args.prepare:
            prepare(args.prepare, rows)
            print(f"新建 {args.prepare}，待校读 {len(rows)} 项")
        if args.records:
            verify(args.records, rows, args.coverage_only)
    except (ValueError, KeyError, OSError, csv.Error) as exc:
        print(f"核验未通过：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""One Markdown quotation per source note, with individually addressable paragraphs."""
import re

SEGMENTS = re.compile(r"(?m)(?=^<!-- id: )")
HEAD = re.compile(r"<!-- gw-note-head: (\S+) -->")
BREAK = "\n>\n> <!-- id: "
AFTER_NOTE = re.compile(r"\n\n(?=<!-- gw-navigation -->|> \[注\] |> <!-- 笔记 -->)")
OLD_MARK = re.compile(r"[↪↩]|^> 注\d*（续）", re.M)


def join_notes(text):
    """Lay out logical ID blocks in reading order. Keep figures in their paragraph."""
    if "<!-- gw-note-head:" not in text:
        return text
    out = []
    for block in SEGMENTS.split(text):
        head = HEAD.search(block)
        if not head:
            out.append(block)
            continue
        key = block.split()[2]
        anchor = f'<a id="{key}"></a>'
        start, actual, meta, body = block.split("\n\n", 3)
        if (actual != anchor or not body.startswith("> ")
                or not out[-1].startswith(f"<!-- id: {head[1]} -->")
                or not out[-1].endswith("\n\n")):
            raise ValueError(f"{key} 续段没有紧接所属原注 {head[1]}")
        # Keep scans, translator notes and personal notes outside the source note.
        end = AFTER_NOTE.search(body)
        content = body[:end.start()] if end else body.rstrip("\n")
        lines = [start, *meta.splitlines(), *(anchor + content[2:]).splitlines()]
        quoted = "\n".join("> " + line if line else ">" for line in lines)
        out[-1] = out[-1][:-1] + ">\n" + quoted + body[len(content):]
    return "".join(out)


def logical_notes(text):
    """Recover the original ID blocks for collation and translation checks."""
    if OLD_MARK.search(text):
        raise ValueError("注释中仍有翻页箭头或续注标记")
    if "<!-- gw-note-head:" not in text:
        return text
    out = []
    for block in SEGMENTS.split(text):
        first, *parts = block.split(BREAK)
        if HEAD.search(first):
            raise ValueError(f"{first.split()[2]} 续段须并入注首的引用块")
        out.append(first)
        if not parts:
            continue
        parent = first.split()[2]
        _, tag, quote = first.partition("<!-- gw-type: note -->\n\n")
        if not tag or not quote.startswith("> ") or "\n\n" in quote:
            raise ValueError(f"{parent} 注首格式错误")
        for part in parts:
            key = part.split()[0]
            anchor = f'<a id="{key}"></a>'
            header, sep, body = part.partition("\n> " + anchor)
            head = HEAD.search(header)
            if not sep or not head or head[1] != parent or not header.endswith("<!-- gw-type: note -->"):
                raise ValueError(f"{key} 续段锚点或注释归属错误")
            tag, meta = header.split("\n> ", 1)
            meta = meta.replace("\n> ", "\n")
            quoted, gap, after = body.partition("\n\n")
            body = re.sub(r"(?m)^> ?", "", quoted) + gap + after
            out.append(f"\n\n<!-- id: {tag}\n\n{anchor}\n\n{meta}\n\n> {body}")
    logical = "".join(out)
    if join_notes(logical) != text:
        raise ValueError("续段须与所属注释排在同一个引用块内")
    return logical

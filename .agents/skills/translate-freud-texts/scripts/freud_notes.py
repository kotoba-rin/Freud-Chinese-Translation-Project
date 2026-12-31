"""One Markdown quotation per source note, with individually addressable paragraphs."""
import re

SEGMENTS = re.compile(r"(?m)(?=^<!-- id: )")
HEAD = re.compile(r"<!-- gw-note-head: (\S+) -->")
BREAK = "\n>\n> <!-- id: "
AFTER_NOTE = re.compile(r"\n\n(?=<!-- gw-navigation -->|> \[注\] |> <!-- 笔记 -->)")
OLD_MARK = re.compile(r"[↪↩]|^> 注\d*（续）", re.M)
TRANSLATOR = re.compile(r"(?m)^> \[注\] [^\n]*(?:\n>[^\n]*)*")
NOTE_ANCHOR = re.compile(r"(?m)^<!-- gw-note-anchor: (\S+) -->$")
CALL = re.compile(r'<a (?:id="[^"]+" )?href="#([^"]+)">\[注\d+\]</a>|\[注\]')


def _without_notes(part, matches, key):
    for match in reversed(matches):
        if part[match.start() - 2:match.start()] != "\n\n":
            raise ValueError(f"{key} 译注须独立成块")
        part = part[:match.start() - 2] + part[match.end():]
    return part


def detach_translator_notes(part):
    """Separate a source note's own glosses from those of the referring paragraph."""
    anchor = NOTE_ANCHOR.search(part)
    if not anchor or "> [注] " not in part:
        return part, None, []
    # Count calls in the whole quotation, including any continued paragraphs.
    own = TRANSLATOR.sub("", part).count("[注]")
    extra = list(TRANSLATOR.finditer(part))[own:]
    if not extra:
        return part, None, []
    return _without_notes(part, extra, anchor[1]), anchor[1], [m[0] for m in extra]


def _append_notes(part, notes):
    # Keep the separate plate with its note, and the scan links with their ID.
    tail = re.search(r"\n\n(?=<!-- gw-navigation -->|> <!-- 笔记 -->)|\n*\Z", part)
    return part[:tail.start()] + "".join("\n\n" + n for n in notes) + part[tail.start():]


def translator_placements(key, body, anchors):
    """Pair each translator quote with the ID after which it should appear."""
    notes = list(TRANSLATOR.finditer(body))
    slots = []
    slot = key
    seen = set()
    for mark in CALL.finditer(TRANSLATOR.sub("", body)):
        target = mark[1]
        if not target:
            slots.append(slot)
        elif target not in seen and anchors.get(target) == key:
            slot = target
            seen.add(target)
    if len(slots) != len(notes):
        raise ValueError(f"{key} 译注与引标数量不符")
    return zip(slots, notes)


def arrange_translator_notes(text, *, logical=False):
    """Convert between reading order and the original per-ID collation view."""
    if "> [注] " not in text or "<!-- gw-note-anchor:" not in text:
        return text
    header, *parts = SEGMENTS.split(text)
    blocks = {}
    anchors = {}
    for part in parts:
        marker = re.match(r"<!-- id: (\S+) -->", part)
        if not marker:
            raise ValueError("段号标记格式错误")
        key = marker[1]
        if key in blocks:
            raise ValueError(f"重复段号 {key}")
        anchor = NOTE_ANCHOR.search(part)
        if anchor:
            anchors[key] = anchor[1]
            part, owner, extra = detach_translator_notes(part)
            if extra:
                if owner not in blocks:
                    raise ValueError(f"{key} 译注找不到所引段落 {owner}")
                blocks[owner] = _append_notes(blocks[owner], extra)
        blocks[key] = part

    if not logical:
        # Move only whole translator quotations. The source notes, their IDs,
        # and unnumbered editorial notices never change places.
        moves = {}
        for key, part in blocks.items():
            if "> [注] " not in part or 'href="#' not in part:
                continue
            moved = []
            for slot, note in translator_placements(key, part, anchors):
                if slot != key:
                    moves.setdefault(slot, []).append(note[0])
                    moved.append(note)
            blocks[key] = _without_notes(part, moved, key)
        for slot, notes in moves.items():
            blocks[slot] = _append_notes(blocks[slot], notes)
    return header + "".join(blocks.values())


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

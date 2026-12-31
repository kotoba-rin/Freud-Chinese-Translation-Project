"""Read the Lacan project's paragraph index and render links to the same site."""

import json
import re
from html import escape
from pathlib import Path
from typing import NamedTuple
from unicodedata import normalize
from urllib.parse import quote

INDEX = Path("references/lacan.json")
FREUD_ID = re.compile(r"freud-(?:[0-9]{2}|nb)-[0-9]{2}-[0-9]{4}")
LESSON = re.compile(
    r"texts/((s[1-9][0-9]*b?)(?:-[a-z0-9]+)+)/translation/Leçon-([0-9]{2})\.md"
)


class Reference(NamedTuple):
    href: str
    label: str
    topic: str
    preview: str = ""


def read_lacan(path=INDEX):
    if path.is_symlink():
        raise ValueError(f"Unexpected symlink: {path}")
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("backlinks"), dict)):
        raise ValueError(f"Invalid Lacan index: {path}")
    result = {}
    for pid, rows in data["backlinks"].items():
        if not FREUD_ID.fullmatch(pid) or not isinstance(rows, list) or not rows:
            raise ValueError(f"Invalid Lacan references for {pid}")
        seen = set()
        result[pid] = []
        for row in rows:
            if not isinstance(row, dict) or not all(
                isinstance(row.get(key), str) and row[key].strip()
                and not re.search(r"[\x00-\x1f\x7f]", row[key])
                for key in ("id", "path", "label", "topic")
            ):
                raise ValueError(f"Invalid Lacan reference for {pid}")
            # mdBook drops texts/ and translation/. Never accept a URL from the index.
            source = LESSON.fullmatch(normalize("NFC", row["path"]))
            anchor = row["id"]
            if not source or not re.fullmatch(rf"{source[2]}-{source[3]}-[0-9]{{4}}", anchor):
                raise ValueError(f"Invalid Lacan lesson or anchor for {pid}: {row}")
            lesson = anchor.rsplit("-", 1)[0]
            if lesson in seen:
                raise ValueError(f"Duplicate Lacan lesson for {pid}: {anchor}")
            seen.add(lesson)
            href = quote(f"/seminars/{source[1]}/Leçon-{source[3]}.html") + "#" + anchor
            preview = row.get("preview", "")
            if not isinstance(preview, str) or len(preview) > 121 or re.search(r"[\x00-\x1f\x7f]", preview):
                raise ValueError(f"Invalid seminar preview for {pid}")
            result[pid].append(Reference(href, row["label"], row["topic"], preview))
    return result


def render_lacan(ids, references):
    def text(value):
        # Raw HTML is still passed through mdBook's {{#include}} preprocessor.
        return escape(value).replace("{", "&#123;")

    items = []
    for pid in ids:
        for ref in references.get(pid, ()):
            # Continuations share the note's section, but not its citation ID.
            target = f" · {pid}" if len(ids) > 1 else ""
            preview = f' title="{text(ref.preview)}"' if ref.preview else ""
            items.append(f'<li><a href="{ref.href}"{preview}>{text(ref.label)}</a>'
                         f' · {text(ref.topic)}{target}</li>')
    if not items:
        return ""
    opened = " open" if len(items) <= 3 else ""
    return (f'<details class="seminar-links"{opened}>\n'
            f'<summary>拉康研讨班引用（{len(items)}）</summary>\n'
            '<ul>\n' + "\n".join(items) + '\n</ul>\n</details>')

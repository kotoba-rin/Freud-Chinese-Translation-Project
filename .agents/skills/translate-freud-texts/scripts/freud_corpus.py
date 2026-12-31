"""Read the project's Markdown directly. No dependency on local OCR or build caches."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import unquote

from freud_notes import arrange_translator_notes, logical_notes

PREFIX = r"(?:freud-(?:\d{2}|nb)-\d{2}|gw-(?:ed|bib)-\d{2})"
SEGMENT = re.compile(rf"{PREFIX}-\d{{4}}")
START = re.compile(r"^<!-- id: (\S+) -->[ \t]*$", re.M)
FIELD = re.compile(r"^<!-- ([a-z0-9-]+): (.+?) -->[ \t]*$", re.M)
# Bibliographical notes put the reference and return IDs on links.
ANCHOR = re.compile(r'<a id="([^"]+)"(?:></a>| href="#[^"]+">)')
ALIAS = re.compile(rf"<!-- gw-alias: ({SEGMENT.pattern}) -->")
OLD_TARGET = re.compile(rf'(?m)<a id="{SEGMENT.pattern}"></a>|\^{SEGMENT.pattern}[ \t]*$')
PENDING = "<!-- untranslated -->"
FIELDS = ("gw-pages", "gw-order", "gw-note-anchor", "gw-note-head",
          "gw-note-number", "gw-note-print", "source-language", "gw-type")
LOCATIONS = {
    "texts": ("texts/*_GW-*/original/*.md",),
    "supplement": ("supplement/*_GW-*/original/*.md",),
    "appendices": ("appendices/GW-*.md", "appendices/bibliography/GW-*.md"),
}


def nfc(value):
    return unicodedata.normalize("NFC", str(value))


def fields(text):
    items = FIELD.findall(text)
    result = dict(items)
    if len(items) != len(result):
        raise ValueError("元数据字段重复")
    return result


def files(root, scopes=LOCATIONS):
    for scope in scopes:
        for pattern in LOCATIONS[scope]:
            yield from sorted(root.glob(pattern))


def relative(root, path):
    return nfc(path.resolve().relative_to(root.resolve()).as_posix())


def translation_path(path):
    if path.parent.name == "original":
        return path.parent.parent / "translation" / path.name
    if path.parent.name in ("appendices", "bibliography"):
        return path.parent / "translation" / path.name
    return None


def split_md(text):
    if OLD_TARGET.search(text):
        raise ValueError("段号只用 id 注释，旧段号只用 gw-alias 注释，勿另加 HTML 锚点或块号")
    # Recover the citing paragraph before splitting a long note into its IDs.
    text = arrange_translator_notes(text, logical=True)
    parts = START.split(logical_notes(text))
    if len(parts) == 1 or len(re.findall(r"<!--\s*ids?\s*:", text)) != len(parts) // 2:
        raise ValueError("段号缺失、标记格式不合或出现多段 ids")
    return parts[0], [Block(key, raw) for key, raw in zip(parts[1::2], parts[2::2])]


@dataclass
class Block:
    id: str
    raw: str

    def __post_init__(self):
        self.meta = fields(self.raw)
        # The marker is the primary destination. Merged paragraphs keep their
        # old IDs inline, and bibliographical links retain special HTML IDs.
        self.anchors = [self.id, *ANCHOR.findall(self.raw), *ALIAS.findall(self.raw)]
        self.body = FIELD.sub("", self.raw).strip()
        if self.body == "> " + PENDING:
            self.body = PENDING

    def mapping(self):
        return {k: self.meta[k] for k in FIELDS if k in self.meta}

    @property
    def note_anchor(self):
        return self.meta.get("gw-note-anchor") or self.meta.get("gw-note-for")

    def translated_text(self):
        # Editorial notes, links and scratch comments alone are not a translation.
        body = re.split(r"(?m)^> (?:\[注\]|<!-- 笔记 -->)|^<!-- gw-navigation -->", self.body)[0]
        body = re.sub(r'^> (?:\[注\d+\]|注\d*（[^）]+）) ', '', body, flags=re.M)
        body = re.sub(r'<a (?:id="[^"]+" )?href="#[^"]+">\[注\d+\]</a>', '', body)
        return re.sub(r'<!--.*?-->|<a id="[^"]+"></a>|\[[^\]]*\]\(#[^)]+\)', "", body,
                      flags=re.S).strip(" \t\n>#")


class Work:
    def __init__(self, root, path):
        self.path = path
        self.source = relative(root, path)
        self.dst = translation_path(path)
        self.translation = relative(root, self.dst) if self.dst else None
        self.header, self.blocks = split_md(path.read_text(encoding="utf-8"))
        self.meta = fields(self.header)
        self.prefix = self.meta["id-prefix"]
        self.volume = self.meta["gw-volume"]
        self.language = self.meta["source-language"]
        self.title = self.header.splitlines()[0].removeprefix("# ")
        self.by_id = {}
        self.anchors = {}
        self.note_numbers = {}
        for order, block in enumerate(self.blocks, 1):
            if (not SEGMENT.fullmatch(block.id) or not block.id.startswith(self.prefix + "-")
                    or block.meta.get("gw-order") != str(order)
                    or not block.meta.get("gw-pages") or not block.meta.get("gw-type")):
                raise ValueError(f"{self.source} 第 {order} 段 {block.id} 的标记或顺序异常")
            self.by_id[block.id] = block
            number = block.meta.get("gw-note-number")
            if number:
                # The two journal rubrics and the Stekel note have inline anchors.
                target = block.anchors[-1] if block.meta["gw-type"] == "body" else block.id
                if number != str(len(self.note_numbers) + 1) or not block.meta.get("gw-note-print"):
                    raise ValueError(f"{self.source} {block.id} 原注编号或底本注号异常")
                self.note_numbers[target] = number
            for key in block.anchors:
                if key in self.anchors:
                    raise ValueError(f"{self.source} 重复锚点 {key}")
                self.anchors[key] = block
        if not re.fullmatch(PREFIX, self.prefix):
            raise ValueError(f"无法识别的篇号 {self.prefix}")

    def block(self, key):
        if key not in self.anchors:
            raise ValueError(f"{self.source} 没有段号或锚点 {key}")
        return self.anchors[key]

    def describe(self, block):
        m = block.meta
        return {
            "id": block.id, "order": int(m["gw-order"]), "type": m["gw-type"],
            "language": m.get("source-language", self.language),
            "volume": self.volume, "pages": m["gw-pages"], "status": m.get("gw-status"),
            "scan": m.get("gw-scan", self.meta.get("gw-scan")),
            "note_number": m.get("gw-note-number") or self.note_numbers.get(m.get("gw-note-head")),
            "printed_signs": m.get("gw-note-print"),
            "note_anchor": block.note_anchor, "note_head": m.get("gw-note-head"),
            "inline_anchors": block.anchors[1:],
            "original": f"{self.source}#{block.id}",
        }

    def draft(self, path=None):
        """Match only complete mappings, never zip a partial file to unrelated IDs."""
        path = path or self.dst
        if path is None or not path.is_file():
            return None
        header, blocks = split_md(path.read_text(encoding="utf-8"))
        meta = fields(header)
        if nfc(meta.get("source-original", "")) != self.source:
            raise ValueError(f"{path} 的 source-original 与原文不符")
        if (meta.get("source-language") != self.language or meta.get("target-language") != "zh"
                or meta.get("gw-volume") != self.volume):
            raise ValueError(f"{path} 篇头语种或卷次不符")
        if [b.id for b in blocks] != list(self.by_id):
            raise ValueError(f"{path} 段号、顺序或数量与原文不符")
        return header, {b.id: b for b in blocks}

    def lookup_draft(self, problems):
        """Keep the original searchable if an existing draft is malformed."""
        try:
            return self.draft()
        except (OSError, ValueError) as exc:
            problems[self.translation] = str(exc)
            return None


def resolve(root, target):
    """Accept an exact work prefix, segment, or repo file optionally ending in #ID."""
    name, _, key = target.partition("#")
    if SEGMENT.fullmatch(name):
        if key:
            raise ValueError("请指定一个段号")
        name, key = name.rsplit("-", 1)[0], name
    if re.fullmatch(PREFIX, name):
        scope = "appendices" if name.startswith("gw-") else (
            "supplement" if name.startswith("freud-nb-") else "texts")
        matches = []
        for path in files(root, [scope]):
            with path.open(encoding="utf-8") as stream:
                if f"<!-- id-prefix: {name} -->" in stream.read(2048):
                    matches.append(path)
        if len(matches) != 1:
            raise ValueError(f"{name} 匹配到 {len(matches)} 篇，无法唯一定位")
        path = matches[0]
    else:
        requested = nfc((root / unquote(name)).absolute())
        # Resolve only known project paths, including the two appendix layouts.
        path = next((p for p in files(root)
                     if requested in (nfc(p), nfc(translation_path(p)))), None)
        if path is None:
            raise ValueError(f"未找到项目原文 {target}")
    work = Work(root, path)
    return work, work.block(key) if key else None

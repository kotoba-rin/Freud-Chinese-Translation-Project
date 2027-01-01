"""Render GW paragraph pairs without changing the source or its citation IDs."""

import os
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

from lacan import FREUD_ID, render_lacan

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".agents/skills/translate-freud-texts/scripts"))
from freud_notes import arrange_translator_notes, detach_translator_notes

PARAGRAPH_ID = rf"(?:{FREUD_ID.pattern}|gw-(?:ed|bib)-[0-9]{{2}}-[0-9]{{4}})"
START = re.compile(rf"(?=^<!-- id: {PARAGRAPH_ID} -->$)", re.M)
IDS = re.compile(rf"^(?:> )?<!-- id: ({PARAGRAPH_ID}) -->$", re.M)
ALIASES = re.compile(rf"<!-- gw-alias: ({PARAGRAPH_ID}) -->")
CONTINUATION = re.compile(
    rf"^> <!-- id: ({PARAGRAPH_ID}) -->\n(?:> <!-- (?:gw-|source-language: )[^\n]+ -->\n)*> (?!<!--|$)", re.M
)
CONTINUED_TEXT = re.compile(rf"(?P<meta>{CONTINUATION.pattern})(?P<body>.+(?:\n> .+)*)", re.M)
INLINE_ID = re.compile(rf'<a id="({PARAGRAPH_ID})"></a>')
QUOTES = re.compile(r'^(?:<a id="nb-[\w-]+"></a>\n\n)?>(?: [^\n]*)?(?:\n>(?: [^\n]*)?)*', re.M)


def field(text, name, default=None):
    match = re.search(rf"^<!-- {name}: (.+?) -->$", text, re.M)
    if not match:
        if default is not None:
            return default
        raise ValueError(f"Missing {name} in {text[:100]}")
    return match[1]


def title(text):
    heading = text.split("\n", 1)[0].removeprefix("# ")
    return re.sub(r'<a href="#[^"]+">.*?</a>|\[[^]]+\]\(#[^)]+\)', "", heading)


def annotations(text):
    """A note may continue across multiple quoted paragraphs, then return to prose."""
    def wrap(match):
        quote = match[0]
        # The witness and its editorial status remain visible with notes hidden.
        if quote.startswith(("> **底本与校订**", "> <strong>底本与校订</strong>")):
            return f'<div class="witness-source">\n\n{quote}\n\n</div>\n'
        kind = "commentary" if quote.startswith("> <!-- 笔记 -->") else "note"
        return f'<div class="{kind}-block">\n\n{quote}\n\n</div>\n'

    return QUOTES.sub(wrap, text)


def secondary_text(text, source, dest, prefix, aliases):
    # Main anchors are shared on the enclosing section. Namespace only inline
    # aliases and note continuations on the second side of the page.
    def local(match):
        start, anchor = match.groups()
        if anchor not in aliases:
            return match[0]
        # Inline supplement notes are grouped with their nb- anchor by QUOTES
        # and by the reader's reciprocal-link lookup in both languages.
        if anchor.startswith("nb-"):
            return start + "nb-" + prefix + anchor[3:]
        return start + prefix + anchor

    text = re.sub(r'(<a id="|href="#|\]\(#)([\w-]+)', local, text)

    def rebase(match):
        path = Path(os.path.relpath(source.parent / match[1], dest.parent))
        return "](" + path.as_posix()

    return re.sub(r"\]\((?![a-z]+:|/)([^)#\n]+)", rebase, text)


def source_ids(text):
    """Include historical inline destinations without treating them as new paragraphs."""
    return IDS.findall(text) + ALIASES.findall(text)


def split_article(text, path):
    ids = IDS.findall(text)
    aliases = ALIASES.findall(text)
    if (len(ids) != text.count("<!-- id:") or len(aliases) != text.count("<!-- gw-alias:")
            or len(ids) != text.count("<!-- gw-pages:") or len(ids) != text.count("<!-- gw-type:")):
        raise ValueError(f"Missing or malformed paragraph ID or metadata: {path}")
    if len(set(ids + aliases)) != len(ids) + len(aliases):
        raise ValueError(f"Duplicate paragraph ID or alias: {path}")
    if INLINE_ID.search(text) or re.search(rf"\^{PARAGRAPH_ID}\b", text):
        raise ValueError(f"Use hidden comments for paragraph IDs: {path}")
    if path.parent.name == "translation":
        text = arrange_translator_notes(text)
    header, *parts = START.split(text)
    if source_ids(header):
        raise ValueError(f"Orphan paragraph ID or alias: {path}")
    blocks = {}
    for part in parts:
        pid = field(part, "id")
        # Insert the anchor after the quoted metadata, on the same line as
        # the text. An extra quoted line would split or indent the note.
        def continuation(match):
            if (field(part, "gw-type") != "note" or f"> <!-- gw-note-head: {pid} -->\n" not in match[0]
                    or not match[0].endswith("> <!-- gw-type: note -->\n> ")):
                raise ValueError(f"Wrong note continuation owner or type: {path}#{match[1]}")
            return match[0] + f'<a id="{match[1]}"></a>'

        part = CONTINUATION.sub(continuation, part)
        part = ALIASES.sub(r'<a id="\1"></a>', part)
        blocks[pid] = part.strip()
    if not blocks:
        raise ValueError(f"No paragraphs in {path}")
    if len(blocks) + sum(len(INLINE_ID.findall(block)) for block in blocks.values()) != len(ids) + len(aliases):
        raise ValueError(f"Missing continuation anchor: {path}")
    return header.strip(), blocks


def citation(volume, pages):
    if pages == "pending":
        return ""
    numbers = pages.split(",")
    label = numbers[0] if len(numbers) == 1 else f"{numbers[0]}–{numbers[-1]}"
    return f'<span class="gw-pages">GW {escape(volume)}, {escape(label)}</span>'


def original_languages(text, default):
    """One displayed note can contain several separately tagged paragraphs."""
    language = field(text, "source-language", default)
    codes = [language]

    def mark(match):
        meta = match["meta"]
        # Each continuation inherits the work's language, not the note head's.
        code = field(meta.replace("\n> ", "\n"), "source-language", default)
        if code == language:
            return match[0]
        if code not in codes:
            codes.append(code)
        return f'{meta}<span lang="{escape(code)}">{match["body"]}</span>'

    if "> <!-- gw-note-head:" in text:
        text = CONTINUED_TEXT.sub(mark, text)
    return text, escape(language), escape(" / ".join(codes).upper())


def article(pages, path, other=None, backlinks=None, seminars=None):
    """Render a chapter from the selected language's entry point."""
    header, primary = split_article(pages[path], path)
    source_header = header
    volume = field(header, "gw-volume")
    chinese = path.parent.name == "translation"
    out = [annotations(header)]
    if other:
        if source_ids(pages[path]) != source_ids(pages[other]):
            raise ValueError(f"Paragraph IDs differ: {path}, {other}")
        other_header, secondary = split_article(pages[other], other)
        if chinese:
            source_header = other_header
        if primary.keys() != secondary.keys():
            raise ValueError(f"Note continuations differ: {path}, {other}")
        # A reference and the matching note often live in different paragraphs.
        aliases = {name for block in secondary.values()
                   for name in re.findall(r'<a id="([\w-]+)"', block)}
        url = quote(Path(os.path.relpath(other, path.parent)).with_suffix(".html").as_posix())
        label = "原文" if chinese else "中文译稿"
        out.append(f'<p class="alternate-title">{label} · <a href="{url}">{escape(title(pages[other]))}</a></p>')

    default_language = field(source_header, "source-language")
    out.append('<div class="parallel-text">')
    for pid, first in primary.items():
        ids = " ".join(IDS.findall(first))
        destinations = [pid, *INLINE_ID.findall(first)]
        kind = field(first, "gw-type")
        ref = citation(volume, field(first, "gw-pages"))
        second = ""
        if other:
            second = secondary_text(secondary[pid], other, path, "orig-" if chinese else "zh-", aliases)
        original, translation = (second, first) if chinese else (first, second)
        # Body annotations can follow a numbered note, even a multi-page one.
        # Keep the note's own annotations inside its bilingual section.
        trailing = []
        if kind == "note":
            translation, owner, trailing = detach_translator_notes(translation)

        # Four notes have a separate plate after the quotation. Hide only the
        # quotation in those cases so that switching notes off keeps the plate.
        note = kind == "note" and "\n<!-- gw-figure -->" not in first
        classes = "parallel-paragraph note-block" if note else "parallel-paragraph"
        out.append(
            f'<section id="{pid}" class="{classes}" data-paragraph-ids="{ids}" data-type="{escape(kind)}">\n'
            f'<a class="paragraph-id" href="#{pid}">{pid}</a>{ref}'
        )
        if original:
            original, language, label = original_languages(original, default_language)
            body = original if note else annotations(original)
            out.append(
                f'<details class="original-block" open>\n'
                f'<summary data-language="{label}">原文<span class="original-ids"> · {pid}</span></summary>\n'
                f'<div class="original-paragraph" lang="{language}">\n\n{body}\n\n</div>\n</details>'
            )
        body = translation if note else annotations(translation)
        out.append(f'<div class="translation-block">\n\n{body}\n\n</div>')
        # A continued note can have several cited IDs in a single section.
        if backlinks:
            cards = {}
            for key in destinations:
                cards.update(backlinks.get(key, {}))
            if cards:
                links = []
                for dest, label in cards.items():
                    href = os.path.relpath(dest, path.parent).replace(" ", "%20")
                    links.append(f"[{label}]({href})")
                out.append('<div class="knowledge-links">\n\n相关知识卡　' + "　·　".join(links) + "\n\n</div>")
        if seminars:
            links = render_lacan(destinations, seminars)
            if links:
                out.append(links)
        out.append("</section>")
        for quote_text in trailing:
            out.append(f'<div class="translation-block note-block" data-note-for="{escape(owner)}">\n\n'
                       f'{quote_text}\n\n</div>')
    out.append("</div>")
    result = "\n\n".join(out) + "\n"
    if not chinese:
        # The other entry already prints both languages.
        result = "<!-- freud-source-start -->\n\n" + result + "\n<!-- freud-source-end -->\n"
    return result

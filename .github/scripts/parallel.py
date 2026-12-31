"""Render GW paragraph pairs without changing the source or its citation IDs."""

import os
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".agents/skills/translate-freud-texts/scripts"))
from freud_notes import arrange_translator_notes, detach_translator_notes

START = re.compile(r"(?=^<!-- id: [\w-]+ -->$)", re.M)
IDS = re.compile(r"^(?:> )?<!-- id: ([\w-]+) -->$", re.M)
QUOTES = re.compile(r'^(?:<a id="nb-[\w-]+"></a>\n\n)?>(?: [^\n]*)?(?:\n>(?: [^\n]*)?)*', re.M)


def field(text, name):
    match = re.search(rf"^<!-- {name}: (.+?) -->$", text, re.M)
    if not match:
        raise ValueError(f"Missing {name} in {text[:100]}")
    return match[1]


def title(text):
    heading = text.split("\n", 1)[0].removeprefix("# ")
    return re.sub(r'<a href="#[^"]+">.*?</a>|\[[^]]+\]\(#[^)]+\)', "", heading)


def annotations(text):
    """A note may continue across multiple quoted paragraphs, then return to prose."""
    def wrap(match):
        quote = match[0]
        kind = "commentary" if quote.startswith("> <!-- 笔记 -->") else "note"
        return f'<div class="{kind}-block">\n\n{quote}\n\n</div>\n'

    return QUOTES.sub(wrap, text)


def secondary_text(text, source, dest, prefix, aliases):
    # Main anchors are shared on the enclosing section. Namespace only inline
    # aliases and note continuations on the second side of the page.
    def local(match):
        start, anchor = match.groups()
        return start + (prefix if anchor in aliases else "") + anchor

    text = re.sub(r'(<a id="|href="#|\]\(#)([\w-]+)', local, text)

    def rebase(match):
        path = Path(os.path.relpath(source.parent / match[1], dest.parent))
        return "](" + path.as_posix()

    return re.sub(r"\]\((?![a-z]+:|/)([^)#\n]+)", rebase, text)


def split_article(text, path):
    if path.parent.name == "translation":
        text = arrange_translator_notes(text)
    header, *parts = START.split(text)
    blocks = {}
    for part in parts:
        pid = field(part, "id")
        anchor = f'<a id="{pid}"></a>'
        if pid in blocks or part.count(anchor) != 1:
            raise ValueError(f"Missing or duplicate paragraph anchor: {path}#{pid}")
        blocks[pid] = part.replace(anchor, "", 1).strip()
    if not blocks:
        raise ValueError(f"No paragraphs in {path}")
    return header.strip(), blocks


def citation(volume, pages):
    if pages == "pending":
        return ""
    numbers = pages.split(",")
    label = numbers[0] if len(numbers) == 1 else f"{numbers[0]}–{numbers[-1]}"
    return f'<span class="gw-pages">GW {escape(volume)}, {escape(label)}</span>'


def article(pages, path, other=None, backlinks=None):
    """Build either public entry point. The supplement has Chinese text only."""
    header, primary = split_article(pages[path], path)
    language = escape(field(header, "source-language"))
    volume = field(header, "gw-volume")
    chinese = path.parent.name == "translation"
    out = [annotations(header)]
    if other:
        if IDS.findall(pages[path]) != IDS.findall(pages[other]):
            raise ValueError(f"Paragraph IDs differ: {path}, {other}")
        _, secondary = split_article(pages[other], other)
        if primary.keys() != secondary.keys():
            raise ValueError(f"Note continuations differ: {path}, {other}")
        # A reference and the matching note often live in different paragraphs.
        aliases = {name for block in secondary.values()
                   for name in re.findall(r'<a id="([\w-]+)"', block)}
        url = quote(Path(os.path.relpath(other, path.parent)).with_suffix(".html").as_posix())
        label = "原文" if chinese else "中文译稿"
        out.append(f'<p class="alternate-title">{label} · <a href="{url}">{escape(title(pages[other]))}</a></p>')

    out.append('<div class="parallel-text">')
    for pid, first in primary.items():
        ids = " ".join(IDS.findall(first))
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
            body = original if note else annotations(original)
            out.append(
                f'<details class="original-block" open>\n'
                f'<summary data-language="{language.upper()}">原文<span class="original-ids"> · {pid}</span></summary>\n'
                f'<div class="original-paragraph" lang="{language}">\n\n{body}\n\n</div>\n</details>'
            )
        body = translation if note else annotations(translation)
        out.append(f'<div class="translation-block">\n\n{body}\n\n</div>')
        # A continued note can have several cited IDs in a single section.
        if backlinks:
            cards = {}
            for key in ids.split():
                cards.update(backlinks.get(key, {}))
            if cards:
                links = []
                for dest, label in cards.items():
                    href = os.path.relpath(dest, path.parent).replace(" ", "%20")
                    links.append(f"[{label}]({href})")
                out.append('<div class="knowledge-links">\n\n相关知识卡　' + "　·　".join(links) + "\n\n</div>")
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

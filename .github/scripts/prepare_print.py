"""Finalize mdBook chapter assets and the bilingual print edition."""

import re
from pathlib import Path

START = '<div style="break-before: page; page-break-before: always;"></div><!-- freud-source-start -->'
END = '<!-- freud-source-end -->'
ALT = '<p class="alternate-title">'


def combine(html):
    # Reading links are useful on individual pages, not in the printed corpus.
    html = re.sub(r'<details class="seminar-links"[^>]*>.*?</details>', '', html, flags=re.S)
    # Each original entry directly follows its parallel Chinese entry in SUMMARY.
    # Keep its original title ID, imprint and editorial notes with the Chinese
    # preface, then discard just the second copy of the aligned paragraphs.
    parts = html.split(START)
    if len(parts) - 1 != html.count(END) or html.count(ALT) != 2 * (len(parts) - 1):
        raise ValueError("Unexpected mdBook page break before original chapter")
    output = []
    previous = parts[0]
    for part in parts[1:]:
        original, end_marker, following = part.partition(END)
        before, marker, after = previous.rpartition(ALT)
        if not end_marker or not marker or ALT not in original:
            raise ValueError("Missing original or translation in print layout")
        preface = original.split(ALT, 1)[0]
        preface = preface.replace("<h1 ", "<h2 ", 1).replace("</h1>", "</h2>", 1)
        # Both entry points carry the same witness and editorial status.
        preface = re.sub(r'<div class="witness-source">.*?</div>',
                         lambda m: "" if m[0] in before else m[0], preface, flags=re.S)
        output.extend((before, preface, after.split("</p>", 1)[1]))
        previous = following
    output.append(previous)
    result = "".join(output)
    # mdBook disambiguates links to the second instance with a trailing -1.
    ids = set(re.findall(r'\sid="([^"]+)"', result))

    def redirect(match):
        if match[1] in ids and match[1] + "-1" not in ids:
            return f'href="#{match[1]}"'
        return match[0]

    return re.sub(r'href="#((?:freud|gw)-[\w-]+)-1"', redirect, result)


# An unnecessary MathJax startup can move the saved page after card navigation.
# Keep the local runtime only on pages with TeX or MathML.
MATH_CONFIG = b'<script id="freud-math-config">'
MATH_END = b'vendor/mathjax/tex-mml-chtml.js"></script>'
MATH_INPUT = re.compile(br'\\[\[(]|\\begin\{|<math(?:\s|>)', re.I)


def omit_unused_math(html):
    before, tag, content = html.partition(MATH_CONFIG)
    if not tag:
        return html
    _, end, after = content.partition(MATH_END)
    if not end:
        raise ValueError("Unexpected local MathJax script")
    return html if MATH_INPUT.search(after) else before + after


if __name__ == "__main__":
    for chapter in Path("book").rglob("*.html"):
        original = chapter.read_bytes()
        output = omit_unused_math(original)
        if output != original:
            chapter.write_bytes(output)
    page = Path("book/print.html")
    html = combine(page.read_text(encoding="utf-8"))
    # mdBook's built-in print wait uses the obsolete MathJax 2 Hub API.
    before = "window.setTimeout(window.print, 100);"
    if html.count(before) != 1:
        raise ValueError("Unexpected mdBook print handler")
    after = """Promise.resolve(window.MathJax?.startup?.promise)
                    .then(() => document.fonts.ready)
                    .finally(() => window.setTimeout(window.print, 100));"""
    page.write_text(html.replace(before, after), encoding="utf-8")

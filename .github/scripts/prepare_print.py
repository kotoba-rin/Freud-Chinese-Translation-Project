"""Keep one bilingual copy per work in mdBook's combined print edition."""

import re
from pathlib import Path

START = '<div style="break-before: page; page-break-before: always;"></div><!-- freud-source-start -->'
END = '<!-- freud-source-end -->'
ALT = '<p class="alternate-title">'


def combine(html):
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


if __name__ == "__main__":
    page = Path("book/print.html")
    page.write_text(combine(page.read_text(encoding="utf-8")), encoding="utf-8")

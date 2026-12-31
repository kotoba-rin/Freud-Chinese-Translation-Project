"""Regression checks for the reader's two entry points and printed edition."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from parallel import annotations, article
from prepare_print import ALT, END, START, combine


ZH = Path("texts/volume/translation/example.md")
SOURCE = Path("texts/volume/original/example.md")


def manuscript(language):
    return f"""# {language}

<!-- source-language: de -->
<!-- gw-volume: XII -->

<!-- id: freud-12-07-0003 -->

<a id="freud-12-07-0003"></a>

<!-- gw-pages: 229,230 -->
<!-- gw-type: body -->

{language} <a id="ref" href="#note">1</a>

<!-- id: freud-12-07-0092 -->

<a id="freud-12-07-0092"></a>

<!-- gw-pages: 230 -->
<!-- gw-type: note -->

> <a id="note" href="#ref">1)</a> {language}
>
> <!-- id: freud-12-07-0093 -->
> <a id="freud-12-07-0093"></a>{language}
"""


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.pages = {ZH: manuscript("中文"), SOURCE: manuscript("Deutsch")}

    def test_both_entries_preserve_footnote_round_trips(self):
        for primary, other, prefix in [(ZH, SOURCE, "orig-"), (SOURCE, ZH, "zh-")]:
            page = article(self.pages, primary, other)
            self.assertEqual(page.count("<section "), 2)
            self.assertEqual(page.count('id="freud-12-07-0093"'), 1)
            self.assertIn('data-paragraph-ids="freud-12-07-0092 freud-12-07-0093"', page)
            self.assertIn('id="ref" href="#note"', page)
            self.assertIn(f'id="{prefix}ref" href="#{prefix}note"', page)
            self.assertIn(f'id="{prefix}note" href="#{prefix}ref"', page)
            self.assertIn("GW XII, 229–230", page)
            self.assertIn('<summary data-language="DE">原文<span class="original-ids"> · freud-12-07-0003</span></summary>', page)

    def test_cited_continuations_share_one_set_of_backlinks(self):
        first = Path("知识库/第一 张.md")
        second = Path("知识库/第二张.md")
        backlinks = {
            "freud-12-07-0092": {first: "第一张"},
            "freud-12-07-0093": {first: "第一张", second: "第二张"},
        }
        for path, other in [(ZH, SOURCE), (SOURCE, ZH)]:
            page = article(self.pages, path, other, backlinks)
            self.assertEqual(page.count('class="knowledge-links"'), 1)
            self.assertEqual(page.count("[第一张](../../../知识库/第一%20张.md)"), 1)
            self.assertEqual(page.count("[第二张](../../../知识库/第二张.md)"), 1)

    def test_mismatched_continuation_id_fails(self):
        self.pages[SOURCE] = self.pages[SOURCE].replace("0093", "0094")
        with self.assertRaisesRegex(ValueError, "Paragraph IDs differ"):
            article(self.pages, ZH, SOURCE)

    def test_plate_after_note_remains_visible(self):
        for path in self.pages:
            self.pages[path] += "\n<!-- gw-figure -->\n![图版](../../../assets/full/01.png)"
        page = article(self.pages, ZH, SOURCE)
        self.assertNotIn('class="parallel-paragraph note-block"', page)
        self.assertEqual(page.count('class="note-block"'), 2)
        self.assertEqual(len(re.findall(r"</div>\s+<!-- gw-figure -->", page)), 2)

    def test_supplement_has_no_original_or_pending_page_label(self):
        self.pages[ZH] = self.pages[ZH].replace("229,230", "pending")
        page = article(self.pages, ZH)
        self.assertNotIn('class="original-block"', page)
        self.assertNotIn("GW XII, pending", page)
        self.assertIn('class="translation-block"', page)

    def test_notes_and_personal_comments_are_distinct(self):
        html = annotations('正文\n\n<a id="nb-13-rubric-1"></a>\n\n> [注1] 说明\n\n> <!-- 笔记 -->\n> 随笔')
        self.assertIn('class="note-block">\n\n<a id="nb-13-rubric-1"', html)
        self.assertIn('class="commentary-block">', html)

    def test_body_annotations_after_a_continued_note_keep_their_owner(self):
        self.pages[ZH] = self.pages[ZH].replace(
            '中文 <a id="ref" href="#note">1</a>',
            '甲[注]乙<a href="#freud-12-07-0092">[注1]</a>丙[注]丁[注]\n\n> [注] 释甲'
        ).replace('<!-- gw-type: note -->', '<!-- gw-note-anchor: freud-12-07-0003 -->\n<!-- gw-type: note -->')
        self.pages[ZH] = self.pages[ZH].rstrip() + '[注]\n\n> [注] 释续段\n\n> [注] 释丙\n\n> [注] 释丁\n'
        grouped = self.pages.copy()
        trailing = '\n\n> [注] 释丙\n\n> [注] 释丁'
        grouped[ZH] = grouped[ZH].replace(trailing, '').replace('释甲', '释甲' + trailing)
        for primary, other in [(ZH, SOURCE), (SOURCE, ZH), (ZH, None)]:
            page = article(self.pages, primary, other)
            self.assertEqual(article(grouped, primary, other), page)
            body, note, tail = page.split("</section>")
            self.assertIn("> [注] 释甲", body)
            self.assertIn("> [注] 释续段", note)
            self.assertIn('data-paragraph-ids="freud-12-07-0092 freud-12-07-0093"', note)
            self.assertEqual(tail.count('class="translation-block note-block" data-note-for="freud-12-07-0003"'), 2)
            self.assertLess(tail.index("释丙"), tail.index("释丁"))
            self.assertEqual(page.count("> [注] "), 4)

    def test_print_has_one_copy_and_keeps_real_note_suffixes(self):
        pair = ('<h1>译稿</h1>' + ALT + '原题</p><section id="gw-bib-01-ref-1">'
                '<a href="#gw-bib-01-ref-1-1">1</a></section>')
        source = '<h1 id="source">Titel</h1>' + ALT + '译稿</p>duplicate'
        result = combine(pair + START + source + END)
        self.assertIn('<h2 id="source">Titel</h2>', result)
        self.assertNotIn("duplicate", result)
        self.assertIn('href="#gw-bib-01-ref-1"', result)


if __name__ == "__main__":
    unittest.main()

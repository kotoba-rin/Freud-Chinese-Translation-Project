"""Regression checks for the reader's two entry points and printed edition."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_book import GLOSSARY, INDEX, make_summary
from check_book import Page, check_links, check_paragraphs
from lacan import read_lacan
from parallel import annotations, article
from prepare_print import ALT, END, START, combine


ZH = Path("texts/volume/translation/example.md")
SOURCE = Path("texts/volume/original/example.md")


def manuscript(language):
    return f"""# {language}

<!-- source-language: de -->
<!-- gw-volume: XII -->

<!-- id: freud-12-07-0003 -->

<!-- gw-pages: 229,230 -->
<!-- gw-type: body -->

{language} <a id="ref" href="#note">1</a>

<!-- id: freud-12-07-0092 -->

<!-- gw-pages: 230 -->
<!-- gw-type: note -->

> <a id="note" href="#ref">1)</a> {language}
>
> <!-- id: freud-12-07-0093 -->
> <!-- gw-pages: 231 -->
> <!-- gw-note-head: freud-12-07-0092 -->
> <!-- gw-type: note -->
> {language}
"""


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.pages = {ZH: manuscript("中文"), SOURCE: manuscript("Deutsch")}

    def test_missing_duplicate_and_stale_markers_fail_even_in_monolingual_text(self):
        text = self.pages[ZH]
        for bad in (
            text.replace("<!-- id: freud-12-07-0003 -->", ""),
            text.replace("> <!-- id: freud-12-07-0093 -->", ""),
            text.replace("0093", "0092"),
            text.replace("0093", "009X"),
            text.replace("gw-note-head: freud-12-07-0092", "gw-note-head: freud-12-07-0003"),
            text.replace("> 中文\n", ">\n"),
            text + '<a id="freud-12-07-0003"></a>',
            text + "^freud-12-07-0003",
            text + "<!-- gw-alias: freud-12-07-0093 -->",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                article({ZH: bad}, ZH)

    def test_duplicates_across_translations_are_rejected(self):
        pages = {ZH: self.pages[ZH], ZH.with_name("copy.md"): self.pages[ZH],
                 Path("index.md"): "", Path("texts/index.md"): ""}
        with self.assertRaisesRegex(ValueError, "Duplicate paragraph IDs across chapters"):
            make_summary(pages, {}, {})

    def test_appendices_and_historical_aliases_keep_their_position(self):
        for prefix in ("freud-12-07", "gw-ed-12", "gw-bib-12", "freud-nb-07"):
            pages = {path: text.replace("freud-12-07", prefix).replace(
                '<a id="ref"', f'甲<!-- gw-alias: {prefix}-0999 -->乙<a id="ref"'
            ) for path, text in self.pages.items()}
            for main, other, local in [(ZH, SOURCE, "orig-"), (SOURCE, ZH, "zh-"), (ZH, None, "")]:
                page = article(pages, main, other)
                self.assertIn(f'<section id="{prefix}-0003"', page)
                self.assertIn(f'甲<a id="{prefix}-0999"></a>乙', page)
                self.assertIn(f'甲<a id="{local}{prefix}-0999"></a>乙', page)
                self.assertEqual(page.count(f'id="{prefix}-0999"'), 1)
                self.assertNotIn("gw-alias:", page)

    def test_both_entries_preserve_footnote_round_trips(self):
        for primary, other, prefix in [(ZH, SOURCE, "orig-"), (SOURCE, ZH, "zh-")]:
            page = article(self.pages, primary, other)
            self.assertEqual(page.count("<section "), 2)
            self.assertEqual(page.count('id="freud-12-07-0093"'), 1)
            first, second = ("中文", "Deutsch") if primary == ZH else ("Deutsch", "中文")
            self.assertIn(f'> <a id="freud-12-07-0093"></a>{first}', page)
            self.assertIn(f'> <a id="{prefix}freud-12-07-0093"></a>{second}', page)
            self.assertIn('data-paragraph-ids="freud-12-07-0092 freud-12-07-0093"', page)
            self.assertIn('id="ref" href="#note"', page)
            self.assertIn(f'id="{prefix}ref" href="#{prefix}note"', page)
            self.assertIn(f'id="{prefix}note" href="#{prefix}ref"', page)
            self.assertIn("GW XII, 229–230", page)
            self.assertIn('<summary data-language="DE">原文<span class="original-ids"> · freud-12-07-0003</span></summary>', page)

    def test_original_language_is_scoped_to_one_paragraph_in_both_entries(self):
        for path in (SOURCE, ZH):
            override = "<!-- source-language: en -->\n" if path == SOURCE else ""
            self.pages[path] = self.pages[path].replace(
                "<!-- id: freud-12-07-0092 -->",
                "<!-- id: freud-12-07-0004 -->\n<!-- gw-pages: 230 -->\n"
                f"{override}<!-- gw-type: body -->\n\n"
                + ("Quotation" if path == SOURCE else "引文")
                + "\n\n<!-- id: freud-12-07-0092 -->",
            )
        for main, other in ((SOURCE, ZH), (ZH, SOURCE)):
            with self.subTest(main=main):
                page = article(self.pages, main, other)
                self.assertEqual(re.findall(r'<summary data-language="([^"]+)"', page), ["DE", "EN", "DE"])
                self.assertEqual(re.findall(r'class="original-paragraph" lang="([^"]+)"', page),
                                 ["de", "en", "de"])

    def test_mixed_note_keeps_one_label_and_the_continuation_anchor(self):
        for head, continuation, label, lang in (
            ("", "> <!-- source-language: en -->\n", "DE / EN", "en"),
            ("<!-- source-language: fr -->\n", "", "FR / DE", "de"),
        ):
            pages = {path: text.replace("<!-- gw-type: note -->", head + "<!-- gw-type: note -->", 1)
                     .replace("> <!-- gw-type: note -->", continuation + "> <!-- gw-type: note -->")
                     for path, text in self.pages.items()}
            for main, other, prefix in ((SOURCE, ZH, ""), (ZH, SOURCE, "orig-")):
                with self.subTest(main=main, label=label):
                    page = article(pages, main, other)
                    self.assertEqual(page.count('<summary data-language='), 2)
                    self.assertIn(f'<summary data-language="{label}">', page)
                    self.assertIn(f'<span lang="{lang}"><a id="{prefix}freud-12-07-0093"></a>Deutsch</span>', page)
                    self.assertEqual(page.count("<span lang="), 1)

    def test_rendered_checker_uses_manuscript_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "page.html"
            html = article(self.pages, ZH, SOURCE)
            anchor = '<a id="freud-12-07-0093"></a>'
            for replacement, expected in ((anchor, 0), ("", 1), (anchor * 2, 1),
                                          (anchor.replace("0093", "0094"), 2)):
                dest.write_text(html.replace(anchor, replacement), encoding="utf-8")
                self.assertEqual(len(list(check_paragraphs(ZH, self.pages[ZH], Page(dest)))), expected)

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

    def test_supplement_requires_a_pair_and_retains_witness_on_both_pages(self):
        zh = Path("supplement/19/translation/07-Hysterie.md")
        original = Path("supplement/19/original/07-Hysterie.md")
        pages = {Path(p): "" for p in ("index.md", "texts/index.md", "supplement/index.md",
                                      "appendices/index.md", "appendices/bibliography/index.md",
                                      GLOSSARY.with_name("index.md"), INDEX, "CONTRIBUTING.md", "NOTICE.md")}
        for path, language in ((zh, "中文"), (original, "Deutsch")):
            text = manuscript(language).replace("freud-12-07", "freud-nb-07")
            text = re.sub(r"<!-- gw-pages: [\d,]+ -->", "<!-- gw-pages: pending -->", text)
            pages[path] = text.replace("<!-- gw-volume: XII -->",
                "<!-- gw-volume: Nachtragsband -->\n\n> **底本与校订**　[原刊](https://example.org/) · 待校订")
        missing = pages.copy()
        del missing[original]
        with self.assertRaisesRegex(ValueError, "Missing original"):
            make_summary(missing, {}, {})
        summary = make_summary(pages, {}, {})
        self.assertIn(f"[07 · 中文]({zh})\n        - [原文 · Deutsch]({original})", summary)
        for page in (pages[zh], pages[original]):
            self.assertIn('class="original-block"', page)
            self.assertIn('class="translation-block"', page)
            self.assertIn('class="witness-source"', page)
            self.assertIn('[原刊](https://example.org/) · 待校订', page)
            self.assertNotIn('class="gw-pages"', page)
            self.assertEqual(page.count('id="freud-nb-07-0093"'), 1)

    def test_notes_and_personal_comments_are_distinct(self):
        html = annotations('正文\n\n<a id="nb-13-rubric-1"></a>\n\n> [注1] 说明\n\n> <!-- 笔记 -->\n> 随笔')
        self.assertIn('class="note-block">\n\n<a id="nb-13-rubric-1"', html)
        self.assertIn('class="commentary-block">', html)

    def test_supplement_inline_notes_keep_a_distinct_target_per_language(self):
        pages = {}
        for path, call in ((ZH, '<a href="#nb-47-note-1">[注1]</a>'), (SOURCE, '[¹](#nb-47-note-1)')):
            text = self.pages[path].replace('freud-12-07', 'freud-nb-47')
            pages[path] = text.replace('<a id="ref" href="#note">1</a>',
                call + '\n\n<a id="nb-47-note-1"></a>\n\n> [1)](#freud-nb-47-0003) 说明')
        for main, other, prefix in ((ZH, SOURCE, "orig-"), (SOURCE, ZH, "zh-")):
            page = article(pages, main, other)
            for language in ("", prefix):
                anchor = f"nb-{language}47-note-1"
                self.assertEqual(page.count(f'class="note-block">\n\n<a id="{anchor}"></a>'), 1)
                self.assertEqual(page.count(f"#{anchor}"), 1)

    def test_body_annotations_after_a_continued_note_keep_their_owner(self):
        self.pages[ZH] = self.pages[ZH].replace(
            '中文 <a id="ref" href="#note">1</a>',
            '甲[注]乙<a href="#freud-12-07-0092">[注1]</a>丙[注]丁[注]\n\n> [注] 释甲'
        ).replace('<!-- gw-type: note -->', '<!-- gw-note-anchor: freud-12-07-0003 -->\n<!-- gw-type: note -->', 1)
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
        witness = '<div class="witness-source">底本与校订</div>'
        pair = ('<h1>译稿</h1>' + witness + ALT + '原题</p><section id="gw-bib-01-ref-1">'
                '<a href="#gw-bib-01-ref-1-1">1</a></section>')
        source = '<h1 id="source">Titel</h1>' + witness + ALT + '译稿</p>duplicate'
        result = combine(pair + START + source + END)
        self.assertEqual(result.count(witness), 1)
        self.assertIn('<h2 id="source">Titel</h2>', result)
        self.assertNotIn("duplicate", result)
        self.assertIn('href="#gw-bib-01-ref-1"', result)


class SeminarTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "lacan.json"
        self.row = {"id": "s19b-01-0005", "path": "texts/s19b-test/translation/Leçon-01.md",
                    "label": "第19b卷 · 第1课 · 0005", "topic": "释梦与梦的意义"}

    def index(self, backlinks):
        self.path.write_text(json.dumps({"version": 1, "backlinks": backlinks}), encoding="utf-8")
        return read_lacan(self.path)

    def test_optional_index_rejects_unpublished_targets(self):
        self.assertEqual(read_lacan(self.path), {})
        refs = self.index({"freud-12-07-9999": [self.row]})
        pages = {ZH: manuscript("中文"), Path("index.md"): "", Path("texts/index.md"): ""}
        with self.assertRaisesRegex(ValueError, "Unknown Freud paragraphs"):
            make_summary(pages, {}, {}, refs)

    def test_invalid_source_and_duplicate_rows_are_rejected(self):
        for change in [
            {"path": "//example.org/s19b-test/translation/Leçon-01.md"},
            {"path": "texts/s19b-../translation/Leçon-01.md"},
            {"path": "texts/s19b-%2f/translation/Leçon-01.md"},
            {"id": "s19b-02-0005"}, {"id": "s19-01-0005"}, {"id": "s19b-01-0005?x"},
            {"topic": "a\nb"}, {"preview": "a\nb"}, {"preview": "文" * 122},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.index({"freud-12-07-0003": [{**self.row, **change}]})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.index({"freud-12-07-0003": [self.row, self.row]})

    def test_one_reference_per_lesson_and_target_paragraph(self):
        later = {**self.row, "id": "s19b-01-0006", "topic": "另一处讨论"}
        with self.assertRaisesRegex(ValueError, "Duplicate Lacan lesson"):
            self.index({"freud-12-07-0003": [self.row, later]})
        refs = self.index({"freud-12-07-0003": [self.row], "freud-12-07-0004": [later]})
        self.assertEqual(len(refs), 2)

    def test_both_entries_show_continuation_links_outside_the_text(self):
        refs = self.index({"freud-12-07-0093": [self.row]})
        pages = {ZH: manuscript("中文"), SOURCE: manuscript("Deutsch")}
        for primary, other in [(ZH, SOURCE), (SOURCE, ZH), (ZH, None)]:
            page = article(pages, primary, other, seminars=refs)
            self.assertEqual(page.count('class="seminar-links"'), 1)
            self.assertIn('<details class="seminar-links" open>', page)
            self.assertIn('拉康研讨班引用（1）', page)
            self.assertIn('href="/seminars/s19b-test/Le%C3%A7on-01.html#s19b-01-0005"', page)
            self.assertIn("释梦与梦的意义 · freud-12-07-0093", page)
            self.assertLess(page.rfind("中文"), page.index('class="seminar-links"'))
        self.assertNotIn("拉康研讨班引用", combine(page))

    def test_seminar_preview_stays_in_escaped_title(self):
        refs = self.index({"freud-12-07-0003": [{**self.row, "preview": '她说 "<梦>"'}]})
        page = article({ZH: manuscript("中文")}, ZH, seminars=refs)
        self.assertIn('title="她说 &quot;&lt;梦&gt;&quot;"', page)
        self.assertNotIn('她说', combine(page))

    def test_long_list_collapses_and_escapes_labels(self):
        rows = [{**self.row, "id": f"s19b-{i:02d}-0005",
                 "path": f"texts/s19b-test/translation/Leçon-{i:02d}.md",
                 "label": "<img>", "topic": "{{#include x}}"}
                for i in range(1, 5)]
        refs = self.index({"freud-nb-33-0003": rows})
        text = manuscript("中文").replace("freud-12-07", "freud-nb-33")
        page = article({ZH: text}, ZH, seminars=refs)
        self.assertIn('<details class="seminar-links">', page)
        self.assertIn('拉康研讨班引用（4）', page)
        self.assertEqual(page.count('&lt;img&gt;'), 4)
        self.assertNotIn("{{#include", page)
        self.assertNotIn("/seminars/", combine(page))

    def test_checker_requires_matching_section_and_url(self):
        refs = self.index({"freud-12-07-0093": [self.row]})
        page = article({ZH: manuscript("中文")}, ZH, seminars=refs)
        path = self.path.with_suffix(".html")

        def seminar_errors(text):
            path.write_text(text, encoding="utf-8")
            return [e for e in check_links({path.name: Page(path, refs)}, {path.name}) if "seminar link" in e]

        self.assertFalse(seminar_errors(page))
        self.assertEqual(len(seminar_errors(page.replace("s19b-01-0005", "s19b-01-0006"))), 2)
        self.assertEqual(len(seminar_errors(page.replace('<details class="seminar-links"', '</section><details'))), 2)
        self.assertEqual(len(seminar_errors(combine(page))), 1)


if __name__ == "__main__":
    unittest.main()

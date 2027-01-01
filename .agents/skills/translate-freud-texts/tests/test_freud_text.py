"""Behavioral tests with live originals and isolated draft copies."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
sys.path.insert(0, str(SKILL / "scripts"))
from freud_corpus import Block, PENDING, Work, files, resolve
from freud_text import additional_notes, check, compare_block, initialize, show, template
from freud_notes import arrange_translator_notes, join_notes, logical_notes


def inspect(key, context=0):
    work, target = resolve(ROOT, key)
    with contextlib.redirect_stdout(io.StringIO()) as stream:
        show(ROOT, work, target, context, key)
    return json.loads(stream.getvalue())


class OriginalTests(unittest.TestCase):
    def test_all_templates_preserve_actual_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "draft.md"
            for src in files(ROOT):
                work = Work(ROOT, src)
                if src.parent.name != "original":
                    continue
                with self.subTest(prefix=work.prefix):
                    candidate.write_text(template(work), encoding="utf-8")
                    self.assertEqual(check(work, candidate, True), (len(work.blocks), []))

    def test_paragraph_notes_and_continuations(self):
        data = inspect("freud-12-07-0091", 1)["segments"]
        self.assertEqual([(s["id"][-4:], s["role"]) for s in data], [
            ("0003", "context"), ("0091", "target"), ("0092", "linked")])
        self.assertEqual(data[0]["pages"], "229,230")
        continuation = inspect("freud-12-07-0098", 1)["segments"]
        self.assertEqual([s["id"][-4:] for s in continuation], ["0048", "0097", "0098", "0049"])
        first = continuation[0]["order"]
        self.assertEqual([s["order"] for s in continuation], list(range(first, first + 4)))

    def test_title_nested_and_multiple_notes(self):
        for prefix, sequence in [
            ("freud-01-03", ["0004", "0001"]),
            ("freud-05-05", ["0014", "0232", "0233"]),
            ("freud-14-04", ["0057", "0058", "0062", "0063", "0064", "0059"]),
            ("freud-14-24", ["0001", "0003", "0004", "0005", "0006", "0007", "0008", "0002"]),
        ]:
            with self.subTest(prefix=prefix):
                work, _ = resolve(ROOT, prefix)
                ids = [b.id[-4:] for b in work.blocks]
                start = ids.index(sequence[0])
                self.assertEqual(ids[start:start + len(sequence)], sequence)
                if prefix == "freud-01-03":
                    self.assertEqual(start, 0)

    def test_note_numbers_follow_first_reference_across_pages(self):
        work, para = resolve(ROOT, "freud-14-04-0003")
        draft = work.draft()[1]
        for i, key in enumerate(("0004", "0005", "0008"), 1):
            target = f"freud-14-04-{key}"
            self.assertIn(f'<a href="#{target}">[注{i}]</a>', draft[para.id].body)
            self.assertTrue(draft[target].body.startswith(f"> [注{i}](#{para.id}) "))
            self.assertNotIn("↩", draft[target].body)
        self.assertEqual(draft[target].meta["gw-note-print"], "¹ / 1)")
        for key in (para.id, target):
            bad = Block(key, draft[key].raw.replace("[注3]", "[注1]"))
            self.assertTrue(list(compare_block(work.block(key), bad, work.note_numbers)))

    def test_continuation_points_to_its_own_head(self):
        work, cont = resolve(ROOT, "freud-12-07-0098")
        head = cont.meta["gw-note-head"]
        n = work.note_numbers[head]
        draft = work.draft()[1][cont.id]
        self.assertTrue(draft.body.startswith("> "))
        self.assertNotIn("（续）", draft.body)
        bad = Block(cont.id, draft.raw.replace("> ", f"> 注{n}（续） ", 1))
        self.assertTrue(list(compare_block(cont, bad, work.note_numbers)))

    def test_one_quote_across_pages_preserves_ids_and_figures(self):
        for group, parts in [
            ("freud-09-01-0468", ("0470", "0471")),
            ("freud-08-08-0187", ("0189", "0190")),
            ("freud-nb-01-0012", ("0013",)),
        ]:
            work, _ = resolve(ROOT, group)
            for file in (work.path, work.dst):
                raw = file.read_text(encoding="utf-8")
                self.assertNotRegex(raw, r"[↪↩]|注\d*（续）")
                note = raw.split(f"<!-- id: {group} -->", 1)[1].split("<!-- gw-type: note -->\n\n", 1)[1]
                quote = note.split("\n\n", 1)[0]
                self.assertTrue(all(line.startswith(">") for line in quote.splitlines()))
                for suffix in parts:
                    self.assertIn(f'> <!-- id: {work.prefix}-{suffix} -->', quote)
                    self.assertNotIn(f'<a id="{work.prefix}-{suffix}"></a>', quote)
                if group.endswith("0187"):
                    self.assertIn("../../../assets/gw/08-141.png", quote)
                self.assertEqual(join_notes(logical_notes(raw)), raw)
                with self.assertRaises(ValueError):
                    logical_notes(logical_notes(raw))
                with self.assertRaises(ValueError):
                    logical_notes(raw.replace("\n>\n> <!-- id:", "\n\n> <!-- id:", 1))

    def test_personal_notes_stay_outside_a_long_note(self):
        work, _ = resolve(ROOT, "freud-09-01-0468")
        raw = work.dst.read_text(encoding="utf-8")
        following = "<!-- id: freud-09-01-0014 -->"
        extra = "> [注] 译者补充。\n\n> <!-- 笔记 -->\n> 个人笔记。\n\n"
        self.assertIn(following, raw)
        edited = raw.replace(following, extra + following, 1)
        self.assertEqual(join_notes(logical_notes(edited)), edited)
        with self.assertRaises(ValueError):
            logical_notes(raw.replace(following, "[↪](#freud-09-01-0470)\n\n" + following))

    def test_interleaved_notes_round_trip_without_changing_ownership(self):
        body = ('<!-- id: body -->\n\n甲[注]乙<a href="#first">[注1]</a>丙[注]丁[注]'
                '戊<a href="#second">[注2]</a>己<a href="#first">[注1]</a>庚[注]')
        first = ('<!-- id: first -->\n<!-- gw-note-anchor: body -->\n\n> [注1] 原注\n'
                 '>\n> <!-- id: continued -->\n> 续文[注]\n\n> [注] 释续文')
        second = '<!-- id: second -->\n<!-- gw-note-anchor: body -->\n\n> [注2] 原注'
        scan = '<!-- gw-navigation -->\n[↗](scan)'
        a, b, c, d = (f'> [注] 释{x}' for x in '甲丙丁庚')
        grouped = "\n\n".join([body, a, b, c, d, scan, first, second]) + "\n"
        ordered = "\n\n".join([body, a, scan, first, b, c, second, d]) + "\n"
        self.assertEqual(arrange_translator_notes(grouped), ordered)
        self.assertEqual(arrange_translator_notes(ordered), ordered)
        self.assertEqual(arrange_translator_notes(ordered, logical=True), grouped)

    def test_note_order_in_the_rat_man_and_a_page_notice(self):
        for pid, sequence in [
            ("freud-07-13-0013", ["[注4](#", "[注5](#", "> [注] 莉娜先用"]),
            ("freud-14-04-0057", ["注（转页提示）", "[注4](#", "> [注] ", "[注5](#"]),
        ]:
            with self.subTest(pid=pid):
                work, _ = resolve(ROOT, pid)
                text = work.dst.read_text(encoding="utf-8").split(f"<!-- id: {pid} -->", 1)[1]
                positions = [text.index(s) for s in sequence]
                self.assertEqual(positions, sorted(positions))
                self.assertIn("> [注] ", work.draft()[1][pid].body)

    def test_language_and_editorial_sources(self):
        data = inspect("freud-13-19-0004")
        self.assertEqual(data["header"]["source-language"], "de")
        self.assertEqual(data["segments"][-1]["language"], "en")
        for key, lang in [("freud-01-03", "fr"), ("freud-13-21", "es"), ("freud-13-18", "en")]:
            self.assertEqual(inspect(key)["header"]["source-language"], lang)
        for key in ("gw-bib-12-0001", "gw-ed-01-0001"):
            with self.subTest(key=key):
                data = inspect(key)
                self.assertTrue(data["translation_exists"])
                self.assertIsNone(data["translation_error"])
                self.assertTrue(data["segments"][0]["translation"])
                self.assertEqual(inspect(data["translation"] + "#" + key)["source"], data["source"])

    def test_appendices_are_checkable_but_never_initialized(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in files(ROOT, ["appendices"]):
                work = Work(ROOT, path)
                with self.subTest(prefix=work.prefix):
                    self.assertEqual(check(work), (0, []))
                    root = Path(tmp)
                    source = root / work.source
                    source.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, source)
                    missing = Work(root, source)
                    with self.assertRaisesRegex(ValueError, "不能新建"):
                        initialize(missing)
                    self.assertFalse(missing.dst.exists())

    def test_bibliography_requires_both_aliases_and_correct_note_links(self):
        for entry, note in (("gw-bib-01-0058", "gw-bib-01-0068"),
                            ("gw-bib-04-0003", "gw-bib-04-0025")):
            work, _ = resolve(ROOT, entry)
            draft = work.draft()[1]
            ref_id = work.prefix + "-ref-1"
            note_id = work.prefix + "-note-1"
            for key, linked in ((entry, note), (note, entry)):
                segments = inspect(key)["segments"]
                self.assertEqual({s["role"]: s["id"] for s in segments},
                                 {"target": key, "linked": linked})
            self.assertEqual(work.block(ref_id).id, entry)
            self.assertEqual(work.block(note_id).id, note)
            changes = [
                (entry, f'id="{ref_id}" ', ""),
                (entry, f'href="#{note_id}"', f'href="#{ref_id}"'),
                (entry, "[注1]", "[注2]"),
                (note, f'<a id="{note_id}"></a>', ""),
                (note, f"(#{ref_id})", f"(#{note_id})"),
                (note, "[注1]", "[注2]"),
                (note, "> [注1]", "[注1]"),
            ]
            for key, before, after in changes:
                with self.subTest(key=key, before=before):
                    self.assertIn(before, draft[key].raw)
                    damaged = Block(key, draft[key].raw.replace(before, after))
                    self.assertTrue(list(compare_block(work.block(key), damaged, work.note_numbers)))

    def test_inline_old_anchor_and_invalid_target(self):
        seg = inspect("freud-01-05-0958")["segments"][0]
        self.assertEqual(seg["id"], "freud-01-05-0409")
        self.assertIn("freud-01-05-0958", seg["inline_anchors"])
        with self.assertRaises(ValueError):
            resolve(ROOT, "freud-12-07-9999")

    def test_numbered_source_call_cannot_move_inside_a_translator_note(self):
        call = '<a href="#freud-nb-45-0138">[注35]</a>'
        note = '> [注] 参见<a href="#freud-nb-45-0136">上文</a>。'
        self.assertEqual(list(additional_notes(f"故事[注]。{call}\n\n{note}")), [])
        for separator in ("", "\n> "):
            errors = list(additional_notes(f"故事[注]。\n\n{note}{separator}{call}"))
            self.assertTrue(any("原注引标" in item for item in errors))

    def test_age_difference_in_words_preserves_the_number_and_relation(self):
        key = "freud-07-13-0013"
        work, src = resolve(ROOT, key)
        draft = work.draft()[1][key]
        age = "比我小一岁半的弟弟"
        self.assertIn(age, draft.raw)
        self.assertEqual(list(compare_block(src, draft, work.note_numbers)), [])
        for other in ("比我小两岁半的弟弟", "比我大一岁半的哥哥", age + " $2$"):
            changed = Block(key, draft.raw.replace(age, other))
            self.assertTrue(any("公式" in m for m in compare_block(src, changed, work.note_numbers)))
        changed = Block(key, src.raw.replace(r"$1\frac{1}{2}$", r"$2\frac{1}{2}$"))
        self.assertTrue(any("公式" in m for m in compare_block(changed, draft, work.note_numbers)))

    def test_structural_checks_detect_lost_material(self):
        samples = {
            "freud-12-07-0091": '<a href="#freud-12-07-0092">[注1]</a>',
            "freud-12-07-0098": "gw-note-head: freud-12-07-0097",
            "freud-01-05-0409": '<!-- gw-alias: freud-01-05-0958 -->',
            "freud-07-13-0174": "../../../assets/gw/07-440.png",
            "freud-12-07-0092": "gw-note-anchor: freud-12-07-0091",
            "freud-13-19-0004": "source-language: en",
        }
        for key, token in samples.items():
            work, src = resolve(ROOT, key)
            clean = work.draft()[1][key]
            self.assertEqual(list(compare_block(src, clean, work.note_numbers)), [])
            self.assertIn(token, clean.raw)
            damaged = Block(key, clean.raw.replace(token, ""))
            self.assertTrue(list(compare_block(src, damaged, work.note_numbers)), key)
        work, _ = resolve(ROOT, "freud-06-01")
        src = next(s for s in work.blocks if "<!-- gw-formula -->" in s.body)
        dst = Block(src.id, src.raw.replace("$$", "$"))
        self.assertTrue(any("公式" in m for m in compare_block(src, dst, work.note_numbers)))


class DraftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        src, _ = resolve(ROOT, "freud-12-07")
        saved = self.root / src.source
        saved.parent.mkdir(parents=True)
        shutil.copyfile(src.path, saved)
        self.work = Work(self.root, saved)
        with contextlib.redirect_stdout(io.StringIO()):
            initialize(self.work)
        self.draft = self.work.dst
        self.old = self.draft.read_text(encoding="utf-8")
        self.baseline = Path(tmp.name) / "before.md"
        shutil.copyfile(self.draft, self.baseline)

    def edit(self, text):
        self.draft.write_text(text, encoding="utf-8")

    def test_no_overwrite_or_false_completion(self):
        self.assertNotIn('<a id="freud-12-07-', self.old)
        self.assertIn('> <!-- id: freud-12-07-0098 -->', self.old)
        self.assertIn('> <!-- gw-type: note -->\n> ' + PENDING, self.old)
        with self.assertRaises(FileExistsError):
            initialize(self.work)
        self.assertEqual(self.old, self.draft.read_text(encoding="utf-8"))
        self.assertTrue(check(self.work)[1])
        self.assertEqual(check(self.work, partial=True)[1], [])
        self.assertEqual(resolve(self.root, str(self.draft))[0].source, self.work.source)

    def test_complete_single_paragraph_and_invalid_header(self):
        small, _ = resolve(ROOT, "freud-08-16")
        candidate = self.root / "single.md"
        complete = template(small).replace(PENDING, "单段译稿的结构测试。")
        candidate.write_text(complete, encoding="utf-8")
        self.assertEqual(check(small, candidate), (0, []))
        candidate.write_text(complete.replace("target-language: zh", "target-language: de"),
                             encoding="utf-8")
        with self.assertRaises(ValueError):
            check(small, candidate)

    def test_scope_and_anchors(self):
        selected = ["freud-12-07-0001"]
        text = self.old.replace(PENDING, "## 一", 1)
        self.edit(text)
        self.assertEqual(check(self.work, None, True, self.baseline, selected)[1], [])
        self.edit(text.replace(PENDING, "范围之外", 1))
        self.assertTrue(check(self.work, None, True, self.baseline, selected)[1])
        self.edit(text.replace("gw-pages: 229", "gw-pages: 227", 1))
        self.assertTrue(check(self.work, partial=True)[1])
        self.edit(text.replace("<!-- id: freud-12-07-0002 -->", "<!-- id: freud-12-07-0001 -->"))
        with self.assertRaises(ValueError):
            check(self.work, partial=True)

    def test_commentary_cannot_swallow_an_annotation(self):
        draft = self.old.replace(PENDING, "## 一", 1)
        mixed = "正文[注]。\n\n> [注] 说明\n> <!-- 笔记 -->\n> 读书笔记"
        self.edit(draft.replace(PENDING, mixed, 1))
        self.assertTrue(check(self.work, partial=True)[1])

    def test_translator_note_or_marker_alone_is_not_a_translation(self):
        text = self.old.replace(PENDING, "## 一", 1)
        for invalid in ("> [注] 解释", "<!-- 笔记 -->", "译文[注]", "译文[注1]", "译文\n" + PENDING, ""):
            self.edit(text.replace(PENDING, invalid, 1))
            self.assertTrue(check(self.work, partial=True)[1], invalid)
        self.edit(text.replace(PENDING, "译文[注]。\n\n> [注] 说明\n\n> <!-- 笔记 -->\n> 读书笔记", 1))
        self.assertEqual(check(self.work, partial=True)[1], [])


if __name__ == "__main__":
    unittest.main()

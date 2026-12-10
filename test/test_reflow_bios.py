"""Unit tests for the library bio layout tool (build/reflow_bios.py)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import reflow_bios as R  # noqa: E402


class ReflowBiosTest(unittest.TestCase):
    def test_record_lines_share_one_width(self):
        # 37 cells: 18/18/1 at full width; the narrowest width keeping 3 lines
        # gives 13/13/11 (owner, 2026-12-10: every line of a bio equally wide)
        page = "甲" * 36 + "。"
        [shown] = R.page_lines(None, [page])
        self.assertEqual(len(shown), len(R.fill(page, 18)))
        self.assertEqual([len(t) for t, _ in shown], [13, 13, 11])

    def test_no_break_inside_latin_run_when_avoidable(self):
        page = "一" * 14 + "ZZ" + "二" * 14 + "。"
        [shown] = R.page_lines(None, [page])
        for (a, _), (b, _) in zip(shown, shown[1:]):
            self.assertFalse(R.ALNUM.match(a[-1]) and R.ALNUM.match(b[0]), (a, b))

    def test_no_line_starts_with_closing_mark(self):
        text = "一" * 18 + "。」" + "二" * 5
        for ln in R.fill(text, 18)[1:]:
            self.assertNotIn(ln[0], R.NO_START)

    def test_layout_grammar_and_roundtrip(self):
        quote = "「" + "台" * 20 + "」"
        pages = ["正" * 30 + "。", "后" * 10 + "。"]
        zh = R.layout(quote, pages)
        self.assertTrue(zh.endswith("{00}{01}"))
        self.assertIn("{00}·{01}", zh)          # indented quote continuation
        self.assertEqual(zh.count("{00}々"), 1)
        self.assertEqual(R.parse(zh), (quote, pages))

    def test_overlong_page_splits_at_sentence_end(self):
        page = "".join("句" * 16 + "。" for _ in range(8))
        shown = R.page_lines(None, [page])
        self.assertEqual(len(shown), 2)
        self.assertTrue(all(len(p) <= R.PAGE_LINES for p in shown))
        self.assertTrue(shown[0][-1][0].endswith("。"))

    def test_banks_parse_and_relayout_within_limits(self):
        for kind, path in R.BANKS.items():
            for rec in json.loads(path.read_text(encoding="utf-8"))["records"]:
                quote, pages = R.parse(rec["zh"])
                for page in R.page_lines(quote, pages):
                    self.assertLessEqual(len(page), R.PAGE_LINES, (kind, rec["index"]))
                    for text, indent in page:
                        self.assertLessEqual(len(text), R.QUOTE_LINE if indent else R.LINE)


if __name__ == "__main__":
    unittest.main()

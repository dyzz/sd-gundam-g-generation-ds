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
    def test_line_count_matches_greedy_and_prefers_sentence_ends(self):
        text = "甲乙丙丁戊己庚辛。" + "子丑寅卯辰巳午未申酉戌亥甲乙。"
        lines = R.fill(text, 18)
        self.assertEqual(len(lines), len(R._greedy(text, 18, False)))
        self.assertEqual(lines[0], "甲乙丙丁戊己庚辛。")
        self.assertTrue(all(len(ln) <= 18 for ln in lines))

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

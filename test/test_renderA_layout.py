#!/usr/bin/env python3
"""The renderA code table is one cell per character, laid out canonically
(build/relayout_renderA.py, docs/TEXT_SYSTEM.md §3).

* ZH band (>= 2196): every non-mode1 / non-hanzi character, packed from 2196
  with no hole (hazard slots skipped), non-hanzi first, then hanzi in
  code-point order; the free cells are one run above it.
* renderA-only block (JP band): hanzi only utils.capacity.MODE1_ONLY sources
  draw, in code-point order, ending right under the ZH band (its free cells
  below it); the bank table never hands one out.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import relayout_renderA as R  # noqa: E402
from utils import text_codec  # noqa: E402

ZH = R.ZH


class RenderALayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((REPO / "data/charmap.json").read_text(encoding="utf-8"))
        cls.table = {c: int(s) for c, s in cls.raw["two_byte_zh"].items()}
        cls.cm = text_codec.Charmap()

    def test_one_table_no_side_tables(self):
        self.assertFalse(self.raw.get("two_byte_zh_bank"))
        self.assertFalse(self.raw.get("slot_chars_extra"))
        self.assertEqual(len(set(self.table.values())), len(self.table))

    def test_zh_band_is_packed_and_ordered(self):
        zh = sorted((s, c) for c, s in self.table.items() if s >= ZH)
        safe = [s for s in range(ZH, R.SLOTS) if R.safe(s)]
        self.assertEqual([s for s, _ in zh], safe[:len(zh)])
        chars = [c for _, c in zh]
        nonhanzi = [c for c in chars if not R.is_hanzi(c)]
        self.assertEqual(chars[:len(nonhanzi)], sorted(nonhanzi, key=ord))
        hanzi = chars[len(nonhanzi):]
        self.assertTrue(all(R.is_hanzi(c) for c in hanzi))
        self.assertEqual(hanzi, sorted(hanzi, key=ord))

    def test_block_is_ordered_safe_and_mode1_only(self):
        block = sorted((s, c) for c, s in self.table.items() if s < ZH)
        chars = [c for _, c in block]
        self.assertTrue(block)
        self.assertTrue(all(R.is_hanzi(c) for c in chars))
        self.assertEqual(chars, sorted(chars, key=ord))
        self.assertTrue(all(R.safe(s) and s >= 224 for s, _ in block))
        use = R.usage(self.raw)
        leak = {c: sorted(r for r in use[c] if not (R.mode1(r) or r in R.MODE1_FEEDS))
                for c in chars}
        self.assertEqual({c: r for c, r in leak.items() if r}, {})

    def test_bank_surface_refuses_block_characters(self):
        for c, s in self.table.items():
            if s < ZH:
                self.assertEqual(self.cm.slot_of(c, allow_low15=True), s)
                self.assertIsNone(self.cm.slot_of(c, allow_low15=True, surface="bank"))
                break

    def test_block_avoids_cells_text_draws_as_jp_glyphs(self):
        block = {s for s in self.table.values() if s < ZH}
        self.assertEqual(block & R.referenced_jp_cells(self.raw), set())

    def test_block_ends_under_the_zh_band(self):
        # one run: the block's top is the highest JP-band cell it may take, so
        # its free cells (the headroom for new mode1-only hanzi) lie below it
        block = {s for s in self.table.values() if s < ZH}
        refs = R.referenced_jp_cells(self.raw)
        top = max(s for s in range(224, ZH) if R.safe(s) and s not in refs)
        self.assertEqual(max(block), top)

    def test_nonhanzi_cells_follow_the_table(self):
        cells = json.loads((REPO / "data/font/nonhanzi_cells.json").read_text(encoding="utf-8"))
        carried = {e["char"] for e in cells["cells"]}
        self.assertEqual(carried, {c for c in self.table if not R.is_hanzi(c)})


if __name__ == "__main__":
    unittest.main()

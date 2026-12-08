#!/usr/bin/env python3
"""The encoder's JP-band fallback only targets cells that still draw the char.

`Charmap.jp_char_to_slot` used to trust raw `jp_slot_chars`, so a character
whose JP label was later corrected (844 is 拶, not 授) or whose cell a mint
took over (1136 draws 衍, not 浅) encoded to a token that drew a different
glyph: 传授 rendered 传拶 and 目光短浅 rendered 目光短衍 in the shipped bios.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import font_atlas, text_codec  # noqa: E402
from utils.extract import layout as L  # noqa: E402


class JpFallbackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cm = text_codec.Charmap()

    def test_fallback_identity_is_effective_identity(self):
        bad = {ch: s for ch, s in self.cm.jp_char_to_slot.items()
               if self.cm.slot_to_char.get(s) != ch}
        self.assertEqual(bad, {})

    def test_fallback_never_targets_a_minted_cell(self):
        minted = {s for s in self.cm.two_byte_zh.values() if s < 2196}
        self.assertFalse(minted & set(self.cm.jp_char_to_slot.values()))

    def test_fallback_cells_are_not_repainted_by_a_layer(self):
        cell = L.GLYPH_CELL
        base = (REPO / "data/font/atlas12.bin").read_bytes()
        eff = font_atlas.load_effective_atlas(REPO / "data")
        moved = [s for s in set(self.cm.jp_char_to_slot.values())
                 if eff[s * cell:(s + 1) * cell] != base[s * cell:(s + 1) * cell]]
        self.assertEqual(moved, [])

    def test_known_garbles_are_refused(self):
        self.assertNotEqual(self.cm.slot_of("授"), 844)   # 844 draws 拶
        self.assertIsNone(self.cm.slot_of("浅"))          # 1136 draws the 衍 mint
        self.assertIsNone(self.cm.slot_of("勘"))          # 511 draws 勧
        with self.assertRaises(ValueError):
            text_codec.encode("目光短浅")


if __name__ == "__main__":
    unittest.main()

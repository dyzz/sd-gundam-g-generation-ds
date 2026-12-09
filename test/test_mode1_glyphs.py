"""The mode1 glyph layer (data/font/mode1_glyphs.json, build/move_mode1_glyphs.py).

Each mint is a hanzi moved out of the ZH band into a JP-band cell.  On a
trampoline (bank) surface that token would draw the renderB glyph of the same
slot number, so every string containing the character must live in a mode1-only
source (utils.capacity.MODE1_ONLY) it declares, and the bank encoder must refuse
it.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "test"))

from utils import capacity, font_atlas, text_codec  # noqa: E402
from test_bio_glyphs import mode1_hits  # noqa: E402

PLAN = REPO / "data/font/mode1_glyphs.json"
CHARMAP = REPO / "data/charmap.json"


class Mode1GlyphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(PLAN.read_text(encoding="utf-8"))
        cm = json.loads(CHARMAP.read_text(encoding="utf-8"))
        cls.zh = cm["two_byte_zh"]
        cls.bank = cm.get("two_byte_zh_bank", {})

    def test_mints_are_registered_jp_band_and_unique(self):
        slots = [int(m["slot"]) for m in self.plan["mints"]]
        by_slot = {s: c for c, s in self.zh.items()}
        minted = {m["char"] for m in self.plan["mints"]}
        self.assertEqual(len(slots), len(set(slots)))
        for mint in self.plan["mints"]:
            slot = int(mint["slot"])
            self.assertEqual(self.zh.get(mint["char"]), slot, mint["char"])
            self.assertTrue(224 <= slot < capacity.ZH_BAND, mint["char"])
            self.assertGreaterEqual(int(mint["from_slot"]), capacity.ZH_BAND)
            # The vacated ZH cell is free for bank text: it may be re-registered,
            # but only by a character that is not itself a mint.
            owner = by_slot.get(int(mint["from_slot"]))
            self.assertNotIn(owner, minted, f"{mint['char']!r}: old ZH slot reused by a mint")
            # ... or by the bank table: the mint's own bank-table cell, or a
            # non-mint character's
            owner = {s: c for c, s in self.bank.items()}.get(int(mint["from_slot"]))
            if owner is not None and owner != mint["char"]:
                self.assertNotIn(owner, minted, f"{mint['char']!r}: old ZH slot reused by a mint")

    def test_mints_are_scoped_to_mode1_sources(self):
        for mint in self.plan["mints"]:
            for source in mint["allowed_text_sources"]:
                rel = source.removeprefix("data/zh/")
                self.assertTrue(capacity._rel_match(rel, capacity.MODE1_ONLY), source)
        for mint in self.plan["mints"]:
            hits = mode1_hits(mint["char"], int(mint["slot"]))
            self.assertTrue(hits, f"{mint['char']!r} is minted but unused")
            self.assertLessEqual(hits, set(mint["allowed_text_sources"]), mint["char"])

    def test_bank_surface_refuses_and_stage_surface_uses_mint(self):
        # the bank table never hands out the mint: either no cell, or the
        # character's own ZH-band bank-table cell (charmap two_byte_zh_bank)
        cm = text_codec.Charmap(CHARMAP)
        for mint in self.plan["mints"]:
            bank = cm.slot_of(mint["char"], surface="bank")
            if bank is not None:
                self.assertGreaterEqual(bank, capacity.ZH_BAND, mint["char"])
                self.assertEqual(cm.two_byte_zh_bank.get(mint["char"]), bank, mint["char"])
            self.assertEqual(cm.slot_of(mint["char"], allow_low15=True, surface="stage"),
                             int(mint["slot"]))

    def test_tokens_are_safe_and_cells_compose(self):
        atlas = font_atlas.load_effective_atlas(REPO / "data")
        c = font_atlas.CELL_BYTES
        for mint in self.plan["mints"]:
            slot = int(mint["slot"])
            token = text_codec.encode_slot(slot)
            self.assertEqual(len(token), 2)
            self.assertNotIn(token[1], (0x00, 0x15))
            self.assertEqual(atlas[slot * c:(slot + 1) * c].hex(), mint["cell_hex"])
            src = int(mint["from_slot"])
            if src in set(self.zh.values()) | set(self.bank.values()):
                continue                 # re-registered: holds its new owner's cell
            self.assertEqual(atlas[src * c:(src + 1) * c].hex(), mint["cell_hex"],
                             f"{mint['char']!r}: old ZH cell is not the same glyph")


if __name__ == "__main__":
    unittest.main()

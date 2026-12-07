"""The encyclopedia-bio glyph layer (data/font/bio_glyphs.json).

Bio mints sit in cells whose tokens no other text uses; a JP-band one would
draw the renderB glyph on a trampoline surface, so each minted character must
stay inside the renderA-direct (mode1) sources it declares (the bio banks,
or stage / EV / briefing text since 2026-12-07), and be used there.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from utils import capacity, font_atlas, text_codec  # noqa: E402

PLAN = REPO / "data/font/bio_glyphs.json"
CHARMAP = REPO / "data/charmap.json"
NOTE_KEYS = {"what", "why", "_about", "note", "notes"}   # prose about edits, never encoded


def text_hits(char: str) -> set[str]:
    hits: set[str] = set()
    for path in (REPO / "data/zh").rglob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))

        def walk(value) -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    if key not in NOTE_KEYS:
                        walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)
            elif isinstance(value, str) and char in value:
                hits.add(str(path.relative_to(REPO)))

        walk(document)
    return hits


class BioGlyphTest(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text(encoding="utf-8"))
        self.zh = json.loads(CHARMAP.read_text(encoding="utf-8"))["two_byte_zh"]

    def test_mints_are_registered_and_scoped(self):
        for mint in self.plan["mints"]:
            char, slot = mint["char"], int(mint["slot"])
            self.assertEqual(self.zh.get(char), slot, char)
            hits = text_hits(char)
            self.assertTrue(hits, f"{char!r} is minted but unused")
            self.assertLessEqual(hits, set(mint["allowed_text_sources"]), char)
            for source in mint["allowed_text_sources"]:   # renderA-direct (mode1) only
                rel = source.removeprefix("data/zh/")
                self.assertTrue(capacity._rel_match(rel, capacity.MODE1_ONLY), source)

    def test_tokens_are_safe_and_cells_compose(self):
        atlas = font_atlas.load_effective_atlas(REPO / "data")
        for mint in self.plan["mints"]:
            slot = int(mint["slot"])
            token = text_codec.encode_slot(slot)
            self.assertEqual(len(token), 2)
            self.assertNotIn(token[1], (0x00, 0x15))
            cell = atlas[slot * font_atlas.CELL_BYTES:(slot + 1) * font_atlas.CELL_BYTES]
            self.assertEqual(cell.hex(), mint["cell_hex"])

    def test_collision_is_rejected(self):
        base = (REPO / "data/font/atlas12.bin").read_bytes()
        atlas = font_atlas.compose_title_glyphs(
            base, json.loads((REPO / "data/font/stage_title_glyphs.json").read_text(encoding="utf-8")))
        slot = int(self.plan["mints"][1]["slot"])
        broken = bytearray(atlas)
        broken[slot * font_atlas.CELL_BYTES] ^= 1
        with self.assertRaisesRegex(ValueError, "target drifted"):
            font_atlas.compose_bio_glyphs(bytes(broken), self.plan)


if __name__ == "__main__":
    unittest.main()

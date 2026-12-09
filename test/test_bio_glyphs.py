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
_SLOT_HITS: dict[int, set[str]] | None = None
_TEXT: dict[str, str] | None = None


def mode1_hits(char: str, slot: int) -> set[str]:
    """data/zh MODE1_ONLY sources that draw the mint: payload bytes carrying
    ``slot`` (event_text pointer lines are addresses, not tokens) or, in a
    source with no committed payload bytes, text that the build encodes on the
    stage surface (library bios, barks).  A payload source's text fields are
    annotations (event_text's expand its briefing pointers), not draws.  The
    character may also appear in other sources through its bank-table cell
    (charmap two_byte_zh_bank): the bank encoder never hands out a mint, and
    gate charmap_surface_tables holds committed non-mode1 bytes to that."""
    global _SLOT_HITS, _TEXT
    if _SLOT_HITS is None:
        _SLOT_HITS, _TEXT = {}, {}
        payload_files = set()
        for path, label, raw in capacity.sources(REPO / "data"):
            if path != "1":
                continue
            rel = "data/zh/" + label.split("#")[0]
            payload_files.add(rel)
            for _off, tok, ln in text_codec.iter_tokens(raw):
                if ln == 2 and 0xE000 <= tok < 0xF000:
                    _SLOT_HITS.setdefault(tok - 0xDF20, set()).add(rel)
        for path in (REPO / "data/zh").rglob("*.json"):
            rel = str(path.relative_to(REPO / "data/zh"))
            if (not capacity._rel_match(rel, capacity.MODE1_ONLY)
                    or "data/zh/" + rel in payload_files):
                continue
            parts: list[str] = []

            def walk(value) -> None:
                if isinstance(value, dict):
                    for key, child in value.items():
                        if key not in NOTE_KEYS:
                            walk(child)
                elif isinstance(value, list):
                    for child in value:
                        walk(child)
                elif isinstance(value, str):
                    parts.append(value)

            walk(json.loads(path.read_text(encoding="utf-8")))
            _TEXT["data/zh/" + rel] = "\n".join(parts)
    return (_SLOT_HITS.get(slot, set())
            | {rel for rel, text in _TEXT.items() if char in text})


class BioGlyphTest(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text(encoding="utf-8"))
        self.zh = json.loads(CHARMAP.read_text(encoding="utf-8"))["two_byte_zh"]

    def test_mints_are_registered_and_scoped(self):
        for mint in self.plan["mints"]:
            char, slot = mint["char"], int(mint["slot"])
            self.assertEqual(self.zh.get(char), slot, char)
            hits = mode1_hits(char, slot)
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

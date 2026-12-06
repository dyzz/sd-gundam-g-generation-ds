"""Unit tests for the hand-drawn icon glyph generator (build/generate_icon_glyphs.py)."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as G  # noqa: E402
from utils import static_graphics  # noqa: E402


def resource(entries: tuple[int, ...], tiles: int) -> bytes:
    header = bytearray(12)
    header[2:4] = bytes((2, 1))
    screen_len = 2 * len(entries)
    struct.pack_into("<HHHH", header, 4, 12, screen_len, 12 + screen_len, 32 * tiles)
    screen = b"".join(struct.pack("<H", e) for e in entries)
    return bytes(header) + screen + bytes(32 * tiles)


class IconGlyphTests(unittest.TestCase):
    def test_masks_keep_their_box(self):
        for key, (old, new) in G.GLYPHS.items():
            self.assertEqual((len(old), len(old[0])), (len(new), len(new[0])), key)
            self.assertNotEqual(old, new, key)

    def test_ring_must_be_stroke_free(self):
        mask = G._mask("#\n#")
        canvas = [[0] * 6 for _ in range(6)]
        canvas[2][2] = canvas[3][2] = G.STROKE
        self.assertEqual(G._find(canvas, mask), [(2, 2)])
        canvas[4][3] = G.STROKE  # a diagonal neighbour makes it part of a larger glyph
        self.assertEqual(G._find(canvas, mask), [])

    def test_replace_recomputes_outline(self):
        canvas = [[0] * 5 for _ in range(5)]
        canvas[2][2] = G.STROKE
        for y in range(1, 4):
            for x in range(1, 4):
                if (x, y) != (2, 2):
                    canvas[y][x] = G.OUTLINE
        G._replace(canvas, 2, 2, G._mask("."))
        self.assertTrue(all(v == 0 for row in canvas for v in row))

    def test_write_back_rejects_shared_tile_conflict(self):
        data = resource((0, 0), tiles=1)  # both cells show tile 0
        canvas, _ = static_graphics.decode_index_canvas(data)
        canvas[0][0] = G.STROKE  # only the left cell changes
        with self.assertRaises(ValueError):
            G._write_back(data, canvas)

    def test_write_back_in_place(self):
        data = resource((0, 1 | 0x400), tiles=2)  # right cell is h-flipped tile 1
        canvas, _ = static_graphics.decode_index_canvas(data)
        canvas[3][9] = G.STROKE
        out = G._write_back(data, canvas)
        self.assertEqual(len(out), len(data))
        self.assertEqual(static_graphics.decode_index_canvas(out)[0], canvas)
        self.assertEqual(out[:12 + 4], data[:12 + 4])  # header and screen map untouched


if __name__ == "__main__":
    unittest.main()

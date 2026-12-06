"""Unit and schema tests for the map unit command menu writer."""
from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path

from utils import map_command_menu as M

REPO = Path(__file__).resolve().parent.parent
SPEC_PATH = REPO / "data" / "zh" / "map_command_menu.json"


class MapCommandMenuTest(unittest.TestCase):
    def test_rle_ops_match_bgmap_decode_rle(self):
        # 2x3 block, encoded: op 1 repeat, op 2 ascending, op 3 descending.
        block = struct.pack("<BBH", 3, 2, 1)
        block += struct.pack("<BBH", 2, 1, 7) + struct.pack("<BBH", 2, 2, 0x10)
        block += struct.pack("<BBH", 2, 3, 0x405)
        image = bytearray(0x100)
        image[0x40:0x40 + len(block)] = block
        struct.pack_into("<I", image, 0x80 + 4 * 2, 0x02000040)
        self.assertEqual(M.decode_part(bytes(image), 0x80, 2),
                         (3, 2, [7, 7, 0x10, 0x11, 0x405, 0x404]))

    def test_background_fills_ink_from_neighbours(self):
        ink = {15, 2}
        a = [[6, 6, 6], [6, 15, 6], [6, 6, 6]]
        b = [[6, 6, 6], [6, 2, 6], [6, 6, 6]]
        self.assertEqual(M._background([a, b], ink), [[6] * 3] * 3)

    def test_render_applies_flips(self):
        tile = bytearray(32)
        tile[0] = 0x01  # pixel (0, 0) = 1
        part = (1, 1, [0x0C00])  # h + v flip
        pixels = M.render_part(bytes(tile), part)
        self.assertEqual(pixels[7][7], 1)
        self.assertEqual(pixels[0][0], 0)

    def test_mask_glyph_drop_shadow(self):
        self.assertEqual(M._mask_glyph(["#.", ".."]),
                         [[1, 2, 0], [2, 2, 0], [0, 0, 0]])

    def test_pack_spec_schema(self):
        spec = json.loads((REPO / "data" / "zh" / "pack_menu_labels.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["format"], "pack_menu_labels")
        for name, entry in spec["files"].items():
            for label in entry["labels"]:
                self.assertIn(label["background"], entry["background_parts"], name)
                self.assertTrue(entry["first_part"] <= label["part"] <= entry["last_part"], name)

    def test_spec_schema(self):
        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        self.assertEqual(spec["format"], "arm9_map_command_menu")
        parts = range(int(spec["source"]["first_part"]), int(spec["source"]["last_part"]) + 1)
        seen = set()
        for label in spec["labels"]:
            self.assertIn(label["part"], label["variants"])
            self.assertTrue(set(label["variants"]) <= set(parts))
            self.assertNotIn(label["part"], seen)
            seen.add(label["part"])
            self.assertEqual(len(label["jp"]) >= len(label["zh"]), True, label["jp"])
            self.assertIn(label["background"], spec["background_parts"])
            x0, y0, x1, y1 = label["clear"]
            for char, x, y in label["draw"]:
                self.assertIn(char, label["zh"])
                if not label.get("clip"):
                    self.assertTrue(x0 <= x and x + 12 <= x1 and y0 <= y and y + 12 <= y1, char)


if __name__ == "__main__":
    unittest.main()

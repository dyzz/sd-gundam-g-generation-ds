"""Regression tests for the tactical field bank. No cartridge or HD folder required."""

import struct
import unittest
from pathlib import Path

import numpy as np

from utils.extract import layout as L, map_icons

BANK = (Path(__file__).resolve().parents[1] / "data/patches/map_icons.bin").read_bytes()


class MapIconTest(unittest.TestCase):
    def test_roster_and_palette_variants(self):
        ids = BANK[L.MAP_ICON_RIDS : L.MAP_ICON_ART]
        self.assertEqual(set(ids), set(range(217)))
        self.assertEqual([i for i, slot in enumerate(ids) if not slot], [0, *range(610, 631)])
        for rid in (82, 100, 544, 592):
            with self.subTest(rid=rid):
                self.assertEqual(len(set(ids[rid : rid + 3])), 1)
                self.assertNotEqual(ids[rid - 1], ids[rid])
        # The two silver families use the same drawing, as do all three X3 records.
        self.assertEqual(len(set(ids[592:598])), 1)
        self.assertEqual(ids[217:220], bytes([L.MAP_ICON_X3]) * 3)

    def test_x3_silhouette_and_legible_three_in_both_directions(self):
        def pixels(slot):
            base = L.MAP_ICON_ART + (slot - 1) * L.MAP_ICON_RECORD
            raw = np.frombuffer(BANK, "u1", L.MAP_ICON_STRIDE, base + 32)
            values = np.column_stack((raw & 15, raw >> 4))
            return values.reshape(3, 3, 8, 8).transpose(0, 2, 1, 3).reshape(24, 24)

        left = pixels(L.MAP_ICON_X3)
        right = pixels(L.MAP_ICON_ART_COUNT + 1)
        np.testing.assert_array_equal(left[:, ::-1] != 0, right != 0)
        for pix, x in ((left, 3), (right, 18)):
            white = pix[10:15, x : x + 3] == 2
            self.assertEqual(
                ["".join(str(int(v)) for v in row) for row in white], ["111", "001", "011", "001", "111"]
            )

    def test_every_drawing_reaches_two_opposite_edges_of_its_cell(self):
        for slot in range(L.MAP_ICON_ART_COUNT + 1):
            raw = np.frombuffer(BANK, "u1", L.MAP_ICON_STRIDE, L.MAP_ICON_ART + slot * L.MAP_ICON_RECORD + 32)
            px = np.column_stack((raw & 15, raw >> 4)).reshape(3, 3, 8, 8).transpose(0, 2, 1, 3).reshape(24, 24) > 0
            with self.subTest(slot=slot + 1):
                self.assertTrue(px[0].any() and px[-1].any() or px[:, 0].any() and px[:, -1].any())

    def test_palette_and_pixel_guards(self):
        map_icons.validate_art(BANK)
        for offset, value, why in (
            (0, 0, "header"),
            (6, 1, "badge inks"),
            (8, 3, "grey ramp"),
            (L.MAP_ICON_ART + 15, 64, "invalid ink"),
            (L.MAP_ICON_ART + 16, 1, "invalid ink"),
            (L.MAP_ICON_ART + 18, 1, "acted ink"),
            (L.MAP_ICON_ART + 31, 64, "invalid ink"),
        ):
            with self.subTest(offset=offset):
                broken = bytearray(BANK)
                broken[offset] = value
                with self.assertRaisesRegex(ValueError, why):
                    map_icons.validate_art(broken)
        broken = bytearray(BANK)
        broken[-L.MAP_ICON_STRIDE :] = bytes(L.MAP_ICON_STRIDE)
        with self.assertRaisesRegex(ValueError, "transparency"):
            map_icons.validate_art(broken)

    def test_guide_slices_and_boundaries(self):
        head = bytearray(L.GUIDE_HEAD)
        start = len(head) + 8
        scene = start + len(BANK)
        struct.pack_into("<4sI", head, 0, b"GDE2", len(head))
        struct.pack_into("<II", head, 4 * L.MAP_ICON_HEAD_WORD, start, len(BANK))
        struct.pack_into("<II", head, 4 * L.NUKE_HEAD_WORD, scene, 4)
        data = head + bytes(8) + BANK + b"GP02"
        self.assertEqual(map_icons.from_guide(data), BANK)
        for offset, value in (
            (0, 0),
            (4, scene),
            (L.NUKE_HEAD_WORD * 4, scene - 4),
            (L.MAP_ICON_HEAD_WORD * 4, start + 1),
            (L.MAP_ICON_HEAD_WORD * 4 + 4, len(BANK) - 1),
        ):
            broken = bytearray(data)
            struct.pack_into("<I", broken, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                map_icons.from_guide(broken)
        with self.assertRaises(ValueError):
            map_icons.from_guide(data[:-1])

    def test_rejects_missing_and_out_of_range_original_icons(self):
        for icon in (0, L.MAP_ICON_COUNT + 1, 1):
            with self.assertRaises(ValueError):
                map_icons.tiles(b"", icon)
        for rid in (0, L.MAP_UNIT_COUNT):
            with self.assertRaises(ValueError):
                map_icons.icon_for(b"", rid)

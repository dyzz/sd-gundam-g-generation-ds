"""Unit tests for the ID cut-in effect plates (utils/cutin_labels.py, 4af.bin)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from utils import cutin_labels as CL  # noqa: E402

KANA = range(0x3041, 0x30FB)


class CutinLabelTests(unittest.TestCase):
    def test_labels_cover_the_file_without_overlap(self):
        spans = sorted((o, o + w * 8) for o, w in CL.LABELS.values())
        self.assertEqual(spans[0][0], 0x940)
        self.assertEqual(spans[-1][1], CL.SIZE)
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertEqual(end, start)

    def test_write_reads_back(self):
        data = bytearray(CL.SIZE)
        for kind, (_, width) in CL.LABELS.items():
            rows = [[(x * 3 + y * 5 + kind) & 15 for x in range(width)] for y in range(16)]
            CL.write_label(data, kind, rows)
            self.assertEqual(CL.read_label(data, kind), rows)

    def test_word_must_stay_on_the_plate(self):
        plate = [[3] * 72 for _ in range(16)]
        with self.assertRaises(ValueError):
            CL.draw(plate, 0x13, [[True] * 63], 4)      # reaches x 63, under the plate end
        with self.assertRaises(ValueError):
            CL.draw(plate, 0x03, [[True] * 31], 4)
        rows = CL.draw(plate, 0x03, [[True] * 24], 4)
        self.assertEqual([x for x, v in enumerate(rows[4]) if v == CL.INK], list(range(7, 31)))

    def test_every_japanese_label_has_a_word(self):
        zh = json.loads((REPO / "data/zh/cutin_labels.json").read_text(encoding="utf-8"))["labels"]
        for key, lab in zh.items():
            self.assertIn(int(key, 16), CL.LABELS)
            if any(ord(c) in KANA for c in lab["jp"]):
                self.assertIn("zh", lab, key)
                self.assertIn("zh-hant", lab, key)
        en = json.loads((REPO / "data/en/battle_labels.json").read_text(encoding="utf-8"))
        self.assertEqual({int(k, 16) for k in en["cutin_effects"]["labels"]}, set(CL.LABELS) - {2})


if __name__ == "__main__":
    unittest.main()

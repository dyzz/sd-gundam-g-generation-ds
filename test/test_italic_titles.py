"""Unit and schema tests for the italic title generator."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "build"))

import generate_italic_titles as T  # noqa: E402


class ItalicTitlesTest(unittest.TestCase):
    def test_components_attach_antialias_to_nearest_stroke(self):
        canvas = [[1] * 8 for _ in range(3)]
        canvas[1][1] = canvas[1][2] = 15   # left stroke
        canvas[1][5] = canvas[1][6] = 14   # right stroke
        canvas[0][3] = 3                   # AA nearer the left stroke
        canvas[2][4] = 2                   # AA nearer the right stroke
        groups = T.components(canvas, [0, 0, 8, 3], 1)
        self.assertEqual(len(groups), 2)
        left, right = sorted(groups, key=lambda g: min(x for x, _ in g))
        self.assertIn((3, 0), left)
        self.assertIn((4, 2), right)

    def test_ramp_takes_bright_mode_and_fills_gaps(self):
        canvas = [[1, 13, 13, 4], [1, 1, 3, 1], [1, 9, 9, 15]]
        self.assertEqual(T.ramp(canvas, [0, 0, 4, 3], 1, range(3)), [13, 13, 9])

    def test_spec_schema(self):
        spec = json.loads(T.SPEC.read_text(encoding="utf-8"))
        self.assertEqual(spec["format"], "italic_titles")
        self.assertEqual(spec["font"]["spdx"], "OFL-1.1")
        for name, entry in spec["files"].items():
            for title in entry["titles"]:
                self.assertIn(title["render"], title["zh"], name)
                x0, y0, x1, y1 = title["box"]
                self.assertTrue(0 <= x0 < x1 <= 256 and 0 <= y0 < y1, name)
                keep = title.get("keep")
                if keep:
                    self.assertIn(keep["side"], ("prefix", "suffix"))
                    kept = title["zh"].replace(title["render"], "")
                    self.assertTrue(kept and kept in title["jp"], title["jp"])


if __name__ == "__main__":
    unittest.main()

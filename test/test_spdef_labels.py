"""Unit tests for the special-defense names (utils/spdef_labels.py, 320.bin)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import text_codec as T  # noqa: E402


class SpdefLabelsTest(unittest.TestCase):
    def setUp(self):
        self.labels = json.loads((REPO / "data/zh/spdef_labels.json").read_text(encoding="utf-8"))["labels"]

    def test_every_part_is_named_in_every_edition(self):
        en = json.loads((REPO / "data/en/battle_labels.json").read_text(encoding="utf-8"))
        self.assertEqual(set(self.labels), set(en["spdef_labels"]["labels"]))
        for key, lab in self.labels.items():
            self.assertEqual(lab["jp"], en["spdef_labels"]["labels"][key]["jp"])
            for edition in ("zh", "zh-hant"):
                self.assertTrue(lab[edition])
                self.assertFalse(any("ぁ" <= ch <= "ヺ" for ch in lab[edition]), lab)

    def test_characters_have_cells(self):
        cm = T.Charmap(REPO / "data/charmap.json")
        for lab in self.labels.values():
            for ch in lab["zh"]:
                self.assertIsNotNone(cm.slot_of(ch), f"{lab['zh']}: {ch}")

    def test_names_are_the_ability_names(self):
        ui = json.loads((REPO / "data/zh/ui.json").read_text(encoding="utf-8"))
        names = {a["zh"] for a in ui["abilities"]}
        for key in ("3", "7", "8", "9", "10", "11", "12", "13", "14", "16", "17"):
            self.assertIn(self.labels[key]["zh"], names)


if __name__ == "__main__":
    unittest.main()

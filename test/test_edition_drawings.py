"""The Traditional drawings (data/zh-hant/_drawings/image_text.json) follow the Simplified specs."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import edition as E  # noqa: E402

LISTS = {"obj_labels": ("glyphs", "labels"), "sprite_labels": ("labels",),
         "italic_titles": ("titles",), "pack_menu_labels": ("labels",)}


class EditionDrawingsTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(E.DRAWINGS.read_text(encoding="utf-8"))
        self.specs = {s: json.loads((REPO / "data/zh" / f"{s}.json").read_text(encoding="utf-8"))["files"]
                      for s in LISTS}

    def entries(self, spec, name):
        return next(self.specs[spec][name][k] for k in LISTS[spec] if k in self.specs[spec][name])

    def test_every_listed_file_follows_its_spec(self):
        for spec in LISTS:
            for name in self.doc[spec]:
                with self.subTest(spec=spec, name=name):
                    E.for_edition(spec, name, self.entries(spec, name), "zh-hant")

    def test_no_font_is_needed(self):
        for name in self.specs["italic_titles"]:
            if not E.same_drawing(name, "zh-hant"):
                for t in E.for_edition("italic_titles", name, self.entries("italic_titles", name), "zh-hant"):
                    self.assertIn("coverage", t, f"{name} {t['jp']}")
        for name in self.specs["obj_labels"]:
            if not E.same_drawing(name, "zh-hant"):
                for g in E.for_edition("obj_labels", name, self.entries("obj_labels", name), "zh-hant"):
                    self.assertTrue("mask" in g or g.get("source") in ("atlas", "art"), f"{name} {g['jp']}")

    def test_simplified_is_untouched(self):
        for spec in LISTS:
            for name in self.specs[spec]:
                e = self.entries(spec, name) if any(k in self.specs[spec][name] for k in LISTS[spec]) else []
                self.assertIs(E.for_edition(spec, name, e, "zh"), e)


if __name__ == "__main__":
    unittest.main()

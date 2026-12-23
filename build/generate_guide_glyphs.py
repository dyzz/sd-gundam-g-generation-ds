#!/usr/bin/env python3
"""Regenerate data/font/guide_glyphs.json: the characters of the in-game guide (data/zh/guide.json, stage titles)
that the dialogue atlas of this edition has no cell for, drawn from the same font in the same way.

The guide takes its glyphs along in guide.bin (utils/guide.py), so such a character costs no atlas cell.
A Traditional build runs this in its clone, on its own text and atlas.

    python build/generate_guide_glyphs.py --fusion fusion-pixel-12px-proportional-zh_hans.ttf --jp <JP ROM>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "build")]

from gamehanfont import GameHanFont, is_hanzi  # noqa: E402
from utils import guide  # noqa: E402
from utils.font_atlas import shadowed_cell  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fusion", required=True, type=Path)
    ap.add_argument("--jp", required=True, type=Path, help="the JP ROM")
    args = ap.parse_args()
    import ndspy.rom

    data = REPO / "data"
    out = data / guide.GLYPHS
    out.unlink(missing_ok=True)
    han, own, pen = guide.HanFont(data), {}, GameHanFont(None, args.fusion)

    class Font(guide.HanFont):
        """draws what the atlas has not"""
        def glyph(self, ch: str):
            if not self.has(ch):
                if is_hanzi(ch):
                    cell = pen.cell(ch)
                else:                       # a sign: the last row and column are the shadow's
                    rows = pen._fusion_rows(ch, -3)
                    cell = shadowed_cell([r[:11] + "." for r in rows[:11]] + ["." * 12])
                self.own[ch] = own[ch] = cell
            return super().glyph(ch)

    jp = bytes(ndspy.rom.NintendoDSRom.fromFile(str(args.jp)).arm9)
    doc = json.loads((data / guide.SOURCE).read_text(encoding="utf-8"))
    font = Font(data)
    font.slots, font.atlas = han.slots, han.atlas
    guide.build(doc, guide.zh_titles(data, jp), font, b"", b"")
    out.write_text(json.dumps({
        "_about": "in-game guide characters without an atlas cell (build/generate_guide_glyphs.py): Fusion Pixel 12px "
                  "(OFL-1.1) in the atlas grammar, 36 bytes each",
        "cells": {c: own[c].hex() for c in sorted(own)}}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(own)} guide glyphs drawn: {''.join(sorted(own))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

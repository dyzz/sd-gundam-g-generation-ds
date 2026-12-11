#!/usr/bin/env python3
"""build/regenerate_gamehanfont_atlas.py for the Traditional build, without GameHanFont.

Every hanzi cell comes from Fusion Pixel 12px zh_hans (GameHanFont's hanzi are Fusion
Pixel's; build/zh_hant/make_font.py checks that this reproduces every Simplified cell).
Afterwards the one-byte cells of the hanzi named by ``--one-byte`` are redrawn in their
own form (the Traditional code table names 來 體 國 當 there, data/zh-hant/_font).
Run from a checkout whose data/ is the Traditional tree (build/zh_hant/build_rom.py).

    python build/zh_hant/fusion_atlas.py --fusion FP.ttf --base-atlas BASE.bin --jp JP.nds \
        [--one-byte 來體國當]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))

import regenerate_gamehanfont_atlas as R  # noqa: E402
from make_font import fusion_font  # noqa: E402
from utils.font_atlas import CELL_BYTES  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fusion", required=True, type=Path)
    ap.add_argument("--base-atlas", required=True, type=Path)
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--one-byte", default="")
    args = ap.parse_args()
    font = fusion_font(args.fusion)
    out = R.compose(font, R.baseline_atlas(args.base_atlas), R.jp_atlas(args.jp))
    atlas = bytearray(out["data/font/atlas12.bin"])
    one_byte = json.loads(R.CHARMAP_PATH.read_text(encoding="utf-8"))["one_byte"]
    for ch in args.one_byte:
        code = one_byte[ch]
        atlas[code * CELL_BYTES:(code + 1) * CELL_BYTES] = font.cell(ch)
    (R.REPO / "data/font/atlas12.bin").write_bytes(bytes(atlas))
    (R.REPO / "data/font/gamehanfont_cells.json").write_bytes(out["data/font/gamehanfont_cells.json"])
    print("atlas:", json.loads(out["data/font/gamehanfont_cells.json"])["counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

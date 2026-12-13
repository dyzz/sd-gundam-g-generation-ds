#!/usr/bin/env python3
"""Redraw the Simplified labels of 478.bin (the in-combat force-HUD faction table) in Traditional.

The Simplified build draws 战舰 / 我军 / 敌军 from its 12 px atlas cells (data/zh/files/graphics/
478.json); 友 keeps the JP drawing and MS is the English pixel face. This script runs inside the
Traditional clone once its atlas is final (build_rom.py pass 2): it starts from the JP bytes with
the clone's 478.json applied, clears the ink and shadow pixels of each Simplified glyph, draws the
Traditional cell from the clone's atlas at the same place (header without shadow, faction rows
with the cell's own 1 px shadow, as in the Simplified drawing), re-encodes the canvas into the
file's 55 tiles and stores the whole byte difference back in the clone's 478.json.

    python build/zh_hant/make_force_hud.py --jp jp.nds
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import battle_labels as BL  # noqa: E402
import generate_ms_header as MS  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils import text_codec as T  # noqa: E402
from utils.rom import load_rom  # noqa: E402

NAME = "478.bin"
DOC = REPO / "data" / "zh" / "files" / "graphics" / "478.json"
# (Simplified glyph, Traditional glyph, x, y, shadow): the Simplified cells' places in 478
GLYPHS = (("战", "戰", 173, 51, False), ("舰", "艦", 185, 51, False),
          ("我", "我", 144, 67, True), ("军", "軍", 155, 67, True),
          ("军", "軍", 155, 83, True),
          ("敌", "敵", 143, 99, True), ("军", "軍", 155, 99, True))
FACE, INK, SHADOW = 3, 15, 2
NOTE = (" Traditional builds redraw 戰艦 / 我軍 / 友軍 / 敵軍 from their own atlas cells at the same "
        "places (build/zh_hant/make_force_hud.py, run by build_rom.py).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))
    jp = bytes(rom.files[rom.filenames.idOf(NAME)])
    table = json.loads(DOC.read_text(encoding="utf-8"))
    cur = bytearray(jp)
    for reg in table["regions"]:
        o = int(reg["offset"], 16)
        cur[o:o + reg["size"]] = bytes.fromhex(reg["zh_hex"])
    canvas, _ = SG.decode_index_canvas(bytes(cur))
    atlas = (REPO / "data" / "font" / "atlas12.bin").read_bytes()
    cm = T.Charmap(REPO / "data" / "charmap.json")
    for _, _, x0, y0, _ in GLYPHS:                       # clear every box first: boxes touch
        for y in range(y0, y0 + 12):
            for x in range(x0, x0 + 12):
                if canvas[y][x] in (INK, SHADOW):
                    canvas[y][x] = FACE
    for simp, trad, x0, y0, shadow in GLYPHS:
        cell = SG.atlas_cell(atlas, cm.slot_of(trad))
        for y, row in enumerate(cell):
            for x, v in enumerate(row):
                if v == 1:
                    canvas[y0 + y][x0 + x] = INK
                elif v == 2 and shadow:
                    canvas[y0 + y][x0 + x] = SHADOW
    zh = BL._retile(bytes(cur), canvas)
    if NOTE not in table["what"]:
        table["what"] += NOTE
    table["regions"] = MS._tile_regions(jp, zh)
    DOC.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{DOC.relative_to(REPO)}: {len(table['regions'])} region(s), "
          f"{sum(r['size'] for r in table['regions'])} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

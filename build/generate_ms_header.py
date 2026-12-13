#!/usr/bin/env python3
"""Redraw the ＭＳ column header of 478.bin (the in-combat force-HUD faction table) in Latin.

The JP header is two wide hand-drawn letters, "Ｍ Ｓ"; the Simplified build kept them. Owner
ruling 2026-12-13: draw it as "MS" in the English build's 12 px pixel face (MuzaiPixel, OFL),
in the JP colours (fill 15, 1 px shadow 2 right / below / diagonal), centred in the header
cell like 战舰. The rest of the committed Simplified repaint is kept: the script starts from
the JP bytes with data/zh/files/graphics/478.json applied, clears only the header cell's face,
re-encodes the canvas into the file's own tiles (the header shares plain-face tiles with other
cells; build/en/battle_labels._retile) and stores the whole byte difference back in 478.json.

    python build/generate_ms_header.py --jp jp.nds --font MZPXorig.ttf
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import battle_labels as BL  # noqa: E402
import generate_icon_glyphs as icons  # noqa: E402
import obj_text as OT  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils.rom import load_rom  # noqa: E402

NAME = "478.bin"
OUT = REPO / "data" / "zh" / "files" / "graphics" / "478.json"
CELL = (203, 50, 234, 64)       # the header cell's face (x0, y0, x1, y1), index 3
TOP, FACE, FILL, SHADOW = 52, 3, 15, 2
NOTE = (" The ＭＳ header is redrawn as MS in the English 12 px pixel face, fill 15 with a 1 px "
        "shadow 2 (build/generate_ms_header.py).")


def _tile_regions(jp: bytes, zh: bytes) -> list[dict]:
    """the byte difference as regions; in the tile block every changed 8x8 tile is stored whole
    (test_force_hud_battleship_has_no_drop_shadow reads tiles out of single regions)"""
    gfx = int.from_bytes(jp[8:10], "little")          # header: gfx offset u16 at 8 (0x610)
    spans = []
    for r in icons._regions(jp, zh):
        a, b = int(r["offset"], 16), int(r["offset"], 16) + r["size"]
        if b > gfx:                                    # widen to whole tiles
            if a >= gfx:
                a = gfx + (a - gfx) // 32 * 32
            b = gfx + -(-(b - gfx) // 32) * 32
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    return [{"offset": hex(a), "size": b - a, "jp_hex": jp[a:b].hex(), "zh_hex": zh[a:b].hex()}
            for a, b in spans]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--font", required=True, type=Path, help="MuzaiPixel (MZPXorig.ttf)")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))
    jp = bytes(rom.files[rom.filenames.idOf(NAME)])
    table = json.loads(OUT.read_text(encoding="utf-8"))
    cur = bytearray(jp)
    for reg in table["regions"]:
        o = int(reg["offset"], 16)
        cur[o:o + reg["size"]] = bytes.fromhex(reg["zh_hex"])
    canvas, _ = SG.decode_index_canvas(bytes(cur))
    x0, y0, x1, y1 = CELL
    for y in range(y0, y1):
        for x in range(x0, x1):
            canvas[y][x] = FACE
    rows = [[c == "#" for c in r] for r in OT.word_mask("MS", str(args.font), 12, x1 - x0 - 1, pixel=True)]
    w = len(rows[0]) + 1
    left = x0 + (x1 - x0 - w) // 2
    px = {}
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            if v:
                px[(left + x, TOP + y)] = FILL
    for (x, y) in [k for k, v in px.items() if v == FILL]:
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            px.setdefault((x + dx, y + dy), SHADOW)
    for (x, y), v in px.items():
        if not (x0 <= x < x1 and y0 <= y < y1):
            raise SystemExit(f"MS pixel ({x},{y}) leaves the header cell")
        canvas[y][x] = v
    zh = BL._retile(bytes(cur), canvas)   # the header shares plain-face tiles with other cells
    if NOTE not in table["what"]:
        table["what"] += NOTE
    table["regions"] = _tile_regions(jp, zh)
    OUT.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(REPO)}: {len(table['regions'])} region(s), "
          f"{sum(r['size'] for r in table['regions'])} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

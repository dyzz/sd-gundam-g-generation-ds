#!/usr/bin/env python3
"""Regenerate 4d5.bin, the event-EXP pop-up label (イベントEXP → 剧情EXP).

EvCmd_AddEventExp (script 14:C6) shows effect 0x65, a number pop-up whose
frame is 4d5.bin (Efx_HandleNumber).  The bank has two drawings, every other
cell is one of them under another palette:

* cell 0 (96x16, tiles 0-23): an italic gradient — fill 3/4/5/6/7 from top to
  bottom, outline 15 on the top rows and 7/6 below, dark 2 on the right and
  bottom edges of the strokes;
* cell 16 (104x24, tiles 24-61): the enlarged flash — fill 15, outline 7/6/5
  from top to bottom.

Noto at 14 px cannot hold 剧/情's many horizontal strokes with an outline between
them, so the two characters are the committed 12x12 runtime-atlas cells,
doubled horizontally and stretched to 14 rows by repeating their sparsest
rows (cell 16: doubled both ways), upright (owner rulings 2026-12-11:
事件 → 剧情, not italic, taller).  Per row, fill and outline come from the JP
drawing's untouched EXP letters.  The kana area left of EXP is cleared and
the glyphs sit right-aligned against EXP.  Tiles are written through the
cells' own tile map (never the OAM structure); the byte difference goes to
data/zh/files/graphics/4d5.json.

A Traditional build runs this inside its clone with --edition zh-hant (劇情, from its own atlas).

    python build/generate_event_exp_label.py --jp jp.nds [--edition zh] [--preview sheet.png]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as icons  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import font_atlas, static_graphics  # noqa: E402
from utils.edition import EDITIONS  # noqa: E402
from utils.obj_bank import ObjBank, set_pixel  # noqa: E402
from utils.rom import load_rom  # noqa: E402

NAME = "4d5.bin"
TEXT = {"zh": "剧情", "zh-hant": "劇情"}
OUT = REPO / "data" / "zh" / "files" / "graphics" / "4d5.json"
# per drawing: cell, first EXP column (cell coordinates), glyph rows, scale,
# gap between the two glyphs, the dark edge index (None: no shading)
DRAWINGS = (
    {"cell": 0, "exp_x": 62, "rows": (1, 15), "sx": 2, "sy": 1, "height": 14, "gap": 3, "shade": 2},
    {"cell": 16, "exp_x": 68, "rows": (1, 23), "sx": 2, "sy": 2, "gap": 4, "shade": None},
)
# Cells 16 and 19 (the enlarged drawing) show tile 24 twice: slot 0 (top-left
# corner, blank) and slot 28 (x 16-23, y 16-23, inside 事).  The bank has no
# spare tile, so slot 0 is pointed at the blank tile 0: the run list
# [8018 001c][0018][8034 000a] + the cell's alignment pad becomes
# [0000][8019 001b][0018][8034 000a], still 39 tiles
# (SpriteS_CopyTilesBoundary: a bare code t copies tile t).
SLOT_RUNS = {16: ("1880 1c00 1800 3480 0a00", "0000 1980 1b00 1800 3480 0a00"),
             19: ("1880 1c00 1800 3480 0a00", "0000 1980 1b00 1800 3480 0a00")}


def atlas_glyph(atlas: bytes, slots: dict[str, int], ch: str) -> list[list[bool]]:
    rows = [[v == 1 for v in row] for row in static_graphics.atlas_cell(atlas, slots[ch])]
    while not any(rows[-1]):
        rows.pop()
    while not any(rows[0]):
        rows.pop(0)
    while not any(r[-1] for r in rows):
        rows = [r[:-1] for r in rows]
    while not any(r[0] for r in rows):
        rows = [r[1:] for r in rows]
    return rows


def stretched(g: list[list[bool]], height: int) -> list[list[bool]]:
    """Grow a glyph to ``height`` rows by repeating its sparsest rows (the ones
    that are mostly vertical strokes), so horizontal strokes stay one pixel
    and the strokes keep a clear row between them."""
    extra = height - len(g)
    if extra <= 0:
        return g
    order = sorted(range(1, len(g) - 1), key=lambda y: (sum(g[y]), abs(y - len(g) // 2)))
    pick = set(order[:extra])
    out = []
    for y, row in enumerate(g):
        out.append(row)
        if y in pick:
            out.append(list(row))
    return out


def scaled(g: list[list[bool]], sx: int, sy: int) -> list[list[bool]]:
    h = len(g) * sy
    out = [[False] * (len(g[0]) * sx) for _ in range(h)]
    for y in range(h):
        for x, v in enumerate(g[y // sy]):
            if v:
                for k in range(sx):
                    out[y][x * sx + k] = True
    return out


def row_style(image, x0: int) -> dict[int, tuple[int | None, int | None]]:
    """Per row of the EXP letters: (outline, fill).  Outline: the most common
    index at a run's ends; fill: the most common interior index other than the
    dark edge 2 (or the outline itself when the row has nothing else)."""
    out = {}
    for y, row in enumerate(image):
        seg = row[x0:]
        edges, inner = Counter(), Counter()
        for x, v in enumerate(seg):
            if not v:
                continue
            if x == 0 or not seg[x - 1] or x == len(seg) - 1 or not seg[x + 1]:
                edges[v] += 1
            elif v != 2:
                inner[v] += 1
        ol = edges.most_common(1)[0][0] if edges else None
        fills = [v for v, _ in inner.most_common() if v != ol]
        out[y] = (ol, fills[0] if fills else (inner.most_common(1)[0][0] if inner else None))
    return out


def nearest(style: dict, y: int, k: int) -> int:
    for d in range(len(style)):
        for yy in (y - d, y + d):
            if yy in style and style[yy][k] is not None:
                return style[yy][k]
    raise ValueError("no style")


def cell_offsets(data: bytes) -> list[int]:
    a = 0x14 + struct.unpack_from("<I", data, 0x14)[0]
    tab = a + 0x18
    return [tab + 4 * k + struct.unpack_from("<I", data, tab + 4 * k)[0]
            for k in range(struct.unpack_from("<H", data, a + 4)[0])]


def split_shared_corner(data: bytearray) -> None:
    cells = cell_offsets(bytes(data))
    for k, (old, new) in SLOT_RUNS.items():
        c = cells[k]
        runs = c + struct.unpack_from("<H", data, c + 10)[0]
        old_b, new_b = bytes.fromhex(old.replace(" ", "")), bytes.fromhex(new.replace(" ", ""))
        if bytes(data[runs:runs + len(old_b)]) != old_b or runs + len(new_b) > cells[k + 1]:
            raise ValueError(f"cell {k}: unexpected slot runs at {runs:#x}")
        data[runs:runs + len(new_b)] = new_b


def paint(bank: ObjBank, tiles: bytearray, d: dict, glyphs: list) -> int:
    cell = bank.anims[0][d["cell"]]
    full = bank.cell_box(cell)
    image, owner, _ = bank.compose(cell, full, bytes(tiles))
    H, W = len(image), len(image[0])
    style = row_style(image, d["exp_x"])
    shapes = [scaled(stretched(g, d.get("height", 0)), d["sx"], d["sy"]) for g in glyphs]
    y0, y1 = d["rows"]
    right = d["exp_x"] - 3  # one outline column each side of the gap
    total = sum(len(s[0]) for s in shapes) + d["gap"] * (len(shapes) - 1)
    x = right - total + 1
    if x < 1:
        raise ValueError(f"cell {d['cell']}: glyphs need {total} px, {right} available")
    M = [[False] * W for _ in range(H)]
    for s in shapes:
        top = y0 + ((y1 - y0) - len(s)) // 2
        if top < 1 or top + len(s) > H - 1:
            raise ValueError(f"cell {d['cell']}: glyph rows leave the drawing")
        for yy, row in enumerate(s):
            for xx, v in enumerate(row):
                if v:
                    M[top + yy][x + xx] = True
        x += len(s[0]) + d["gap"]
    clear = d["exp_x"]  # columns left of EXP are the kana (ト's arm runs into E's outline column)
    written = 0
    for y in range(H):
        for xx in range(clear):
            if M[y][xx]:
                v = nearest(style, y, 1)
                if d["shade"] is not None and xx >= 2 and M[y][xx - 1] and M[y][xx - 2] \
                        and not M[y][xx + 1]:
                    v = d["shade"]
            elif any(0 <= y + dy < H and 0 <= xx + dx < W and M[y + dy][xx + dx]
                     for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                v = nearest(style, y, 0)
            else:
                v = 0
            o = owner[y][xx]
            if o is None:
                if v:
                    raise ValueError(f"cell {d['cell']}: pixel ({xx},{y}) has no tile")
                continue
            set_pixel(tiles, bank.gfx_off, *o, v)
            written += 1
    return written


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--edition", choices=EDITIONS, default="zh")
    ap.add_argument("--preview", type=Path, help="write a JP/ZH sheet of every changed drawing here")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))
    jp = bytes(rom.files[rom.filenames.idOf(NAME)])
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    slots = PL.char_slots()
    glyphs = [atlas_glyph(atlas, slots, ch) for ch in TEXT[args.edition]]
    tiles = bytearray(jp)
    split_shared_corner(tiles)
    bank = ObjBank(bytes(tiles))
    used = []
    for d in DRAWINGS:
        cell = bank.anims[0][d["cell"]]
        mine = {t for o in cell.oams for t in cell.slots[o.slot:o.slot + o.w * o.h // 64]} - {0}
        if any(mine & u for u in used):
            raise ValueError(f"cell {d['cell']} shares tiles with another redrawn cell")
        used.append(mine)
        print(f"  {NAME} cell {d['cell']}: {paint(bank, tiles, d, glyphs)} pixels")
    zh = bytes(tiles)
    table = {
        "file": NAME,
        "what": "Event-EXP pop-up label (effect 0x65, Efx_HandleNumber): イベントEXP → 剧情EXP; "
                "剧情 is the 12x12 runtime-atlas cells widened, upright, in the JP drawing's "
                "per-row colours. Generated by build/generate_event_exp_label.py.",
        "format": "graphics",
        "regions": icons._regions(jp, zh),
    }
    OUT.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(REPO)}: {len(table['regions'])} region(s), "
          f"{sum(r['size'] for r in table['regions'])} bytes")
    if args.preview:
        from PIL import Image
        sheets = []
        for d in DRAWINGS:
            cell = bank.anims[0][d["cell"]]
            box = bank.cell_box(cell)
            for data in (jp, zh):
                img, _, banks = bank.compose(cell, box, data)
                im = Image.new("RGB", (len(img[0]), len(img)), (24, 24, 64))
                for y, row in enumerate(img):
                    for x, v in enumerate(row):
                        if v:
                            im.putpixel((x, y), bank.color(banks[y][x], v))
                sheets.append(im)
        w = max(i.width for i in sheets)
        sheet = Image.new("RGB", (w, sum(i.height + 4 for i in sheets)), "white")
        y = 0
        for im in sheets:
            sheet.paste(im, (0, y))
            y += im.height + 4
        sheet.resize((sheet.width * 4, sheet.height * 4), Image.NEAREST).save(args.preview)
    return 0


if __name__ == "__main__":
    sys.exit(main())

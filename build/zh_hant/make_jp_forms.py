#!/usr/bin/env python3
"""Redraw the JP-drawn characters whose form is also the Simplified one, but not the Traditional:
the 数 / 号 of the profile index tabs (43a: 英數, 記號) and the 万 of the in-combat terrain legend
(48a: 萬).

The Simplified generators leave these alone, so this script starts from the clone's committed
table and changes only those characters, with the cells of the clone's final atlas.
build_rom.py runs it in pass 2, after generate_italic_titles.py. (条 of the objective titles, 装 of
the status markers and the 万 icons are handled by the Simplified generators' --edition zh-hant,
see utils/edition.py and generate_icon_glyphs.HANT_GLYPHS.)

    python build/zh_hant/make_jp_forms.py --jp jp.nds
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as icons  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import font_atlas  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils.obj_bank import ObjBank, _cells, set_pixel  # noqa: E402
from utils.rom import load_rom  # noqa: E402

TABLES = REPO / "data" / "zh" / "files" / "graphics"
# 43a index tabs: left edges of the three columns, tops of the four rows; face 32 x 14
TAB_COLUMNS, TAB_ROWS, TAB_SIZE = (4, 39, 75), (32, 56, 80, 104), (32, 14)
TAB_INK = {0xF, 0x3}
TABS = ((2, 2, "數"), (2, 3, "號"))       # (column, row, second character)
TAB_GLYPH = (17, 2)                        # its place on the tab, one pixel right of the cleared box
WAN_TILES = (0, 1, 2, 3)                   # the 16 x 16 sprite of 万 in 48a, shown once
WAN_AT = (2, 2)


def current(jp: bytes, table: dict) -> bytearray:
    out = bytearray(jp)
    for r in table["regions"]:
        o = int(r["offset"], 16)
        out[o:o + r["size"]] = bytes.fromhex(r["zh_hex"])
    return out


def tabs(jp: bytes, cur: bytes, cell) -> bytes:
    canvas, mapping = SG.decode_index_canvas(cur)
    w, h = TAB_SIZE
    faces = [[row[x:x + w] for row in canvas[y:y + h]] for x in TAB_COLUMNS for y in TAB_ROWS]
    gx, gy = TAB_GLYPH
    for col, row, ch in TABS:
        x0, y0 = TAB_COLUMNS[col], TAB_ROWS[row]
        for y in range(gy, h - 1):
            for x in range(gx - 1, gx + 12):
                if canvas[y0 + y][x0 + x] in TAB_INK:       # the face every other tab shows there
                    # (行 covers some pixels on every tab: then the nearest face pixel of the row)
                    near = next(xs for d in range(w) if (xs := [
                        f[y][xx] for xx in {x - d, x + d} if 0 <= xx < w
                        for f in faces if f[y][xx] not in TAB_INK]))
                    canvas[y0 + y][x0 + x] = Counter(near).most_common(1)[0][0]
        for y, line in enumerate(cell(ch)):
            for x, v in enumerate(line):
                if v:
                    canvas[y0 + gy + y][x0 + gx + x] = 0xF if v == 1 else 0x3
    return SG.repack_canvas(jp, canvas, mapping, where="43a.bin")


def legend(cur: bytes, cell) -> bytes:
    bank = ObjBank(cur)
    users = Counter(t for _, _, slots in _cells(cur, bank) for t, _ in slots)
    if any(users[t] != 1 for t in WAN_TILES):
        raise SystemExit("48a: the tiles of 万 are shared")
    out = bytearray(cur)
    glyph = cell("萬")
    for y in range(16):
        for x in range(16):
            gx, gy = x - WAN_AT[0], y - WAN_AT[1]
            v = glyph[gy][gx] if 0 <= gx < 12 and 0 <= gy < 12 else 0
            set_pixel(out, bank.gfx_off, WAN_TILES[y // 8 * 2 + x // 8], y % 8, x % 8,
                      {0: 0, 1: 0xF}.get(v, 2))
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))
    atlas, slots = font_atlas.load_effective_atlas(REPO / "data"), PL.char_slots()

    def cell(ch: str):
        return SG.atlas_cell(atlas, slots[ch])

    for name, what in (("43a", "the index tabs 英數 / 記號"), ("48a", "the terrain badge 萬")):
        path = TABLES / f"{name}.json"
        table = json.loads(path.read_text(encoding="utf-8"))
        jp = bytes(rom.files[rom.filenames.idOf(f"{name}.bin")])
        cur = bytes(current(jp, table))
        new = tabs(jp, cur, cell) if name == "43a" else legend(cur, cell)
        table["what"] += f" Traditional builds also draw {what} (build/zh_hant/make_jp_forms.py)."
        table["regions"] = icons._regions(jp, new)
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {what}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

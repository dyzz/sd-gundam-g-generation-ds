#!/usr/bin/env python3
"""Regenerate the hand-drawn BackStage icon glyph tables (raw ``graphics`` format).

The weapon-row and ID-badge icons of the BackStage screens are 8px outlined
glyphs (stroke 0xE, outline 0xA) baked into tile resources, not text.  The
JP forms 実 / 単 / 間 are redrawn here in Simplified Chinese (实 / 单 / 间),
and the 場 of the profile pages' 登場作品 caption (a drop-shadow face) as 场;
命 弾 射 全 近 回 待 攻 防 他 万 避 keep their pixels (弾 and 弹 are the same
pixels at this size: a three-pixel 単 body under two dots).

Every glyph is a stroke mask.  Each target resource is searched for the JP
mask (its one-pixel ring must hold no stroke, so a mask never matches part of
a larger glyph); the box is replaced by the ZH mask and the outline in the box
and its ring is recomputed as the 8-neighbour dilation of the strokes.  The
canvas is then written back into the existing tiles in place (no screen-map
change); a tile shared with an unchanged cell, or two cells asking one tile
for different pixels, is an error.  The result must re-decode to exactly the
edited canvas.

The captain badge 艦長 (388 ship-info panel, 380 assign page, 45b status-page
class badges) is redrawn 舰长 from Fusion Pixel 12px bitmaps (KANCHO_ROWS). 380
also carries a copy of the 戦闘 / マップ badges whose translated forms exist in
38d (战斗 / 地图); that block is copied from the rebuilt 38d canvas.

A Traditional build runs this inside its clone with --edition zh-hant: 実 / 単 become 實 / 單
(HANT_GLYPHS), 間, 場 and the 艦長 badge keep the JP drawing, and 380's badges come from the
clone's own 38d (戰鬥 / 地圖).

    python build/generate_icon_glyphs.py --jp jp.nds [--edition zh]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import static_graphics as SG  # noqa: E402
from utils.data_files import build_data_file  # noqa: E402
from utils.edition import EDITIONS  # noqa: E402
from utils.rom import load_rom  # noqa: E402

OUT_DIR = REPO / "data" / "zh" / "files" / "graphics"
STROKE_OFF = (0x0, 0xA, 0xD)  # transparent, outline, inner dark shade
OUTLINE = 0xA
STROKE = 0xE


def _mask(text: str) -> tuple[tuple[bool, ...], ...]:
    rows = [r.strip() for r in text.strip().splitlines()]
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ValueError(f"ragged mask:\n{text}")
    return tuple(tuple(c == "#" for c in r) for r in rows)


# (JP mask, ZH mask).  Small glyphs live on rows 3..13 of an 8x16 cell.
GLYPHS = {
    "実→实": (_mask("""
        ..#..
        #####
        #.#.#
        .###.
        ..#..
        .###.
        ..#..
        #####
        ..#..
        .#.#.
        #...#
    """), _mask("""
        ..#..
        #####
        #...#
        .#.#.
        ...#.
        .#.#.
        #####
        ..#..
        ..##.
        .#..#
        #...#
    """)),
    "単→单": (_mask("""
        #.#.#
        #.#.#
        .....
        #####
        #.#.#
        #####
        #.#.#
        #####
        ..#..
        #####
        ..#..
    """), _mask("""
        #...#
        .#.#.
        .....
        #####
        #.#.#
        #####
        #.#.#
        #####
        ..#..
        #####
        ..#..
    """)),
    "間→间": (_mask("""
        ##..##
        #....#
        #....#
        ##..##
        #....#
        #....#
        #.##.#
        #.#..#
        #.##.#
        #.#..#
        #.##.#
    """), _mask("""
        #.####
        .#...#
        #....#
        #.##.#
        #.#..#
        #.##.#
        #.#..#
        #.##.#
        #....#
        #....#
        #...##
    """)),
    "間→间 (16px)": (_mask("""
        #####.#####
        #...#.#...#
        #####.#####
        #...#.#...#
        #####.#####
        #.........#
        #..#####..#
        #..#...#..#
        #..#####..#
        #..#...#..#
        #..#####.##
    """), _mask("""
        .#.........
        ..#.#######
        #.........#
        #.........#
        #..#####..#
        #..#...#..#
        #..#####..#
        #..#...#..#
        #..#####..#
        #.........#
        #........##
    """)),
    # 登場作品 caption of the profile pages: a 9px face, stroke 8 with a
    # drop shadow (index 2), not the outlined icon style.  土 is kept.
    "場→场 (caption)": (_mask("""
        .#..#####.
        .#..#...#.
        .#..#####.
        ###.#...#.
        .#.#######
        .#...#....
        .#..######
        .#.#.#.#.#
        #...#..#.#
        ...#..#..#
        .....#..#.
    """), _mask("""
        .#.######.
        .#.....#..
        .#....#...
        ###..#....
        .#.#######
        .#...#.#.#
        .#..#..#.#
        .#....#..#
        #....#...#
        ...##....#
        .......##.
    """)),
}

# The Traditional editions: 間 and 場 keep the JP drawing, 実 and 単 become 實 and 單, and the
# 万 badge, which the Simplified edition keeps, becomes 萬 (the 12x12 atlas glyph).
_WAN = """
        ...#...#...
        ###########
        ...#...#...
        .#########.
        .#...#...#.
        .#########.
        .#...#...#.
        ###########
        #....#.#..#
        #.#######.#
        #........##
"""
HANT_GLYPHS = {
    "実→实": (GLYPHS["実→实"][0], _mask("""
        ..#..
        #####
        #...#
        .###.
        #####
        .###.
        .#.#.
        .###.
        .#.#.
        .###.
        #...#
    """)),
    "単→单": (GLYPHS["単→单"][0], _mask("""
        ##.##
        ##.##
        .....
        #####
        #.#.#
        #####
        #.#.#
        #####
        ..#..
        #####
        ..#..
    """)),
    "万→萬 (16px)": (_mask("""
        ###########
        ....#......
        ....#......
        ....#......
        ....######.
        ....#....#.
        ...#.....#.
        ...#.....#.
        ..#......#.
        .#.....##..
        ...........
    """), _mask(_WAN)),
    "万→萬 (16px b)": (_mask("""
        ###########
        ....#......
        ....#......
        ....#......
        ....######.
        ....#....#.
        ...#.....#.
        ...#.....#.
        ...#.....#.
        ..#......#.
        .#.....##..
    """), _mask(_WAN)),
}
# resource -> the Traditional editions' further glyphs and their match counts
HANT_EXTRA = {"380": {"万→萬 (16px)": 1}, "421": {"万→萬 (16px)": 1}, "496": {"万→萬 (16px)": 1},
              "474": {"万→萬 (16px b)": 1}, "215.bin": {"万→萬 (16px b)": 2},
              "488.bin": {"万→萬 (16px b)": 1}}


def glyphs(edition: str) -> dict:
    return HANT_GLYPHS if edition == "zh-hant" else GLYPHS


# Glyph styles: which pixels are strokes and how the edge is recomputed.
# "outline": stroke 0xE, outline 0xA = 8-neighbour dilation (0xD is a
# non-stroke inner shade).  "drop": stroke 8, shadow 2 right / below /
# below-right of a stroke.
STYLES = {
    "outline": {"stroke": STROKE, "off": STROKE_OFF},
    "drop": {"stroke": 0x8, "shadow": 0x2},
}
GLYPH_STYLE = {"場→场 (caption)": "drop"}

# resource -> (description, {glyph key: expected match count})
TARGETS = {
    "37c": ("Assign-page weapon rows (BG tiles): the 実 (physical-ammo) icon "
            "redrawn 实.", {"実→实": 1}),
    "385": ("Weapon-row template (BG tiles; sibling of 37c): the 実 icon redrawn 实.",
            {"実→实": 1}),
    "380": ("Assign-page icon sheet (BG tiles): 実/単/間 icons redrawn 实/单/间, "
            "the 16px 間 badge 间, the 艦長 badge redrawn 舰长 (Fusion Pixel 12px) and "
            "the 戦闘 / マップ badges copied from the translated 38d (战斗/地图).",
            {"実→实": 1, "単→单": 1, "間→间": 1, "間→间 (16px)": 1}),
    "45b": ("Status-page class badges (BG tiles; SubDetail_Init loads it at 0x20,0x18 and "
            "the pilot page copies the class row from 0x28,0x18 + 2 * class): the 艦長 badge "
            "redrawn 舰长 (Fusion Pixel 12px).", {}),
    "388": ("Ship-info panel (BG tiles): the captain badge 艦長 redrawn 舰长 (Fusion Pixel 12px).",
            {}),
    "421": ("Unit-info icon sheet (BG tiles): 実/単/間 icons redrawn 实/单/间 and "
            "the 16px 間 badge 间.",
            {"実→实": 1, "単→单": 1, "間→间": 1, "間→间 (16px)": 1}),
    "496": ("Weapon-list icon sheet (BG tiles): 実/単/間 icons redrawn 实/单/间 and "
            "the 16px 間 badge 间.",
            {"実→实": 1, "単→单": 1, "間→间": 1, "間→间 (16px)": 1}),
    "474": ("In-battle weapon-type icons (BG tiles): 射単/近単 redrawn 射单/近单 and "
            "the 16px 間 badge 间.",
            {"単→单": 2, "間→间 (16px)": 1}),
    "49f": ("Weapon-type pairs 射単/射全/近単/近全 (BG tiles): 単 redrawn 单.",
            {"単→单": 2}),
    "43c": ("Character-profile page (BG tiles): the 登場作品 caption's 場 redrawn 场.",
            {"場→场 (caption)": 1}),
    "443": ("Unit-profile page (BG tiles): the 登場作品 caption's 場 redrawn 场.",
            {"場→场 (caption)": 1}),
}

# The captain badge 艦長 -> 舰长 in its three copies (388 ship-info panel, 380 assign page,
# 45b status-page class badges): the 28 x 11 inner glyph box (x, y) is redrawn from Fusion
# Pixel 12px (OFL-1.1, data/font/OFL-FusionPixel.txt) bitmaps, stroke 8 on the badge face 3.
# 45b's frame is one row taller, so its box starts a row higher.
KANCHO_ROWS = (
    "...#..#####.....#.....#.....",
    "..###.#...#.....#....#......",
    "..#.#.#...#.....#...#.......",
    "..###.#.#.#.....#.##........",
    "..#.#.#.#.#.....#...........",
    ".####.#.#.#...###########...",
    "..#.#.#.#.#.....#..#........",
    "..###.#.#.......#...#.......",
    "..#.#..#.#.#....#....#......",
    "..#.#.#..#.#....#.#...#.....",
    ".#.###...###....##.....##...",
)
KANCHO_BOXES = {"388": (66, 3), "380": (66, 35), "45b": (66, 34)}
KANCHO_FACE, KANCHO_STROKE = 0x3, 0x8

# 380 badge blocks (x, y, w, h) and the translated resource that holds the
# identical JP block.
BADGES = (("380", (96, 32, 64, 16), "38d"),)


def _is_stroke(v: int, style: str = "outline") -> bool:
    if style == "outline":
        return v not in STROKE_OFF
    return v == STYLES[style]["stroke"]


def find_mask(strokes, mask) -> list[tuple[int, int]]:
    """(x, y), row by row, of every exact copy of ``mask`` in the stroke map ``strokes`` (rows of
    truth values) whose one-pixel ring holds no stroke; outside the map there is none"""
    h, w, width = len(mask), len(mask[0]), len(strokes[0])
    if any(v not in (0, 1) for r in mask for v in r):
        return []
    blank = bytes(width + 2)
    rows = [blank, *(bytes([0, *map(bool, r), 0]) for r in strokes), blank]
    want = [bytes(w + 2), *(bytes([0, *map(bool, r), 0]) for r in mask), bytes(w + 2)]
    hits = []
    for y in range(len(strokes) - h + 1):
        x = rows[y + 1].find(want[1])
        while x >= 0:
            if all(rows[y + k][x:x + w + 2] == want[k] for k in range(h + 2)):
                hits.append((x, y))
            x = rows[y + 1].find(want[1], x + 1)
    return hits


def _find(canvas, mask, style: str = "outline"):
    return find_mask([[_is_stroke(v, style) for v in r] for r in canvas], mask)


def _replace(canvas, x, y, mask, style: str = "outline"):
    h, w = len(mask), len(mask[0])
    H, W = len(canvas), len(canvas[0])
    stroke = STYLES[style]["stroke"]
    for dy in range(h):
        for dx in range(w):
            canvas[y + dy][x + dx] = stroke if mask[dy][dx] else 0
    if style == "outline":
        edge, around = OUTLINE, [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    else:
        edge, around = STYLES[style]["shadow"], [(0, -1), (-1, 0), (-1, -1)]
    for yy in range(max(0, y - 1), min(H, y + h + 1)):
        for xx in range(max(0, x - 1), min(W, x + w + 1)):
            if _is_stroke(canvas[yy][xx], style):
                continue
            near = any(
                0 <= yy + a < H and 0 <= xx + b < W
                and _is_stroke(canvas[yy + a][xx + b], style)
                for a, b in around
            )
            if style == "drop" and not near and canvas[yy][xx] != edge:
                continue  # leave other art in the ring alone
            canvas[yy][xx] = edge if near else 0


def _write_back(data: bytes, canvas) -> bytes:
    """Write ``canvas`` into the existing tiles; the screen map is untouched."""
    jp_canvas, tm = SG.decode_index_canvas(data)
    buf = bytearray(data)
    want: dict[int, dict[tuple[int, int], int]] = {}
    for cell, entry in enumerate(tm.entries):
        tile = entry & 0x3FF
        hflip, vflip = bool(entry & 0x400), bool(entry & 0x800)
        cx, cy = cell % tm.width_tiles, cell // tm.width_tiles
        for y in range(8):
            for x in range(8):
                v = canvas[cy * 8 + y][cx * 8 + x]
                key = (7 - x if hflip else x, 7 - y if vflip else y)
                got = want.setdefault(tile, {}).setdefault(key, v)
                if got != v:
                    raise ValueError(f"tile {tile} is shared by cells that now differ")
    for tile, pixels in want.items():
        base = tm.gfx_offset + tile * 32
        for (x, y), v in pixels.items():
            i = base + y * 4 + x // 2
            buf[i] = (buf[i] & 0x0F) | (v << 4) if x & 1 else (buf[i] & 0xF0) | v
    out = bytes(buf)
    if SG.decode_index_canvas(out)[0] != canvas:
        raise AssertionError("in-place write does not reproduce the edited canvas")
    return out


def _regions(jp: bytes, zh: bytes):
    regions, i = [], 0
    while i < len(jp):
        if jp[i] == zh[i]:
            i += 1
            continue
        j = i
        while j < len(jp) and (jp[j] != zh[j] or zh[j:j + 4] != jp[j:j + 4]):
            j += 1
        regions.append({"offset": hex(i), "size": j - i,
                        "jp_hex": jp[i:j].hex(), "zh_hex": zh[i:j].hex()})
        i = j
    return regions


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--edition", choices=EDITIONS, default="zh")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))

    def jp_file(name: str) -> bytes:
        return bytes(rom.files[rom.filenames.idOf(name + ".bin")])

    for name, (what, expect) in TARGETS.items():
        jp = jp_file(name)
        canvas = [row[:] for row in SG.decode_index_canvas(jp)[0]]
        own = glyphs(args.edition)
        if args.edition == "zh-hant":
            expect = expect | HANT_EXTRA.get(name, {})
        for key, count in expect.items():
            if key not in own:
                continue        # this edition keeps the JP drawing
            old, new = own[key]
            style = GLYPH_STYLE.get(key, "outline")
            hits = _find(canvas, old, style)
            if len(hits) != count:
                raise SystemExit(f"{name}: {key} found {len(hits)}x, expected {count}: {hits}")
            for x, y in hits:
                _replace(canvas, x, y, new, style)
        if name in KANCHO_BOXES and args.edition == "zh":     # 艦長 is the Traditional form too
            kx, ky = KANCHO_BOXES[name]
            box = [row[kx:kx + 28] for row in canvas[ky:ky + 11]]
            if {v for row in box for v in row} != {KANCHO_FACE, KANCHO_STROKE}:
                raise SystemExit(f"{name}: the captain badge box at {kx},{ky} is not stroke-on-face")
            for r, line in enumerate(KANCHO_ROWS):
                canvas[ky + r][kx:kx + 28] = [KANCHO_STROKE if c == "#" else KANCHO_FACE for c in line]
        for target, (bx, by, bw, bh), source in BADGES:
            if target != name:
                continue
            src_jp = jp_file(source)
            src_canvas = SG.decode_index_canvas(src_jp)[0]
            zh_canvas = SG.decode_index_canvas(
                build_data_file(source + ".bin", src_jp, verify=False))[0]
            block = [row[bx:bx + bw] for row in canvas[by:by + bh]]
            spots = [
                (x, y)
                for y in range(len(src_canvas) - bh + 1)
                for x in range(len(src_canvas[0]) - bw + 1)
                if all(src_canvas[y + r][x:x + bw] == block[r] for r in range(bh))
            ]
            if len(spots) != 1:
                raise SystemExit(f"{name}: badge block {bx},{by} found {len(spots)}x in {source}")
            sx, sy = spots[0]
            for r in range(bh):
                canvas[by + r][bx:bx + bw] = zh_canvas[sy + r][sx:sx + bw]
        zh = _write_back(jp, canvas)
        table = {
            "file": name + ".bin",
            "what": what + " Generated by build/generate_icon_glyphs.py.",
            "format": "graphics",
            "regions": _regions(jp, zh),
        }
        path = OUT_DIR / f"{name}.json"
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {len(table['regions'])} region(s), "
              f"{sum(r['size'] for r in table['regions'])} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

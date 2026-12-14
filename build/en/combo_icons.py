"""English combined weapon-type icons: one 16 x 16 picture for shooting / melee and one / all.

The JP weapon rows show two 8 x 16 cells side by side: 射 (shooting) or 近 (melee), then 単
(one target) or 全 (all three). The English draws one picture over both cells, a pistol or a
sword with a small 1 or 3 at its lower right, so the pictogram can be larger than one cell.

The four pictures share their left cells (the pistol's and the sword's first 8 columns do not
depend on the digit), so an atlas needs six cells where the JP had four:

* the JP cells 射 全 近 単 become pistol-left, pistol-3-right, sword-left, sword-1-right, so the
  pairs the games copies for melee-one (近単) and shooting-all (射全) are already right;
* two new cells, pistol-1-right and sword-3-right, go into blank cells of the atlas (the resource
  grows by their tiles: every loader allocates tiles by the resource's own count, and each screen
  has room below its fixed text tiles), and the code that copies the right cell of shooting-one
  (射単) and melee-all (近全) is pointed at them (``CODE``).

Atlases: 496 (status page, BG3 rows 0x2C-0x30, StatusScr_DrawWeaponRow), 380 (sub BG at x 0x20:
the map unit panel MapSub15 and the BackStage unit info / assign panels), 421 (battle lower screen
row 0x18: the preview icons and the long-range team line). 37c / 385 hold a static 射全 pair
(panel templates) and get the shooting-all picture in place. The pre-battle weapon list (215) has
the four pairs as 24 x 16 parts already (the upper icons per member); its list rows copy those
parts too (``CODE``: the four branches each draw their own pair) and the single cells stay unused.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from utils import static_graphics as SG

OUTLINE = 0xA
INK = {"#": 0xE, "+": 0xD, "*": 0xC}
GLYPH = {0xA, 0xB, 0xC, 0xD, 0xE, 0xF}

DOC = Path(__file__).resolve().parents[2] / "data" / "en" / "icon_glyphs.json"


def _combos() -> dict[str, list[str]]:
    return json.loads(DOC.read_text(encoding="utf-8"))["combos"]


def picture(kind: str, n: int) -> list[list[int]]:
    """16 x 16 index rows of icon_glyphs.json combos["<kind> <n>"]: ink, its 8-neighbour outline"""
    key = f"{kind} {n}"
    rows = _combos()[key]
    if len(rows) != 16 or any(len(r) != 16 for r in rows):
        raise ValueError(f"combo {key}: not 16 rows of 16")
    bad = set("".join(rows)) - set(INK) - {"."}
    if bad:
        raise ValueError(f"combo {key}: unknown colour letter(s) {''.join(sorted(bad))!r}")
    out = [[INK.get(ch, 0) for ch in r] for r in rows]
    ink = {(x, y) for y in range(16) for x in range(16) if out[y][x]}
    for x, y in ink:
        if not (1 <= x <= 14 and 1 <= y <= 14):
            raise ValueError(f"combo {key}: ink at {x},{y} leaves no room for the outline")
    for y in range(16):
        for x in range(16):
            if not out[y][x] and any((x + a, y + b) in ink for a in (-1, 0, 1) for b in (-1, 0, 1)):
                out[y][x] = OUTLINE
    return out


KINDS = ("shoot", "melee")


def _check_halves():
    for kind in KINDS:
        a, b = picture(kind, 1), picture(kind, 3)
        if [r[:8] for r in a] != [r[:8] for r in b]:
            raise ValueError(f"combo {kind}: the left 8 columns of '{kind} 1' and '{kind} 3' differ "
                             "(the game shares that cell)")


#: atlas files: (cell col, cell row) of the JP 射 全 近 単 cells and of the two new cells
#: (pistol-1-right, sword-3-right); a cell is 8 x 16 (two map rows)
ATLASES = {
    "496": {"jp": [(13, 0), (14, 0), (15, 0), (16, 0)], "new": [(23, 2), (24, 2)]},
    "380": {"jp": [(7, 0), (8, 0), (9, 0), (10, 0)], "new": [(16, 2), (17, 2)]},
    "421": {"jp": [(7, 0), (8, 0), (9, 0), (10, 0)], "new": [(17, 2), (18, 2)]},
}
#: static 射全 pairs (left cell col, row) drawn in place
PAIRS = {"37c": [(28, 0), (28, 2), (28, 4), (28, 6)], "385": [(29, 0)]}
#: packs with the four pairs as 24 x 16 parts: {file: (parts {index: picture}, the picture's x,
#: parts whose tiles may be dealt too)}. 215: the pre-battle weapon screen (the upper icon per member
#: and, with ``CODE``, the list rows; x 3 keeps the 16 x 16 tiles inside the pool). 488: the enemy
#: team's chosen weapon on the lower screen (x 0: the four parts own only 16 tiles).
PACKS = {
    "215.bin": ({0x35: ("shoot", 1), 0x36: ("shoot", 3), 0x37: ("melee", 1), 0x38: ("melee", 3)},
                3, (0x29, 0x2A, 0x2B, 0x2C)),
    "488.bin": ({0x20: ("shoot", 1), 0x21: ("shoot", 3), 0x22: ("melee", 1), 0x23: ("melee", 3)},
                0, ()),
}

#: ARM9 (offset, old, new) Thumb halfwords
CODE = [
    # StatusScr_DrawWeaponRow 0x02037EAC: 射単 / 近全 right cell -> atlas (0x11 / 0x12, 0x2E)
    (0x382D2, "0a21", "1121"), (0x382D4, "2c22", "2e22"),
    (0x38320, "0821", "1221"), (0x38322, "2c22", "2e22"),
    # MapSub15 lower list 0x0203CE28 (380 at x 0x20): -> (0x30 / 0x31, 2)
    (0x3D1A0, "2a21", "3021"), (0x3D1A2, "0022", "0222"),
    (0x3D1D2, "2821", "3121"), (0x3D1D4, "0022", "0222"),
    # BackStage unit info weapons 0x02055DBC
    (0x560E0, "2a21", "3021"), (0x560E2, "0022", "0222"),
    (0x5610E, "2821", "3121"), (0x56110, "0022", "0222"),
    # BackStage assign panel weapons 0x02056F14
    (0x57246, "2a21", "3021"), (0x57248, "0022", "0222"),
    (0x57274, "2821", "3121"), (0x57276, "0022", "0222"),
    # battle preview icons 0x0208F92C (421 at row 0x18): -> (0x11 / 0x12, 0x1A)
    (0x8FAFE, "0a21", "1121"), (0x8FB00, "1822", "1a22"),
    (0x8FB46, "0821", "1221"), (0x8FB48, "1822", "1a22"),
    # team-attack line 0x0207EB74, melee (drawn as all): 近全 right cell
    (0x7ECB8, "0821", "1221"), (0x7ECBA, "1822", "1a22"),
    # BtlSelectWeapon_DrawBG 0x0205D0B4 list rows: one branch per class, each copying its pair part
    # (cls 1 / 2 / 3 / 4 -> 0x35 / 0x33 / 0x36 / 0x34, the parts the upper icons use) at column 0x1B
    (0x5D8C4, "012f", "032f"), (0x5D8C6, "01d0", "29d0"),   # cls 3 -> the third block
    (0x5D8C8, "032f", "012f"),                              # cls 1 -> the first block
    (0x5D8D0, "2821", "3521"), (0x5D8EC, "13e0", "37e0"),   # first block: 0x35, then to the end
    (0x5D8EE, "022f", "042f"), (0x5D8F0, "01d0", "25d0"),   # cls 4 -> the fourth block
    (0x5D8F2, "042f", "022f"), (0x5D8F4, "0fd1", "33d1"),   # cls 2 -> the second block, else end
    (0x5D8FA, "2721", "3321"), (0x5D916, "781e", "22e0"),   # second block: 0x33, then to the end
    (0x5D920, "2a21", "3621"), (0x5D934, "1c21", "1b21"),   # third block: 0x36 at 0x1B
    (0x5D942, "2921", "3421"), (0x5D956, "1c21", "1b21"),   # fourth block: 0x34 at 0x1B
]


def _cell(canvas, col, row):
    return [r[col * 8:col * 8 + 8] for r in canvas[row * 8:row * 8 + 16]]


def _put(canvas, col, row, img, x0=0):
    for y in range(16):
        canvas[row * 8 + y][col * 8:col * 8 + 8] = img[y][x0:x0 + 8]


def _on_bg(img, bg):
    return [[v or bg for v in r] for r in img]


def _bg(cells) -> int:
    seen = [v for c in cells for r in c for v in r if v not in GLYPH]
    return max(set(seen), key=seen.count) if seen else 0


def atlas(name: str, jp: bytes, canvas) -> bytes | None:
    """the atlas resource with the combined icons (grown by the new cells' tiles), or None when
    ``name`` is no combined-icon file; ``canvas``: the resource after the single-glyph pass"""
    _check_halves()
    if name in PAIRS:
        for col, row in PAIRS[name]:
            bg = _bg([_cell(canvas, col, row), _cell(canvas, col + 1, row)])
            img = _on_bg(picture("shoot", 3), bg)
            _put(canvas, col, row, img, 0)
            _put(canvas, col + 1, row, img, 8)
        return None                        # in place (the caller writes it back)
    if name not in ATLASES:
        return None
    spec = ATLASES[name]
    tm = SG.tile_map(jp)
    (c7, r7), (c8, r8), (c9, r9), (c10, r10) = spec["jp"]
    (ca, ra), (cb, rb) = spec["new"]
    for col, row in spec["new"]:
        if {v for r in _cell(canvas, col, row) for v in r} != {0}:
            raise ValueError(f"{name}: new icon cell {col},{row} is not blank")
    g1, g3, s1, s3 = (picture(k, n) for k, n in (("shoot", 1), ("shoot", 3), ("melee", 1),
                                                  ("melee", 3)))
    _put(canvas, c7, r7, g3, 0)
    _put(canvas, c8, r8, g3, 8)
    _put(canvas, c9, r9, s1, 0)
    _put(canvas, c10, r10, s1, 8)
    _put(canvas, ca, ra, g1, 8)
    _put(canvas, cb, rb, s3, 8)
    # grow: room for the two new cells' tiles; their map entries take the icon cells' palette
    grow = 4
    out = bytearray(jp) + bytes(32 * grow)
    struct.pack_into("<H", out, 10, tm.gfx_len + 32 * grow)
    pal = tm.entries[r7 * tm.width_tiles + c7] & 0xF000
    for col, row in spec["new"]:
        for dy in (0, 1):
            i = (row + dy) * tm.width_tiles + col
            struct.pack_into("<H", out, tm.screen_offset + 2 * i, pal | (tm.entries[i] & 0x0FFF))
    grown = bytes(out)
    return SG.repack_canvas(grown, canvas, SG.tile_map(grown), where=f"{name} combined icons")


def pack(name: str, data: bytes, first: int, last: int) -> bytes:
    """``name`` (a PACKS file) with the four pair parts redrawn as the combined pictures. The pairs
    shared their 単 / 全 tiles; the pictures do not, so their tiles are dealt anew from the tiles
    only these parts (and 215's single 射 近 全 単 parts, unused once ``CODE`` is in) show, and the
    four parts get new map blocks after the end of the file (the loader reads the whole pack)."""
    import generate_pack_labels as P
    from utils import map_command_menu as M
    _check_halves()
    src = P.source_contract(data, first, last)
    chr_data, parts, stock = M.load(data, src)
    PACK_PARTS, PACK_X, singles = PACKS[name]
    PACK = name
    mine = set(PACK_PARTS) | set(singles)
    users: dict[int, set[int]] = {}
    for i, (_, _, values) in parts.items():
        for v in values:
            users.setdefault(v & 0x3FF, set()).add(i)
    pool = sorted(t for t, s in users.items() if s <= mine)
    pool.sort(key=lambda t: not (users[t] & set(PACK_PARTS)))   # the pairs' own tiles first
    out_chr = bytearray(chr_data)
    dealt: dict[bytes, int] = {}
    blocks = {}
    for index, (kind, n) in PACK_PARTS.items():
        w, h, values = parts[index]
        if (w, h) != (3, 2):
            raise ValueError(f"{PACK} part 0x{index:X} is {w} x {h} cells, not 3 x 2")
        pal = {v & 0xF000 for v in values}
        if len(pal) != 1:
            raise ValueError(f"{PACK} part 0x{index:X} mixes palettes")
        bg = _bg([stock[index]])
        img = _on_bg(picture(kind, n), bg)
        surface = [[bg] * 24 for _ in range(16)]
        for y in range(16):
            surface[y][PACK_X:PACK_X + 16] = img[y]
        entries = []
        for cy in range(2):
            for cx in range(3):
                tile = bytearray(32)
                for y in range(8):
                    for x in range(8):
                        tile[y * 4 + x // 2] |= surface[cy * 8 + y][cx * 8 + x] << (4 * (x & 1))
                tile = bytes(tile)
                if tile not in dealt:
                    if len(dealt) == len(pool):
                        raise ValueError(f"{PACK}: the combined icons need more than {len(pool)} tiles")
                    dealt[tile] = pool[len(dealt)]
                    out_chr[dealt[tile] * 32:dealt[tile] * 32 + 32] = tile
                entries.append((values[0] & 0xF000) | dealt[tile])
        blocks[index] = struct.pack("<BBH6H", 3, 2, 0, *entries)
    try:
        out = bytearray(P.store_chars(PACK, data, src, bytes(out_chr), append=False))
    except ValueError as e:               # the redrawn chars no longer fit their block
        if "capacity" not in str(e):
            raise
        out = bytearray(P.store_chars(PACK, data, src, bytes(out_chr), append=True))
    table = int(src["pointer_table_offset"], 0)
    for index, block in blocks.items():
        out += bytes(-len(out) % 4)
        struct.pack_into("<I", out, table + 4 * index, len(out))
        out += block
    out += bytes(-len(out) % 4)
    check = M.load(bytes(out), P.source_contract(bytes(out), first, first))[0]
    for index, (kind, n) in PACK_PARTS.items():
        got = M.render_part(check, M.decode_part(bytes(out), table, index, 0))
        if [r[PACK_X:PACK_X + 16] for r in got] != _on_bg(picture(kind, n), _bg([stock[index]])):
            raise AssertionError(f"{PACK} part 0x{index:X} does not show its picture")
    return bytes(out)

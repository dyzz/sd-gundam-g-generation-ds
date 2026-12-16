"""320.bin: the special-defense / evasion names shown over a unit in battle (bsc_D
BtlScene_ShowSpDefLabel): 完全回避, Iフィールド ... チーム防護.

One 13 x 2 cell BG part per name, loaded at tile 0x2F2, so the whole set has 0x400 - 0x2F2 = 270
tiles. ``repaint`` draws every part again: the word's ink in the JP row gradient (index = row + 1,
clamped to 4..14) inside a 1 px ring of index 1, centred on the fewest whole cells and these
centred in the part. The tiles are rebuilt from scratch (blank tile 0, duplicates shared), every
part block is rewritten raw in place and the chars go back into their own LZSS block.
"""
from __future__ import annotations

import struct

from . import map_command_menu as M

NAME = "320.bin"
CELLS, WIDTH = 13, 104
TILE_BUDGET = 0x400 - 0x2F2


def parts_of(jp: bytes, source_contract) -> tuple[dict, dict]:
    """(source contract, {part: (w, h, map values)})"""
    table = struct.unpack_from("<I", jp, 0)[0]
    src = source_contract(jp, 2, (len(jp) - table) // 4 - 1)
    return src, M.load(jp, src)[1]


def repaint(jp: bytes, words: dict[int, tuple[list[list[bool]], int]], pack) -> tuple[bytes, dict]:
    """The file with ``words`` ({part: (ink rows, top row)}) drawn, and its layout facts.
    ``pack`` is build/generate_pack_labels.py (the pack's contract and its char block)."""
    table = struct.unpack_from("<I", jp, 0)[0]
    src, parts = parts_of(jp, pack.source_contract)
    if sorted(words) != sorted(parts):
        raise SystemExit(f"320: labels {sorted(words)} != parts {sorted(parts)}")
    tiles, index = [bytes(32)], {bytes(32): 0}
    out = bytearray(jp)
    widths = {}
    for i, (w, h, values) in sorted(parts.items()):
        if (w, h) != (CELLS, 2):
            raise SystemExit(f"320 part {i}: {w}x{h}")
        ink, y0 = words[i]
        rows = [y for y, r in enumerate(ink) if any(r)]
        width = max(x for r in ink for x, v in enumerate(r) if v) + 1
        cells = (width + 2 + 7) // 8
        if cells > CELLS:
            raise SystemExit(f"320 part {i}: the word is {width} px")
        x0 = (CELLS - cells) // 2 * 8 + (cells * 8 - width - 2) // 2 + 1
        if rows[0] + y0 < 1 or rows[-1] + y0 > 14:
            raise SystemExit(f"320 part {i}: the word leaves rows 1-14")
        px = [[0] * WIDTH for _ in range(16)]
        for y in rows:
            for x in range(width):
                if ink[y][x]:
                    px[y0 + y][x0 + x] = min(14, max(4, y0 + y + 1))
        for y in range(16):
            for x in range(WIDTH):
                if not px[y][x] and any(0 <= y + dy < 16 and 0 <= x + dx < WIDTH and px[y + dy][x + dx] > 1
                                        for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                    px[y][x] = 1
        new = []
        for c, value in enumerate(values):
            cx, cy = c % CELLS * 8, c // CELLS * 8
            tile = bytes(px[cy + y][cx + 2 * k] | px[cy + y][cx + 2 * k + 1] << 4
                         for y in range(8) for k in range(4))
            if tile not in index:
                index[tile] = len(tiles)
                tiles.append(tile)
            new.append(value & 0xF000 | index[tile])
        at = struct.unpack_from("<I", jp, table + 4 * i)[0]
        struct.pack_into("<BBH26H", out, at, CELLS, 2, 0, *new)
        widths[i] = width
    if len(tiles) > TILE_BUDGET:
        raise SystemExit(f"320: {len(tiles)} tiles > {TILE_BUDGET}")
    return (pack.store_chars(NAME, bytes(out), src, b"".join(tiles), append=False),
            {"widths": widths, "tiles": len(tiles)})

"""Deterministic ARM9 writer for the map unit command menu labels.

The command menu (移動 / ID / 攻撃 / 間接 / ... and the 全体 / 個別 and
通常攻撃 / チーム攻撃 sub menus) is BG art, not text: ``g_MenuGfx``
(0x02168468) points at an LZSS-compressed 4bpp tile set inside ARM9
(0x0216702C) and at 74 BG map blocks (parts 2..75) that MapCmdMenu_DrawList /
_DrawSub copy onto BG0 (decomp cmd_C.c).  Every label is drawn in six
variants (left / right window side, normal / highlighted / grey); the
variants differ in palette and edge tiles but share the label's text tiles.

This writer repaints the text tiles in place.  For each label the committed
table names its canonical part, the box whose stroke / shadow pixels are
cleared to the reconstructed button background, and the Simplified Chinese
glyphs (from the effective 12x12 atlas) drawn at the JP glyph origins; a
label marked ``clip`` draws only inside its box (別→别 keeps the art's 刂,
whose tiles 列 shares).  The
changed pixels are written back into the existing tiles: no BG map block
changes, a tile shared with another label or asked for two different pixel
values is an error, and the recompressed tile set must fit the original
compressed capacity.
"""
from __future__ import annotations

import hashlib
import struct
from collections import Counter

from . import static_graphics
from .battle_system_graphics import (
    TILE_BYTES,
    compress_lzss_optimal,
    decompress_lzss,
)


def _int(value) -> int:
    return int(value, 0) if isinstance(value, str) else int(value)


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_hash(data: bytes, expected: str, where: str) -> None:
    if _hash(data) != expected:
        raise ValueError(f"map command menu: {where} sha256 drift")


def decode_part(arm9: bytes, pointer_table: int, index: int,
                arm9_base: int = 0x02000000) -> tuple[int, int, list[int]]:
    """A BG map block as BgMap_DecodeRle reads it: u8 w, u8 h, u16 encoded,
    then (u8 count, u8 op, u16 value) runs: op 0 / 1 repeat, op 2 value + k,
    op 3 value - k."""
    offset = struct.unpack_from("<I", arm9, pointer_table + 4 * index)[0] - arm9_base
    width, height, encoded = struct.unpack_from("<BBH", arm9, offset)
    total = width * height
    if not encoded:
        return width, height, list(struct.unpack_from(f"<{total}H", arm9, offset + 4))
    values: list[int] = []
    cursor = offset + 4
    while len(values) < total:
        count, op, value = struct.unpack_from("<BBH", arm9, cursor)
        cursor += 4
        if op > 3 or not count:
            raise ValueError(f"part {index}: unsupported RLE run ({count}, {op})")
        for k in range(count):
            values.append(value if op < 2 else (value + k if op == 2 else value - k) & 0xFFFF)
    if len(values) != total:
        raise ValueError(f"part {index}: RLE expands past {width}x{height}")
    return width, height, values


def _nibble(tile: bytes, x: int, y: int) -> int:
    return (tile[y * 4 + x // 2] >> (4 if x & 1 else 0)) & 0xF


def render_part(chr_data: bytes, part: tuple[int, int, list[int]]) -> list[list[int]]:
    width, height, values = part
    pixels = [[0] * (width * 8) for _ in range(height * 8)]
    for cell, value in enumerate(values):
        tile = chr_data[(value & 0x3FF) * TILE_BYTES:][:TILE_BYTES]
        if len(tile) != TILE_BYTES:
            raise ValueError(f"tile {value & 0x3FF} is outside the tile set")
        cx, cy = cell % width * 8, cell // width * 8
        for y in range(8):
            for x in range(8):
                sx = 7 - x if value & 0x400 else x
                sy = 7 - y if value & 0x800 else y
                pixels[cy + y][cx + x] = _nibble(tile, sx, sy)
    return pixels


def _background(surfaces: list[list[list[int]]], ink: set[int]) -> list[list[int]]:
    """Per-pixel majority of the non-ink pixels of same-size buttons; pixels
    that are ink in every button are filled from their diagonal and
    horizontal neighbours (the button face is a flat field with diagonal
    stripes toward both ends)."""
    height, width = len(surfaces[0]), len(surfaces[0][0])
    if any(len(s) != height or len(s[0]) != width for s in surfaces):
        raise ValueError("map command menu: background parts differ in size")
    base: list[list[int | None]] = []
    for y in range(height):
        row = []
        for x in range(width):
            seen = [s[y][x] for s in surfaces if s[y][x] not in ink]
            row.append(Counter(seen).most_common(1)[0][0] if seen else None)
        base.append(row)
    while any(v is None for row in base for v in row):
        filled = 0
        for y in range(height):
            for x in range(width):
                if base[y][x] is not None:
                    continue
                near = [base[y + dy][x + dx]
                        for dy, dx in ((-1, 1), (1, -1), (-1, -1), (1, 1), (0, -1), (0, 1))
                        if 0 <= y + dy < height and 0 <= x + dx < width
                        and base[y + dy][x + dx] is not None]
                if near:
                    base[y][x] = Counter(near).most_common(1)[0][0]
                    filled += 1
        if not filled:
            raise ValueError("map command menu: background cannot be reconstructed")
    return base  # type: ignore[return-value]


def _mask_glyph(rows: list[str]) -> list[list[int]]:
    """A hand-drawn glyph ('#' stroke) as atlas-style cell values: 1 stroke,
    2 drop shadow (right, below and below-right of a stroke), 0 clear."""
    height, width = len(rows), len(rows[0])
    if any(len(r) != width or set(r) - {"#", "."} for r in rows):
        raise ValueError(f"bad glyph mask {rows}")
    ink = {(x, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#"}
    return [[1 if (x, y) in ink else
             2 if {(x - 1, y), (x, y - 1), (x - 1, y - 1)} & ink else 0
             for x in range(width + 1)] for y in range(height + 1)]


def _ringed(glyph: list[list[int]]) -> list[list[int]]:
    """The strokes of ``glyph`` one pixel down and right, the 8 neighbours of each as shadow."""
    ink = {(x + 1, y + 1) for y, r in enumerate(glyph) for x, v in enumerate(r) if v == 1}
    width, height = len(glyph[0]) + 2, len(glyph) + 2
    return [[1 if (x, y) in ink else
             2 if any((x + i, y + j) in ink for j in (-1, 0, 1) for i in (-1, 0, 1)) else 0
             for x in range(width)] for y in range(height)]


def load(source: bytes, src: dict) -> tuple[bytes, dict, dict]:
    """Validate the pristine source and return (tile set, parts, stock surfaces).

    ``src`` names the compressed tile block (descriptor ``0x80000000 | size``
    then LZSS data), the part pointer table, and the part arena; pointers are
    RAM addresses for ARM9 (``arm9_base`` 0x02000000) and file offsets for a
    packed NitroFS resource (``arm9_base`` 0)."""
    base = _int(src.get("arm9_base", "0x02000000"))
    graphics_offset = _int(src["graphics_offset"])
    pointer_table = _int(src["pointer_table_offset"])
    first, last = _int(src["first_part"]), _int(src["last_part"])
    descriptor = struct.unpack_from("<I", source, graphics_offset)[0]
    if descriptor != _int(src["graphics_descriptor"]):
        raise ValueError(f"map command menu: descriptor {descriptor:#010x} drift")
    capacity = descriptor & 0xFFFF
    _require_hash(source[graphics_offset:graphics_offset + 4 + capacity],
                  src["graphics_block_sha256"], "compressed block")
    chr_data = decompress_lzss(source[graphics_offset + 4:graphics_offset + 4 + capacity])
    _require_hash(chr_data, src["decoded_sha256"], "decoded tile set")
    _require_hash(source[pointer_table + 4 * first:pointer_table + 4 * (last + 1)],
                  src["pointer_table_sha256"], "part pointers")
    layout_start, layout_end = _int(src["layout_start"]), _int(src["layout_end"])
    _require_hash(source[layout_start:layout_end], src["layout_region_sha256"], "part blocks")
    parts = {i: decode_part(source, pointer_table, i, base) for i in range(first, last + 1)}
    stock = {i: render_part(chr_data, p) for i, p in parts.items()}
    return chr_data, parts, stock


def paint_labels(table: dict, stock: dict, *, atlas: bytes,
                 char_slots: dict[str, int]) -> list[tuple[str, int, list[list[int]], set[int] | None]]:
    """The 12px label edits: (name, canonical part, edited surface, variants)."""
    stroke = _int(table["palette_indices"]["stroke"])
    shadow = _int(table["palette_indices"]["shadow"])
    ink = {stroke, shadow}
    backgrounds = {key: _background([stock[i] for i in ids], ink)
                   for key, ids in table["background_parts"].items()}
    edits = []
    for label in table["labels"]:
        index = _int(label["part"])
        what = f"{label['jp']}→{label['zh']}"
        surface = [row[:] for row in stock[index]]
        base = backgrounds[label["background"]]
        x0, y0, x1, y1 = (_int(v) for v in label["clear"])
        # Optional flat face per row (the button middle is a plain vertical
        # gradient): keeps the refill exact where the stock face is all ink.
        face_rows = label.get("face_rows")
        for y in range(y0, y1):
            for x in range(x0, x1):
                if surface[y][x] in ink:
                    surface[y][x] = face_rows[y - y0] if face_rows else base[y][x]
        more = [tuple(_int(v) for v in r) for r in label.get("clear_more", [])]
        for mx0, my0, mx1, my1 in more:     # further boxes refilled from the background
            for y in range(my0, my1):
                for x in range(mx0, mx1):
                    if surface[y][x] in ink:
                        surface[y][x] = (face_rows[y - y0] if face_rows and y0 <= y < y1
                                         else base[y][x])
        clip = bool(label.get("clip"))
        ring = bool(label.get("ring"))      # the art outlines its text all round, no drop shadow
        for item in label["draw"]:
            if isinstance(item, dict):
                glyph = _mask_glyph(item["mask"])
                gx, gy = item["x"], item["y"]
            else:
                char, gx, gy = item
                if char not in char_slots:
                    raise ValueError(f"{what}: no atlas slot for {char!r}")
                glyph = static_graphics.atlas_cell(atlas, int(char_slots[char]))
            if ring:
                glyph, gx, gy = _ringed(glyph), _int(gx) - 1, _int(gy) - 1
            for y, row in enumerate(glyph):
                for x, value in enumerate(row):
                    px, py = _int(gx) + x, _int(gy) + y
                    if value and (not clip or (x0 <= px < x1 and y0 <= py < y1)):
                        surface[py][px] = stroke if value == 1 else shadow
        if any(surface[y][x] != stock[index][y][x]
               for y in range(len(surface)) for x in range(len(surface[0]))
               if not (x0 <= x < x1 and y0 <= y < y1)
               and not any(a <= x < c and b <= y < d for a, b, c, d in more)):
            raise ValueError(f"{what}: glyphs spill outside the clear box")
        edits.append((what, index, surface, {_int(v) for v in label["variants"]}))
    return edits


def write_back(chr_data: bytes, parts: dict, stock: dict,
               edits: list[tuple[str, int, list[list[int]], set[int] | None]]) -> bytes:
    """Write edited part surfaces into the existing tiles (no part changes).

    Every part that shows a changed tile must be an edited part or listed in
    the variants of an edit that changed it; edited parts that share a tile
    must ask it for identical pixels."""
    owner: dict[int, set[str]] = {}
    variants: dict[str, set[int]] = {}
    edited: dict[int, list[list[int]]] = {}
    for what, index, surface, allowed in edits:
        if index in edited and edited[index] != surface:
            raise ValueError(f"part {index} is edited twice")
        edited[index] = surface
        variants.setdefault(what, set()).update(allowed or ())
        width, _, values = parts[index]
        for cell, value in enumerate(values):
            cx, cy = cell % width * 8, cell // width * 8
            if any(surface[cy + y][cx + x] != stock[index][cy + y][cx + x]
                   for y in range(8) for x in range(8)):
                owner.setdefault(value & 0x3FF, set()).add(what)
    for index, (_, _, values) in parts.items():
        for value in values:
            names = owner.get(value & 0x3FF)
            if names and index not in edited and not any(index in variants[n] for n in names):
                raise ValueError(f"part {index} shows tile {value & 0x3FF} of {sorted(names)}")

    out = bytearray(chr_data)
    want: dict[int, dict[tuple[int, int], int]] = {}
    for index, surface in edited.items():
        width, _, values = parts[index]
        for cell, value in enumerate(values):
            tile = value & 0x3FF
            if tile not in owner:
                continue
            cx, cy = cell % width * 8, cell // width * 8
            for y in range(8):
                for x in range(8):
                    key = (7 - x if value & 0x400 else x, 7 - y if value & 0x800 else y)
                    v = surface[cy + y][cx + x]
                    if want.setdefault(tile, {}).setdefault(key, v) != v:
                        raise ValueError(f"tile {tile} is asked for two different pixels")
    for tile, pixels in want.items():
        for (x, y), v in pixels.items():
            i = tile * TILE_BYTES + y * 4 + x // 2
            out[i] = (out[i] & 0x0F) | (v << 4) if x & 1 else (out[i] & 0xF0) | v
    out = bytes(out)
    for index, surface in edited.items():
        if render_part(out, parts[index]) != surface:
            raise AssertionError(f"part {index}: in-place write does not reproduce the edit")
    return out


def repaint(source: bytes, table: dict, *, atlas: bytes, char_slots: dict[str, int]) -> bytes:
    """Return the repainted (uncompressed) tile set of the table's labels."""
    chr_data, parts, stock = load(source, table["source"])
    edits = paint_labels(table, stock, atlas=atlas, char_slots=char_slots)
    return write_back(chr_data, parts, stock, edits)


def compress_into(block_capacity: int, chr_data: bytes) -> bytes:
    """Descriptor plus optimal LZSS, zero-padded to the original block size."""
    packed = compress_lzss_optimal(chr_data)
    if len(packed) > block_capacity:
        raise ValueError(f"menu labels: compressed {len(packed)} B > capacity {block_capacity}")
    if decompress_lzss(packed) != chr_data:
        raise AssertionError("menu labels: LZSS round-trip failed")
    return struct.pack("<I", 0x80000000 | len(packed)) + packed + bytes(block_capacity - len(packed))


def patch_arm9(source: bytes, target: bytearray, table: dict, *, atlas: bytes,
               char_slots: dict[str, int]) -> dict[str, int]:
    """Repaint the labels and write the recompressed tile set into ``target``."""
    if table.get("format") != "arm9_map_command_menu":
        raise ValueError("map command menu has unexpected format")
    src = table["source"]
    if len(source) != _int(src["arm9_size"]):
        raise ValueError("map command menu: source ARM9 size drift")
    graphics_offset = _int(src["graphics_offset"])
    capacity = _int(src["graphics_descriptor"]) & 0xFFFF
    span = slice(graphics_offset, graphics_offset + 4 + capacity)
    if target[span] != source[span]:
        raise ValueError("map command menu: tile block was changed by another writer")
    chr_data = repaint(source, table, atlas=atlas, char_slots=char_slots)
    expected = table.get("expected", {})
    if "decoded_sha256" in expected and _hash(chr_data) != expected["decoded_sha256"]:
        raise ValueError("map command menu: repainted tile set drift")
    block = compress_into(capacity, chr_data)
    target[span] = block
    packed_size = struct.unpack_from("<I", block)[0] & 0xFFFF
    return {"compressed_size": packed_size, "compressed_slack": capacity - packed_size}

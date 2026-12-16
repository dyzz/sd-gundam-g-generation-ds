"""Deterministic text repainting for indexed 4bpp BG tile resources.

The strategy-hub labels are baked into NitroFS tile graphics rather than
drawn by either runtime text renderer. This module copies glyph cells from
the committed 12x12 atlas into those resources without invoking a host font
rasterizer.

By default only tiles touched by an annotated clear rectangle are rewritten.
Before a tile is written, every screen-map reference to that tile is
reconstructed and must agree byte-for-byte. Shared-tile damage is therefore a
build error.

Some menu resources deliberately reuse letter-bearing tiles between different
buttons. Those tables opt into ``repack_tiles``: every visible screen cell is
re-encoded and deduplicated (including flipped variants) inside the original
fixed tile capacity. This is copy-on-write for the tilemap: editing one label
can no longer leak pixels into another screen cell.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass


ATLAS_CELL = 12
ATLAS_CELL_BYTES = 36

#: The English build sets this: label text -> 12 rows of 0 / 1 (stroke) / 2 (shadow) of any
#: width, drawn whole in place of the per-character atlas cells (repaint_atlas_text,
#: settings_graphics, save_load_graphics). None: the atlas cells, as always.
TEXT_RENDERER = None


def text_glyphs(text: str, atlas: bytes, char_slots: dict, where: str):
    """([(x offset, rows, slot)], width) of one label's lettering"""
    if TEXT_RENDERER is not None:
        rows = TEXT_RENDERER(text)
        return [(0, rows, None)], (len(rows[0]) if rows else 0)
    out = []
    for i, char in enumerate(text):
        try:
            slot = int(char_slots[char])
        except KeyError as exc:
            raise ValueError(f"{where}: no two-byte atlas slot for {char!r}") from exc
        out.append((i * ATLAS_CELL, _atlas_cell(atlas, slot), slot))
    return out, len(text) * ATLAS_CELL


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


@dataclass(frozen=True)
class TileMap:
    width_tiles: int
    height_tiles: int
    screen_offset: int
    gfx_offset: int
    gfx_len: int
    entries: tuple[int, ...]

    @property
    def width(self) -> int:
        return self.width_tiles * 8

    @property
    def height(self) -> int:
        return self.height_tiles * 8


def _tile_map(data: bytes) -> TileMap:
    if len(data) < 12:
        raise ValueError("tile resource is shorter than its 12-byte header")
    width_tiles, height_tiles = data[2], data[3]
    screen_offset = _u16(data, 4)
    screen_len = _u16(data, 6)
    gfx_offset = _u16(data, 8)
    gfx_len = _u16(data, 10)
    expected_screen_len = width_tiles * height_tiles * 2
    if screen_len != expected_screen_len:
        raise ValueError(
            f"screen map has {screen_len} bytes; expected {expected_screen_len}"
        )
    if screen_offset + screen_len > len(data):
        raise ValueError("screen map extends past the resource")
    if gfx_len % 32 or gfx_offset + gfx_len > len(data):
        raise ValueError("4bpp tile graphics have invalid bounds")
    entries = tuple(
        _u16(data, screen_offset + index * 2)
        for index in range(width_tiles * height_tiles)
    )
    tile_count = gfx_len // 32
    bad = sorted({entry & 0x3FF for entry in entries if (entry & 0x3FF) >= tile_count})
    if bad:
        raise ValueError(f"screen map references missing tile(s): {bad}")
    return TileMap(
        width_tiles,
        height_tiles,
        screen_offset,
        gfx_offset,
        gfx_len,
        entries,
    )


def tile_map(data: bytes) -> TileMap:
    """Parse and validate one fixed-capacity BG tile resource."""
    return _tile_map(data)


def decode_index_canvas(data: bytes) -> tuple[list[list[int]], TileMap]:
    """Decode the visible nibble indices, applying screen-entry flips."""
    tile_map = _tile_map(data)
    canvas = [[0] * tile_map.width for _ in range(tile_map.height)]
    for cell_index, entry in enumerate(tile_map.entries):
        tile_index = entry & 0x3FF
        hflip = bool(entry & 0x400)
        vflip = bool(entry & 0x800)
        start = tile_map.gfx_offset + tile_index * 32
        tile = data[start:start + 32]
        cell_x = cell_index % tile_map.width_tiles
        cell_y = cell_index // tile_map.width_tiles
        for y in range(8):
            source_y = 7 - y if vflip else y
            for x in range(8):
                source_x = 7 - x if hflip else x
                packed = tile[source_y * 4 + source_x // 2]
                canvas[cell_y * 8 + y][cell_x * 8 + x] = (
                    packed >> (4 if source_x & 1 else 0)
                ) & 0xF
    return canvas, tile_map


def _encode_screen_cell(
    canvas: list[list[int]], tile_map: TileMap, cell_index: int
) -> bytes:
    entry = tile_map.entries[cell_index]
    hflip = bool(entry & 0x400)
    vflip = bool(entry & 0x800)
    cell_x = cell_index % tile_map.width_tiles
    cell_y = cell_index // tile_map.width_tiles
    tile = bytearray(32)
    for y in range(8):
        target_y = 7 - y if vflip else y
        for x in range(8):
            target_x = 7 - x if hflip else x
            value = canvas[cell_y * 8 + y][cell_x * 8 + x] & 0xF
            byte_offset = target_y * 4 + target_x // 2
            shift = 4 if target_x & 1 else 0
            tile[byte_offset] |= value << shift
    return bytes(tile)


def _flip_tile(tile: bytes, *, hflip: bool = False, vflip: bool = False) -> bytes:
    """Return an encoded 4bpp tile flipped in pixel space."""
    pixels = [[0] * 8 for _ in range(8)]
    for y in range(8):
        for x in range(8):
            packed = tile[y * 4 + x // 2]
            pixels[y][x] = (packed >> (4 if x & 1 else 0)) & 0xF
    if hflip:
        pixels = [list(reversed(row)) for row in pixels]
    if vflip:
        pixels = list(reversed(pixels))
    output = bytearray(32)
    for y, row in enumerate(pixels):
        for x, value in enumerate(row):
            output[y * 4 + x // 2] |= value << (4 if x & 1 else 0)
    return bytes(output)


def _repack_canvas(
    source: bytes,
    canvas: list[list[int]],
    tile_map: TileMap,
    *,
    where: str,
) -> bytes:
    """Copy-on-write every screen cell into the resource's fixed tile budget."""
    tile_capacity = tile_map.gfx_len // 32
    tiles: list[bytes] = []
    tile_ids: dict[bytes, int] = {}
    entries: list[int] = []

    for cell_index, original_entry in enumerate(tile_map.entries):
        tile = _encode_screen_cell(canvas, tile_map, cell_index)
        # _encode_screen_cell preserves the source entry's flip convention.
        # Normalize it to the visible cell orientation before assigning a new
        # tile id and fresh flip bits.
        tile = _flip_tile(
            tile,
            hflip=bool(original_entry & 0x0400),
            vflip=bool(original_entry & 0x0800),
        )
        variants = (
            (tile, 0),
            (_flip_tile(tile, hflip=True), 0x0400),
            (_flip_tile(tile, vflip=True), 0x0800),
            (_flip_tile(tile, hflip=True, vflip=True), 0x0C00),
        )
        tile_index = None
        flip_bits = 0
        for candidate, candidate_flip in variants:
            if candidate in tile_ids:
                tile_index = tile_ids[candidate]
                flip_bits = candidate_flip
                break
        if tile_index is None:
            tile_index = len(tiles)
            if tile_index >= tile_capacity:
                raise ValueError(
                    f"{where}: repacked canvas needs {tile_index + 1} tiles; "
                    f"resource holds {tile_capacity}"
                )
            tiles.append(tile)
            tile_ids[tile] = tile_index
        entries.append((original_entry & 0xF000) | flip_bits | tile_index)

    output = bytearray(source)
    for cell_index, entry in enumerate(entries):
        struct.pack_into("<H", output, tile_map.screen_offset + cell_index * 2, entry)
    output[tile_map.gfx_offset:tile_map.gfx_offset + tile_map.gfx_len] = (
        b"\x00" * tile_map.gfx_len
    )
    for tile_index, tile in enumerate(tiles):
        start = tile_map.gfx_offset + tile_index * 32
        output[start:start + 32] = tile

    decoded, _ = decode_index_canvas(bytes(output))
    if decoded != canvas:
        raise AssertionError(f"{where}: repacked canvas does not round-trip")
    return bytes(output)


def repack_canvas(
    source: bytes,
    canvas: list[list[int]],
    mapping: TileMap,
    *,
    where: str,
) -> bytes:
    """Copy-on-write every visible cell inside the fixed source tile budget."""
    if len(canvas) != mapping.height or any(
        len(row) != mapping.width for row in canvas
    ):
        raise ValueError(f"{where}: canvas geometry differs from source")
    return _repack_canvas(source, canvas, mapping, where=where)


def _atlas_cell(atlas: bytes, slot: int) -> list[list[int]]:
    start = slot * ATLAS_CELL_BYTES
    cell = atlas[start:start + ATLAS_CELL_BYTES]
    if len(cell) != ATLAS_CELL_BYTES:
        raise ValueError(f"atlas slot {slot} is out of bounds")
    pixels = [[0] * ATLAS_CELL for _ in range(ATLAS_CELL)]
    for y in range(ATLAS_CELL):
        for x in range(ATLAS_CELL):
            bit = y * ATLAS_CELL + x
            pixels[y][x] = (cell[bit // 4] >> ((bit % 4) * 2)) & 0x3
    return pixels


def atlas_cell(atlas: bytes, slot: int) -> list[list[int]]:
    """Decode one committed 12x12 2bpp atlas cell."""
    return _atlas_cell(atlas, slot)


def _apply_pixel_moves(
    canvas: list[list[int]], table: dict
) -> None:
    """Move selected palette pixels while restoring their original background.

    This is for small typography corrections to source artwork that should
    otherwise remain intact (for example adding one pixel of tracking between
    two crisp Latin letters). Moves run after semantic labels are repainted.
    """
    height = len(canvas)
    width = len(canvas[0])
    for index, move in enumerate(table.get("pixel_moves", [])):
        source = move["source"]
        source_x = int(source["x"])
        source_y = int(source["y"])
        source_width = int(source["width"])
        source_height = int(source["height"])
        delta_x = int(move.get("dx", 0))
        delta_y = int(move.get("dy", 0))
        sample_x = int(move["sample_x"])
        indices = {int(value) for value in move["indices"]}
        where = (
            f"{table['file']} pixel move {index} "
            f"{move.get('what', '')!r}"
        )
        if (
            source_width <= 0
            or source_height <= 0
            or source_x < 0
            or source_y < 0
            or source_x + source_width > width
            or source_y + source_height > height
            or source_x + delta_x < 0
            or source_y + delta_y < 0
            or source_x + delta_x + source_width > width
            or source_y + delta_y + source_height > height
            or not 0 <= sample_x < width
            or not indices
            or any(not 0 <= value <= 15 for value in indices)
        ):
            raise ValueError(f"{where}: invalid source/destination geometry")

        snapshot = [
            canvas[y][source_x:source_x + source_width]
            for y in range(source_y, source_y + source_height)
        ]
        for local_y, row in enumerate(snapshot):
            y = source_y + local_y
            background = canvas[y][sample_x]
            if background in indices:
                raise ValueError(
                    f"{where}: background sample ({sample_x}, {y}) "
                    f"uses a moved palette index"
                )
            for local_x, value in enumerate(row):
                if value in indices:
                    canvas[y][source_x + local_x] = background
        for local_y, row in enumerate(snapshot):
            target_y = source_y + delta_y + local_y
            for local_x, value in enumerate(row):
                if value in indices:
                    target_x = source_x + delta_x + local_x
                    canvas[target_y][target_x] = value


def _diagonal_fill(
    canvas: list[list[int]], erase: set[int], x: int, y: int, top: int, bottom: int
) -> int | None:
    """Background under an erased glyph pixel, continued along the '/' diagonal.

    Button and tab faces carry diagonal light streaks; filling from one sample
    column breaks them under the old lettering.  The nearest original pixel on
    the same up-right diagonal (within the label's rows) that is not old ink
    restores the streak; up-right wins a tie.
    """
    width = len(canvas[0])
    for k in range(1, width):
        for dx, dy in ((k, -k), (-k, k)):
            tx, ty = x + dx, y + dy
            if top <= ty <= bottom and 0 <= tx < width and canvas[ty][tx] not in erase:
                return canvas[ty][tx]
        if y - k < top and y + k > bottom:
            break
    return None


def _restore_shared_face(canvas: list[list[int]], table: dict) -> None:
    """``shared_face``: a row of buttons with one face under different words.

    The copies (``period`` pixels apart) agree wherever the lettering leaves the face visible, so
    each pixel under a word is read from the copies whose word does not cover it.  A pixel every
    word covers continues the face's '/' streak inside ``rows`` (first, last).
    """
    spec = table["shared_face"]
    period, copies = int(spec["period"]), int(spec["copies"])
    top, bottom = (int(v) for v in spec["rows"])
    ink = {int(v) for v in table["palette_indices"].values()}
    blank = min(ink)
    face = []
    for y in range(len(canvas)):
        row = []
        for x in range(period):
            seen = {canvas[y][x + period * k] for k in range(copies)} - ink
            if len(seen) > 1:
                raise ValueError(f"{table['file']}: shared_face copies differ at ({x}, {y}): {sorted(seen)}")
            row.append(seen.pop() if seen else blank)
        face.append(row)
    for y, row in enumerate(face):
        for x, value in enumerate(row):
            if value == blank:
                value = _diagonal_fill(face, {blank}, x, y, top, bottom)
                if value is None:
                    raise ValueError(f"{table['file']}: shared_face has no pixel for ({x}, {y})")
            for k in range(copies):
                canvas[y][x + period * k] = value


def repaint_atlas_text(
    source: bytes,
    table: dict,
    *,
    atlas: bytes,
    char_slots: dict[str, int],
) -> bytes:
    """Repaint annotated labels from committed atlas cells.

    Each label supplies a clear rectangle and one ``sample_x`` column outside
    the old lettering. ``sample_y`` optionally chooses the clean donor rows;
    together they restore the button background before new glyphs are drawn.
    ``clip_shadow`` may discard only value-2 edge shadow pixels that cross into
    a shared tile; stroke pixels are never clipped.

    A label may override the table's ``palette_indices`` (one resource can
    carry differently coloured labels, e.g. the dimmed parent crumb of a
    breadcrumb).  ``shadow`` may be null for flat two-colour badges: the
    atlas shadow pixels are then not drawn.  ``clear_indices`` lists extra
    palette indices of the old lettering to erase inside the clear rectangle.
    ``clear.fill = "diagonal"`` rebuilds erased pixels along the face's '/'
    streaks instead of copying the sample column; ``clear.fill = "column"``
    takes the most common non-ink value of the pixel's own column inside the
    clear rows (faces with a left-to-right gradient); ``clear.fill = "row"``
    the most common non-ink value of its own row inside the clear columns
    (top-to-bottom gradients whose colours include an ink index).
    """
    canvas, tile_map = decode_index_canvas(source)
    original_canvas = [row[:] for row in canvas]
    if "shared_face" in table:
        _restore_shared_face(canvas, table)

    def _palette(spec: dict) -> tuple[int, int | None]:
        stroke = int(spec["stroke"])
        shadow = None if spec.get("shadow") is None else int(spec["shadow"])
        if not 0 <= stroke <= 15 or (shadow is not None and not 0 <= shadow <= 15):
            raise ValueError("4bpp stroke/shadow indices must be in 0..15")
        return stroke, shadow

    for label_index, label in enumerate(table["labels"]):
        stroke_index, shadow_index = _palette(
            label.get("palette_indices", table["palette_indices"]))
        erase = {stroke_index, *(int(v) for v in label.get("clear_indices", ()))}
        if shadow_index is not None:
            erase.add(shadow_index)
        text = label["text"]
        x = int(label["x"])
        y = int(label["y"])
        repack_tiles = bool(table.get("repack_tiles", False))
        safe_tiles = (
            None
            if repack_tiles
            else {int(tile) for tile in label["tiles"]}
        )
        clip_shadow = bool(label.get("clip_shadow", False))
        clear = label["clear"]
        clear_x = int(clear["x"])
        clear_y = int(clear["y"])
        clear_width = int(clear["width"])
        clear_height = int(clear["height"])
        sample_x = int(clear["sample_x"])
        sample_y = int(clear.get("sample_y", clear_y))
        where = f"{table['file']} label {label_index} {text!r}"

        if (
            clear_width <= 0
            or clear_height <= 0
            or clear_x < 0
            or clear_y < 0
            or clear_x + clear_width > tile_map.width
            or clear_y + clear_height > tile_map.height
            or not 0 <= sample_x < tile_map.width
            or sample_y < 0
            or sample_y + clear_height > tile_map.height
        ):
            raise ValueError(f"{where}: clear rectangle/sample is out of bounds")
        glyphs, text_width = text_glyphs(text, atlas, char_slots, where)
        if (
            x < clear_x
            or y < clear_y
            or x + text_width > clear_x + clear_width
            or y + ATLAS_CELL > clear_y + clear_height
        ):
            raise ValueError(f"{where}: atlas text does not fit its clear rectangle")

        diagonal = clear.get("fill") == "diagonal"
        column = clear.get("fill") == "column"
        by_row = clear.get("fill") == "row"
        for target_y in range(clear_y, clear_y + clear_height):
            background_y = sample_y + target_y - clear_y
            background = canvas[background_y][sample_x]
            if by_row:
                kept = [original_canvas[target_y][xx]
                        for xx in range(clear_x, clear_x + clear_width)
                        if original_canvas[target_y][xx] not in erase]
                if not kept:            # a row whose face is the shadow index itself
                    kept = [original_canvas[target_y][xx]
                            for xx in range(clear_x, clear_x + clear_width)
                            if original_canvas[target_y][xx] != stroke_index]
                if not kept:
                    raise ValueError(f"{where}: row {target_y} has no background pixel")
                background = max(set(kept), key=lambda v: (kept.count(v), -v))
            elif background in erase:
                raise ValueError(
                    f"{where}: background sample ({sample_x}, {background_y}) "
                    f"uses text index {background}"
                )
            for target_x in range(clear_x, clear_x + clear_width):
                if column and canvas[target_y][target_x] in erase:
                    kept = [original_canvas[yy][target_x]
                            for yy in range(clear_y, clear_y + clear_height)
                            if original_canvas[yy][target_x] not in erase]
                    if not kept:
                        raise ValueError(
                            f"{where}: column {target_x} has no background pixel")
                    background = max(set(kept), key=lambda v: (kept.count(v), -v))
                elif column:
                    continue
                if diagonal and canvas[target_y][target_x] in erase:
                    fill = _diagonal_fill(
                        original_canvas, erase, target_x, target_y,
                        clear_y, clear_y + clear_height - 1)
                    if fill is not None:
                        cell_index = (
                            (target_y // 8) * tile_map.width_tiles + target_x // 8
                        )
                        if (
                            safe_tiles is None
                            or (tile_map.entries[cell_index] & 0x3FF) in safe_tiles
                        ):
                            canvas[target_y][target_x] = fill
                        continue
                cell_index = (
                    (target_y // 8) * tile_map.width_tiles + target_x // 8
                )
                if (
                    safe_tiles is not None
                    and (tile_map.entries[cell_index] & 0x3FF) not in safe_tiles
                ):
                    continue
                if canvas[target_y][target_x] in erase:
                    canvas[target_y][target_x] = background

        for offset, pixels, slot in glyphs:
            origin_x = x + offset
            for glyph_y, row in enumerate(pixels):
                for glyph_x, value in enumerate(row):
                    target_x = origin_x + glyph_x
                    target_y = y + glyph_y
                    cell_index = (
                        (target_y // 8) * tile_map.width_tiles + target_x // 8
                    )
                    tile_index = tile_map.entries[cell_index] & 0x3FF
                    if value == 2 and shadow_index is None:
                        continue
                    if (
                        value
                        and safe_tiles is not None
                        and tile_index not in safe_tiles
                    ):
                        if value == 2 and clip_shadow:
                            continue
                        raise ValueError(
                            f"{where}: glyph reaches unapproved tile {tile_index} "
                            f"at ({target_x}, {target_y})"
                        )
                    if value == 1:
                        canvas[target_y][target_x] = stroke_index
                    elif value == 2:
                        canvas[target_y][target_x] = shadow_index
                    elif value != 0:
                        raise ValueError(
                            f"{where}: atlas slot {slot} contains unsupported value {value}"
                        )

    _apply_pixel_moves(canvas, table)

    if table.get("repack_tiles", False):
        return _repack_canvas(
            source,
            canvas,
            tile_map,
            where=str(table["file"]),
        )

    touched_cells = {
        (y // 8) * tile_map.width_tiles + (x // 8)
        for y in range(tile_map.height)
        for x in range(tile_map.width)
        if canvas[y][x] != original_canvas[y][x]
    }

    owners: dict[int, list[int]] = {}
    for cell_index, entry in enumerate(tile_map.entries):
        owners.setdefault(entry & 0x3FF, []).append(cell_index)

    output = bytearray(source)
    touched_tiles = {tile_map.entries[index] & 0x3FF for index in touched_cells}
    for tile_index in sorted(touched_tiles):
        renderings = {
            _encode_screen_cell(canvas, tile_map, cell_index)
            for cell_index in owners[tile_index]
        }
        if len(renderings) != 1:
            raise ValueError(
                f"{table['file']}: tile {tile_index} is shared by incompatible "
                f"screen cells {owners[tile_index]}"
            )
        start = tile_map.gfx_offset + tile_index * 32
        output[start:start + 32] = renderings.pop()
    return bytes(output)

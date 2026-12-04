"""Proportional Latin letters and digits on trampoline surfaces.

The ZH band of the 12x12 atlas carries the Latin letters, digits and ``% + - ( )``
that translated UI text uses (``VSBR``, ``V2``, ``NT等级5``, ``+20%`` ...).  Their
ink sits roughly centred in the 12px cell, which suits renderA-direct text
(dialogue, 12px pitch) but on trampoline surfaces — where the same line mixes
them with 8px renderB glyphs — reads as ``V S B R`` / ``N T等级 5``.  The old
cave advanced five slots (parens, S/E/D) by a hand-picked 6 or 8 px and every
other Latin cell by 12.

This module gives every one of those slots a **trampoline-only duplicate**:

* cell: the atlas cell moved left by ``shift`` so its ink starts in column 1,
  the renderB left bearing (``shift`` = first ink column - 1; S/E/D start in
  column 0, so they move right by one; an 11px-wide glyph keeps column 0 so
  its shadow column stays inside the cell);
* advance: bearing + ink width + shadow column = ink width + 2, the renderB
  grammar (the next glyph's bearing is the blank column).

The duplicates live in the retired JP atlas (ledger pool
``retired_atlas_trampoline_latin``) as a sorted table of
``(u16 slot, u8 advance, u8 0)`` records, terminated by ``0xFFFF``, followed by
the cells.  The advance-select routine of the trampoline cave
(``data/patches/code_patches.json`` @0x11A2A0, routine @0x0211A362) looks the
slot up; on a hit it advances ``advance`` px and draws duplicate ``i`` by
passing ``FAKE0 + i`` as the slot: the atlas blit 0x02013108 computes
``atlas_base + slot * 36`` with a 32-bit multiply, and FAKE0 is the (negative)
index that lands on ``CELLS_RAM``.  The cave's two literals are ``RAM`` and
``FAKE0``; gate ``trampoline_latin`` checks them against this module.

Why a duplicate cell instead of drawing the shared cell further left: the
pixel writer 0x02012FE4 also writes a cell's EMPTY pixels whenever ctx+0x64
bit 1 is clear, so a glyph drawn left of the pen could erase the previous
glyph's ink; a cell whose ink already starts at the bearing needs no
assumption about the context.  renderA-direct surfaces never reach the cave
and keep the centred cells.

Every renderer model takes the layout from :func:`layout` — ``{slot: (shift,
advance)}`` — so the gates, ``test/render_oracle.py`` and the guide draw what
the game draws.
"""
from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path

from . import font_atlas

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ATLAS_RAM = 0x023027A0          # relocated atlas (the blit's base literal)
RAM = 0x02120500                # table; the ID-name bank must end at or before it
LIMIT = 0x02121000              # briefing bank
POOL = "retired_atlas_trampoline_latin"
CAPACITY = 64                   # table records (fixed, so FAKE0 is a constant)
CELL = font_atlas.CELL_BYTES
ZH_BAND_MIN = 2196
CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789%+-()")
TABLE_BYTES = 4 * (CAPACITY + 1)


def _cells_ram() -> int:
    ram = RAM + TABLE_BYTES
    while (ram - ATLAS_RAM) % CELL:
        ram += 1
    return ram


CELLS_RAM = _cells_ram()
FAKE0 = (CELLS_RAM - ATLAS_RAM) // CELL
SIZE = CELLS_RAM + CAPACITY * CELL - RAM
assert RAM + SIZE <= LIMIT


def _rows(cell: bytes) -> list[list[int]]:
    return [[(cell[(y * 12 + x) // 4] >> (((y * 12 + x) % 4) * 2)) & 3
             for x in range(12)] for y in range(12)]


def _pack(rows: list[list[int]]) -> bytes:
    raw = bytearray(CELL)
    for i in range(144):
        raw[i // 4] |= rows[i // 12][i % 12] << ((i % 4) * 2)
    return bytes(raw)


def shift_rows(rows: list[list[int]], shift: int) -> list[list[int]]:
    """Cell rows moved left by ``shift`` (right when negative), zero-filled."""
    return [[r[x + shift] if 0 <= x + shift < len(r) else 0 for x in range(len(r))]
            for r in rows]


def latin_slots(charmap: dict) -> dict[int, str]:
    """ZH-band slots whose encodable identity is a Latin letter, digit or % + - ( )."""
    out = {}
    for ch, slot in charmap["two_byte_zh"].items():
        if ch in CHARS and int(slot) >= ZH_BAND_MIN:
            out[int(slot)] = ch
    return dict(sorted(out.items()))


@lru_cache(maxsize=None)
def _entries(data_dir: Path) -> tuple:
    import json
    atlas = font_atlas.load_effective_atlas(data_dir)
    charmap = json.loads((data_dir / "charmap.json").read_text(encoding="utf-8"))
    out = []
    for slot, ch in latin_slots(charmap).items():
        rows = _rows(atlas[slot * CELL:(slot + 1) * CELL])
        xs = [x for r in rows for x, v in enumerate(r) if v == 1]
        if not xs:
            raise ValueError(f"Latin slot {slot} {ch!r} has no ink")
        x0, x1 = min(xs), max(xs)
        # ink from column 1, unless that would push the shadow column past 11
        shift = max(x0 - 1, x1 - 10)
        advance = x1 - shift + 2            # bearing + ink + shadow column
        out.append((slot, ch, shift, advance, _pack(shift_rows(rows, shift))))
    if len(out) > CAPACITY:
        raise ValueError(f"{len(out)} trampoline Latin slots > capacity {CAPACITY}")
    return tuple(out)


def layout(data_dir: Path = DATA_DIR) -> dict[int, tuple[int, int]]:
    """slot -> (shift, advance) for every trampoline Latin duplicate."""
    return {s: (shift, adv) for s, _, shift, adv, _ in _entries(Path(data_dir))}


def advances(data_dir: Path = DATA_DIR) -> dict[int, int]:
    """slot -> trampoline advance (px); atlas slots not listed advance 12."""
    return {s: adv for s, (_, adv) in layout(data_dir).items()}


def build(data_dir: Path = DATA_DIR) -> bytes:
    """The SIZE-byte blob written at RAM: table, padding, cells, zero tail."""
    entries = _entries(Path(data_dir))
    blob = bytearray(SIZE)
    for i, (slot, _, _, adv, _) in enumerate(entries):
        struct.pack_into("<HBB", blob, 4 * i, slot, adv, 0)
    struct.pack_into("<HBB", blob, 4 * len(entries), 0xFFFF, 0, 0)
    for i, (*_, cell) in enumerate(entries):
        off = CELLS_RAM - RAM + i * CELL
        blob[off:off + CELL] = cell
    return bytes(blob)

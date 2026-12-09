"""The renderA (12x12) atlas as the build loads it.

``data/font/atlas12.bin`` holds one cell per registered character
(build/regenerate_gamehanfont_atlas.py, from data/charmap.json ``two_byte_zh``
as laid out by build/relayout_renderA.py).  One layer is composed over it in
memory: the Latin redraws (``data/font/latin_glyphs.json``), each cell with its
own old-cell contract.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


CELL_BYTES = 36
ATLAS_SLOTS = 4320
ATLAS_REL = Path("font/atlas12.bin")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cell(atlas: bytes | bytearray, slot: int) -> bytes:
    start = slot * CELL_BYTES
    return bytes(atlas[start:start + CELL_BYTES])


def _replace_cell(
    target: bytearray,
    *,
    slot: int,
    payload: bytes,
    old_sha256: str,
    what: str,
) -> None:
    """Apply one cell contract while accepting an already-composed input."""
    current = _cell(target, slot)
    if current == payload:
        return
    current_hash = sha256(current)
    if current_hash != old_sha256:
        raise ValueError(
            f"{what} target drifted at slot {slot}: "
            f"{current_hash} != {old_sha256}"
        )
    start = slot * CELL_BYTES
    target[start:start + CELL_BYTES] = payload


def load_effective_atlas(data_dir: Path | str) -> bytes:
    """The committed base atlas with the Latin layer composed over it."""
    data_dir = Path(data_dir)
    return load_effective_atlas_from((data_dir / ATLAS_REL).read_bytes(), data_dir)


def load_effective_atlas_from(atlas: bytes, data_dir: Path | str) -> bytes:
    if len(atlas) != ATLAS_SLOTS * CELL_BYTES:
        raise ValueError(f"atlas size {len(atlas)} != {ATLAS_SLOTS * CELL_BYTES}")
    latin_path = Path(data_dir) / LATIN_PLAN_REL
    if latin_path.exists():
        atlas = compose_latin_glyphs(
            atlas, json.loads(latin_path.read_text(encoding="utf-8")))
    return atlas


# ---------------------------------------------------------------------------
# Latin redraw layer: hand-drawn replacements for malformed ZH-band Latin cells
# ---------------------------------------------------------------------------

LATIN_PLAN_REL = Path("font/latin_glyphs.json")


def shadowed_cell(ink: list[str]) -> bytes:
    """12 strings of 12 chars ('#' stroke) -> 36-byte 2bpp cell with the JP
    drop shadow (stroke dilated right / down / down-right, value 2)."""
    if len(ink) != 12 or any(len(r) != 12 or set(r) - {"#", "."} for r in ink):
        raise ValueError("a Latin cell is 12 rows of 12 '#'/'.' characters")
    px = [[1 if c == "#" else 0 for c in r] for r in ink]
    for y in range(12):
        for x in range(12):
            if px[y][x] == 0 and any(
                    0 <= y - dy and 0 <= x - dx and ink[y - dy][x - dx] == "#"
                    for dy, dx in ((0, 1), (1, 0), (1, 1))):
                px[y][x] = 2
    raw = bytearray(CELL_BYTES)
    for i in range(144):
        raw[i // 4] |= px[i // 12][i % 12] << ((i % 4) * 2)
    return bytes(raw)


def compose_latin_glyphs(source: bytes, plan: dict) -> bytes:
    """Return ``source`` with the Latin redraw layer applied (per-cell contracts)."""
    target = bytearray(source)
    for entry in plan["cells"]:
        _replace_cell(target, slot=int(entry["slot"]), payload=shadowed_cell(entry["ink"]),
                      old_sha256=entry["old_cell_sha256"],
                      what=f"Latin redraw {entry['char']!r}")
    return bytes(target)

"""Deterministic composition for optional glyph layers over the base atlas.

The committed ``data/font/atlas12.bin`` stays byte-identical to the shared
baseline.  Feature-specific glyph plans are applied in memory by every build
consumer, which lets independently developed branches add disjoint glyphs
without creating an unavoidable binary merge conflict.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


CELL_BYTES = 36
ATLAS_SLOTS = 4320
ATLAS_REL = Path("font/atlas12.bin")
TITLE_PLAN_REL = Path("font/stage_title_glyphs.json")
BIO_PLAN_REL = Path("font/bio_glyphs.json")
MODE1_PLAN_REL = Path("font/mode1_glyphs.json")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cell(atlas: bytes | bytearray, slot: int) -> bytes:
    start = slot * CELL_BYTES
    return bytes(atlas[start:start + CELL_BYTES])


def _payload(entry: dict, what: str) -> bytes:
    payload = bytes.fromhex(entry["cell_hex"])
    if len(payload) != CELL_BYTES:
        raise ValueError(
            f"{what} payload has {len(payload)} bytes, expected {CELL_BYTES}"
        )
    return payload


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


def compose_title_glyphs(source: bytes, plan: dict) -> bytes:
    """Return ``source`` with the chapter-title glyph layer composed over it.

    Contracts are asserted per touched cell rather than against one whole-file
    hash.  Therefore an atlas carrying unrelated changes from another branch is
    accepted, while any true collision in a title-owned cell is rejected.
    """
    if len(source) != ATLAS_SLOTS * CELL_BYTES:
        raise ValueError(
            f"atlas size {len(source)} != {ATLAS_SLOTS * CELL_BYTES}"
        )

    target = bytearray(source)

    # Moves are performed before their old ZH cells are reused by mints.
    for move in plan["moves"]:
        char = move["char"]
        from_slot = int(move["from_slot"])
        to_slot = int(move["to_slot"])
        payload = _payload(move, f"move {char!r}")
        if sha256(payload) != move["source_cell_sha256"]:
            raise ValueError(f"move payload hash drifted for {char!r}")
        if _cell(target, to_slot) != payload:
            source_cell = _cell(source, from_slot)
            if source_cell != payload:
                raise ValueError(f"move source drifted for {char!r}")
            _replace_cell(
                target,
                slot=to_slot,
                payload=payload,
                old_sha256=move["target_old_cell_sha256"],
                what=f"move {char!r}",
            )

    for mint in plan["mints"]:
        char = mint["char"]
        payload = _payload(mint, f"mint {char!r}")
        if sha256(payload) != mint["new_cell_sha256"]:
            raise ValueError(f"mint payload hash drifted for {char!r}")
        _replace_cell(
            target,
            slot=int(mint["slot"]),
            payload=payload,
            old_sha256=mint["old_cell_sha256"],
            what=f"mint {char!r}",
        )

    for promotion in plan["promotions"]:
        char = promotion["char"]
        source_slot = int(promotion["from_slot"])
        payload = _payload(promotion, f"promotion {char!r}")
        if sha256(payload) != promotion["source_cell_sha256"]:
            raise ValueError(f"promotion payload hash drifted for {char!r}")
        if _cell(target, int(promotion["slot"])) != payload:
            if _cell(source, source_slot) != payload:
                raise ValueError(f"promotion source drifted for {char!r}")
            _replace_cell(
                target,
                slot=int(promotion["slot"]),
                payload=payload,
                old_sha256=promotion["old_cell_sha256"],
                what=f"promotion {char!r}",
            )

    for restore in plan["restores"]:
        payload = _payload(restore, f"restore slot {restore['slot']}")
        if sha256(payload) != restore["new_cell_sha256"]:
            raise ValueError(
                f"restore payload hash drifted at slot {restore['slot']}"
            )
        _replace_cell(
            target,
            slot=int(restore["slot"]),
            payload=payload,
            old_sha256=restore["old_cell_sha256"],
            what="restore",
        )

    for reuse in plan.get("native_reuses", []):
        slot = int(reuse["slot"])
        if sha256(_cell(target, slot)) != reuse["cell_sha256"]:
            raise ValueError(
                f"native glyph reuse drifted for {reuse['char']!r} "
                f"at slot {slot}"
            )

    result = bytes(target)
    if sha256(source) == plan["source_atlas_sha256"]:
        result_hash = sha256(result)
        if result_hash != plan["target_atlas_sha256"]:
            raise ValueError(
                "stage-title glyph target atlas hash mismatch: "
                f"{result_hash} != {plan['target_atlas_sha256']}"
            )
    return result


def load_effective_atlas(data_dir: Path | str) -> bytes:
    """Load the base atlas and compose the checked-in layers: chapter-title
    glyphs, encyclopedia-bio glyphs (``data/font/bio_glyphs.json``), mode1
    glyph moves (``data/font/mode1_glyphs.json``), then the Latin redraws
    (``data/font/latin_glyphs.json``)."""
    data_dir = Path(data_dir)
    source = (data_dir / ATLAS_REL).read_bytes()
    atlas = source
    plan_path = data_dir / TITLE_PLAN_REL
    if plan_path.exists():
        atlas = compose_title_glyphs(
            atlas, json.loads(plan_path.read_text(encoding="utf-8")))
    bio_path = data_dir / BIO_PLAN_REL
    if bio_path.exists():
        atlas = compose_bio_glyphs(
            atlas, json.loads(bio_path.read_text(encoding="utf-8")))
    mode1_path = data_dir / MODE1_PLAN_REL
    if mode1_path.exists():
        atlas = compose_mode1_glyphs(
            atlas, json.loads(mode1_path.read_text(encoding="utf-8")))
    latin_path = data_dir / LATIN_PLAN_REL
    if latin_path.exists():
        atlas = compose_latin_glyphs(
            atlas, json.loads(latin_path.read_text(encoding="utf-8")))
    return atlas


def compose_bio_glyphs(source: bytes, plan: dict) -> bytes:
    """Return ``source`` with the encyclopedia-bio glyph layer applied.

    Each mint paints a GameHanFont cell into a JP-band cell whose token no
    text uses; the character is confined to the renderA-direct bio banks
    (``allowed_text_sources``, enforced by test/test_bio_glyphs.py)."""
    target = bytearray(source)
    for mint in plan["mints"]:
        char = mint["char"]
        payload = _payload(mint, f"bio mint {char!r}")
        if sha256(payload) != mint["new_cell_sha256"]:
            raise ValueError(f"bio mint payload hash drifted for {char!r}")
        _replace_cell(target, slot=int(mint["slot"]), payload=payload,
                      old_sha256=mint["old_cell_sha256"], what=f"bio mint {char!r}")
    return bytes(target)


def compose_mode1_glyphs(source: bytes, plan: dict) -> bytes:
    """Return ``source`` with the mode1 glyph layer applied: hanzi only
    renderA-direct (mode1) text draws, moved from their ZH-band ``from_slot``
    into JP-band cells no built text draws (build/move_mode1_glyphs.py).
    Same per-cell contracts as the bio layer."""
    target = bytearray(source)
    for mint in plan["mints"]:
        char = mint["char"]
        payload = _payload(mint, f"mode1 mint {char!r}")
        if sha256(payload) != mint["new_cell_sha256"]:
            raise ValueError(f"mode1 mint payload hash drifted for {char!r}")
        _replace_cell(target, slot=int(mint["slot"]), payload=payload,
                      old_sha256=mint["old_cell_sha256"], what=f"mode1 mint {char!r}")
    return bytes(target)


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

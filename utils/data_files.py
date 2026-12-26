"""Builders for the miscellaneous translated NitroFS data files.

Thirty-two flat data files outside the stage-dialogue (_STG*) system carry
translated content: battle-voice barks, battle cut-in quotes, ID command /
ability effect labels, special ability & defense descriptions, encyclopedia
biographies, weapon and part names, and a handful of raw-tile UI graphics.
Their translation data lives under ``data/zh/files/`` in seven JSON layouts:

  * ``edits``         — in-place rewrites of a fixed-layout text bank: each edit
                        re-encodes ``zh`` (utils.text_codec) at ``offset`` and
                        0x00-pads it to the original run's ``size``; the file
                        keeps its JP length.  The four effect banks
                        (1da/1db/1df/1e0) are packed instead (``bank_layout``):
                        an edit may outgrow its run, records are repacked and
                        the arm9 offset tables rewritten.
  * ``cutin_groups``  — full rebuild of the battle cut-in quote bank: the file is
                        the concatenation of all records, each ``header`` +
                        encoded ``zh`` + terminator ``00 03 00 01`` + zero padding
                        to a 4-byte boundary. Records may grow; the matching
                        record-offset table lives in the code binary image.
  * ``table``         — full rebuild of a fixed-total-size name table: entries
                        written at explicit offsets, 0x00-padded to their slots.
  * ``bio_bank``      — full rebuild of an encyclopedia biography bank from
                        explicit record offsets and encoded Chinese prose,
                        preserving the source file's total size.
  * ``graphics``      — raw-tile bitmap repaints (not text): each region carries
                        the original bytes (``jp_hex``, asserted before writing)
                        and the replacement bytes (``zh_hex``).
  * ``atlas_graphics`` — static BG labels rebuilt directly from committed
                        12x12 atlas cells, with explicit text boxes. Shared-tile
                        resources use a fixed-capacity copy-on-write repack
                        (no host font rasterizer and no file growth).
  * ``settings_graphics`` — paired system-settings BG canvases repainted from
                        semantic labels and button styles, then copy-on-write
                        repacked inside each source resource's tile capacity.
  * ``save_load_graphics`` — the compressed save/load BG tile set and all of
                        its shared layouts rebuilt atomically inside the
                        original fixed-size container.
  * ``name_list``     — system-screen name lists (sound-mode BGM/SE titles,
                        free-battle stages, dev-tree systems) rebuilt by
                        utils.system_text from explicit per-entry zh / hex;
                        44a/b40 offset tables live in the code binary.

Text fields use the game text codec (utils.text_codec): plain characters plus
byte-faithful escapes — ``{00}`` separators/padding, ``{03}``/``{04}`` control
bytes, ``{F0:n}`` dictionary macros, ``{SLOT:n}`` glyph slots without a charmap
character. Every ``zh`` field re-encodes to the exact target bytes; a record
that cannot round-trip through the codec would carry ``zh_hex`` instead
(none currently do).

Public API:
    build_data_file(name, jp_bytes) -> bytes
        Rebuild data file ``name`` (e.g. "1dc.bin") from its Japanese original,
        self-checked against data/manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import struct
from functools import lru_cache
from pathlib import Path

from . import (
    font_atlas,
    save_load_graphics,
    settings_graphics,
    static_graphics,
    system_text,
    text_codec,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FILES_DIR = DATA_DIR / "zh" / "files"

#: data file name -> JSON table (relative to data/files/) that rebuilds it.
DATA_FILE_TABLES = {
    "0.bin": "barks/0.json",
    "1.bin": "barks/1.json",
    "1dd.bin": "barks/1dd.json",
    "1de.bin": "barks/1de.json",
    "c4f.bin": "barks/c4f.json",
    "1da.bin": "battle/ability_cards.json",
    "1db.bin": "battle/command_effects.json",
    "1dc.bin": "battle/cutin_quotes.json",
    "1df.bin": "battle/special_abilities.json",
    "1e0.bin": "battle/special_defenses.json",
    "31e.bin": "library/weapon_names.json",
    "324.bin": "library/character_bios.json",
    "c4b.bin": "library/unit_bios.json",
    "b6e.bin": "hangar/part_names.json",
    "b6f.bin": "hangar/part_captions.json",
    "21e.bin": "system/21e.json",                  # GP02 weapon animation records
    "42d.bin": "graphics/42d.json",
    "388.bin": "graphics/388.json",
    "c43.bin": "graphics/c43.json",
    "3d3.bin": "graphics/3d3.json",
    "3d4.bin": "graphics/3d4.json",
    "3d5.bin": "graphics/3d5.json",
    "3d6.bin": "graphics/3d6.json",
    "3d7.bin": "graphics/3d7.json",
    "3e3.bin": "graphics/3e3.json",
    "3e4.bin": "graphics/3e4.json",
    "478.bin": "graphics/478.json",
    "48a.bin": "graphics/48a.json",
    "c34.bin": "graphics/c34.json",
    "38d.bin": "graphics/38d.json",
    "38f.bin": "graphics/38f.json",
    "39a.bin": "graphics/39a.json",
    "39b.bin": "graphics/39b.json",
    "39d.bin": "graphics/39d.json",
    "3a8.bin": "graphics/3a8.json",
    "3b0.bin": "graphics/3b0.json",
    "3b6.bin": "graphics/3b6.json",
    "3b7.bin": "graphics/3b7.json",
    "3b9.bin": "graphics/3b9.json",
    "3bb.bin": "graphics/3bb.json",
    "3bd.bin": "graphics/3bd.json",
    "3be.bin": "graphics/3be.json",
    "3bf.bin": "graphics/3bf.json",
    "3c4.bin": "graphics/3c4.json",
    "3c5.bin": "graphics/3c5.json",
    "3c6.bin": "graphics/3c6.json",
    "3ca.bin": "graphics/3ca.json",
    "3e1.bin": "graphics/3e1.json",
    "3eb.bin": "graphics/3eb.json",
    "3ec.bin": "graphics/3ec.json",
    "3ed.bin": "graphics/3ed.json",
    "3ef.bin": "graphics/3ef.json",
    "3f0.bin": "graphics/3f0.json",
    "42e.bin": "graphics/42e.json",
    "433.bin": "graphics/433.json",
    "48e.bin": "graphics/48e.json",
    "48f.bin": "graphics/48f.json",
    "37c.bin": "graphics/37c.json",
    "380.bin": "graphics/380.json",
    "385.bin": "graphics/385.json",
    "45b.bin": "graphics/45b.json",
    "421.bin": "graphics/421.json",
    "496.bin": "graphics/496.json",
    "474.bin": "graphics/474.json",
    "49f.bin": "graphics/49f.json",
    "486.bin": "graphics/486.json",
    "215.bin": "graphics/215.json",
    "216.bin": "graphics/216.json",
    "210.bin": "graphics/210.json",
    "214.bin": "graphics/214.json",
    "4a2.bin": "graphics/4a2.json",
    "4a1.bin": "graphics/4a1.json",
    "217.bin": "graphics/217.json",
    "426.bin": "graphics/426.json",
    "431.bin": "graphics/431.json",
    "4af.bin": "graphics/4af.json",
    "320.bin": "graphics/320.json",
    "4d7.bin": "graphics/4d7.json",
    "211.bin": "graphics/211.json",
    "212.bin": "graphics/212.json",
    "316.bin": "graphics/316.json",
    "398.bin": "graphics/398.json",
    "46a.bin": "graphics/46a.json",
    "4d5.bin": "graphics/4d5.json",
    "476.bin": "graphics/476.json",
    "313.bin": "graphics/313.json",
    "31f.bin": "graphics/31f.json",
    "424.bin": "graphics/424.json",
    "c2c.bin": "graphics/c2c.json",
    "425.bin": "graphics/425.json",
    "4b3.bin": "graphics/4b3.json",
    "44f.bin": "graphics/44f.json",
    "42b.bin": "graphics/42b.json",
    "48b.bin": "graphics/48b.json",
    "489.bin": "graphics/489.json",
    "4a5.bin": "graphics/4a5.json",
    "488.bin": "graphics/488.json",
    "42f.bin": "graphics/42f.json",
    "3bc.bin": "graphics/3bc.json",
    "43c.bin": "graphics/43c.json",
    "443.bin": "graphics/443.json",
    "437.bin": "graphics/437.json",
    "444.bin": "graphics/444.json",
    "439.bin": "graphics/439.json",
    "43a.bin": "graphics/43a.json",
    "442.bin": "graphics/442.json",
    "c35.bin": "graphics/c35.json",
    "c2f.bin": "graphics/c2f.json",
    "1ea.bin": "system/1ea.json",
    "b74.bin": "system/b74.json",
    "44a.bin": "system/44a.json",
    "b40.bin": "system/b40.json",
}

CUTIN_TERMINATOR = b"\x00\x03\x00\x01"


@lru_cache(maxsize=None)
def _load_table(relpath: str) -> dict:
    return json.loads((FILES_DIR / relpath).read_text(encoding="utf-8"))


# Mode0 text banks: the in-battle effect / command card readers and the hangar
# parts list draw every code from the 8x16 renderB font, never the 12x12 atlas
# (atlas slot 206 = 兵, renderB 206 = 無).  Their zh strings are renderB text
# in the notation of utils/renderb_names.encode_bank: a hanzi is its name-face
# glyph (data/font/idname_glyphs.json), kana / Latin / digits the native
# renderB glyph, {00} {03} the line framing, {F0:n} a DICT_SYS macro.  No
# record passes through the renderA table (data/charmap.json).
#
# A description-bank record (fixed layout, read at precomputed offsets) also
# commits its bytes as zh_hex, the verbatim build input; gate
# idcmd_name_glyphs holds encode_bank(zh) == zh_hex and
# build/encode_renderb_names.py refreshes zh_hex after a zh edit.
BANK_SURFACE_FILES = {"1da.bin", "1db.bin", "1df.bin", "1e0.bin"}

# Hangar parts (names b6e, captions b6f; utils/extract/walkers.parts) carry zh
# only and are encoded at build time.  The spare records (JP 予備N) keep
# their JP bytes.
MODE0_TEXT_FILES = {"b6e.bin", "b6f.bin"}
#: every file whose text a mode0 reader draws: renderB text
RENDERB_FILES = BANK_SURFACE_FILES | MODE0_TEXT_FILES


def text_surface(file_name: str) -> str:
    """Code table of a data file's zh text: "renderb" for mode0 readers
    (utils/renderb_names.encode_bank), "stage" for the renderA table."""
    return "renderb" if file_name in RENDERB_FILES else "stage"


def _record_bytes(rec: dict, surface: str = "stage") -> bytes:
    """Encoded payload of one JSON record: zh_hex verbatim, else zh text
    through its surface's own table."""
    if "zh_hex" in rec:
        return bytes.fromhex(rec["zh_hex"])
    if surface == "renderb":
        from . import renderb_names
        return renderb_names.encode_bank(rec["zh"])
    # flat text banks tolerate 0x15-low glyph tokens (no stage-script framing)
    return text_codec.encode(rec["zh"], allow_low15=True, surface=surface)


# Battle line scripts: BtlLine_Next (0x02065750) walks these files token by token —
# a nonzero byte is a glyph (two bytes from 0xE0), a 0x00 always takes the next byte
# as its control op (00 03 line break, 00 01/02 end, 00 05/06 + u16, any other pair
# a no-op) — and hands each line to MsgWin_DrawText, which draws every code 0x01-0xDF
# as that 12x12 atlas cell.  Every in-place slot of these files is followed by the
# JP line break 00 03.  An odd run of 0x00 padding pairs its last zero with that
# 00, leaving 03 to be drawn as the glyph 。.  Zero pairs can not fix an odd
# remainder (every invisible construct is 2 or 4 bytes; header/terminator positions
# are pinned by gate battle_voice_structure), so the first padding byte becomes the
# 0x01 blank cell (empty atlas cell, docs/TEXT_SYSTEM.md): invisible at the end of
# the line, and the rest of the padding is even again.
# (1dd.bin awakening talk is read by a different path and is not listed.)
BTLLINE_FILES = {"0.bin", "1.bin", "1de.bin", "c4f.bin"}
BLANK_CELL = 0x01


def _btlline_tokens(data: bytes):
    """(start, end) of each BtlLine_Next token of ``data``; ``end`` exceeds
    len(data) when the last token runs past it."""
    i = 0
    while i < len(data):
        if data[i] == 0:
            op = data[i + 1] if i + 1 < len(data) else None
            width = 4 if op in (5, 6) else 2
        else:
            width = 2 if data[i] >= 0xE0 else 1
        yield i, i + width
        i += width


def _btlline_aligned(data: bytes) -> bool:
    """True when BtlLine_Next's walk over ``data`` ends exactly at its end, so the
    following 00 03 is read as the line break it is in the JP file."""
    return all(end <= len(data) for _, end in _btlline_tokens(data))


def _btlline_slot(payload: bytes, size: int, jp_slot: bytes, where: str) -> bytes:
    """``payload`` zero-padded to ``size`` so that BtlLine_Next leaves the slot on a
    token boundary, like the JP slot it replaces."""
    if not _btlline_aligned(jp_slot):
        raise ValueError(f"{where}: JP slot does not end on a BtlLine token boundary")
    out = bytearray(payload + b"\x00" * (size - len(payload)))
    if not _btlline_aligned(out):
        # first token from which the slot holds only zeros: the padding run
        tail = next((start for start, _ in _btlline_tokens(bytes(out))
                     if not any(out[start:])), len(out))
        if tail >= len(out):
            raise ValueError(f"{where}: no padding byte to realign the closing 00 03")
        out[tail] = BLANK_CELL
        if not _btlline_aligned(out):
            raise ValueError(f"{where}: padding still leaves the closing 00 03 misread")
    return bytes(out)


def _write_padded(buf: bytearray, offset: int, payload: bytes, size: int, where: str):
    if len(payload) > size:
        raise ValueError(f"{where}: encoded payload {len(payload)} B exceeds its {size}-byte slot")
    buf[offset:offset + size] = payload + b"\x00" * (size - len(payload))


def _canonical_record(rec: bytes) -> bytes:
    """An effect-bank record in the JP's own grammar: a line ends ``00 03``, so a
    zero run in front of a ``03`` carries one zero (in-place payloads padded it
    to their slot), and the record keeps one trailing zero at most.  The
    drawers find line k by scanning for the k-th ``00 03`` and draw a line up to
    its first ``00``, so the rendering is unchanged (a 2-byte token never has a
    0x00 low byte)."""
    out = bytearray()
    i = 0
    while i < len(rec):
        b = rec[i]
        if b >= 0xE0 and i + 1 < len(rec):
            out += rec[i:i + 2]
            i += 2
            continue
        if b == 0:
            j = i
            while j < len(rec) and rec[j] == 0:
                j += 1
            keep = 1 if j == len(rec) or rec[j] == 0x03 else j - i
            out += b"\0" * keep
            i = j
            continue
        out.append(b)
        i += 1
    return bytes(out)


def bank_records(table: dict, jp: bytes, jp_arm9: bytes) -> tuple[list[bytes], bytes]:
    """Every record of effect bank ``table`` (1da/1db/1df/1e0) in the JP's own
    grammar, plus the JP bytes past the last record.

    Every edit lies inside one JP record (the arm9 offset tables give the
    records).  A payload up to its JP ``size`` is written in place, 0x00-padded
    as before; a longer one grows its record.  Each record is then brought to
    the JP grammar (``_canonical_record``)."""
    from .extract.walkers import effect_bank_offsets

    name = table["file"]
    bounds = effect_bank_offsets(jp_arm9, name, len(jp))
    buf = bytearray(jp)
    grown: dict[int, tuple[bytes, int]] = {}
    for rec in table["edits"]:
        off, size = int(rec["offset"], 16), rec["size"]
        where = f"{name} edit @{rec['offset']}"
        if "zh_hex" not in rec:
            raise ValueError(f"{where}: trampoline-surface record must carry zh_hex")
        k = max(i for i, b in enumerate(bounds[:-1]) if b <= off)
        if off + size > bounds[k + 1]:
            raise ValueError(f"{where}: edit spans the JP record end {bounds[k + 1]:#x}")
        payload = _record_bytes(rec, "renderb")
        if len(payload) <= size:
            buf[off:off + size] = payload + b"\0" * (size - len(payload))
        else:
            grown[off] = (payload, size)
    recs = []
    for a, b in zip(bounds, bounds[1:]):
        rec, pos = bytearray(), a
        for off in sorted(o for o in grown if a <= o < b):
            payload, size = grown[off]
            rec += buf[pos:off] + payload
            pos = off + size
        rec += buf[pos:b]
        recs.append(_canonical_record(bytes(rec)))
    return recs, jp[bounds[-1]:]


def _pad4(n: int) -> int:
    return n + (-n % 4)


def bank_split(recs: list[bytes], tail: bytes, jp_len: int) -> set[int]:
    """Records that leave the file: none while the packed bank fits its JP
    size (the loaders place the four banks back to back in fixed slots, and
    1e0/1df are boot-resident); otherwise the longest records, longest first
    (ties: higher index), until the rest fits.  They live in pool A
    (utils/renderb_names.bank_overflow_layout) and both arm9 table copies aim
    there through their reader's constant base (layout.EFFECT_BANK_BASES)."""
    total = sum(_pad4(len(r)) for r in recs) + len(tail)
    moved: set[int] = set()
    for k in sorted(range(len(recs)), key=lambda i: (-len(recs[i]), -i)):
        if total <= jp_len:
            break
        moved.add(k)
        total -= _pad4(len(recs[k]))
    if total > jp_len:
        raise ValueError(f"packed bank {total} B exceeds its JP size {jp_len} B")
    return moved


def bank_layout(table: dict, jp: bytes, jp_arm9: bytes,
                moved: dict[int, int] | None = None) -> tuple[bytes, list]:
    """Packed effect bank and its record offsets + end sentinel.

    The records (``bank_records``) are concatenated on 4-byte boundaries,
    followed by the JP bytes past the last record; the file keeps its JP size.
    ``moved`` maps a record index to its pool A RAM address (the committed
    entries utils/renderb_names.bank_overflow_layout packs; None = the split,
    addresses not needed, as for the file builder); such a record is not in the file and its offset is
    ``("ram", address)`` — utils.arm9_layout turns it into a per-copy word.
    The same function feeds the builder and the table writer, so the two
    table copies always match the bytes."""
    name = table["file"]
    recs, tail = bank_records(table, jp, jp_arm9)
    want = bank_split(recs, tail, len(jp))
    if moved is None:
        moved = {k: None for k in want}
    if want != set(moved):
        raise ValueError(f"{name}: pool A overflow records {sorted(moved)} differ from the "
                         f"split {sorted(want)}")
    out = bytearray()
    offsets: list = []
    for k, rec in enumerate(recs):
        if k in moved:
            offsets.append(("ram", moved[k]))
            continue
        offsets.append(len(out))
        out += rec
        out += b"\0" * (-len(out) % 4)
    offsets.append(len(out))
    out += tail
    if len(out) > len(jp):
        raise ValueError(f"{name}: packed bank {len(out)} B exceeds its JP size {len(jp)} B")
    return bytes(out) + b"\0" * (len(jp) - len(out)), offsets


BARK_FILES = {"0.bin", "1.bin", "1dd.bin", "1de.bin", "c4f.bin"}


def bark_layout(table: dict, jp: bytes, jp_arm9: bytes) -> tuple[bytes, list[int]]:
    """Bark file and its record offsets + end sentinel.

    An edit up to its JP ``size`` is written in place exactly as before
    (0x00-padded, BtlLine-realigned); a longer one grows its record: the
    payload replaces the slot (it ends on a token boundary, so the JP 00 03
    after it stays an op), the record's zero tail after its terminator is
    re-padded to 4 bytes and the records after it move.  With no grown edit
    the file is the in-place rewrite, byte for byte.  The builder and
    utils.arm9_layout's table writer share this function."""
    from .extract import layout as L
    from .extract.walkers import bark_offsets

    name = table["file"]
    bounds = bark_offsets(jp_arm9, name, len(jp))
    buf = bytearray(jp)
    grown: dict[int, tuple[bytes, int]] = {}
    for rec in table["edits"]:
        off, size = int(rec["offset"], 16), rec["size"]
        where = f"{name} edit @{rec['offset']}"
        payload = _record_bytes(rec, text_surface(name))
        if len(payload) > size:
            grown[off] = (payload, size)
            continue
        if name in BTLLINE_FILES:
            payload = _btlline_slot(payload, size, jp[off:off + size], where)
        _write_padded(buf, off, payload, size, where)
    if not grown:
        return bytes(buf), bounds
    out = bytearray()
    offsets = []
    for a, b in zip(bounds, bounds[1:]):
        hits = sorted(o for o in grown if a <= o < b)
        if hits:
            rec, pos = bytearray(), a
            for off in hits:
                payload, size = grown[off]
                if off + size > b:
                    raise ValueError(f"{name} edit @{off:#x}: spans the JP record end {b:#x}")
                rec += buf[pos:off] + payload
                pos = off + size
            rec += buf[pos:b]
            rec = bytearray(bytes(rec).rstrip(b"\0"))
            if rec[-2:] not in (b"\x00\x01", b"\x00\x02"):
                raise ValueError(f"{name} record @{a:#x}: grown record lost its terminator")
            rec += b"\0" * (-len(rec) % 4)
        else:
            rec = buf[a:b]
        if len(rec) > L.BARK_RECORD_MAX[name]:
            raise ValueError(f"{name} record @{a:#x}: {len(rec)} B exceeds its reader's "
                             f"{L.BARK_RECORD_MAX[name]} B")
        offsets.append(len(out))
        out += rec
    offsets.append(len(out))
    if len(out) > L.BARK_FILE_MAX.get(name, 1 << 30):
        raise ValueError(f"{name}: {len(out)} B exceeds its load buffer "
                         f"({L.BARK_FILE_MAX[name]} B)")
    return bytes(out), offsets


def _build_edits(table: dict, jp: bytes, jp_arm9: bytes | None = None) -> bytes:
    """In-place text-bank rewrite (effect banks: packed, see bank_layout;
    barks: records may grow, see bark_layout)."""
    if table["file"] in BANK_SURFACE_FILES | BARK_FILES:
        if jp_arm9 is None:
            raise ValueError(f"{table['file']}: the record layout needs the JP arm9")
        layout = bank_layout if table["file"] in BANK_SURFACE_FILES else bark_layout
        return layout(table, jp, jp_arm9)[0]
    buf = bytearray(jp)
    for rec in table["edits"]:
        off = int(rec["offset"], 16)
        where = f"{table['file']} edit @{rec['offset']}"
        payload = _record_bytes(rec, text_surface(table["file"]))
        _write_padded(buf, off, payload, rec["size"], where)
    if "append" in table:
        # bytes past a bank's JP end land in whatever the loader's buffer holds
        # next (1da's copy sat in the status screen's g_FileBuf+0x4524 scratch)
        raise ValueError(f"{table['file']}: appending past the JP file end is not supported")
    return bytes(buf)


def _build_cutin_groups(table: dict, jp: bytes) -> bytes:
    """Battle cut-in quote bank: concatenation of grown, 4-aligned records."""
    out = bytearray()
    for rec in table["groups"]:
        out += bytes.fromhex(rec["header"])
        out += _record_bytes(rec)
        out += CUTIN_TERMINATOR
        out += b"\x00" * (-len(out) % 4)
    return bytes(out)


def _build_name_records(table: dict, jp: bytes) -> bytes:
    """b6e.bin (format "name_records"): the file keeps its JP bytes; all 40
    part names (the 予備 spares' JP bytes included) live in pool A
    (utils/renderb_names.name_layout) and the arm9 table 0x16B474 is aimed
    there, so no reader looks inside the file (utils/extract/layout.PART_NAME_RAM)."""
    return jp


def bio_record_lengths(table: dict, jp_len_only: bool = True) -> list[int]:
    """Emitted length of every bio-bank record, in index order (4-aligned).

    Shared between the file builder below and utils.arm9_layout's offset-table
    applier so the arm9 tables can never desynchronize from the bank bytes
    (the cut-in lesson).  zh records: encoded length rounded up to 4;
    passthrough records: the original JP slice length (already 4-aligned)."""
    out = []
    for rec in table["records"]:
        if "zh" in rec or "zh_hex" in rec:
            n = len(_record_bytes(rec))
            out.append(n + (-n % 4))
        else:
            out.append(int(rec["jp_len"]))
    return out


def _build_bio_bank(table: dict, jp: bytes) -> bytes:
    """Encyclopedia bio bank: full rebuild, records concatenated in index
    order.  Translated records are re-encoded prose (grown freely — the arm9
    offset table is derived from this same JSON at build time); untranslated
    records are carved verbatim from the Japanese original at jp_off/jp_len."""
    out = bytearray()
    lens = bio_record_lengths(table)
    for rec, want in zip(table["records"], lens):
        if "zh" in rec or "zh_hex" in rec:
            payload = _record_bytes(rec)
            out += payload + b"\x00" * (want - len(payload))
        else:
            off = int(rec["jp_off"], 16)
            out += jp[off:off + int(rec["jp_len"])]
    return bytes(out)


def _build_graphics(table: dict, jp: bytes) -> bytes:
    """Raw-tile repaint: replace annotated regions, asserting the original bytes.
    ``append_hex`` (optional) is added after the original end of the file — a
    pack whose repainted chars no longer fit their block gets a new block
    there, with its table entry re-pointed by a region."""
    buf = bytearray(jp)
    for reg in table["regions"]:
        off = int(reg["offset"], 16)
        old = bytes.fromhex(reg["jp_hex"])
        new = bytes.fromhex(reg["zh_hex"])
        if len(old) != reg["size"] or len(new) != reg["size"]:
            raise ValueError(f"{table['file']} region @{reg['offset']}: size mismatch")
        if buf[off:off + len(old)] != old:
            raise ValueError(
                f"{table['file']} region @{reg['offset']}: source bytes differ from the "
                "expected Japanese original — wrong input file?")
        buf[off:off + len(new)] = new
    buf += bytes.fromhex(table.get("append_hex", ""))
    return bytes(buf)


def _build_title_version(table: dict, jp: bytes) -> bytes:
    """The title's lower screen with the patch version in its corner: white with a dark outline, in the picture's
    own colours. The file is flags, w, h, offsets / sizes of map, tiles and palette; map cell n shows tile n."""
    chars, chars_size, pal, pal_size = struct.unpack_from("<4H", jp, 8)
    if struct.unpack_from("<4H", jp) != (0, 0x1820, 16, 0x600) or chars_size != 768 * 64 \
            or struct.unpack_from("<768H", jp, 16) != tuple(range(768)):
        raise ValueError("c43.bin: not the title picture")
    colours = [struct.unpack_from("<H", jp, pal + 2 * i)[0] for i in range(pal_size // 2)]
    light = [(c & 31) + (c >> 5 & 31) + (c >> 10 & 31) for c in colours]
    ink, edge = light.index(max(light)), light.index(min(light))
    dots, x = set(), 0
    for ch in table["version"]:
        rows = table["glyphs"][ch]
        dots |= {(x + i, y) for y, row in enumerate(rows) for i, c in enumerate(row) if c == "#"}
        x += len(rows[0]) + 1
    left, top = table["right"] - (x - 1), table["top"]
    outline = {(a + i, b + j) for a, b in dots for i in (-1, 0, 1) for j in (-1, 0, 1)} - dots
    buf = bytearray(jp)
    for cells, colour in ((outline, edge), (dots, ink)):
        for a, b in cells:
            a, b = a + left, b + top
            if not (0 <= a < 256 and 0 <= b < 192):
                raise ValueError("title version: outside the screen")
            buf[chars + (b // 8 * 32 + a // 8) * 64 + b % 8 * 8 + a % 8] = colour
    return bytes(buf)


def _build_atlas_graphics(table: dict, jp: bytes) -> bytes:
    """Static BG labels rebuilt from the committed 12x12 atlas (ZH-band
    cells; symbols such as × and ： that only exist as retained JP cells fall
    back to those)."""
    charmap = json.loads((DATA_DIR / "charmap.json").read_text(encoding="utf-8"))
    atlas = font_atlas.load_effective_atlas(DATA_DIR)
    slots = {char: int(slot) for slot, char in charmap["jp_slot_chars"].items()}
    slots.update({char: int(slot) for char, slot in charmap["two_byte_zh"].items()})
    return static_graphics.repaint_atlas_text(
        jp,
        table,
        atlas=atlas,
        char_slots=slots,
    )


def _build_settings_graphics(table: dict, jp: bytes) -> bytes:
    """System-settings canvas rebuilt from committed atlas cells."""
    charmap = json.loads((DATA_DIR / "charmap.json").read_text(encoding="utf-8"))
    atlas = font_atlas.load_effective_atlas(DATA_DIR)
    return settings_graphics.repaint_settings(
        jp,
        settings_graphics.chinese_layout(table),
        atlas=atlas,
        char_slots=charmap["two_byte_zh"],
    )


def _build_save_load_graphics(table: dict, jp: bytes) -> bytes:
    """Shared save/load layouts rebuilt from committed atlas cells."""
    charmap = json.loads((DATA_DIR / "charmap.json").read_text(encoding="utf-8"))
    atlas = font_atlas.load_effective_atlas(DATA_DIR)
    return save_load_graphics.repaint_save_load(
        jp,
        table,
        atlas=atlas,
        char_slots=charmap["two_byte_zh"],
    )


def _build_name_list(table: dict, jp: bytes) -> bytes:
    """System name list (sound mode, free battle, dev tree): utils.system_text."""
    return system_text.build_name_file(table, jp)[0]


def _build_weapon_list(table: dict, jp: bytes) -> bytes:
    """31e.bin (format "weapon_list"): the u16 index (one name offset per weapon
    id, JP's id -> JP-name mapping kept), then every distinct name 00-terminated
    in JP order, the file padded to 4 bytes.  Names grow freely up to the
    reader's buffer (layout.WEAPON_LIST_FILE_MAX)."""
    from .extract import layout as LX
    from .extract.walkers import weapon_list_index
    index = weapon_list_index(jp)
    zh = {int(r["offset"], 16): _record_bytes(r, text_surface(table["file"]))
          for r in table["records"]}
    missing = sorted(set(index) - set(zh))
    if missing:
        raise ValueError(f"31e: no zh record for JP name offset(s) {[hex(o) for o in missing]}")
    head = 2 * len(index)
    names, where = bytearray(), {}
    for off in sorted(set(index)):
        payload = zh[off]
        if not payload or b"\0" in payload:
            raise ValueError(f"31e@0x{off:X}: name must be non-empty with no 00 byte")
        where[off] = head + len(names)
        names += payload + b"\0"
    out = bytearray(struct.pack(f"<{len(index)}H", *(where[o] for o in index)))
    out += names
    out += b"\0" * (-len(out) % 4)
    if len(out) > LX.WEAPON_LIST_FILE_MAX:
        raise ValueError(f"31e: {len(out)} B exceeds its 0x{LX.WEAPON_LIST_FILE_MAX:X}-byte load buffer")
    return bytes(out)


def _build_caption_records(table: dict, jp: bytes) -> bytes:
    """b6f.bin (format "caption_records"): the file keeps its JP bytes (the
    予備 spares still read them); every translated caption lives in pool A
    (utils/renderb_names.caption_layout) and the arm9 table is re-aimed there."""
    return jp


_BUILDERS = {
    "caption_records": _build_caption_records,
    "name_list": _build_name_list,
    "edits": _build_edits,
    "cutin_groups": _build_cutin_groups,
    "name_records": _build_name_records,
    "graphics": _build_graphics,
    "atlas_graphics": _build_atlas_graphics,
    "settings_graphics": _build_settings_graphics,
    "save_load_graphics": _build_save_load_graphics,
    "title_version": _build_title_version,
    "bio_bank": _build_bio_bank,
    "weapon_list": _build_weapon_list,
}


@lru_cache(maxsize=None)
def _expected_sha1(name: str) -> str | None:
    manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    return manifest.get("components", {}).get(name)


def build_data_file(name: str, jp_bytes: bytes, verify: bool = True,
                    jp_arm9: bytes | None = None) -> bytes:
    """Rebuild translated data file ``name`` from its Japanese original bytes.

    Deterministic and self-checking: the result is asserted against the
    component sha1 recorded in data/manifest.json (raises on any mismatch,
    unless ``verify`` is False — the development mode used while editing
    translations, mirroring build.py --skip-verify)."""
    relpath = DATA_FILE_TABLES.get(name)
    if relpath is None:
        raise KeyError(f"no data-file table registered for {name!r}")
    table = _load_table(relpath)
    if table["file"] != name:
        raise ValueError(f"{relpath} rebuilds {table['file']!r}, not {name!r}")
    if name in BANK_SURFACE_FILES | BARK_FILES:
        out = _build_edits(table, jp_bytes, jp_arm9)
    else:
        out = _BUILDERS[table["format"]](table, jp_bytes)
    if verify:
        want = _expected_sha1(name)
        got = hashlib.sha1(out).hexdigest()
        if want is not None and got != want:
            raise AssertionError(
                f"{name}: rebuilt component sha1 {got} != manifest {want} — the data under "
                f"data/zh/files/{relpath} (or data/charmap.json) no longer reproduces the "
                "expected component")
    return out

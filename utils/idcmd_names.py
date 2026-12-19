"""ID-command names: 8x12 renderB glyphs + a resident name bank.

The JP game draws ID-command names (the 名台词 title of every ID command) with
the renderB 8x16 UI font: 8px advance, kanji ink in a 7x12 box.  Every surface
that shows them goes through the trampoline, and every surface truncates at
runtime by glyph CODE count (map ID menu 15, 配属 / unit detail / backstage /
pilot page 9 with a ～ tile, unit list 8+～, top detail 14, pre-battle 8; call
sites in docs/TEXT_SYSTEM.md).  The translation therefore keeps the full line
and uses the same 8px glyph box:

* Glyphs — ``data/font/idname_glyphs.json`` registers, per Chinese character a
  name uses, ONE renderB slot (< 2196, so the trampoline draws it from renderB
  with the native 8px advance) and its 32-byte 2bpp cell.  A slot is either the
  renderB slot whose identity is already that character (``reuse``) or a slot
  no live trampoline text draws (``build/generate_idname_glyphs.py`` proves it
  with a token scan; gate ``idcmd_name_glyphs`` re-proves it on every ROM).
  Cells are 7x12 bitmaps derived from MuzaiPixel (SIL OFL 1.1, see
  ``data/font/OFL-MuzaiPixel.txt``) drawn in the renderB grammar: ink columns
  1..7, the 11-row hanzi on rows 3..13 (the renderB digit rows), shadow one
  row straight below; the registry's ``refit`` cells redraw the 12-row native
  Latin letters and symbols to the same rows.
* Encoding — surface ``idname``: registered characters encode as their slot;
  punctuation, digits and Latin letters encode as the renderB-native glyph
  (one byte where renderB has one: 、。…！？『』（）・ 1 2 3 D I M S).  ``·``
  is drawn with renderB ・ and ``—`` with renderB ー (the JP lines use ーー).
* Bank — names are compiled at build time from ``data/zh/characters.json``
  ``ids[].name.zh`` into a bank in the retired JP glyph atlas after the
  system-text bank; pool ``retired_atlas_idcmd_names`` in the relocation ledger
  owns it.  Each IDCmdTable name word is re-aimed with its JP value asserted.

``Pilot_GetIDCmdNameLen`` counts bytes in the JP binary; the code patch at
file 0x54DBC makes it count codes so a two-byte name gets the ～ only when it
really overflows.
"""
from __future__ import annotations

import json
import struct
from functools import lru_cache
from pathlib import Path

from .extract import layout as L

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
REGISTRY_REL = "font/idname_glyphs.json"
RAM_BASE = 0x02000000
BANK_RAM = 0x0211D600
BANK_LIMIT = 0x02120500        # utils/trampoline_latin.RAM
BANK_POOL = "retired_atlas_idcmd_names"
#: every name may use at least this many codes (the map ID menu shows 15);
#: a JP name longer than that keeps its own length as the limit
NAME_CODES_MIN = 15
#: characters drawn with another renderB glyph of the same look (ASCII parens
#: and plus are the JP names' fullwidth （ ） ＋)
#: Ⅴ draws the Latin V: the renderB cell identified as Ⅴ (slot 2019) is Y-shaped
#: at 8px (the JP library bio even types ガンダムMkY), and Roman five is a V
ALIASES = {"·": "・", "—": "ー", "(": "（", ")": "）", "+": "＋", "Ⅴ": "V"}
#: simplified characters that take over the renderB slot of their Japanese form:
#: the slot is redrawn as the simplified character in the name face, so every
#: mode0 string that draws it (including the read-only DICT_SYS macros the
#: battle-effect banks call, e.g. 反応 -> 反应) shows the Chinese form.  The
#: character is registered whether or not a zh string spells it.
VARIANTS = {"应": "応"}
#: characters pinned to one renderB slot: the JP names write the hyphen of
#: Ex-S / ファッツ-00 with the dash at 338, not the kana ー at 220
NATIVE_PINS = {"-": 338}
CELL_BYTES = L.RENDERB_CELL
#: the JP renderB table: file 0x133F14 up to the system dictionary (DICT_SYS)
RENDERB_NATIVE = (L.DICT_SYS - L.RENDERB_OFF) // L.RENDERB_CELL      # 2093
#: renderB-path slots: the trampoline sends slots < 2196 to renderB, so slots
#: 2093..2195 (which the JP table would read out of DICT_SYS) draw from an
#: extension table in the retired JP atlas.  The 4-byte cell-address step of
#: the trampoline cave (+0x1A, ``lsls r0,r1,#5; adds r6,r2,r0``) is a BL to
#: ``EXT_ROUTINE``, which rebases those slots onto ``EXT_TABLE``
#: (data/patches/code_patches.json; ledger pool ``EXT_POOL``).
RENDERB_SLOTS = L.TRAMPOLINE_SPLIT                                   # 2196
EXT_ROUTINE_RAM = 0x0211A3A0
EXT_TABLE_RAM = 0x0211A3C0
EXT_END_RAM = EXT_TABLE_RAM + (RENDERB_SLOTS - RENDERB_NATIVE) * L.RENDERB_CELL
EXT_POOL = "retired_atlas_renderb_ext"
#: the routine's bytes (data/patches/code_patches.json @0x11A3A0)
EXT_ROUTINE_HEX = "034b994201dbc91a024a4801161870472d080000c0a31102"


def _i(value) -> int:
    return value if isinstance(value, int) else int(value, 16)


def is_cjk(ch: str) -> bool:
    """Characters that get a registry glyph: the CJK ideographs.  Everything
    else (kana, Latin, digits, Greek, fullwidth punctuation and symbols such
    as ／ ＋ ∀) must be a renderB-native glyph, as in the JP names."""
    o = ord(ch)
    return 0x3400 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or o >= 0x20000


def token(slot: int) -> bytes:
    if slot < 224:
        return bytes([slot])
    t = slot - 224
    return bytes([0xE0 + (t >> 8), t & 0xFF])


def token_safe(slot: int) -> bool:
    """Slots a name may encode: renderB range, not the control bytes, and no
    two-byte token whose low byte is 0x00 (terminator) or 0x15."""
    if not 0x02 <= slot < RENDERB_SLOTS:
        return False
    return slot < 224 or ((slot - 224) & 0xFF) not in (0x00, 0x15)


@lru_cache(maxsize=None)
def cell_offset(slot: int) -> int:
    """arm9 file offset of renderB slot ``slot``'s 32-byte cell."""
    if 0 <= slot < RENDERB_NATIVE:
        return L.RENDERB_OFF + slot * CELL_BYTES
    if slot < RENDERB_SLOTS:
        return EXT_TABLE_RAM - RAM_BASE + (slot - RENDERB_NATIVE) * CELL_BYTES
    raise ValueError(f"slot {slot} is not on the renderB path")


def renderb_cell(arm9: bytes, slot: int) -> bytes:
    off = cell_offset(slot)
    return bytes(arm9[off:off + CELL_BYTES])


@lru_cache(maxsize=None)
def native_slots(data_dir: Path = DATA_DIR) -> dict[str, int]:
    """renderB-native slots for non-CJK name characters (lowest safe slot)."""
    rc = json.loads((data_dir / "renderb_charset.json").read_text())["slots"]
    out: dict[str, int] = {}
    for s in sorted(rc, key=int):
        ch = rc[s].get("char")
        if ch and len(ch) == 1 and not is_cjk(ch) and token_safe(int(s)):
            out.setdefault(ch, int(s))
    out.update(NATIVE_PINS)
    return out


@lru_cache(maxsize=None)
def load_registry(data_dir: Path = DATA_DIR) -> dict:
    return json.loads((data_dir / REGISTRY_REL).read_text())


@lru_cache(maxsize=None)
def registry_slots(data_dir: Path = DATA_DIR) -> dict[str, int]:
    return {e["char"]: int(s) for s, e in load_registry(data_dir)["slots"].items()}


def registry_cells(data_dir: Path = DATA_DIR) -> dict[int, bytes]:
    return {int(s): bytes.fromhex(e["cell"]) for s, e in load_registry(data_dir)["slots"].items()}


def refit_cells(data_dir: Path = DATA_DIR) -> dict[int, bytes]:
    """Native Latin / symbol cells redrawn to the hanzi rows 3..13."""
    return {int(s): bytes.fromhex(e["cell"])
            for s, e in load_registry(data_dir).get("refit", {}).items()}


def encode(text: str, data_dir: Path = DATA_DIR) -> bytes:
    reg, nat = registry_slots(data_dir), native_slots(data_dir)
    out = bytearray()
    for ch in text:
        ch = ALIASES.get(ch, ch)
        if ch in reg:
            out += token(reg[ch])
        elif ch in nat and not is_cjk(ch):
            out += token(nat[ch])
        else:
            raise ValueError(f"ID name {text!r}: {ch!r} has no idname glyph "
                             f"(run build/generate_idname_glyphs.py)")
    return bytes(out)


def codes(raw: bytes) -> int:
    """Glyph codes, the unit every ID-name limit counts."""
    n = i = 0
    while i < len(raw):
        i += 2 if raw[i] >= 0xE0 else 1
        n += 1
    return n


def _cstr(buf: bytes, off: int) -> bytes:
    end = off
    while buf[end]:
        end += 2 if buf[end] >= 0xE0 else 1
    return bytes(buf[off:end])


def name_limit(jp_arm9: bytes, idn: int) -> int:
    rec = L.IDCMD_TABLE + idn * L.IDCMD_STRIDE
    ptr = struct.unpack_from("<I", jp_arm9, rec + L.IDCMD_NAME)[0]
    return max(NAME_CODES_MIN, codes(_cstr(jp_arm9, ptr - RAM_BASE)))


def names(characters: dict) -> dict[int, str]:
    """idn -> translated name (records without ``name.zh`` keep the JP string)."""
    out = {}
    for e in characters["characters"]:
        for idc in e.get("ids", []):
            name = idc.get("name") or {}
            if "ptr" in name:
                raise ValueError(f"idn {idc['idn']}: ID names are built from name.zh; "
                                 "a placement ptr is no longer accepted")
            if name.get("zh"):
                out[idc["idn"]] = name["zh"]
    return out


def build_bank(jp_arm9: bytes, characters: dict, data_dir: Path = DATA_DIR) -> dict:
    """Compile the name bank.  Returns ram, bytes, table edits and glyph cells."""
    bank = bytearray()
    placed: dict[bytes, int] = {}
    edits = []
    for idn, text in sorted(names(characters).items()):
        if not 0 <= idn < L.IDCMD_COUNT:
            raise ValueError(f"idn {idn}: outside IDCmdTable")
        raw = encode(text, data_dir)
        if not raw:
            raise ValueError(f"idn {idn}: empty name")
        limit = name_limit(jp_arm9, idn)
        if codes(raw) > limit:
            raise ValueError(f"idn {idn} {text!r}: {codes(raw)} codes > {limit}")
        blob = raw + b"\0"
        if blob not in placed:
            placed[blob] = len(bank)
            bank += blob
        site = L.IDCMD_TABLE + idn * L.IDCMD_STRIDE + L.IDCMD_NAME
        edits.append({"site": site,
                      "old": struct.unpack_from("<I", jp_arm9, site)[0],
                      "new": BANK_RAM + placed[blob],
                      "what": f"IDCmdTable[{idn}].name"})
    bank += bytes(-len(bank) % 4)
    if BANK_RAM + len(bank) > BANK_LIMIT:
        raise ValueError(f"ID name bank {len(bank)} B overruns {BANK_LIMIT:#x}")
    glyphs = {s: bytes(CELL_BYTES) for s in range(RENDERB_NATIVE, RENDERB_SLOTS)}
    glyphs.update(refit_cells(data_dir))
    glyphs.update(registry_cells(data_dir))
    cells = [(cell_offset(slot), cell, slot) for slot, cell in sorted(glyphs.items())]
    return {"ram": BANK_RAM, "bytes": bytes(bank), "edits": edits, "cells": cells}


# ---------------------------------------------------------------------------
# live-slot scan (generator + gate): which renderB slots does OTHER text draw?
# ---------------------------------------------------------------------------

def _scan(raw: bytes, acc: set, expanders, depth: int = 0):
    i = 0
    while i < len(raw):
        b = raw[i]
        if b >= 0xE0 and i + 1 < len(raw):
            tok = (b << 8) | raw[i + 1]
            if tok >= 0xF000:
                if depth < 6:
                    for ex in expanders:
                        sub = ex(tok - 0xF000)
                        if sub:
                            _scan(sub, acc, expanders, depth + 1)
            else:
                acc.add(tok - 0xE000 + 224)
            i += 2
        else:
            acc.add(b)
            i += 1


def _walk(obj, fn):
    if isinstance(obj, dict):
        fn(obj)
        for v in obj.values():
            _walk(v, fn)
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, fn)


def live_slots(arm9: bytes, data_dir: Path = DATA_DIR, *, jp_file) -> set[int]:
    """Every renderB slot drawn by mode0 text OTHER than the registry text
    (the ID-command names and the renderB names of utils/renderb_names.py),
    per draw path: a source only a mode1 (12x12 atlas) reader draws does not
    take a renderB cell.  See utils/capacity.py for the classification;
    unproven sources and every string a pointer site of ``arm9`` reaches
    count, with 0xF0 macros expanded, and so do the JP bytes the mode0 files
    keep (``jp_file(name)`` reads a JP ROM file)."""
    from . import capacity
    return capacity.renderb_live(arm9, data_dir, jp_file=jp_file)

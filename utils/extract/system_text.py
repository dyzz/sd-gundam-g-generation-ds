"""System-screen text reached through ARM9 tables and small NitroFS name lists.

Every source here is read exactly the way the game code reads it
(sdgundam-recomp decomp references in each comment):

* win/lose conditions — ``g_CondTexts`` 0x0216A418, 114 string pointers; each
  string is two NUL-terminated lines drawn in font mode 1 by OpInfo_DrawText
  (mui_E.c), at most 18 codes per line.  Entry 0 is the null pointer.
* terrain names — ``g_TerrainTable`` 0x020E6D70, 68 0x10-byte records, name pointer
  at +0, drawn in font mode 0 by SubMode6_DrawTerrainBar (12 codes).
* sound-mode names — 1ea.bin (BGM, BgmMode_DrawPage, mode 0, 24 codes) and
  b74.bin (SE, SeMode_DrawNamePage, mode 0, 5 codes): u32 offset table at the
  start of the file, word 0 = first string = table size.
* free-battle stage names — 44a.bin through ARM9 ``g_FreeBattleStageNameOfs``
  0x02177E7C (12 words: count, ten string offsets, file size), mode 1, 13 codes.
* development-tree system names — b40.bin through ARM9 0x02177EDC (17 words:
  count, fifteen string offsets, file size), mode 0, drawn by
  BstgTree_InitSelectList (bs_G.c).
"""
from __future__ import annotations

import struct

from .gamerom import GameROM
from .identities import decode_text

RAM_BASE = 0x02000000

COND_TABLE = 0x16A418
COND_COUNT = 114
COND_LINE_CODES = 18

TERRAIN_TABLE = 0xE6D70
TERRAIN_STRIDE = 0x10
TERRAIN_MAX = 68  # JP records 0..67; 0x020E71B0 onward is zero padding
TERRAIN_CODES = 12

#: file -> (layout, ARM9 table file offset or None, table words, font surface, code limit)
NAME_FILES = {
    "1ea.bin": ("file_table", None, None, "bank", 24),
    "b74.bin": ("file_table", None, None, "bank", 5),
    "44a.bin": ("arm9_table", 0x177E7C, 12, "stage", 13),
    "b40.bin": ("arm9_table", 0x177EDC, 17, "bank", 15),
}


def _hex(value: int) -> str:
    return f"0x{value:X}"


def cstr(data: bytes, off: int) -> bytes:
    """NUL-terminated code string; a lead byte >= 0xE0 always takes its partner."""
    end = off
    while data[end]:
        end += 2 if data[end] >= 0xE0 else 1
    return data[off:end]


def _decode(rom: GameROM, raw: bytes, surface: str) -> str:
    expander = rom.expand_sys if surface == "bank" else rom.expand
    return decode_text(rom, raw, surface, expander)


def name_file_offsets(arm9: bytes, name: str, data: bytes) -> list[int]:
    """Per-entry string offsets of one name file, in the game's index order."""
    layout, table, words, _surface, _limit = NAME_FILES[name]
    if layout == "file_table":
        count = struct.unpack_from("<I", data, 0)[0] // 4
        return list(struct.unpack_from(f"<{count}I", data, 0))
    vals = struct.unpack_from(f"<{words}I", arm9, table)
    if vals[0] != words or vals[-1] != len(data):
        raise ValueError(f"{name}: ARM9 table at {table:#x} is not [count, offsets..., size]")
    return list(vals[1:-1])


def system_text(rom: GameROM) -> dict:
    arm9 = rom.arm9
    conditions = []
    for k in range(COND_COUNT):
        site = COND_TABLE + 4 * k
        ptr = struct.unpack_from("<I", arm9, site)[0]
        if ptr == 0:
            continue
        off = ptr - RAM_BASE
        line1 = cstr(arm9, off)
        line2 = cstr(arm9, off + len(line1) + 1)
        conditions.append({
            "index": k, "site": _hex(site), "ptr": _hex(ptr), "off": _hex(off),
            "len": len(line1) + 1 + len(line2) + 1,
            "lines": [_decode(rom, line1, "stage"), _decode(rom, line2, "stage")],
            "hex": [line1.hex(), line2.hex()],
        })

    terrain = []
    for k in range(TERRAIN_MAX):
        site = TERRAIN_TABLE + k * TERRAIN_STRIDE
        ptr = struct.unpack_from("<I", arm9, site)[0]
        if k == 0 and ptr == 0:
            continue
        if not RAM_BASE <= ptr < RAM_BASE + len(arm9):
            break
        raw = cstr(arm9, ptr - RAM_BASE)
        terrain.append({"index": k, "site": _hex(site), "ptr": _hex(ptr),
                        "off": _hex(ptr - RAM_BASE), "len": len(raw),
                        "text": _decode(rom, raw, "bank"), "hex": raw.hex()})

    files = {}
    for name, (layout, table, words, surface, limit) in NAME_FILES.items():
        data = rom.file(name)
        entries = []
        for k, off in enumerate(name_file_offsets(arm9, name, data)):
            raw = cstr(data, off)
            entries.append({"index": k, "off": _hex(off), "len": len(raw),
                            "text": _decode(rom, raw, surface), "hex": raw.hex()})
        files[name] = {"layout": layout, "surface": surface, "code_limit": limit,
                       "size": len(data),
                       "arm9_table": None if table is None else _hex(table),
                       "table_words": words, "entries": entries}
    return {"conditions": conditions, "terrain": terrain, "files": files}

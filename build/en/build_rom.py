#!/usr/bin/env python3
"""Build the English ROM: the Simplified ROM with English stage dialogue and pilot names.

    python build/en/build_rom.py --jp JP.nds --zh-rom sd-gundam-g-generation-zh.nds \
        --muzai MZPXorig.ttf [--out sd-gundam-g-generation-en.nds] [--report work/en]

docs/EN.md describes the method. In short:
  1. Glyphs. Latin is drawn from the 12x12 atlas, 1..3 letters per cell (MuzaiPixel 12px, the
     JP stroke/shadow grammar). The most used cells take the one-byte codes (kana cells) no
     text left in the ROM draws on the atlas path: 1 byte instead of 2. The rest take ZH-band
     slots no Simplified text draws; when they run short, only the most used multi-letter
     cells are kept. Names (font0) use ZH-band cells only.
  2. Advance. Text_DrawCodes (0x02013220) moves the pen by per-slot tables on both fonts, so
     the letters are set proportionally. The two loop increments call caves in the retired
     atlas tail; any other code keeps 12 (font1) / 8 + 4 (font0, trampoline).
  3. Rows. MsgWin_DrawText's per-row clamp goes from 18 to 32 codes, Talk_Open's "show the
     whole page" count from 0x24 to 0x40.
  4. Dialogue. Each block is refilled by pixel width (<= 216 px, <= 32 codes, 2 rows a page);
     a block that needs more pages becomes several back-to-back 0x15 blocks. Choices keep one
     option per row inside their 0x0C/0x0D brackets. Tutorial banners are re-centred.
  5. Names. Pilot names (char-DB +4) are re-packed into the Simplified name strings' own
     bytes, then into the free tails of three retired-atlas pools; all below 0x02190000.
Lines without English keep their Simplified bytes. The rest of the game stays Simplified.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import ndspy.rom  # noqa: E402

from utils import capacity, data_files, rom, stage_text, text_codec  # noqa: E402
from utils.extract import layout as XL  # noqa: E402
from utils import en_dict as D  # noqa: E402
from utils import en_text as T  # noqa: E402
from utils import idcmd_details as ID  # noqa: E402
from utils import idcmd_names as IN  # noqa: E402
from utils import en_barks as BK  # noqa: E402
from utils import talk_blocks as TB  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402

ZH = REPO / "data/zh"
JP = REPO / "data/jp"
EN = REPO / "data/en"
RAM = 0x02000000
ATLAS_OFF, CELL = 0x1B6DA0, 36            # 12x12 atlas, file offset (RAM 0x023027A0)
TOKEN_BASE = 0xDF20                       # token = slot + 0xDF20
CHARDB, CHARDB_STRIDE, CHARDB_N = 0xDCF18, 0x48, 563
NAME_BAND = 0x02190000                    # name pointers must stay below (ROM_STRUCTURE 4.3)
STG_CAP = 0x13400                         # per-file cap (STAGE_FORMAT.md)
CAVE_OFF, CAVE_END = 0x12BC10, 0x12C3D8   # free tail of the retired_atlas_tail_labels pool
USED = ("draft", "edited", "reviewed")

# (file offset, old, new) -- the old bytes are asserted
ROW_CLAMP = [(0x2BD76, "122d", "202d"), (0x2BD7A, "1225", "2025"),
             (0x2BDA2, "122c", "202c"), (0x2BDA6, "1224", "2024")]
SHOW_ALL = [(o, "2425", "4025") for o in (0x2BB96, 0x2BBD0, 0x2BBFA)]
ADV_SITES = {1: (0x13242, "30880c303080"), 0: (0x13266, "308808303080")}
# Text_CommitToSubBg / Text_CommitToMainBg map cols = (penX + 7) >> 3 (after the Simplified
# clamp caves at 0x12C4A / 0x134AE); English cells advance less than 8, so a line could map
# fewer columns than its codes and leave stale map entries (other strings' tiles) at its end.
# The cave raises cols to the code count -- the JP allocation for the same codes -- then does
# the two replaced instructions (ldrh r0,[r5,#0xa]; str r0,[sp,#0xc]).
COMMIT_SITES = [(0x12C50, "68890390"), (0x134B4, "68890390"),   # Text_CommitToSubBg / ToMainBg
                (0x135A0, "68890390")]                           # TextWork_CommitMain32 (buffered text)
# BtlS_DrawFormationLine (0x0207ED3C, long-range defence order 散開 / 維持 in the battle panel):
# tw->w and the code count share `movs r0, #2`; 8 gives the label 64 px (the row is empty to the
# right; the buffer is cleared for 0x300 bytes = 12 tiles x 2 rows). labels.json sites match.
WIDEN = [(0x7ED6A, "0220", "0820")]
# StageClear_DrawResults (0x02039C00): "None" (no parts received) at x 0x80 sat flush against the
# Items row's divider; `movs r1, #0x80` of that one call -> 0x88 (part names keep 0x80).
RESULT_NONE_X = [(0x39DEA, "8021", "8821")]
# Text_Printf formats (a positive width puts 8 / 12 px blanks before a string of fewer codes):
# BtlLongRangeAsk_DrawLeft prints 対象 as "S2"; "Tg" is one code, so it stood 8 px right with its g
# cut off: "S1".  The chapter card's "S5S4" right-aligns 17b / 09Sp by code count, which leaves
# uneven gaps after "Session" when the cells are proportional: the number left-aligned after one blank, "S5 S-4".
FORMATS = [(0x5B23C, "b0521b02", "6c5b1b02"), (0x1B4230, "53355334000000", "533520532d3400")]
# Map_ShowPhaseBanner (0x02018DBC) loads each bank's whole tile block into main OBJ VRAM at fixed
# tile bases: 4a2 (owner word + PHASE) at 0x100, 4a1 (TURN) at 0x1C8, the digits 4a3 at 0x1FA.
# PLAYER / ENEMY take two more columns of the shared PHASE tiles (copies per animation), so 4a2
# outgrows its 200 tiles; 4a1's base (literal 0x02018FB0, read only there) moves to 0x1D8:
# 4a2 gets 216 tiles, 4a1 34 (it ends before 0x1FA). check_rom en_obj_vram holds the budgets.
PHASE_VRAM = [(0x18FB0, "c8010000", "d8010000")]
PHASE_VRAM_BANKS = (("4a2.bin", 0x100, 0x1D8), ("4a1.bin", 0x1D8, 0x1FA))
from combo_icons import CODE as COMBO_CODE  # noqa: E402  (combined weapon-type icons)
import talk_block as TK  # noqa: E402  (narration rows sized by pixels)
import turn_text as TT  # noqa: E402  (the "Turn 5" counter)


def cave_commit() -> bytes:
    """r5 = tw, r7 = cols.  if cols < tw->count: cols = tw->count; r0 = tw->h; [sp+0xc] = r0"""
    return struct.pack("<8H", 0x8B28, 0x4287, 0xDA00, 0x1C07,   # ldrh r0,[r5,#0x18]; cmp r7,r0; bge; adds r7,r0,#0
                       0x8968, 0x9003, 0x4770, 0x46C0)          # ldrh r0,[r5,#0xa]; str r0,[sp,#0xc]; bx lr; nop
# Text_BlitGlyphRow draws a cell in chunks of 4 px. The Simplified row clip (cave 0x11C448) drops
# a chunk whole when its last pixel is past the row, which is right for 12 px cells at multiples
# of 12; an English cell ends anywhere, so the last letter of a row of 214..216 px lost the
# columns still inside it. The clip's tail jumps to a cave that shortens the chunk instead.
CLIP_SITE, CLIP_OLD = 0x11C52C, "448a64180334a4e7"   # ldrh r4,[r0,#0x12]; adds r4,r1; adds r4,#3; b


def cave_clip() -> bytes:
    """entered from the row clip: r0 = tw, r1 = x in the cell, r4..r7 pushed, [sp+0x14] = n.
    left = tw->w * 8 - (tw->penX + x);  left <= 0: return;  n = min(n, left);  draw"""
    return struct.pack("<16H", 0x8A44, 0x1864, 0x8905, 0x00ED, 0x1B2D, 0xDD06,   # ...; subs r5,r5,r4; ble out
                       0x9C05, 0x42A5, 0xDA00, 0x9505,      # ldr r4,[sp,#0x14]; cmp r5,r4; bge +0; str r5,[sp,#0x14]
                       0xB087, 0x1C04, 0x4770,              # the replaced prologue: sub sp,#0x1c; adds r4,r0,#0; bx lr
                       0xBCF0, 0xBC08, 0x4718)              # out: pop {r4-r7}; pop {r3}; bx r3


def clip_hook(cave: int) -> bytes:
    return struct.pack("<HHI", 0x4D00, 0x4728, cave | 1)    # ldr r5,[pc,#0]; bx r5; .word cave + 1
# cave layout in the retired atlas tail
CAVE1, CAVE0, LITS, TAB1 = CAVE_OFF, CAVE_OFF + 0x28, CAVE_OFF + 0x48, CAVE_OFF + 0x58
TAB2 = TAB1 + 0xE0                        # one byte per one-byte code, then the ZH-band range
# A choice option is wrapped in codes 0x0C / 0x0D (T.is_choice), drawn as 『 』. No other font1
# text of the English ROM uses them (every JP / Simplified text with 『』 is English now; the
# inner voices are double quotes), so their atlas cells become Latin brackets.
CHOICE_MARKS = {0x0C: "[", 0x0D: "]"}
ONE_BYTE_RANGE = range(0x16, 0xE0)        # kana and up; 0x00..0x15 are controls and punctuation
FONT1_CODE_TABLE = 0x16B870 + 4           # g_TextCodeTables[1]: digits, signs (runtime-built text)


# ---------------------------------------------------------------- thumb
def bl(at: int, target: int) -> bytes:
    off = target - (at + 4)
    assert -(1 << 22) <= off < (1 << 22) and off % 2 == 0
    return struct.pack("<HH", 0xF000 | ((off >> 12) & 0x7FF), 0xF800 | ((off >> 1) & 0x7FF))


def _ldr(base: int, idx: int, rd: int, at: int) -> int:
    p = (base + idx * 2 + 4) & ~3
    assert (at - p) % 4 == 0 and 0 <= at - p < 1024
    return 0x4800 | rd << 8 | (at - p) // 4


def cave_font1(base: int, lits: int) -> bytes:
    """r4 = i, r5 = tw, r6 = &tw->penX.  c = tw->codes[i]; a = 12;
    if c < 0xE0: a = tab1[c];  elif c - EN_LO < EN_N: a = tab2[c - EN_LO];  penX += a.
    lits: EN_LO, EN_N, &tab2, &tab1"""
    h = [0x0061, 0x1869, 0x8B49, 0x200C,          # lsls r1,r4,#1; adds r1,r5,r1; ldrh r1,[r1,#0x1a]; movs r0,#12
         0x29E0, 0xD202, _ldr(base, 6, 2, lits + 12), 0x5C50,   # cmp r1,#0xe0; bhs +2; ldr r2,=tab1; ldrb r0,[r2,r1]
         0xE006,                                   # b add
         _ldr(base, 9, 2, lits), 0x1A89, _ldr(base, 11, 2, lits + 4),   # ldr r2,=EN_LO; subs; ldr r2,=EN_N
         0x4291, 0xD201, _ldr(base, 14, 2, lits + 8), 0x5C50,   # cmp r1,r2; bhs add; ldr r2,=tab2; ldrb r0,[r2,r1]
         0x8831, 0x1809, 0x8031, 0x4770]           # add: ldrh r1,[r6]; adds r1,r1,r0; strh r1,[r6]; bx lr
    return struct.pack("<20H", *h)


def cave_font0(base: int, lits: int) -> bytes:
    """c = tw->codes[i]; a = 8; if c - EN_LO < EN_N: a = tab2[c - EN_LO] - 4 (the font0
    trampoline already moved the pen 4 for a ZH-band slot);  penX += a"""
    h = [0x0061, 0x1869, 0x8B49, 0x2008,
         _ldr(base, 4, 2, lits), 0x1A89, _ldr(base, 6, 2, lits + 4),
         0x4291, 0xD202, _ldr(base, 9, 2, lits + 8), 0x5C50, 0x3804,   # ...; subs r0,#4
         0x8831, 0x1809, 0x8031, 0x4770]
    return struct.pack("<16H", *h)


class Arm9:
    def __init__(self, raw: bytes):
        self.b = bytearray(raw)
        self.log: list[tuple[str, str, str]] = []

    def patch(self, off: int, old: str, new: bytes | str):
        new = bytes.fromhex(new) if isinstance(new, str) else new
        cur = bytes(self.b[off:off + len(bytes.fromhex(old))])
        if cur.hex() != old:
            raise SystemExit(f"patch 0x{off:X}: expected {old} found {cur.hex()} -- not the ZH ROM?")
        self.b[off:off + len(new)] = new
        self.log.append((f"0x{off:X}", old, new.hex()))


# ---------------------------------------------------------------- corpus
def load_corpus():
    stages = {}
    for p in sorted((EN / "stages").glob("_STG*.json")):
        stages[p.stem] = {int(e["key"].split("=")[1].rstrip("]"), 16): e["text"]
                          for e in json.loads(p.read_text())["entries"]
                          if e["status"] in USED and e["text"].strip()}
    names = {}
    for e in json.loads((EN / "characters.json").read_text())["entries"]:
        if e["status"] in USED and e["text"].strip():
            cid = int(e["key"].split("=")[1].split("]")[0])
            names[cid] = (e["text"], e.get("short"))
    return stages, names


def load_heads() -> dict[tuple[str, int], int]:
    """(stage, block offset) -> the JP offset where its line starts, for the mixed blocks: the
    Simplified record starts at a 0x15 that is an operand byte, so the bytes before the line are
    live script commands (pointer operands included) and are kept verbatim; the English replaces
    the line only (utils/stage_text.apply_edits relocates the kept operands)"""
    heads = {}
    for p in sorted((EN / "stages").glob("_STG*.json")):
        for e in json.loads(p.read_text())["entries"]:
            if "text_at" in e:
                heads[(p.stem, int(e["key"].split("=")[1].rstrip("]"), 16))] = int(e["text_at"], 16)
    return heads


def load_zh_lines() -> dict[tuple[str, int], tuple[int, int]]:
    """(stage, block offset) -> [start, end) of the line inside the Simplified bytes, for the 3
    STG98 "script" edits whose Simplified rewrote JP subroutine calls into a line of its own: the
    Simplified bytes around the line are kept, the line becomes English"""
    out = {}
    for p in sorted((EN / "stages").glob("_STG*.json")):
        for e in json.loads(p.read_text())["entries"]:
            if "zh_line" in e:
                out[(p.stem, int(e["key"].split("=")[1].rstrip("]"), 16))] = tuple(e["zh_line"])
    return out


#: edit kinds whose line the English replaces ("script": a mixed block the Simplified filed as
#: script, data/en entries with text_at or zh_line)
TEXT_KINDS = ("dialogue", "script")


def load_cutins() -> dict[int, str]:
    doc = json.loads((EN / "cutins.json").read_text())["entries"]
    return {int(e["key"].split("=")[1].rstrip("]")): T.normalize(e["text"])
            for e in doc if e["status"] in USED and e["text"].strip()}


CUTIN_PAGE = 0x40      # IDCmd_PlayCutIn copies a page into msg[0x40] (rules_B.c:620)
CUTIN_RECORD = 0xFF    # IDCmdTalk_GetTextSize returns the record size as a u8


def cutin_body(rows_of_pages: list[list[bytes]]) -> bytes:
    """pages joined by 00 02, rows by 00 03; the record terminator 00 03 00 01 follows"""
    return b"\0\x02".join(b"\0\x03".join(p) for p in rows_of_pages)


def load_id_names() -> dict[int, str]:
    """IDCmdTable name word site -> English line"""
    doc = json.loads((EN / "idnames.json").read_text())["entries"]
    return {XL.IDCMD_TABLE + int(e["key"].split("=")[1].rstrip("]")) * XL.IDCMD_STRIDE + XL.IDCMD_NAME:
            T.normalize(e["text"]) for e in doc if e["status"] in USED and e["text"].strip()}


def load_id_summaries(face) -> dict[int, tuple[str, str, int, int]]:
    """IDCmdTable summary word site -> ("summary", fitted text, px, codes)"""
    out = {}
    for e in json.loads((EN / "idsummaries.json").read_text())["entries"]:
        if e["status"] in USED and e["text"].strip():
            idn = int(e["key"].split("=")[1].rstrip("]"))
            out[XL.IDCMD_TABLE + idn * XL.IDCMD_STRIDE + XL.IDCMD_SUMMARY] = (
                "summary", T.summary_name(face, T.normalize(e["text"])), T.SUMMARY_PX, T.SUMMARY_CODES)
    return out


def load_id_details(face) -> dict[int, list[str]]:
    """didx -> the lines of its map-menu detail"""
    return {int(e["key"].split("=")[1].rstrip("]")): T.detail_rows(face, int(e["key"].split("=")[1].rstrip("]")), e["text"])
            for e in json.loads((EN / "iddetails.json").read_text())["entries"]
            if e["status"] in USED and e["text"].strip()}


# effect banks: file -> (lines per record, px, codes, status-screen slot). The status screen loads
# 1e0 +4, 1df +0x444, 1db +0x1154, 1da +0x3558, a live buffer from +0x4524 (utils/extract/layout);
# 1e0 / 1df are also boot-resident back to back (0x023594EC / 0x0235992C). Readers: 1da / 1db
# columns of 9 renderB codes (mui_H 0x0203E9EC, bs_H 0x02055698), 1df / 1e0 rows of 0x1A codes
# from x 0x18 (mui_D 0x02037BF8 / 0x02037CEC, bs_H).
BANKS = {
    "1da.bin": (6, 72, 9, 0x4524 - 0x3558),
    "1db.bin": (5, 72, 9, 0x3558 - 0x1154),
    "1df.bin": (2, 208, 26, 0x1154 - 0x444),
    "1e0.bin": (3, 208, 26, 0x444 - 4),
}


def load_effect_banks() -> dict[str, dict[int, list[str]]]:
    """bank -> record -> its English lines (1db from command_effects.json, line by line; the
    others from effect_banks.json, record text by record text)"""
    doc = json.loads((EN / "command_effects.json").read_text())
    out = {"1db.bin": {int(k): [doc["lines"][x] if x else "" for x in v] for k, v in doc["records"].items()}}
    for f, d in json.loads((EN / "effect_banks.json").read_text())["banks"].items():
        out[f] = {int(k): d["texts"][jp] for k, jp in d["records"].items()}
    for f, recs in out.items():
        n = BANKS[f][0]
        for k, v in recs.items():
            if len(v) > n:
                raise SystemExit(f"{f} #{k}: {len(v)} lines, the reader draws {n}")
            recs[k] = v + [""] * (n - len(v))
    return out


BARK_WEAPON_PX, BARK_WEAPON_CODES = 144, 20    # a 31e name: two thirds of a 216 px row


def load_barks() -> dict[str, str]:
    """JP segment key (en_barks.seg_key) -> English"""
    doc = json.loads((EN / "barks.json").read_text())["entries"]
    return {e["jp"]: T.normalize(e["text"]) for e in doc if e["status"] in USED and e["text"].strip()}


TEAM_TABLE, TEAM_STRIDE, TEAM_N = 0x16AC64, 28, 15      # word 0 of a combination: its chain
TEAM_ZH_BANK = (0x0211C600, 0x0211CCA0)                 # utils/team_attack.py, the Simplified chains


def load_team() -> dict[int, str]:
    doc = json.loads((EN / "team_attack.json").read_text())["entries"]
    return {int(e["offset"], 16): T.normalize(e["text"])
            for e in doc if e["status"] in USED and e["text"].strip()}


def load_bark_weapons(face, g, jrom) -> dict[int, str]:
    """31e JP name offset -> fitted English"""
    doc = json.loads((EN / "names.json").read_text())["entries"]
    en = {BK.name_key(e["jp"]): (e.get("short") or e["text"]) for e in doc
          if e["key"].startswith("weapon:") and e["status"] in USED and e["text"].strip()}
    out = {}
    for off, jp in BK.jp_weapon_names(g, bytes(jrom.getFileByName("31e.bin"))).items():
        t = BK.WEAPON_EXTRA.get(jp) or en.get(BK.name_key(jp))
        if t is None:
            raise SystemExit(f"31e@0x{off:X}: no English for {jp!r}")
        t = T.fit_name(face, T.normalize(t), T.WEAPON_RULES, BARK_WEAPON_PX, BARK_WEAPON_CODES)
        if not T.name_fits(face, t, BARK_WEAPON_PX, BARK_WEAPON_CODES):
            raise SystemExit(f"31e {jp!r}: {t!r} over {BARK_WEAPON_PX} px")
        out[off] = t
    return out


UI_FAMILIES = {   # kind -> (table start, end, stride, px, codes); decomp readers in docs/EN.md
    "skill": (0xFC648, 0x108E48, 0x20, 72, 9),          # 配属 / hangar columns, 9 codes
    "spdef": (0xE71B0, 0xEC994, 0x1C, 160, 20),         # unit info SPECIAL, 0x14 codes
    "spdef_cmp": (0x1B60DC, 0x1B60DC + 4 * 18, 4, 160, 20),   # g_SpDefNames, memcmp'd 4 bytes
    "terrain": (0xE6D70, 0xE6D70 + 68 * 0x10, 0x10, 96, 12),  # map terrain bar, 12 tiles
}


def load_ui_names(face, jrom) -> dict[int, tuple[str, str, int, int]]:
    """pointer site -> (kind, English, px, codes) for the skill, special-defence and terrain
    tables (data/en/ui_names.json, by the JP string the site held)"""
    doc = json.loads((EN / "ui_names.json").read_text())["entries"]
    en = {e["key"]: e for e in doc}
    jp_str = {int(p["ptr"], 16): p["text"]
              for p in json.loads((JP / "ui.json").read_text())["pointer_strings"]}
    a9 = bytes(jrom.arm9)
    out = {}
    for kind, (start, end, stride, px, codes) in UI_FAMILIES.items():
        fam = "spdef" if kind == "spdef_cmp" else kind
        for site in range(start, end, stride):
            ptr = struct.unpack_from("<I", a9, site)[0]
            if ptr not in jp_str:
                continue                    # 0 / dummy records
            e = en.get(f"{fam}:{jp_str[ptr]}")
            if e is None:
                raise SystemExit(f"{kind} site 0x{site:X}: no English for {jp_str[ptr]!r}")
            t = next((x for x in (e["text"], e.get("short")) if x and T.name_fits(face, x, px, codes)), None)
            if t is None:
                raise SystemExit(f"{kind} {jp_str[ptr]!r}: neither form fits {px} px / {codes} codes")
            out[site] = (fam, t, px, codes)
    return out


def label_fits(face, mode: int, t: str, px: int, codes: int) -> bool:
    try:
        w, n = T.label_span(face, T.label_units(face, t, mode), mode)
    except ValueError:
        return False
    return w <= px and n <= codes


# Label sites whose word is drawn by Text_SetString(.., n) and then copied as a fixed tile
# rect: Text_SetString pads the codes to n with code 0 (8 px font0 / 12 px font1), and
# Text_CommitToMainBg maps (pen + 7) >> 3 columns from tiles numbered tw->tile + 8 per label,
# so a word whose pen with its pads passes the box writes into the next word's tiles.
# BstgList_DrawStaticLabels: the shield types ノーマル / ビームS / ビームC (4 codes, 4 x 2 tiles).
BOXED_SITES = (0x1B511C, 0x1B5120, 0x1B5124)


def boxed_pen(face, units: list, mode: int, n: int) -> int:
    blank = 12 if mode == 1 else 8
    return sum(blank if u is T.BLANK else face.width(u) for u in units) + blank * max(0, n - len(units))


def load_labels(face) -> dict[int, tuple[int, str, int, int]]:
    """pointer site -> (font mode, English, px, codes) for the UI labels (data/en/labels.json):
    each site takes the first of its candidates that fits that site's reader"""
    out = {}
    for e in json.loads((EN / "labels.json").read_text())["entries"]:
        for site_hex, (px, codes) in e["sites"].items():
            cands = e.get("site_text", {}).get(site_hex, e["text"])
            t = next((c for c in cands if label_fits(face, e["mode"], c, px, codes)), None)
            if t is None:
                raise SystemExit(f"label {e['jp']!r} @{site_hex}: no candidate fits {px} px / {codes} codes")
            out[int(site_hex, 16)] = (e["mode"], t, px, codes)
    return out


FILE_SIZES = 0x16BCD4  # g_FileSizes u32[id] (Res_GetFileSize 0x0201F678), id = the "%x.bin" name


def hex_files(rom) -> list[str]:
    names: list[str] = []

    def walk(folder, prefix=""):
        names.extend(prefix + f for f in folder.files)
        for fn, sub in folder.folders:
            walk(sub, prefix + fn + "/")
    walk(rom.filenames)
    return [n for n in names if re.fullmatch(r"[0-9a-f]+\.bin", n)]


def fix_file_sizes(a9: bytearray, rom) -> list[str]:
    """Write every resized file's length into g_FileSizes. The game reads a resource into the field
    work area (Res_LoadToWorkPad 0x0201F4E0) and moves the work position on by the table's size, not
    the file's: a file that grew has its tail overwritten by the next resource loaded (0x4A2's
    appended tiles by 0x4A1, 0x4A1's by 0x4A3 in Map_ShowPhaseBanner). The Simplified ROM's grown
    489 / 42b / 210 are fixed here too."""
    fixed = []
    for n in hex_files(rom):
        at, size = FILE_SIZES + 4 * int(n[:-4], 16), len(rom.getFileByName(n))
        if struct.unpack_from("<I", a9, at)[0] != size:
            struct.pack_into("<I", a9, at, size)
            fixed.append(n)
    return fixed


def image_fonts(args) -> dict[str, str]:
    """the OFL faces the generated image text uses (build/en/obj_text.py)"""
    return {"banner": str(args.chakra / "ChakraPetch-Bold.ttf"),
            "italic": str(args.chakra / "ChakraPetch-BoldItalic.ttf"),
            "pixel12": str(args.muzai), "pixel8": str(args.fusion8)}


def load_cheat_page(face, zarm9: bytes) -> dict[int, tuple[int, str, int, int]]:
    """the QoL cave's 金手指 strings (data/en/cheat_page.json) as mode0 label sites: s_str is
    found by the Simplified label addresses, in its own order"""
    from utils import arm9_layout as AL
    doc = json.loads((EN / "cheat_page.json").read_text())
    pool = RAM + AL.ATLAS_TAIL_LABELS_BAND[0]
    zh = {e["cheat_page"]: pool + int(e["offset"], 16)
          for e in json.loads((ZH / "placements/atlas_tail_labels.json").read_text())["entries"]
          if "cheat_page" in e}
    table = b"".join(struct.pack("<I", zh[s["name"]]) for s in doc["strings"])
    at = zarm9.find(table)
    if at < 0 or zarm9.find(table, at + 1) >= 0:
        raise SystemExit("cheat page: the cave's s_str table is not found once")
    out = {}
    for k, s in enumerate(doc["strings"]):
        t = next((c for c in s["text"] if label_fits(face, 0, c, s["px"], doc["codes"])), None)
        if t is None:
            raise SystemExit(f"cheat page {s['name']}: no candidate fits {s['px']} px")
        out[at + 4 * k] = (0, t, s["px"], doc["codes"])
    return out


COND_TABLE, COND_PX, COND_CODES = 0x16A418, 200, 18   # g_CondTexts; OpInfo_DrawText lines
COND_WRAP = (COND_PX - 8, COND_CODES - 2)   # wrapped with room for the cell restriction to re-split


def load_conditions(face) -> dict[int, list[str]]:
    """condition number -> its English wrapped into <= 2 font1 lines (data/en/conditions.json);
    the text's own break stays where both lines fit"""
    out = {}
    for e in json.loads((EN / "conditions.json").read_text())["entries"]:
        rows = e["text"].split("\\n")
        if len(rows) == 2 and all(label_fits(face, 1, r, COND_PX, COND_CODES) for r in rows):
            out[e["index"]] = rows
            continue
        rows = [""]
        for w in e["text"].replace("\\n", " ").split(" "):
            c = (rows[-1] + " " + w).strip()
            if label_fits(face, 1, c, *COND_WRAP) or not rows[-1]:
                rows[-1] = c
            else:
                rows.append(w)
        if len(rows) > 2 or not all(label_fits(face, 1, r, *COND_WRAP) for r in rows):
            raise SystemExit(f"condition {e['index']}: {e['text']!r} needs {rows}")
        out[e["index"]] = rows + [""] * (2 - len(rows))
    return out


PART_NAME_PX, PART_NAME_CODES = 88, 11     # parts list cell: {01} lead blank + 10 x 8 px (layout.PART_NAME_WIDTH)
PART_CAP_PX, PART_CAP_CODES = 80, 10       # BstgList_DrawPartCaption: Text_DrawStringBuffered(.., 10), 0x14 tiles
PART_CAP_WRAP = (PART_CAP_PX - 8, PART_CAP_CODES - 1)


def load_parts(face) -> tuple[dict[int, str], dict[int, list[str]]]:
    """part index -> its list name ("{01}" + the first fitting candidate), and -> its 5 caption lines"""
    names, caps = {}, {}
    for e in json.loads((EN / "parts.json").read_text())["entries"]:
        if e["status"] not in USED:
            continue
        i = e["index"]
        if not 0 <= i < XL.PART_REAL:
            raise SystemExit(f"part {i}: not a real part")
        fit = [c for c in e["name"] if label_fits(face, 0, "{01}" + c, PART_NAME_PX, PART_NAME_CODES)]
        if not fit:
            raise SystemExit(f"part {i}: no name candidate fits {PART_NAME_PX} px / {PART_NAME_CODES} codes")
        names[i] = "{01}" + fit[0]
        rows = [""]
        for w in e["caption"].split():
            c = (rows[-1] + " " + w).strip()
            if label_fits(face, 0, c, *PART_CAP_WRAP) or not rows[-1]:
                rows[-1] = c
            else:
                rows.append(w)
        if len(rows) > XL.PART_CAPTION_LINES or not all(label_fits(face, 0, r, *PART_CAP_WRAP) for r in rows):
            raise SystemExit(f"part {i} caption needs {rows}")
        caps[i] = rows + [""] * (XL.PART_CAPTION_LINES - len(rows))
    return names, caps


GALLERY_PX = {"ev": XL.EV_GALLERY_TITLE_BUDGET_PX, "series": XL.LIBRARY_GALLERY_SERIES_BUDGET_PX,
              "character": XL.CHAR_GALLERY_NAME_BUDGET_PX, "unit": XL.UNIT_GALLERY_NAME_BUDGET_PX}


def gallery_fits(face, kind: str, t: str) -> bool:
    """a gallery string (renderB face, mode0): last cell ends by the budget, <= one code per 8 px"""
    return label_fits(face, 0, t, GALLERY_PX[kind], GALLERY_PX[kind] // 8)


def load_gallery(face) -> dict[str, dict]:
    """kind -> {identity: (fitted English, every candidate)}: EV titles by event_no, series by
    series_id, profile names by cid / utid"""
    doc = json.loads((EN / "gallery.json").read_text())
    jp = json.loads((JP / "gallery.json").read_text())
    cands = {"ev": {e["event_no"]: e["text"] for e in doc["ev_titles"] if e["status"] in USED},
             "series": {e["series_id"]: e["text"] for e in doc["series"] if e["status"] in USED}}
    chars = {}
    for e in json.loads((EN / "characters.json").read_text())["entries"]:
        if e["status"] in USED and e["text"].strip():
            chars[int(e["key"].split("=")[1].split("]")[0])] = [e["text"]] + ([e["short"]] if e.get("short") else [])
    en_units = {e["key"]: [e["text"]] + ([e["short"]] if e.get("short") else [])
                for e in json.loads((EN / "names.json").read_text())["entries"] if e["status"] in USED}
    jp_unit = {u["utid"]: u["name"]["text"] for u in json.loads((JP / "units.json").read_text())["units"]}
    cands["character"] = {r["char_id"]: chars.get(r["char_id"]) for r in jp["characters"]["records"]}
    cands["unit"] = {r["utid"]: en_units.get(f"unit:{jp_unit.get(r['utid'])}") for r in jp["units"]["records"]}
    for k, texts in doc.get("names", {}).items():
        kind, ident = k.split(":")
        cands[kind][int(ident)] = texts + (cands[kind].get(int(ident)) or [])
    out = {}
    for kind, rows in cands.items():
        out[kind] = {}
        for ident, texts in rows.items():
            if not texts:
                raise SystemExit(f"gallery {kind} {ident}: no English")
            fit = [t for t in texts if gallery_fits(face, kind, t)]
            if not fit:
                raise SystemExit(f"gallery {kind} {ident}: none of {texts} fits {GALLERY_PX[kind]} px")
            out[kind][ident] = (fit[0], texts)
    return out


SYS_LISTS = {"44a.bin": (1, 156, 13), "b40.bin": (0, 88, 15), "b74.bin": (0, 48, 5)}   # mode, px, codes


def load_system_lists(face) -> dict[str, dict[int, str]]:
    doc = json.loads((EN / "system_lists.json").read_text())
    if doc["status"] not in USED:
        return {}
    out = {}
    for f, rows in doc["files"].items():
        m, px, codes = SYS_LISTS[f]
        out[f] = {}
        for k, cands in rows.items():
            fit = [c for c in cands if label_fits(face, m, c, px, codes)]
            if not fit:
                raise SystemExit(f"{f}[{k}]: none of {cands} fits {px} px / {codes} codes")
            out[f][int(k)] = fit[0]
    return out


#: encyclopedia bio banks: file -> (data/en/bios.json key, ARM9 offset table, records, size word,
#: Omake_Load*Bio's literal of the offset from g_AuxWorkBuf, its JP value).
#: The JP loads a record to g_AuxWorkBuf (0x0641C000, OBJ VRAM bank B) + 0x3DBC / + 0x3E50, so a
#: record had to end by 0x06420000 (580 / 432 B); English bios run to ~880 B. With the 32 B OBJ
#: boundary sprites address only the first 32 KB of the bank, and 0x06408700..0x0641C000 was
#: zero on both profile screens (emulator dump), so the literal becomes -0xC000: a record loads
#: to 0x06410000 and may run to 0x0641C000 (the list / palette data at g_AuxWorkBuf stays apart)
BIOS = {"324.bin": ("characters", XL.CHAR_BIO_OFFTAB, XL.CHAR_BIO_N, XL.CHAR_BIO_SIZE_WORD, 0x9B194, 0x3DBC),
        "c4b.bin": ("units", XL.UNIT_BIO_OFFTAB, XL.UNIT_BIO_N, XL.UNIT_BIO_SIZE_WORD, 0x9B130, 0x3E50)}
BIO_AUX, BIO_DST = 0x0641C000, 0x06410000
BIO_CAP = BIO_AUX - BIO_DST


#: event text (EV scenes, briefings, chapter cards): data/zh/event_text.json entries, one
#: 0x15 page each, byte-locked inside the script stream. A row is inline (bytes + 00) or a
#: pointer line [u32 into pool B][0x01 pads]00 that the briefing hook (cave 0x18F480) follows.
#: Pool B below the stage-title fragment (zh/placements/stage_titles.json, from +0x9AA0) holds
#: only Simplified event rows, which English replaces whole; what it leaves is a name region.
#: A pool row carries no macro: Text_PushCode expands one through Text_ParseString, whose
#: hooked prologue sees a source outside the event region and clears the saved line, so the
#: outer parse would return the pool terminator and the page's next row would be read from pool B

POOL_B = (0x02121000, 0x02121000 + 0x9AA0)


def load_events() -> dict[int, tuple[int, str]]:
    doc = json.loads((EN / "event_text.json").read_text())
    if doc["status"] not in USED:
        return {}
    return {int(e["offset"], 16): (e["length"], e["text"]) for e in doc["entries"] if e["status"] in USED}


def load_bios() -> dict[str, dict[int, list[str]]]:
    doc = json.loads((EN / "bios.json").read_text())
    if doc["status"] not in USED:
        return {}
    return {f: {e["index"]: e["pages"] for e in doc[key]} for f, (key, *_r) in BIOS.items()}


def load_unit_weapon_names(face) -> dict[int, tuple[str, str, int, int]]:
    """name pointer site -> (kind, fitted English, px, codes) for the unit (master table +0)
    and weapon (sub-record) names"""
    doc = json.loads((EN / "names.json").read_text())["entries"]
    en = {e["key"]: (e.get("short") or e["text"]) for e in doc if e["status"] in USED and e["text"].strip()}
    out = {}
    for u in json.loads((JP / "units.json").read_text())["units"]:
        items = [("unit", u["name"])] + [("weapon", w) for w in u.get("weapons", [])]
        for kind, rec in items:
            t = en.get(f"{kind}:{rec['text']}")
            if t is None:
                continue
            rules, px, codes = ((T.UNIT_RULES, T.UNIT_PX, T.UNIT_CODES) if kind == "unit"
                                else (T.WEAPON_RULES, T.WEAPON_PX, T.WEAPON_CODES))
            t = T.fit_name(face, T.normalize(t), rules, px, codes)
            if not T.name_fits(face, t, px, codes):
                raise SystemExit(f"{kind} {rec['text']}: {t!r} is {T.name_span(face, t)}, over {px} px / {codes}")
            out[int(rec["ptr_site"], 16)] = (kind, t, px, codes)
    return out


# ---------------------------------------------------------------- layout
def credit_codes(face: T.Face, rows: list[str]) -> int:
    """the width of a credits block in the script's 12 px codes"""
    return max(1, round(max(map(face.width, rows)) / 12))


def layout_block(face: T.Face, raw: bytes, text: str, talk: int = 0, credit: bool = False):
    """-> ("choice", [options]) | ("pages", [[l1, l2?], ...], lead cells) | ("talk", [[rows]], 0).
    talk: the JP row count of a narration block (utils/talk_blocks.py), 0 for dialogue;
    credit: the narration block is one of the staff credits"""
    if credit:
        return ("talk", [T.credit_rows(face, text, talk)], 0)
    if talk:
        return ("talk", [T.talk_rows(face, T.normalize(text), talk)], 0)
    if T.is_choice(raw):
        opts = T.choice_options(text)
        if len(opts) != len([x for x in raw[1:].split(b"\0") if x]):
            raise ValueError(f"choice needs {len(opts)} options")
        for o in opts:
            if not T.line_ok(face, o, T.ROW_PX - 24, T.ROW_CODES - 2):
                raise ValueError(f"choice option too wide: {o!r}")
        return ("choice", [[o] for o in opts], 0)
    pages = T.paginate(face, T.normalize(text))
    lead = 0
    if raw[1] == 0x01:           # tutorial banner: the JP centres it with 0x01 blank cells
        if len(pages) != 1 or len(pages[0]) != 1:
            raise ValueError("a banner must fit one row")
        lead = max(0, round((T.ROW_PX - face.width(pages[0][0])) / 2 / 12))
        while lead and len(T.cells_of(face, pages[0][0])) + lead > T.ROW_CODES:
            lead -= 1
    return ("pages", pages, lead)


_WORK = None            # the job of side_by_side, inherited by the forks


def _part(items: list) -> list:
    return [_WORK(x) for x in items]


def side_by_side(work, items: list, jobs: int = int(os.environ.get("BUILD_JOBS", 2))) -> list:
    """[work(x) for x in items], shared out over forks of this process: work only reads"""
    global _WORK
    if jobs < 2 or len(items) < 2 * jobs or "fork" not in multiprocessing.get_all_start_methods():
        return [work(x) for x in items]
    n = 4 * jobs
    _WORK = work
    try:
        with multiprocessing.get_context("fork").Pool(jobs) as pool:
            parts = pool.map(_part, [items[k::n] for k in range(n)], chunksize=1)
    finally:
        _WORK = None
    return [parts[i % n][i // n] for i in range(len(items))]


def lay_out_all(face, jrom, stages, plates):
    """-> {(stage, offset): layout_block}, the errors; in file order"""
    heads, zh_lines = load_heads(), load_zh_lines()
    files = {p.stem: jrom.getFileByName(p.stem + ".bin") for p in sorted((ZH / "stages").glob("_STG*.json"))}

    def lay_out(stem: str) -> tuple[dict, list[str]]:
        out, errors = {}, []
        en, jp = stages.get(stem, {}), files[stem]
        talk = {o: len(TB.rows(jp, o)) for o in TB.block_offsets(jp)}
        credits = set(TB.credit_offsets(jp))
        for e in json.loads((ZH / "stages" / f"{stem}.json").read_text())["edits"]:
            off = int(e["jp_offset"], 16)
            if e["kind"] not in TEXT_KINDS or off not in en:
                continue
            start = heads.get((stem, off), off)
            if (stem, off) in zh_lines:
                a, b = zh_lines[(stem, off)]
                raw = bytes.fromhex(e["zh_hex"])[a:b]
            elif not off <= start < off + e["jp_len"] or jp[start] != 0x15:
                errors.append(f"{stem} 0x{off:X}: text_at 0x{start:X} is not a 0x15 in the block")
                continue
            else:
                raw = bytes(jp[start:off + e["jp_len"]])
            try:
                out[(stem, off)] = layout_block(face, raw, en[off], talk.get(start, 0), start in credits)
            except ValueError as x:
                errors.append(f"{stem} 0x{off:X}: {x}")
        return out, errors

    out, errors = {}, []
    for part, bad in side_by_side(lay_out, list(files)):
        out.update(part)
        errors += bad
    return out, errors


def inventory(face, lines, one_byte=True) -> collections.Counter:
    inv = collections.Counter()
    for t in lines:
        inv.update(T.cells_of(face, t, one_byte))
    return inv


def free_one_byte(arm9: bytes, jrom, english: set[tuple[str, int]]) -> list[int]:
    """one-byte codes no atlas-path (mode1 or unproven) text draws once the English blocks
    replace their Simplified bytes: every data/zh source, the JP bytes kept, every pointer
    string, macros expanded (the capacity.drawn_slots scan), and the font1 code table"""
    gone = set()
    for src in (ZH / "stages").glob("_STG*.json"):
        for e in json.loads(src.read_text())["edits"]:
            if e["kind"] in TEXT_KINDS and (src.stem, int(e["jp_offset"], 16)) in english:
                gone.add(bytes.fromhex(e["zh_hex"]))
    expand = capacity._expanders(arm9)[1]
    drawn: set[int] = set()

    def scan(raw, path):
        if path != "0":
            IN._scan(raw, drawn, [expand])
    for _label, raw in capacity.jp_kept(jrom.getFileByName):
        scan(raw, "0")                 # MODE0_ONLY files: renderB, never the atlas
    for path, label, raw in capacity.sources():
        if not (label.startswith("stages/") and raw in gone):
            scan(raw, path)
    for _label, raw, path in capacity.pointer_strings(arm9):
        scan(raw, path)
    t1 = struct.unpack_from("<I", arm9, FONT1_CODE_TABLE)[0] - RAM
    drawn.update(struct.unpack_from("<48H", arm9, t1))
    return [c for c in ONE_BYTE_RANGE if c not in drawn]


# ---------------------------------------------------------------- names
def name_regions(arm9: bytes, zh_doc_dir: Path, jp_arm9: bytes, cave_free: int, sites: set[int],
                 detail_end: int, multi: dict[int, int] | None = None):
    """free (kind, start, end) file ranges a name may use. A Simplified name counts only if
    every pointer reaching into it is a name site the English re-aims. Kinds ending "-hi" lie
    at or above NAME_BAND: weapon names only. `multi` adds re-aimed sites whose word starts
    several 0-closed strings in a row (a condition's two lines)."""
    words = collections.defaultdict(list)
    for k in range(0, len(arm9) - 3, 4):
        w = struct.unpack_from("<I", arm9, k)[0]
        if RAM <= w < RAM + len(arm9):
            words[w].append(k)
    multi = multi or {}
    sites = set(sites) | set(multi)
    spans = set()
    for site in sites:
        p = struct.unpack_from("<I", arm9, site)[0]
        if not RAM <= p < min(RAM + len(arm9), ATLAS_OFF + RAM):
            continue
        i = s = p - RAM
        for _ in range(multi.get(site, 1)):
            while arm9[i]:
                i += 2 if arm9[i] >= 0xE0 else 1
            i += 1
        spans.add((s, i))
    regions = []
    for s, e in sorted(spans):     # a span another pointer reaches into stays as it is
        if any(s < e2 and s2 < e for s2, e2 in regions_seen(regions)):
            continue
        if not any(k not in sites for w in range(RAM + s, RAM + e) for k in words.get(w, ())):
            kind = "zh-name" if e <= NAME_BAND - RAM else "zh-name-hi"
            prev = regions[-1] if regions else None
            gap = arm9[prev[2]:s] if prev else b"x"
            if (prev and prev[0] == kind and len(gap) <= 3 and not any(gap)
                    and not any(words.get(RAM + g) for g in range(prev[2], s))):
                regions[-1] = (kind, prev[1], e)      # adjacent (or zero-padded) spans merge
            else:
                regions.append((kind, s, e))
    regions += jp_name_regions(arm9, jp_arm9, words)
    regions.append(("atlas-tail", cave_free, CAVE_END))
    regions.append(("idcmd-detail-tail", detail_end + 1, ID.OVERFLOW[1]))
    bank = IN.build_bank(jp_arm9, json.loads((zh_doc_dir / "characters.json").read_text()), REPO / "data")
    regions.append(("idcmd-name-tail", IN.BANK_RAM - RAM + len(bank["bytes"]) + 1, IN.BANK_LIMIT - RAM))
    return regions


def jp_name_regions(arm9: bytes, jp_arm9: bytes, words) -> list[tuple[str, int, int]]:
    """Japanese name strings the Simplified build re-aimed away from: every ID-command name,
    pilot name and unit / weapon name of data/jp whose bytes are still the JP bytes and that
    no ARM9 word points into; adjacent ones merge"""
    def span(o: int) -> tuple[int, int]:
        e = o
        while jp_arm9[e]:
            e += 2 if jp_arm9[e] >= 0xE0 else 1
        return o, e + 1

    offs = set()

    def walk(o):
        if isinstance(o, dict):
            if "ptr_site" in o and "off" in o:
                offs.add(int(o["off"], 16))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads((JP / "characters.json").read_text())["characters"])
    walk(json.loads((JP / "units.json").read_text()))
    dead = sorted(sp for sp in map(span, offs)
                  if arm9[sp[0]:sp[1]] == jp_arm9[sp[0]:sp[1]]
                  and not any(words.get(RAM + w) for w in range(*sp)))
    out: list[list] = []
    for s, e in dead:
        kind = "jp-name" if e <= NAME_BAND - RAM else "jp-name-hi"
        if out and out[-1][0] == kind and s <= out[-1][2]:
            out[-1][2] = max(out[-1][2], e)
        else:
            out.append([kind, s, e])
    return [tuple(r) for r in out]


def regions_seen(regions):
    return [(s, e) for _k, s, e in regions]


def place_names(arm9, blobs: dict[str, bytes], regions, low: set[str]):
    """best fit, longest first, the names that must stay below NAME_BAND (low) first;
    -> {text: file offset}"""
    free = [[kind, s, e] for kind, s, e in regions if e > s]
    at = {}
    for text in sorted(blobs, key=lambda t: (t not in low, -len(blobs[t]), t)):
        b = blobs[text]
        fit = [r for r in free if r[2] - r[1] >= len(b) and not (text in low and r[0].endswith("-hi"))]
        if not fit:
            room = collections.Counter()
            for kind, s0, e0 in free:
                room[kind] += e0 - s0
            left = sum(len(blobs[t]) for t in blobs if t not in at)
            raise SystemExit(f"no room for the name {text!r}: {left} B left to place, free {dict(room)}")
        r = min(fit, key=lambda r: r[2] - r[1])
        arm9.b[r[1]:r[1] + len(b)] = b
        at[text] = r[1]
        r[1] += len(b)
    for kind, s, e in free:       # the rest of a re-used Simplified name: zero
        if kind.startswith("zh-name"):
            arm9.b[s:e] = bytes(e - s)
    return at


def restore_jp_plate(arm9) -> None:
    """The Chinese editions widen the story dialogue's speaker plate for 12x12 names
    (data/patches/qol/nameplate.c); the English names keep the JP plate: put the JP bytes back
    at every code patch marked "edition": "zh". The cave and its table stay, unreached. A patch
    with "en_hex" is written with those bytes instead (the 設定 screen has one row less)."""
    patches = json.loads((REPO / "data/patches/code_patches.json").read_text(encoding="utf-8"))
    for p in patches["entries"]:
        if "en_hex" in p:
            off, new = int(p["file_offset"], 16), bytes.fromhex(p["new_hex"])
            assert bytes(arm9.b[off:off + len(new)]) == new, p["file_offset"]
            arm9.b[off:off + len(new)] = bytes.fromhex(p["en_hex"])
    marked = [p for p in patches["entries"] if p.get("edition") == "zh"]
    assert marked
    for p in marked:
        off, old, new = int(p["file_offset"], 16), bytes.fromhex(p["old_hex"]), bytes.fromhex(p["new_hex"])
        assert bytes(arm9.b[off:off + len(new)]) == new, p["file_offset"]
        arm9.b[off:off + len(old)] = old


def restore_jp_talk_origins(arm9, jp_arm9: bytes) -> None:
    """The Chinese build moves the x of the EV replays' narration blocks for its 12 px rows
    (utils/talk_origin.py); English rows are sized in pixels (talk_block.py) and keep the
    Japanese origins, in arm9 as in the stage files (built here from the JP ones)."""
    from utils import talk_origin as TO
    for site, _x, _bias, _block in TO.sites(jp_arm9, RAM):
        arm9.b[site:site + 2] = jp_arm9[site:site + 2]


# ---------------------------------------------------------------- build
def build(args, held: dict[str, dict]) -> dict:
    """held: stages kept Simplified because their English overran the cap (a first pass
    finds them; a stage's Simplified dialogue then decides which one-byte codes are free)"""
    face = T.Face(args.muzai)
    zrom = ndspy.rom.NintendoDSRom.fromFile(str(args.zh_rom))
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    arm9 = Arm9(zrom.arm9)
    restore_jp_plate(arm9)
    restore_jp_talk_origins(arm9, bytes(jrom.arm9))
    stages, names = load_corpus()
    stages = {k: v for k, v in stages.items() if k not in held}
    cutins = load_cutins()

    plates = {}
    for cid, (text, short) in names.items():
        plates[cid] = short or T.plate_name(face, text)
        if not T.plate_fits(face, plates[cid]):
            raise SystemExit(f"cid {cid}: {plates[cid]!r} is {face.width(plates[cid])} px, over the plate")
    # every font0 name pointer site the English re-aims: site -> (kind, text, px, codes)
    sites = {}
    for cid, p in plates.items():
        site = CHARDB + cid * CHARDB_STRIDE + 4
        if RAM <= struct.unpack_from("<I", arm9.b, site)[0] < 0x02400000:   # JP dummies carry junk
            sites[site] = ("pilot", p, T.PLATE_PX, T.PLATE_CODES)
    sites.update(load_unit_weapon_names(face))
    sites.update(load_id_summaries(face))
    sites.update(load_ui_names(face, jrom))
    labels = load_labels(face)
    labels.update(load_cheat_page(face, bytes(zrom.arm9)))
    conds = load_conditions(face)
    part_names, part_caps = load_parts(face)
    gallery = load_gallery(face)
    sys_lists = load_system_lists(face)
    bios = load_bios()
    events = load_events()
    details = load_id_details(face)
    detail_lines = [r for rows in details.values() for r in rows]
    id_lines = load_id_names()
    id_texts = sorted(set(id_lines.values()))
    banks = load_effect_banks()
    bank_lines = {(ln, BANKS[f][1], BANKS[f][2]) for f, recs in banks.items() for v in recs.values() for ln in v if ln}
    g = GameROM(str(args.jp))
    bark_recs = BK.jp_records(g, jrom)
    barks = load_barks()
    team = load_team()
    bark_keys = {BK.seg_key(sg) for recs in bark_recs.values() for _raw, segs in recs for sg in segs}
    missing = sorted(k for k in bark_keys if k.strip() and k not in barks)
    if missing:
        raise SystemExit(f"{len(missing)} bark segments have no English, e.g. {missing[:3]}")
    barks = {k: t for k, t in barks.items() if k in bark_keys}
    wnames = load_bark_weapons(face, g, jrom)

    # ---- free codes, then the cell inventory
    rep = capacity.glyph_report(bytes(arm9.b), bytes(jrom.arm9), jp_file=jrom.getFileByName)
    free2 = sorted(s for s in rep["_sets"]["zh_empty"] if (s + 0x20) & 0xFF not in (0x00, 0x15))
    english = {(st, off) for st, d in stages.items() for off in d}
    free1 = free_one_byte(bytes(arm9.b), jrom, english)
    paragraphs = ([T.normalize(t) for st in stages.values() for t in st.values()] + list(cutins.values()) + list(team.values())
                  + detail_lines + [" ".join(t.split(BK.W)) for t in barks.values()] + list(wnames.values())
                  + [T.normalize(p) for recs in bios.values() for pages in recs.values() for p in pages]
                  + [T.normalize(t) for _l, t in events.values()])
    names_list = sorted({t for _k, t, _p, _c in sites.values()} | {t for t, _p, _c in bank_lines}
                        | {seg for _m, t, _p, _c in labels.values() for seg in T.label_segments(t)} | {" "}
                        | {r for rows in conds.values() for r in rows if r}
                        | {seg for t in part_names.values() for seg in T.label_segments(t)}
                        | {r for rows in part_caps.values() for r in rows if r}
                        | {t for g in gallery.values() for t, _c in g.values()}
                        | {seg for rows in sys_lists.values() for t in rows.values() for seg in T.label_segments(t)})
    fits = [(t, px, codes) for _k, t, px, codes in sites.values()] + sorted(bank_lines)
    inv = inventory(face, paragraphs)
    for _ in range(3):        # the most used cells take the one-byte codes; re-split, repeat
        face.one_byte = frozenset(c for c, _n in inv.most_common(len(free1)))
        inv = inventory(face, paragraphs)
    inv2 = collections.Counter({c: n for c, n in inv.items() if c not in face.one_byte})
    inv2.update(inventory(face, names_list, one_byte=False))
    inv2.update(inventory(face, id_texts, one_byte=False))
    # the ID names 15 codes can show whole, with the cells that takes
    id_whole = {t: c for t in id_texts if "".join(c := T.id_name_cells(face, t, T.all_cells(face, t))) == t}
    if len(inv2) > len(free2):
        # restrict the multi-letter cells: by use (a name's cells weigh 20 dialogue uses), and a
        # name that no longer fits keeps the cells it was fitted with
        name_cells = inventory(face, names_list, one_byte=False)
        score = collections.Counter()
        for c, n in list(inv2.items()) + [(c, 20 * n) for c, n in name_cells.items()]:
            if len(c) > 1:
                score[c] += n
        singles = set("".join(score)) | set("".join(inv2))
        budget = len(free2) - len(singles) - 16
        forced: set[str] = set()
        for _ in range(12):
            face.allowed = frozenset(forced) | frozenset(
                [c for c, _n in score.most_common() if c not in forced][:budget - len(forced)])
            unfit = [t for t, px, codes in fits if not T.name_fits(face, t, px, codes)]
            unfit += [seg for m, t, px, codes in labels.values() if not label_fits(face, m, t, px, codes)
                      for seg in T.label_segments(t)]
            unfit += [r for rows in conds.values() for r in rows if not label_fits(face, 1, r, COND_PX, COND_CODES)]
            unfit += [seg for t in part_names.values() if not label_fits(face, 0, t, PART_NAME_PX, PART_NAME_CODES)
                      for seg in T.label_segments(t)]
            unfit += [r for rows in part_caps.values() for r in rows
                      if not label_fits(face, 0, r, PART_CAP_PX, PART_CAP_CODES)]
            unfit += [t for kind, g in gallery.items() for t, _c in g.values() if not gallery_fits(face, kind, t)]
            unfit += [seg for f, rows in sys_lists.items() for t in rows.values()
                      if not label_fits(face, *SYS_LISTS[f][:1], t, *SYS_LISTS[f][1:]) for seg in T.label_segments(t)]
            cut = [t for t in id_whole if "".join(T.id_name_cells(face, t, face.allowed | singles)) != t]
            if not unfit and not cut:
                break
            if len(forced) >= budget:
                raise SystemExit(f"the cell restriction does not converge: {(unfit + cut)[:5]}")
            face.allowed = None
            forced |= {c for t in unfit for c in T.cells_of(face, t, one_byte=False) if len(c) > 1}
            forced |= {c for t in cut for c in id_whole[t] if len(c) > 1}
        else:
            raise SystemExit("the cell restriction did not settle in 12 rounds")
        for t, px, codes in fits:
            if not T.name_fits(face, t, px, codes):
                raise SystemExit(f"{t!r} no longer fits {px} px / {codes} codes")
        for m, t, px, codes in labels.values():
            if not label_fits(face, m, t, px, codes):
                raise SystemExit(f"label {t!r} no longer fits {px} px / {codes} codes")
        for rows in conds.values():
            for r in rows:
                if not label_fits(face, 1, r, COND_PX, COND_CODES):
                    raise SystemExit(f"condition line {r!r} no longer fits")
        for t in part_names.values():
            if not label_fits(face, 0, t, PART_NAME_PX, PART_NAME_CODES):
                raise SystemExit(f"part name {t!r} no longer fits")
        for rows in part_caps.values():
            for r in rows:
                if not label_fits(face, 0, r, PART_CAP_PX, PART_CAP_CODES):
                    raise SystemExit(f"part caption line {r!r} no longer fits")
        for kind, g in gallery.items():
            for t, _c in g.values():
                if not gallery_fits(face, kind, t):
                    raise SystemExit(f"gallery {kind} {t!r} no longer fits")
        for f, rows in sys_lists.items():
            for t in rows.values():
                if not label_fits(face, SYS_LISTS[f][0], t, *SYS_LISTS[f][1:]):
                    raise SystemExit(f"{f} {t!r} no longer fits")
    blocks, errors = lay_out_all(face, jrom, stages, plates)
    if errors:
        raise SystemExit("layout failed:\n  " + "\n  ".join(errors))
    cut_pages = {r: T.paginate(face, t) for r, t in cutins.items()}
    lines = [ln for kind, pages, _ in blocks.values() for p in pages for ln in p]
    lines += [ln for pages in cut_pages.values() for p in pages for ln in p]
    lines += detail_lines
    wide = (BK.W, max(face.width(t) for t in wnames.values()),
            max(len(T.cells_of(face, t)) for t in wnames.values()))
    bark_pages = dict(zip(barks, side_by_side(lambda t: T.paginate(face, t, wide), list(barks.values()))))
    lines += [part for pages in bark_pages.values() for p in pages for ln in p for part in ln.split(BK.W)
              if part.strip()]
    lines += list(wnames.values())
    team_pages = {o: T.paginate(face, t) for o, t in team.items()}
    lines += [ln for pages in team_pages.values() for p in pages for ln in p]
    bio_layout = {f: {i: T.bio_pages(face, pages) for i, pages in recs.items()} for f, recs in bios.items()}
    lines += [ln for recs in bio_layout.values() for pages in recs.values() for p in pages for ln in p]
    ev_rows = {}
    for o, (_n, t) in events.items():
        pages = T.paginate(face, T.normalize(t))
        if len(pages) != 1:
            raise SystemExit(f"event 0x{o:X}: {len(pages)} pages, the entry holds one: {t!r}")
        ev_rows[o] = pages[0]
    lines += [ln for rows in ev_rows.values() for ln in rows]
    inv = inventory(face, lines)
    used1 = [c for c in inv if c in face.one_byte]
    inv2 = collections.Counter({c: n for c, n in inv.items() if c not in face.one_byte})
    inv2.update(inventory(face, names_list, one_byte=False))
    inv2.update(inventory(face, id_texts, one_byte=False))
    for t in id_whole:
        inv2.update(T.id_name_cells(face, t, T.all_cells(face, t) if face.allowed is None else face.allowed | singles))
    if len(inv2) > len(free2):
        raise SystemExit(f"{len(inv2)} cells > {len(free2)} free ZH-band slots")

    code1 = dict(zip(sorted(used1, key=lambda c: (-inv[c], c)), free1))
    slot_of = dict(zip(sorted(inv2, key=lambda c: (-inv2[c], c)), free2))
    for c, s in list(code1.items()) + list(slot_of.items()):
        arm9.b[ATLAS_OFF + s * CELL:ATLAS_OFF + (s + 1) * CELL] = face.cell_bytes(c)
    en_lo, en_hi = min(slot_of.values()), max(slot_of.values()) + 1
    tab1 = bytearray([12]) * 0xE0
    for c, s in code1.items():
        tab1[s] = face.width(c)
    for code, ch in CHOICE_MARKS.items():   # the choice option markers: 『 』 -> [ ]
        arm9.b[ATLAS_OFF + code * CELL:ATLAS_OFF + (code + 1) * CELL] = face.cell_bytes(ch)
        tab1[code] = face.width(ch)
    tab2 = bytearray([12]) * (en_hi - en_lo)
    for c, s in slot_of.items():
        tab2[s - en_lo] = face.width(c)

    face.one_byte = frozenset(code1)
    face.only = frozenset(code1) | frozenset(slot_of)

    # ---- ID-command names: the stored prefix every truncating surface can show
    id_cells = {t: T.id_name_cells(face, t, frozenset(slot_of)) for t in id_texts}
    for site, t in id_lines.items():
        cells = id_cells[t]
        T.id_shown(face, cells)
        sites[site] = ("idname", "".join(cells), 8 * T.ID_CODES, T.ID_CODES)

    def cell(c: str, one_byte: bool = True) -> bytes:
        if one_byte and c in code1:
            return bytes((code1[c],))
        tok = slot_of[c] + TOKEN_BASE
        return bytes((tok >> 8, tok & 0xFF))

    def plain(s: str, one_byte: bool = True) -> bytes:
        return b"".join(cell(c, one_byte) for c in T.cells_of(face, s, one_byte))

    # ---- dictionary macros (utils/en_dict.py): free DICT_TEXT entries take English phrases
    dct = D.Dict(arm9.b)
    live, live_src = D.live_entries(bytes(arm9.b), zrom, jrom, D.ENGLISH_FILES)
    free_ids = [i for i in range(dct.n) if i not in live and (i & 0xFF) not in (0x00, 0x15)]
    runs = D.free_runs(dct, live)
    rows = lines

    def cost(ph: str) -> int:
        try:
            return len(plain(ph))
        except ValueError:
            return 0                       # no cells cover it: never a macro
    room = sum(e - s for s, e in runs)
    picked = D.choose(rows, cost, budget=room * 97 // 100, max_ids=len(free_ids), run=side_by_side)
    payload = {ph: plain(ph) + b"\0" for ph in picked}
    at_dict = D.pack(payload, runs)
    picked = [ph for ph in picked if ph in at_dict]
    macro_id = dict(zip(picked, free_ids))
    empty = next(dct.span[k][1] - 1 for k in sorted(live))       # a live entry's terminator
    for s0, e0 in runs:
        arm9.b[s0:e0] = bytes(e0 - s0)
    for i in range(dct.n):
        if i not in live:
            struct.pack_into("<H", arm9.b, dct.base + 2 * i, empty - dct.base)
    for ph, i in macro_id.items():
        arm9.b[at_dict[ph]:at_dict[ph] + len(payload[ph])] = payload[ph]
        struct.pack_into("<H", arm9.b, dct.base + 2 * i, at_dict[ph] - dct.base)
    macros = T.Macros(face, macro_id)
    mstats = collections.Counter()

    def enc(s: str, one_byte: bool = True, limit: int = T.ROW_CODES) -> bytes:
        if not one_byte:
            return plain(s, one_byte)
        units = T.units_of(face, s, True, macros)
        if T.codes_of(units, macros) > limit:
            mstats["rows_without_macros"] += 1
            return plain(s)
        out = bytearray()
        for u in units:
            if isinstance(u, T.Macro):
                tok = D.F_BASE + macro_id[u]
                out += bytes((tok >> 8, tok & 0xFF))
                mstats["macro_uses"] += 1
            else:
                out += cell(u)
        return bytes(out)

    # ---- advance caves, literals, tables
    struct.pack_into("<IIII", arm9.b, LITS, en_lo, en_hi - en_lo, RAM + TAB2, RAM + TAB1)
    arm9.b[TAB1:TAB1 + 0xE0] = tab1
    arm9.b[TAB2:TAB2 + len(tab2)] = tab2
    arm9.b[CAVE1:CAVE1 + 40] = cave_font1(RAM + CAVE1, RAM + LITS)
    arm9.b[CAVE0:CAVE0 + 32] = cave_font0(RAM + CAVE0, RAM + LITS)
    for font, cave in ((1, CAVE1), (0, CAVE0)):
        site, old = ADV_SITES[font]
        arm9.patch(site, old, bl(RAM + site, RAM + cave) + b"\xc0\x46")
    for off, old, new in ROW_CLAMP + SHOW_ALL + WIDEN + RESULT_NONE_X + FORMATS + PHASE_VRAM + COMBO_CODE:
        arm9.patch(off, old, new)
    cave_free = (TAB2 + len(tab2) + 3) & ~3
    arm9.b[cave_free:cave_free + 16] = cave_commit()
    for site, old in COMMIT_SITES:
        arm9.patch(site, old, bl(RAM + site, RAM + cave_free))
    cave_free += 16
    # Talk_DrawBlock / BtlTalk_DrawBlock sized by pixels (build/en/talk_block.py)
    lits = (en_lo, en_hi - en_lo, RAM + TAB2, RAM + TAB1)
    code, row_max, row_place = TK.caves(RAM + cave_free, lits)
    arm9.b[cave_free:cave_free + len(code)] = code
    talk_old = bytes(jrom.arm9)
    for delta in (0, TK.DELTA):
        for at, n, new in TK.call_sites(row_max, row_place, delta):
            arm9.patch(at - RAM, talk_old[at - RAM:at - RAM + n].hex(), new)
    cave_free = (cave_free + len(code) + 3) & ~3
    # the turn counter as one "Turn 5" string (build/en/turn_text.py)
    turn_prefix = plain(TT.PREFIX, False)
    turn_digits = [cell(d, False) for d in "0123456789"]
    turn_px = sum(face.width(c) for c in T.cells_of(face, TT.PREFIX, False))
    bad = TT.strings_fit(turn_px + 2 * max(
        face.width(d) for d in "0123456789"), len(turn_prefix) // 2 + 2)
    if bad:
        raise SystemExit(f"turn counter: {bad}")
    code, *turn_caves = TT.cave(RAM + cave_free, turn_prefix, turn_digits, TT.save_x(turn_px))
    arm9.b[cave_free:cave_free + len(code)] = code
    for at, old, new in TT.sites(*turn_caves, TT.save_x(turn_px)):
        arm9.patch(at, old, new)
    cave_free = (cave_free + len(code) + 3) & ~3
    arm9.b[cave_free:cave_free + 32] = cave_clip()
    arm9.patch(CLIP_SITE, CLIP_OLD, clip_hook(RAM + cave_free))
    cave_free += 32
    if cave_free > CAVE_END:
        raise SystemExit("advance tables overrun the atlas tail")

    stats = collections.Counter()

    # ---- ID map-menu details: DETAIL_OFFTAB[didx] = offset from the table, records in the
    # detail pools (utils/idcmd_details), lines 0-terminated, the record 00 00
    zd = {e["didx"]: e["zh"] for e in json.loads((ZH / "idcmd_details.json").read_text())["details"]}
    pools = [list(ID.PRIMARY), list(ID.OVERFLOW)]
    placed, det_report = {}, {}
    cm = text_codec.load_charmap()
    for didx in sorted(set(zd) | set(details)):
        if didx in details:
            blob = b"\0".join(enc(r) for r in details[didx]) + ID.END
            det_report[str(didx)] = details[didx]
        else:
            blob = ID.encode(zd[didx], cm) + ID.END
        if blob not in placed:
            pool = next((p for p in pools if p[1] - p[0] >= len(blob)), None)
            if pool is None:
                raise SystemExit(f"didx {didx}: the detail pools are full")
            arm9.b[pool[0]:pool[0] + len(blob)] = blob
            placed[blob] = pool[0]
            pool[0] += len(blob)
        struct.pack_into("<I", arm9.b, XL.DETAIL_OFFTAB + 4 * didx, placed[blob] - ID.DETAIL_BASE)
    stats["details"] = len(det_report)
    detail_free = {"primary": pools[0][1] - pools[0][0], "overflow": pools[1][1] - pools[1][0]}

    # ---- effect banks (1da / 1db / 1df / 1e0): one record per index (its lines each closed by
    # 00 03), records with no English share one empty record; identical records share bytes; what
    # does not fit the file slot goes to a name region, its words (RAM - reader base) mod 2**32
    bank_recs: dict[str, dict[int, bytes]] = {}
    bank_file: dict[str, bytearray] = {}
    bank_at: dict[str, dict[bytes, int]] = {}
    bank_moved: dict[str, dict[bytes, str]] = {}
    for f, (n, _px, _codes, slot) in BANKS.items():
        recs = bank_recs[f] = {}
        for k in range(XL.EFFECT_BANK_RECORDS[f]):
            rec = b"".join(plain(ln, False) + b"\0\x03" for ln in banks[f].get(k, [""] * n))
            recs[k] = rec + bytes(-len(rec) % 4)
        bank_file[f], bank_at[f], bank_moved[f] = bytearray(), {}, {}
        for rec in sorted(set(recs.values()), key=lambda r: (len(r), r)):
            if len(bank_file[f]) + len(rec) <= slot:
                bank_at[f][rec] = len(bank_file[f])
                bank_file[f] += rec
            else:
                bank_moved[f][rec] = f"\x02{f}:{len(bank_moved[f])}"
    stats["effect_bank_records"] = {f: len(v) for f, v in banks.items()}

    # ---- event text: each entry one page of inline rows / pointer lines, the same length
    pool, pool_at, ev_fail, ev_report = bytearray(), {}, [], {}

    def pool_put(b: bytes) -> int:
        if b not in pool_at:
            if (POOL_B[0] + len(pool)) & 0xFF == 0:       # a pointer may hold no 00 byte
                pool.append(0)
            pool_at[b] = POOL_B[0] + len(pool)
            pool.extend(b)
        return pool_at[b]
    for o in sorted(ev_rows):
        n = events[o][0]
        cur = bytes(arm9.b[o:o + n])
        if cur[:1] != b"\x15" or cur[-2:] != b"\0\0":
            raise SystemExit(f"event 0x{o:X}: not a 0x15 ... 00 00 page in the Simplified ROM")
        rows = [enc(r) for r in ev_rows[o]]
        last = T.codes_of(T.units_of(face, ev_rows[o][-1], True, macros), macros)
        if last > T.ROW_CODES:
            last = len(T.cells_of(face, ev_rows[o][-1]))
        prows = [plain(r) for r in ev_rows[o]]          # pool rows: no macros (see POOL_B)
        room = n - 2
        best = None
        for mask in range(1 << len(rows)):
            src = sum(5 if mask >> k & 1 else len(r) + 1 for k, r in enumerate(rows))
            if src > room:
                continue
            if not mask and last + room - src > T.ROW_CODES:    # the pads are codes of the last row:
                continue                                      # over 32 they leave TextWork.codes
            cost = sum(len(prows[k]) + 1 for k in range(len(rows)) if mask >> k & 1 and prows[k] + b"\0" not in pool_at)
            if best is None or (cost, bin(mask).count("1")) < best[0]:
                best = ((cost, bin(mask).count("1")), mask, src)
        if best is None:
            ev_fail.append(f"0x{o:X} ({n} B): {ev_rows[o]!r} needs {sum(len(r) + 1 for r in rows)} B inline")
            continue
        _cost, mask, src = best
        slack = room - src
        ptrs = [k for k in range(len(rows)) if mask >> k & 1]
        parts = []
        for k, r in enumerate(rows):
            if k in ptrs:
                pad = slack if k == ptrs[-1] else 0
                parts.append(struct.pack("<I", pool_put(prows[k] + b"\0")) + b"\x01" * pad + b"\0")
            else:
                pad = slack if not ptrs and k == len(rows) - 1 else 0    # trailing blanks, past the text
                parts.append(r + b"\x01" * pad + b"\0")
        blob = b"\x15" + b"".join(parts) + b"\0"
        assert len(blob) == n
        arm9.b[o:o + n] = blob
        ev_report[f"0x{o:X}"] = ev_rows[o]
        stats["event_pointer_rows"] += len(ptrs)
    if ev_fail:
        raise SystemExit(f"{len(ev_fail)} event entries do not fit:\n  " + "\n  ".join(ev_fail))
    if len(pool) > POOL_B[1] - POOL_B[0]:
        raise SystemExit(f"pool B: {len(pool)} B of event rows, room {POOL_B[1] - POOL_B[0]}")
    stats["events"] = len(ev_report)
    pb = POOL_B[0] - RAM
    arm9.b[pb:pb + len(pool)] = pool
    pool_free = (pb + len(pool) + 3) & ~3
    arm9.b[pool_free:POOL_B[1] - RAM] = bytes(POOL_B[1] - RAM - pool_free)

    # ---- names
    def key(kind: str, t: str) -> str:
        return "\x01" + t if kind == "idname" else t       # an ID line has its own cells

    blobs = {p: enc(p, one_byte=False) + b"\0" for p in {t for k, t, _p, _c in sites.values() if k != "idname"}}
    for t, cells in id_cells.items():
        blobs[key("idname", "".join(cells))] = b"".join(cell(c, False) for c in cells) + b"\0"
    for moved in bank_moved.values():
        for rec, k in moved.items():
            blobs[k] = rec
    for i, rows in conds.items():
        blobs[f"\x04{i}"] = b"".join(plain(r, False) + b"\0" for r in rows)
    label_units = {}
    for m, t, _px, _c in labels.values():
        units = label_units[(m, t)] = T.label_units(face, t, m)
        blobs[f"\x03{m}{t}"] = b"".join(b"\x01" if u is T.BLANK else cell(u, False) for u in units) + b"\0"
    for site in BOXED_SITES:
        m, t, px, n = labels[site]
        if boxed_pen(face, label_units[(m, t)], m, n) > px:
            raise SystemExit(f"label {t!r} @0x{site:X}: its zero-code pads take it past its {px} px box")
    # special TEAM chains (data/jp/team_attack.json): BtlLine scripts, one segment per record
    tdoc = json.loads((JP / "team_attack.json").read_text())
    trec = {int(r["offset"], 16): r for r in tdoc["records"]}
    team_sites, team_layout = {}, {}
    for combo in tdoc["combinations"]:
        offs = [int(o, 16) for o in combo["record_offsets"]]
        if set(offs) - set(team):
            raise SystemExit(f"TEAM combination {combo['index']}: no English for {sorted(set(offs) - set(team))}")
        segs = []
        for o in offs:
            pages = []
            for p in team_pages[o]:
                rows = [enc(r) for r in p]
                pages += [[r] for r in rows] if BK.page_bytes(rows, 0) > BK.PAGE_BYTES else [rows]
            if any(BK.page_bytes(p, 0) > BK.PAGE_BYTES for p in pages):
                raise SystemExit(f"TEAM 0x{o:X}: a row overflows BtlLine.line")
            segs.append((trec[o]["voiceset"], trec[o]["cid"], pages))
        site = int(combo["table_offset"], 16)
        assert site == TEAM_TABLE + TEAM_STRIDE * combo["index"] and combo["index"] < TEAM_N
        old = struct.unpack_from("<I", arm9.b, site)[0]
        if not TEAM_ZH_BANK[0] <= old < TEAM_ZH_BANK[1]:
            raise SystemExit(f"TEAM root 0x{site:X} = 0x{old:08X}, not the Simplified bank")
        blobs[f"\x05{combo['index']}"] = BK.record(segs)
        team_sites[site] = f"\x05{combo['index']}"
        team_layout[f"0x{site:X}"] = [[trec[o]["voiceset"], trec[o]["cid"], [r for p in team_pages[o] for r in p]]
                                      for o in offs]
        stats["team_chains"] += 1
    # hangar parts: names in the list's units ({01} blank), captions as 00 03-closed lines
    part_units = {i: T.label_units(face, t, 0) for i, t in part_names.items()}
    for i, units in part_units.items():
        blobs[f"\x06{i}"] = b"".join(b"\x01" if u is T.BLANK else cell(u, False) for u in units) + b"\0"
    for i, rows in part_caps.items():
        blobs[f"\x07{i}"] = b"".join(plain(r, False) + b"\0\x03" for r in rows)
    regions = name_regions(bytes(arm9.b), ZH, bytes(jrom.arm9), cave_free, set(sites), pools[1][0],
                           {COND_TABLE + 4 * i: 2 for i in conds})
    if events:
        regions.append(("pool-b", pool_free, POOL_B[1] - RAM))
    if len(team_sites) == TEAM_N:      # every root re-aimed: the Simplified chains (after the EV fragments) are free
        regions.append(("zh-team", TEAM_ZH_BANK[0] + 0x30 - RAM, TEAM_ZH_BANK[1] - 4 - RAM))
    low = ({key(k, t) for k, t, _p, _c in sites.values() if k != "weapon"} | {f"\x03{m}{t}" for m, t, _p, _c in labels.values()}
           | {f"\x04{i}" for i in conds})
    at = place_names(arm9, blobs, regions, low)
    spdef_heads = {blobs[key("spdef", t)][:4]: t for k, t, _p, _c in sites.values() if k == "spdef"}
    if len(spdef_heads) != len({t for k, t, _p, _c in sites.values() if k == "spdef"}):
        raise SystemExit("two special-defence names share their first 4 bytes (bsc_D memcmp)")
    for site, (kind, p, _px, _codes) in sites.items():
        k = key(kind, p)
        struct.pack_into("<I", arm9.b, site, RAM + at[k])
        assert kind == "weapon" or RAM + at[k] + len(blobs[k]) <= NAME_BAND
    for i in conds:
        struct.pack_into("<I", arm9.b, COND_TABLE + 4 * i, RAM + at[f"\x04{i}"])
    for site, k in team_sites.items():
        struct.pack_into("<I", arm9.b, site, RAM + at[k])
    for i in part_units:
        struct.pack_into("<I", arm9.b, XL.PART_NAME_OFFTAB + 4 * i, (RAM + at[f"\x06{i}"] - XL.PART_NAME_RAM) % 2**32)
    for i in part_caps:
        struct.pack_into("<I", arm9.b, XL.PART_CAP_OFFTAB + 4 * (i + 1), (RAM + at[f"\x07{i}"] - XL.PART_CAP_RAM) % 2**32)
    for site, (m, t, _px, _codes) in labels.items():
        k = f"\x03{m}{t}"
        struct.pack_into("<I", arm9.b, site, RAM + at[k])
        assert RAM + at[k] + len(blobs[k]) <= NAME_BAND
    for f, (_n, _px, _codes, slot) in BANKS.items():
        zrom.setFileByName(f, bytes(bank_file[f]) + bytes(slot - len(bank_file[f])))
        for tab, base in zip(XL.EFFECT_BANK_OFFTABS[f], XL.EFFECT_BANK_BASES[f]):
            for k, rec in bank_recs[f].items():
                word = bank_at[f][rec] if rec in bank_at[f] else (RAM + at[bank_moved[f][rec]] - base) % 2**32
                struct.pack_into("<I", arm9.b, tab + 4 * (1 + k), word)
            struct.pack_into("<I", arm9.b, tab + 4 * (1 + len(bank_recs[f])), len(bank_file[f]))

    # ---- gallery (utils/gallery_titles repacks the six files; only the text source and the
    # encoder change: the renderB face draws the same two-byte cells as every mode0 name)
    from utils import gallery_titles as GT
    gal_enc = {}

    def gal_display(text: str, *, budget_px: int, label: str) -> bytes:
        if label_span(text) > budget_px:
            raise SystemExit(f"{label}: {text!r} over {budget_px} px")
        raw = b"".join(b"\x01" if u is T.BLANK else cell(u, False) for u in T.label_units(face, text, 0))
        gal_enc[text] = raw
        return raw

    def label_span(text: str) -> int:
        return T.label_span(face, T.label_units(face, text, 0), 0)[0]

    patched = {"_name_display": gal_display,
               "_ev_text": lambda row: gallery["ev"][row["event_no"]][0],
               "_series_text": lambda row: gallery["series"][row["series_id"]][0],
               "_gallery_name_text": lambda row, _b: gallery["character" if "cid" in row else "unit"][
                   row["cid"] if "cid" in row else row["utid"]][0]}
    saved = {k: getattr(GT, k) for k in patched}
    try:
        for k, f in patched.items():
            setattr(GT, k, f)
        built = GT.build_gallery_files({n: bytes(jrom.getFileByName(n)) for n in GT.GALLERY_FILES})
    finally:
        for k, f in saved.items():
            setattr(GT, k, f)
    for n, data in built.items():
        zrom.setFileByName(n, data)
    stats["gallery_strings"] = len(gal_enc)

    # ---- system name lists (utils/system_text rebuilds each file; English entries as hex)
    from utils import system_text as ST
    from utils.extract.system_text import NAME_FILES
    sys_layout = {}
    for f, rows in sys_lists.items():
        m = SYS_LISTS[f][0]
        table = ST.load_name_table(f, REPO / "data")
        units = {k: T.label_units(face, t, m) for k, t in rows.items()}
        for e in table["entries"]:
            if e["index"] in rows:
                raw = b"".join(b"\x01" if u is T.BLANK else cell(u, False) for u in units[e["index"]])
                for key in ("zh", "hex"):
                    e.pop(key, None)
                e["hex"] = raw.hex()
        data, offsets = ST.build_name_file(table)
        layout_kind, table_off, words, _surface, _limit = NAME_FILES[f]
        if layout_kind == "arm9_table":
            new = [words, *offsets, len(data)]
            if len(new) != words or struct.unpack_from("<I", arm9.b, table_off)[0] != words:
                raise SystemExit(f"{f}: ARM9 offset table shape differs")
            struct.pack_into(f"<{words}I", arm9.b, table_off, *new)
        zrom.setFileByName(f, data)
        sys_layout[f] = {str(k): [rows[k], units[k]] for k in sorted(rows)}

    # ---- battle barks (utils/en_barks): every record rebuilt from its JP segments, the files
    # repacked, their arm9 offset tables and resource-size words rewritten; 31e's names
    wenc = {off: enc(t) for off, t in wnames.items()}
    wmax = max(map(len, wenc.values()))
    w_codes = max(len(T.units_of(face, t, True, macros)) for t in wnames.values())
    jp31e = bytes(jrom.getFileByName("31e.bin"))
    f31e = BK.weapon_list_file(jp31e, wenc.__getitem__)
    zrom.setFileByName("31e.bin", f31e)
    struct.pack_into("<I", arm9.b, XL.FILE_SIZE_TABLE + 4 * 0x31E, len(f31e))

    def bark_row(r: str) -> bytes:
        parts = r.split(BK.W)
        if len(parts) > 1 and sum(len(T.units_of(face, x, True, macros)) for x in parts) + w_codes * (len(parts) - 1) > T.ROW_CODES:
            raise SystemExit(f"bark row {r!r}: over {T.ROW_CODES} codes with the longest weapon name")
        return b"\0\x04".join(enc(x) for x in parts)

    bark_report, bark_sizes = {}, {}
    for f, recs in bark_recs.items():
        data, offs = bytearray(), []
        for raw, segs in recs:
            offs.append(len(data))
            if not segs:
                data += raw
                continue
            out = []
            for sg in segs:
                k = BK.seg_key(sg)
                pages = []
                for p in (bark_pages[k] if k in bark_pages else [[""]]):
                    rows = [bark_row(r) for r in p]
                    if BK.page_bytes(rows, wmax) > BK.PAGE_BYTES:
                        pages += [[r] for r in rows]
                    else:
                        pages.append(rows)
                for p in pages:
                    if BK.page_bytes(p, wmax) > BK.PAGE_BYTES:
                        raise SystemExit(f"{f}: bark {k!r}: a row overflows BtlLine.line")
                out.append((sg["face"], sg["speaker"], pages))
                if k in bark_pages:
                    bark_report[k] = bark_pages[k]
                    stats["bark_segments"] += 1
            rec = BK.record(out)
            if len(rec) > XL.BARK_RECORD_MAX[f]:
                raise SystemExit(f"{f} record {len(offs) - 1}: {len(rec)} B over {XL.BARK_RECORD_MAX[f]} B")
            data += rec
        offs.append(len(data))
        if len(data) > XL.BARK_FILE_MAX.get(f, 1 << 30):
            raise SystemExit(f"{f}: {len(data)} B over its load buffer {XL.BARK_FILE_MAX[f]} B")
        tab, width = XL.BARK_OFFTABS[f]
        fmt = "<I" if width == 4 else "<H"
        if struct.unpack_from(fmt, arm9.b, tab)[0] != len(offs) + 1:      # [count][count-1 words]
            raise SystemExit(f"{f}: {len(offs)} offsets, the table counts {struct.unpack_from(fmt, arm9.b, tab)[0]}")
        for i, o in enumerate(offs):
            struct.pack_into(fmt, arm9.b, tab + width * (1 + i), o)
        struct.pack_into("<I", arm9.b, XL.FILE_SIZE_TABLE + 4 * int(f[:-4], 16), len(data))
        zrom.setFileByName(f, bytes(data))
        bark_sizes[f] = len(data)

    # ---- encyclopedia bios: lines closed by 00 04, pages by 00 07, the record by 00 01
    # (Prof_DrawBioPage); records 4-aligned, the ARM9 offset table and size word follow
    over = []
    for f, recs in bio_layout.items():
        _key, offtab, n, size_word, lit, jp_ofs = BIOS[f]
        arm9.patch(lit, struct.pack("<I", jp_ofs).hex(), struct.pack("<I", (BIO_DST - BIO_AUX) & 0xFFFFFFFF))
        if sorted(recs) != list(range(n)):
            raise SystemExit(f"{f}: English for {len(recs)} of {n} bios")
        bank = bytearray()
        for i in range(n):
            struct.pack_into("<I", arm9.b, offtab + 4 * i, len(bank))
            rec = b"\0\x07".join(b"\0\x04".join(enc(ln, limit=T.BIO_CODES) for ln in p) for p in recs[i]) + b"\0\x01"
            rec += bytes(-len(rec) % 4)
            if len(rec) > BIO_CAP:
                over.append(f"{f}[{i}] {len(rec)} B > {BIO_CAP}")
            bank += rec
        struct.pack_into("<I", arm9.b, offtab + 4 * n, len(bank))
        struct.pack_into("<I", arm9.b, size_word, len(bank))
        zrom.setFileByName(f, bytes(bank))
        stats["bios"] += n
    if over:
        raise SystemExit(f"{len(over)} bios over the load buffer:\n  " + "\n  ".join(over))

    # ---- image text: the structured label tables, relettered in English (build/en/image_text.py)
    sys.path.insert(0, str(REPO / "build/en"))
    import image_text as IT
    img_files, img_layout = IT.build_structured(face, jrom)
    for f, data in img_files.items():
        zrom.setFileByName(f, data)
    stats["image_labels"] = len(img_layout)
    import obj_text as OB
    obj_files, obj_layout = OB.build(jrom, image_fonts(args))
    for f, data in obj_files.items():
        zrom.setFileByName(f, data)
    stats["obj_files"] = len(obj_files)
    import sprite_text as SP
    sp_files, sp_layout = SP.build(jrom, image_fonts(args), obj_files["426.bin"])
    for f, data in sp_files.items():
        zrom.setFileByName(f, data)
    import icon_glyphs as IG
    ig_files, ig_layout = IG.build(jrom, image_fonts(args), lambda f: bytes(zrom.getFileByName(f)))
    for f, data in ig_files.items():
        zrom.setFileByName(f, data)
    import title_menu as TM
    tm_files, tm_layout = TM.build(jrom, image_fonts(args))
    for f, data in tm_files.items():
        zrom.setFileByName(f, data)
    import italic_titles as IT2
    it_files, it_layout = IT2.build(jrom, image_fonts(args))
    for f, data in it_files.items():
        zrom.setFileByName(f, data)
    import battle_labels as BL
    bl_files, bl_layout = BL.build(jrom, image_fonts(args))
    for f, data in bl_files.items():
        zrom.setFileByName(f, data)
    import bg_menus as BG
    bg_files, bg_layout = BG.build(jrom, arm9.b, image_fonts(args))
    for f, data in bg_files.items():
        zrom.setFileByName(f, data)

    # ---- ID cut-in quotes (1dc.bin) and their offset table
    q = json.loads((ZH / "files/battle/cutin_quotes.json").read_text())
    bank, offs, cut_report = bytearray(), [], {}
    for g in q["groups"]:
        offs.append(len(bank))
        if g["group"] in cut_pages:
            pages = []
            for p in cut_pages[g["group"]]:
                enc_rows = [enc(r) for r in p]
                if sum(map(len, enc_rows)) + 2 * len(enc_rows) + 2 > CUTIN_PAGE:
                    pages += [[r] for r in enc_rows]       # one row a page
                else:
                    pages.append(enc_rows)
            for p in pages:
                if sum(map(len, p)) + 2 * len(p) + 2 > CUTIN_PAGE:
                    raise SystemExit(f"cut-in {g['group']}: a row of {len(p[0])} B overflows msg[0x40]")
            body = cutin_body(pages)
            stats["cutins"] += 1
            cut_report[str(g["group"])] = {"pages": cut_pages[g["group"]], "hex": body.hex()}
        else:
            body = (bytes.fromhex(g["zh_hex"]) if g.get("zh_hex")
                    else text_codec.encode(g["zh"], allow_low15=True))
        rec = bytes.fromhex(g["header"]) + body + data_files.CUTIN_TERMINATOR
        rec += bytes(-len(rec) % 4)
        if len(rec) > CUTIN_RECORD:
            raise SystemExit(f"cut-in {g['group']}: {len(rec)} B, over the u8 size")
        bank += rec
    offs.append(len(bank))
    assert len(offs) == XL.CUTIN_OFFTAB_N
    for k, o in enumerate(offs):
        struct.pack_into("<I", arm9.b, XL.CUTIN_OFFTAB + 4 * k, o)
    struct.pack_into("<I", arm9.b, XL.CUTIN_RESOURCE_SIZE_WORD, len(bank))
    zrom.setFileByName("1dc.bin", bytes(bank))

    # ---- stage files
    per_stage, report_blocks = {}, {}
    overflow = {}
    heads, zh_lines = load_heads(), load_zh_lines()
    for src in sorted((ZH / "stages").glob("_STG*.json")):
        if src.stem in held:
            stats["dialogue"] += sum(e["kind"] == "dialogue" for e in json.loads(src.read_text())["edits"])
            stats["held_zh"] += 1
            continue
        sd = json.loads(src.read_text())
        jp = jrom.getFileByName(src.stem + ".bin")
        credits, widths = set(TB.credit_offsets(jp)), []
        mine = {}
        for e in sd["edits"]:
            key = (src.stem, int(e["jp_offset"], 16))
            if e["kind"] == "script" and key in blocks:
                stats["script_lines"] += 1
            elif e["kind"] != "dialogue":
                continue
            else:
                stats["dialogue"] += 1
            if key not in blocks:
                stats["kept_zh"] += 1
                continue
            kind, pages, lead = blocks[key]
            off = int(e["jp_offset"], 16)
            zh_span = zh_lines.get(key)
            if zh_span:          # the Simplified's own line: its bytes around it are kept
                zb = bytes.fromhex(e["zh_hex"])
                blob = bytearray(zb[:zh_span[0]])
            else:
                blob = bytearray(jp[off:heads.get(key, off)])   # a mixed block's live commands
            if kind == "choice":
                blob += b"\x15" + b"".join(b"\x0c" + enc(p[0], limit=T.ROW_CODES - 2) + b"\x0d\0"
                                         for p in pages) + b"\0"
                stats["choices"] += 1
            elif kind == "talk":         # one block, one sprite row each (Talk_DrawBlock)
                blob += b"\x15" + b"".join((enc(r, limit=T.TALK_CODES) or b"\x01") + b"\0"
                                                   for r in pages[0]) + b"\0"
                stats["talk_blocks"] += 1
                line_at = heads.get(key, off)
                if line_at in credits:        # the script centres the block by this width
                    widths.append({"kind": "gameplay", "jp_offset": hex(TB.credit_width_at(line_at)), "jp_len": 2,
                                   "zh_hex": struct.pack("<H", credit_codes(face, pages[0])).hex()})
            else:
                for p in pages:
                    blob += b"\x15" + b"\x01" * lead + enc(p[0], limit=T.ROW_CODES - lead) + b"\0"
                    if len(p) == 2:
                        blob += enc(p[1]) + b"\0"
                    blob += b"\0"
                stats["pages"] += len(pages)
                stats["split"] += len(pages) > 1
            stats["english"] += 1
            if zh_span:
                blob += zb[zh_span[1]:]
            e["zh_hex"] = blob.hex()
            mine[f"{src.stem}@{e['jp_offset']}"] = {"kind": kind, "pages": pages, "lead": lead,
                                                     "hex": blob.hex()}
            if key in heads:                        # the kept command bytes before the line
                mine[f"{src.stem}@{e['jp_offset']}"]["head"] = heads[key] - off
            if zh_span:
                mine[f"{src.stem}@{e['jp_offset']}"].update(
                    zh_head=zb[:zh_span[0]].hex(), zh_tail=zb[zh_span[1]:].hex())
        sd["edits"] += widths
        sd.pop("built_size", None)
        stage_text.STAGE_BUFFER_SIZE, buf = 0x40000, stage_text.STAGE_BUFFER_SIZE
        try:
            built = stage_text.build_stage_file(jp, sd)
        finally:
            stage_text.STAGE_BUFFER_SIZE = buf
        if len(built) > STG_CAP:
            longest = sorted(mine.items(), key=lambda kv: -len(kv[1]["hex"]))[:8]
            overflow[src.stem] = {"bytes": len(built), "over": len(built) - STG_CAP,
                                  "longest": [(k, len(b["hex"]) // 2) for k, b in longest]}
            continue
        report_blocks.update(mine)
        zrom.setFileByName(src.stem + ".bin", built)
        per_stage[src.stem] = len(built)
    if overflow:
        return {"overflow": overflow}

    # ---- profile lists: A-Z by the shown name, letter tabs (utils/profile_index.py)
    from utils import profile_index as PI
    shown_unit = {u["utid"]: sites[int(u["name"]["ptr_site"], 16)][1]
                  for u in json.loads((JP / "units.json").read_text())["units"]
                  if int(u["name"]["ptr_site"], 16) in sites}
    pf = {n: bytes(zrom.getFileByName(n)) for n in ("322.bin", "b38.bin", "43a.bin")}
    pj = {n: bytes(jrom.getFileByName(n)) for n in ("322.bin", "b38.bin")}
    stats["profile_index"] = PI.apply(
        pf, pj, arm9.b, {"chars": lambda i: PI.sort_key(plates[i]),
                         "units": lambda i: PI.sort_key(shown_unit[i])},
        json.loads((EN / "profile_index.json").read_text()))
    for n, data in pf.items():
        zrom.setFileByName(n, data)

    # ---- the in-game guide: its file carries its own text and glyphs (utils/guide.py)
    from utils import guide
    data, facts = guide.build_en(REPO / "data", bytes(jrom.arm9), face)
    zrom.setFileByName(guide.FILE, data)
    stats["guide"] = {k: v for k, v in facts.items() if k != "chars"}

    stats["file_sizes"] = fix_file_sizes(arm9.b, zrom)
    zrom.arm9 = bytes(arm9.b)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(rom.serialize_rom(zrom))

    summary = {
        "rom": str(args.out), "one_byte_cells": len(code1), "free_one_byte_codes": len(free1),
        "two_byte_cells": len(slot_of), "free_zh_slots": len(free2),
        "multi_letter_cells_allowed": None if face.allowed is None else len(face.allowed),
        "en_slots": [en_lo, en_hi], "advance_table_bytes": 0xE0 + len(tab2),
        "names": len(plates), "name_strings": len(blobs),
        "name_sites": dict(collections.Counter(k for k, *_ in sites.values())),
        "label_sites": len(labels),
        "conditions": len(conds),
        "names_shortened": {names[c][0]: p for c, p in sorted(plates.items()) if p != names[c][0]},
        "name_bytes_by_region": dict(collections.Counter(
            k for p in blobs for k, s, e in regions if s <= at[p] < e)),
        "detail_pool_free": detail_free,
        "bark_files": bark_sizes, "bark_weapon_names": {"names": len(wnames), "file": len(f31e),
                                                         "max_px": wide[1], "max_bytes": wmax},
        "effect_bank_files": {f: {"bytes": len(bank_file[f]), "slot": BANKS[f][3], "moved": len(bank_moved[f])}
                              for f in BANKS},
        "id_names": {"records": len(id_lines), "lines": len(id_cells),
                     "whole_on": {N: sum(len("".join(c)) == len(t) and len(c) <= N
                                         for t, c in id_cells.items()) for N in T.ID_SURFACES}},
        "largest_stage": max(per_stage.items(), key=lambda kv: kv[1]),
        "dict": {"entries": dct.n, "live": len(live), "free_ids": len(free_ids),
                 "live_refs_by_source": {k: len(v) for k, v in sorted(live_src.items())},
                 "free_bytes": room, "macros": len(macro_id),
                 "payload_bytes": sum(len(payload[p]) for p in macro_id), **mstats},
        **stats, "held_zh_stages": held, "patches": arm9.log,
    }
    args.report.mkdir(parents=True, exist_ok=True)
    (args.report / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    (args.report / "layout.json").write_text(json.dumps({
        "one_byte": {c: s for c, s in sorted(code1.items(), key=lambda kv: kv[1])},
        "slots": {c: s for c, s in sorted(slot_of.items(), key=lambda kv: kv[1])},
        "plates": {str(c): p for c, p in sorted(plates.items())},
        "name_sites": {f"0x{site:X}": [k, t, px, codes] for site, (k, t, px, codes) in sorted(sites.items())},
        "conditions": {str(i): rows for i, rows in sorted(conds.items())},
        "label_sites": {f"0x{site:X}": [m, t, px, codes, [u for u in label_units[(m, t)]]]
                        for site, (m, t, px, codes) in sorted(labels.items())},
        "macros": {str(i): ph for ph, i in sorted(macro_id.items(), key=lambda kv: kv[1])},
        "stage_bytes": per_stage, "blocks": report_blocks, "cutins": cut_report,
        "details": det_report,
        "effect_banks": {f: {str(k): v for k, v in sorted(recs.items())} for f, recs in banks.items()},
        "team": team_layout,
        "system_lists": sys_layout,
        "events": ev_report, "pool_b_used": len(pool),
        "image_labels": img_layout,
        "obj_labels": obj_layout,
        "bg_menus": bg_layout,
        "sprite_labels": sp_layout,
        "title_menu": tm_layout,
        "icon_glyphs": ig_layout,
        "italic_titles": it_layout,
        "battle_labels": bl_layout,
        "bios": {f: {str(i): pages for i, pages in sorted(recs.items())} for f, recs in bio_layout.items()},
        "gallery": {kind: {str(i): [t, T.label_units(face, t, 0)] for i, (t, _c) in sorted(g.items())}
                    for kind, g in gallery.items()},
        "parts": {str(i): {"name": part_names[i], "units": part_units[i], "caption": part_caps.get(i)}
                  for i in sorted(part_units)},
        "barks": bark_report, "bark_weapons": {f"0x{o:X}": t for o, t in sorted(wnames.items())},
        "id_names": {t: T.id_shown(face, c) for t, c in sorted(id_cells.items())},
    }, ensure_ascii=False, indent=0))
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--zh-rom", required=True, type=Path, help="the Simplified ROM build/build.py made")
    ap.add_argument("--muzai", required=True, type=Path, help="MuzaiPixel MZPXorig.ttf")
    ap.add_argument("--chakra", required=True, type=Path,
                    help="folder with ChakraPetch-Bold.ttf and ChakraPetch-BoldItalic.ttf (OFL)")
    ap.add_argument("--fusion8", required=True, type=Path,
                    help="Fusion Pixel 8px fusion-pixel-8px-proportional-zh_hans.ttf (OFL)")
    ap.add_argument("--out", type=Path, default=REPO / "sd-gundam-g-generation-en.nds")
    ap.add_argument("--report", type=Path, default=REPO / "work/en")
    args = ap.parse_args(argv)
    held: dict[str, dict] = {}
    while True:
        s = build(args, held)
        if "overflow" not in s:
            break
        for stem, o in s["overflow"].items():
            print(f"{stem}: English is {o['bytes']} B, {o['over']} B over 0x{STG_CAP:X}: kept Simplified")
        held.update(s["overflow"])
    print(json.dumps({k: v for k, v in s.items() if k not in ("patches", "names_shortened", "held_zh_stages")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

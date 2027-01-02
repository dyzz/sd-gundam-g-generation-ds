#!/usr/bin/env python3
"""Static gates for the English ROM (docs/EN.md, "Gates").

    python build/en/check_rom.py --rom sd-gundam-g-generation-en.nds --jp JP.nds \
        --zh-rom sd-gundam-g-generation-zh.nds --muzai MZPXorig.ttf [--report work/en]

Everything is read back from the ROM: the advance table and caves through the patched
literals, the atlas cells, the stage files and the char-DB.
  en_patches        the advance BLs, row clamps, show-all counts, widened fields, the commit-column
                    cave (cols >= code count) and the row clip that shortens a chunk are in place
  en_free_slots     every English ZH-band slot was zh_empty in the Simplified ROM, and every
                    English one-byte code is drawn by no other atlas-path text
  en_atlas_cells    every English slot holds exactly the cell its letters draw
  en_turn           the turn counter's caves and call sites (build/en/turn_text.py); it reads
                    "Turn " + 0..9 and two digits fit the three screens
  en_dialogue_rows  every English row, macros expanded through the ROM's own dictionary,
                    reads back as its laid-out text: <= 216 px by the ROM's own advance
                    table and every drawn pixel, <= 32 codes; <= 2 rows a page; every block is in its stage file
  en_stage_left     every Simplified dialogue / script edit with a two-byte line is laid out in
                    English (or is a todo entry of data/en/stages)
  en_dict           macro entries are free (no kept text reaches them, recomputed from this
                    ROM), every live entry keeps its offset and bytes, every macro reads
                    back as its phrase, and English rows reference macros only
  en_choices        a choice keeps the JP option count, each option in 0x0C..0x0D
  en_cutins         1dc.bin matches its offset table and size word; every English record
                    reads back as its laid-out rows (macros expanded), each page fits
                    IDCmd_PlayCutIn's msg[0x40], each record <= 255 B (u8 size)
  en_iddetails      every English map-menu detail read through DETAIL_OFFTAB (macros expanded)
                    equals its laid-out lines: at most 3, each <= 208 px and <= 32 codes
  en_barks          31e: JP's index, every name reads back as laid out, size word; each bark
                    file: its table count and size word, every record within its reader
                    (<= 252 B, c4f 88; c4f / 1dd files within their buffers), textless JP records
                    unchanged; walked as BtlLine_Next does, each segment keeps its face and
                    plate and reads back as its laid-out rows; <= 2 rows a page, a page with the
                    longest weapon name within BtlLine.line[0x80], a row with it <= 216 px / 32 codes
  en_team           the 15 special TEAM roots: each chain walked as BtlLine_Next does keeps every
                    JP record's face / plate, reads back as its laid-out rows, <= 2 rows a page
                    within BtlLine.line[0x80], a row <= ROW_PX / ROW_CODES
  en_effect_banks   1da / 1db / 1df / 1e0 each fill their status-screen slot; through both reader
                    tables every record reads back its laid-out lines (file or ARM9; 6 / 5 / 2 / 3),
                    two-byte cells, each line's last pen + 12 <= 72 px / 9 codes (1da, 1db) or
                    208 px / 26 codes (1df, 1e0)
  en_parts          hangar parts 0..29: each name word (b6e base, wrapping) reads back as its list
                    units ({01} lead blank, two-byte cells), last pen + 12 <= 88 px / 11 codes; each
                    caption word (b6f base) reads 5 lines closed by 00 03, each as laid out, two-byte
                    cells, last pen + 12 <= 80 px / 10 codes
  en_gallery        the 54 EV titles (440 -> 43f) and every character / unit library record
                    (322 -> 323, b38 -> b39): its id, name and series read back as laid out ({01}
                    blanks, two-byte cells), last pen + 12 within the budget (EV / series 104 px,
                    character 88, unit 112), <= one code per 8 px
  en_profiles       322.bin / b38.bin in A-Z order of the shown names (utils/profile_index.py,
                    unlock bits unchanged), the ARM9 tab counts those 12 groups give
  en_talk_blocks    Talk_DrawBlock and its battle copy sized by pixels (build/en/talk_block.py: the
                    caves after the commit cave, both call sites of each copy); every stage file
                    keeps the JP's talk-block count, each block at most the JP's rows, each row
                    (macros expanded) <= 216 px and <= 32 codes (TextWork.codes[0x21])
  en_file_sizes     g_FileSizes (0x0216BCD4) matches every resource's length
  en_battle_code    START skip, capture reasons and repairs: their code once, every hook in place
  en_chat_log       the SELECT dialogue log's nine calls kept, the speaker plate the JP one (the log
                    reads the body tile base 0x14 at 0x2BD2E), the log code in the ARM9 once
  en_obj_vram       the phase banner's banks fit the OBJ VRAM tiles Map_ShowPhaseBanner gives them
                    (4a2 0x100-0x1D7, 4a1 0x1D8-0x1F9 with the PHASE_VRAM base patch)
  en_obj_runs       every changed OBJ bank keeps what its 0x4000 slot runs show (a run tile other
                    animations show unchanged, no JP run slot turned into tile 0;
                    utils.obj_bank.run_slot_faults)
  en_images         every structured image-label table (atlas / settings / save-load) in the ROM
                    equals its English rebuild; every label English, within its box
  en_events         every English event entry (data/zh/event_text.json span): one 0x15 page of
                    the Simplified length; each row inline or a pointer line ([u32 in pool B
                    below the stage-title fragment, no 00 byte][0x01 pads]00, the pool row
                    macro-free); reads back as
                    laid out (macros expanded, trailing pad blanks dropped), ≤ 216 px (advance sum) / 32 codes
  en_bios           both Omake_Load*Bio literals load to 0x06410000; through both offset tables
                    every record (≤ 0xC000 B) reads back, by Prof_DrawBioPage's own scan, as its
                    laid-out pages (macros expanded): lines ≤ 216 px (advance sum) / 18 codes, ≤ 6 a page;
                    sentinel and size word match the file
  en_lists          44a / b40 (through their ARM9 offset tables) and b74 (its own): every English
                    entry reads back as laid out ({01} blanks, two-byte cells), last pen + 12 and
                    codes within 156 px / 13 (44a, mode1), 88 / 15 (b40), 48 / 5 (b74)
  en_conditions     every g_CondTexts word: pointer < 0x02190000, its two lines read back as laid
                    out, two-byte cells, each line's last pen + 12 <= 200 px and <= 18 codes
  en_labels         every re-aimed UI label site: pointer < 0x02190000, reads back as its laid-out
                    units (two-byte cells and 0x01 blanks only), last cell's pen x + 12 and its code
                    count within that site's reader (by the ROM's own advance table); the
                    rect-copied shield types (BOXED_SITES): pen plus the zero-code pads to n within
                    the box
  en_names          every re-aimed font0 name (pilot char-DB +4, unit master +0, weapon
                    sub-records, ID summary +8): pointer < 0x02190000 (weapons: inside the ARM9),
                    decodes to its fitted text, two-byte
                    cells only, last cell's pen x + 12 within the field (pilot 80 px / 10, summary 64 / 8,
                    unit 104 / 13, weapon 96 / 12); ID names (IDCmdTable +0): <= 15 codes and
                    utils/en_text.id_ok: every truncating surface (8 / 9 / 14 / 15 codes)
                    within its field, and the codes under a ～ tile ending before it
  en_stage_cap      every stage file <= 0x13400
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import ndspy.rom  # noqa: E402

from utils import capacity  # noqa: E402
from utils import en_barks as BK  # noqa: E402
from utils import en_dict as D  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402
from utils.extract.walkers import bark_offsets, weapon_list_index  # noqa: E402
from utils import en_text as T  # noqa: E402
from utils.extract import layout as XL  # noqa: E402
from utils.stage_text import STAGE_RAM_BASE as STAGE_RAM  # noqa: E402
sys.path.insert(0, str(REPO / "build/en"))
from build_rom import (ADV_SITES, ATLAS_OFF, BANKS, BOXED_SITES, COND_CODES, COND_PX, COND_TABLE, CAVE0, CAVE1, CELL,
                       BIOS, BIO_AUX, BIO_CAP, BIO_DST, POOL_B, GALLERY_PX, SYS_LISTS, PART_CAP_CODES, PART_CAP_PX, PART_NAME_CODES, PART_NAME_PX,  # noqa: E402
                       LITS, NAME_BAND, RAM, ROW_CLAMP, SHOW_ALL, STG_CAP,
                       TOKEN_BASE, TAB2, COMMIT_SITES, CLIP_SITE, WIDEN, RESULT_NONE_X, FORMATS, PHASE_VRAM, PHASE_VRAM_BANKS, COMBO_CODE, CHOICE_MARKS, bl, cave_clip, cave_commit, clip_hook, free_one_byte)
import talk_block as TK  # noqa: E402
import turn_text as TT  # noqa: E402
from utils import talk_blocks as TB  # noqa: E402


def tokens(b: bytes, d: D.Dict | None = None, refs: set | None = None) -> list[int]:
    """codes as the game pushes them: a macro (>= 0xF000) expands through d"""
    out, i = [], 0
    while i < len(b):
        if b[i] >= 0xE0:
            t = b[i] << 8 | b[i + 1]
            if t >= D.F_BASE and d is not None:
                if refs is not None:
                    refs.add(t - D.F_BASE)
                out += tokens(d.body[t - D.F_BASE], d)
            else:
                out.append(t - TOKEN_BASE)
            i += 2
        else:
            out.append(b[i])           # one-byte code: an English cell, or 0x01 / 0x0C / 0x0D
            i += 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", required=True, type=Path)
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--zh-rom", required=True, type=Path)
    ap.add_argument("--muzai", required=True, type=Path)
    ap.add_argument("--chakra", required=True, type=Path)
    ap.add_argument("--fusion8", required=True, type=Path)
    ap.add_argument("--report", type=Path, default=REPO / "work/en")
    args = ap.parse_args(argv)
    rom = ndspy.rom.NintendoDSRom.fromFile(str(args.rom))
    zrom = ndspy.rom.NintendoDSRom.fromFile(str(args.zh_rom))
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    lay = json.loads((args.report / "layout.json").read_text())
    a = bytes(rom.arm9)
    face = T.Face(args.muzai)
    res: dict[str, list[str]] = {}

    def fail(gate, msg):
        res.setdefault(gate, []).append(msg)

    # ---- patches
    res["en_patches"] = []
    for off, old, new in ROW_CLAMP + SHOW_ALL + WIDEN + RESULT_NONE_X + FORMATS + PHASE_VRAM + COMBO_CODE:
        if a[off:off + len(new) // 2].hex() != new:
            fail("en_patches", f"0x{off:X} = {a[off:off + len(new) // 2].hex()}")
    for font, (site, _old) in ADV_SITES.items():
        cave = CAVE1 if font else CAVE0
        if a[site:site + 6] != bl(RAM + site, RAM + cave) + b"\xc0\x46":
            fail("en_patches", f"advance BL at 0x{site:X}")
    en_lo, en_n, tab2, tab1 = struct.unpack_from("<IIII", a, LITS)
    commit_cave = (TAB2 + en_n + 3) & ~3          # right after tab2 (build_rom: cave_free)
    if a[commit_cave:commit_cave + 16] != cave_commit():
        fail("en_patches", f"commit cave at 0x{commit_cave:X}")
    for site, _old in COMMIT_SITES:
        if a[site:site + 4] != bl(RAM + site, RAM + commit_cave):
            fail("en_patches", f"commit BL at 0x{site:X}")
    clip_at = struct.unpack_from("<I", a, CLIP_SITE + 4)[0] - 1
    if a[CLIP_SITE:CLIP_SITE + 8] != clip_hook(clip_at) or a[clip_at - RAM:clip_at - RAM + 32] != cave_clip():
        fail("en_patches", f"row clip at 0x{CLIP_SITE:X}")
    t2 = a[tab2 - RAM:tab2 - RAM + en_n]
    t1 = a[tab1 - RAM:tab1 - RAM + 0xE0]
    for code, ch in CHOICE_MARKS.items():
        if a[ATLAS_OFF + code * CELL:ATLAS_OFF + (code + 1) * CELL] != face.cell_bytes(ch) \
                or t1[code] != face.width(ch):
            fail("en_patches", f"choice mark 0x{code:02X} is not {ch!r}")

    def adv(code: int) -> int:
        if code < 0xE0:
            return t1[code]
        return t2[code - en_lo] if en_lo <= code < en_lo + en_n else 12

    @lru_cache(maxsize=None)
    def inked(code: int) -> int:
        """columns of the code's atlas cell up to its last drawn pixel (stroke or shadow)"""
        c = a[ATLAS_OFF + code * CELL:ATLAS_OFF + (code + 1) * CELL]
        return max((x + 1 for i, b in enumerate(c) for x in range(i % 3 * 4, i % 3 * 4 + 4)
                    if b >> 2 * (x % 4) & 3), default=0)

    def row_px(toks: list[int]) -> int:
        """the width a font1 row needs: its advances, and every pixel its cells draw"""
        pen = right = 0
        for t in toks:
            right = max(right, pen + inked(t))
            pen += adv(t)
        return max(pen, right)

    # ---- slots and cells
    res["en_free_slots"], res["en_atlas_cells"] = [], []
    rep = capacity.glyph_report(bytes(zrom.arm9), bytes(jrom.arm9), jp_file=jrom.getFileByName)
    free = rep["_sets"]["zh_empty"]
    english = {(k.split("@")[0], int(k.split("@")[1], 16)) for k in lay["blocks"]}
    free1 = set(free_one_byte(bytes(zrom.arm9), jrom, english))
    cell_of = {}
    for c, s in lay["one_byte"].items():
        cell_of[s] = c
        if s not in free1:
            fail("en_free_slots", f"one-byte code 0x{s:02X} ({c!r}) is drawn by other text")
    for c, s in list(lay["one_byte"].items()) + list(lay["slots"].items()):
        cell_of[s] = c
        if s >= 0xE0 and s not in free:
            fail("en_free_slots", f"slot {s} ({c!r}) was not free")
        if a[ATLAS_OFF + s * CELL:ATLAS_OFF + (s + 1) * CELL] != face.cell_bytes(c):
            fail("en_atlas_cells", f"slot {s} does not draw {c!r}")
        if adv(s) != face.width(c):
            fail("en_atlas_cells", f"slot {s} advance {adv(s)} != {face.width(c)}")

    # ---- dictionary
    res["en_dict"] = []
    dz, dn = D.Dict(zrom.arm9), D.Dict(a)
    live_zh, _ = D.live_entries(bytes(zrom.arm9), zrom, jrom)
    zev_len = {int(e["offset"], 16): e["length"] for e in json.loads((REPO / "data/zh/event_text.json").read_text())["entries"]}
    ev_spans = tuple((int(o, 16), int(o, 16) + zev_len[int(o, 16)]) for o in lay.get("events", {}))
    live_now, _ = D.live_entries(a, rom, jrom, D.ENGLISH_FILES, ev_spans)
    macros = {int(k): ph for k, ph in lay["macros"].items()}
    for k in sorted(live_now - live_zh):     # it may shrink: English names drop a few references
        fail("en_dict", f"entry {k} is live here but was free in the Simplified ROM")
    for k in sorted(live_now & set(macros)):
        fail("en_dict", f"macro entry {k} is reached by kept text")
    for k in sorted(live_now):               # what only rewritten files reached may be reused
        if dn.offs[k] != dz.offs[k] or dn.body[k] != dz.body[k]:
            fail("en_dict", f"live entry {k} changed")
    for k, ph in macros.items():
        toks = tokens(dn.body[k])
        if "".join(cell_of.get(t, "\x00") for t in toks) != ph:
            fail("en_dict", f"macro {k} does not read back as {ph!r}")
    seen: set[int] = set()

    # ---- narration (talk blocks)
    res["en_talk_blocks"] = []
    talk_at = commit_cave + 16
    code, row_max, row_place = TK.caves(RAM + talk_at, (en_lo, en_n, tab2, tab1))
    if a[talk_at:talk_at + len(code)] != code:
        fail("en_talk_blocks", f"talk caves at 0x{talk_at:X}")
    for delta in (0, TK.DELTA):
        for at, n, new in TK.call_sites(row_max, row_place, delta):
            if a[at - RAM:at - RAM + n] != new:
                fail("en_talk_blocks", f"call site 0x{at:X}")
    # ---- the turn counter: cave, call sites, and its string as the cave assembles it
    res["en_turn"] = []
    turn_at = (talk_at + len(code) + 3) & ~3
    n_pre = a[turn_at + 20:turn_at + 40].index(0)
    digits = [a[turn_at + 2 * k:turn_at + 2 * k + 2] for k in range(10)]
    prefix = a[turn_at + 20:turn_at + 20 + n_pre]
    pre, dig = tokens(prefix), [tokens(d)[0] for d in digits]
    save_x = TT.save_x(sum(map(adv, pre)))
    want, *turn_caves = TT.cave(RAM + turn_at, prefix, digits, save_x)
    if a[turn_at:turn_at + len(want)] != want:
        fail("en_turn", f"cave at 0x{turn_at:X}")
    for at, _old, new in TT.sites(*turn_caves, save_x):
        if a[at:at + len(new)] != new:
            fail("en_turn", f"call site 0x{at:X}")
    read = "".join(cell_of.get(t, "\x00") for t in pre + dig)
    if read != TT.PREFIX + "0123456789":
        fail("en_turn", f"reads {read!r}")
    for msg in TT.strings_fit(sum(map(adv, pre)) + 2 * max(map(adv, dig)), len(pre) + 2):
        fail("en_turn", msg)
    n_talk = n_credit = 0
    for name in TB.stage_names(jrom):
        jp, built = bytes(jrom.getFileByName(name)), bytes(rom.getFileByName(name))
        jo, bo = TB.block_offsets(jp), TB.block_offsets(built)
        if len(jo) != len(bo):
            fail("en_talk_blocks", f"{name}: {len(bo)} talk blocks, JP has {len(jo)}")
            continue
        for j, b in zip(jo, bo):
            n_talk += 1
            jr, br = TB.rows(jp, j), TB.rows(built, b)
            if len(br) > len(jr):
                fail("en_talk_blocks", f"{name} JP 0x{j:X}: {len(br)} rows, JP has {len(jr)}")
            for k, row in enumerate(br):
                toks = tokens(row, dn)
                px = row_px(toks)
                if px > TK.ROW_PX or len(toks) > T.TALK_CODES:
                    fail("en_talk_blocks", f"{name} JP 0x{j:X} row {k + 1}: {px} px, {len(toks)} codes")
        # the staff credits: centred by the width the script gives, in 12 px codes, and one closed block each
        for j, b in zip(TB.credit_offsets(jp), TB.credit_offsets(built)):
            n_credit += 1
            br = TB.rows(built, b)
            px = max(row_px(tokens(r, dn)) for r in br if r != b"\x01")
            given = struct.unpack_from("<H", built, TB.credit_width_at(b))[0]
            english = f"{name[:-4]}@{hex(j)}" in lay["blocks"]     # most of _STG98's stay Japanese
            if english and abs(12 * given - px) > 6:
                fail("en_talk_blocks", f"{name} JP 0x{j:X}: credits {px} px wide, placed as {12 * given} px")
            if len(br) != len(TB.rows(jp, j)):
                fail("en_talk_blocks", f"{name} JP 0x{j:X}: credits of {len(br)} rows")
            end = b + 1 + sum(len(r) + 1 for r in br) + 1
            if built[end:].lstrip(b"\0")[:1] != b"\x06":
                fail("en_talk_blocks", f"{name} JP 0x{j:X}: the credits block is not closed after its text")
    if (n_talk, n_credit) != (399, 224):
        fail("en_talk_blocks", f"{n_talk} talk blocks, {n_credit} of them credits, expected 399 / 224")

    # ---- dialogue
    res["en_dialogue_rows"], res["en_choices"], res["en_stage_cap"] = [], [], []
    files = {}
    jp_len = {(f.stem, int(e["jp_offset"], 16)): e["jp_len"]
              for f in (REPO / "data/zh/stages").glob("_STG*.json")
              for e in json.loads(f.read_text())["edits"]}
    for key, blk in lay["blocks"].items():
        stem, off = key.split("@")
        if stem not in files:
            files[stem] = bytes(rom.getFileByName(stem + ".bin"))
            if len(files[stem]) > STG_CAP:
                fail("en_stage_cap", f"{stem} {len(files[stem])} B")
        raw = bytes.fromhex(blk["hex"])
        head = blk.get("head", 0)
        if "zh_head" in blk:   # a Simplified line of its own (STG98): its bytes around the line are kept
            zh_h, zh_t = bytes.fromhex(blk["zh_head"]), bytes.fromhex(blk["zh_tail"])
            if not (raw.startswith(zh_h) and raw.endswith(zh_t)) or raw not in files[stem]:
                fail("en_dialogue_rows", f"{key}: block with the kept Simplified bytes not in the stage file")
                continue
            raw = raw[len(zh_h):len(raw) - len(zh_t)]
        elif head:   # a mixed block: JP commands, then the line; the build relocates their pointers
            o = int(off, 16)
            jhead = bytes(jrom.getFileByName(stem + ".bin")[o:o + head])
            if raw[:head] != jhead:
                fail("en_dialogue_rows", f"{key}: the kept head is not the JP command bytes")
            raw, f, ok, at = raw[head:], files[stem], False, -1
            jfile = bytes(jrom.getFileByName(stem + ".bin"))   # i = the opcode, may be at o - 4 .. o - 1
            ptr = [i for i in range(-4, head - 4) if jfile[o + i] == 0x13 and STAGE_RAM <= int.from_bytes(
                jfile[o + i + 1:o + i + 5], "little") < STAGE_RAM + STG_CAP]
            while (at := f.find(raw, at + 1)) >= head:
                got = f[at - head:at]
                skip = {i + 1 + k for i in ptr for k in range(4)}
                if all(got[i] == jhead[i] for i in range(head) if i not in skip) and all(
                        STAGE_RAM <= int.from_bytes(f[at - head + i + 1:at - head + i + 5], "little")
                        < STAGE_RAM + len(f) for i in ptr):
                    ok = True
                    break
            if not ok:
                fail("en_dialogue_rows", f"{key}: line not found after its JP commands")
                continue
        elif raw not in files[stem]:
            fail("en_dialogue_rows", f"{key}: block not found in the stage file")
            continue
        pages = [p for p in raw.split(b"\x15") if p]
        if blk["kind"] == "choice":
            o = int(off, 16)
            ln = jp_len[(stem, o)]
            jn = len([x for x in jrom.getFileByName(stem + ".bin")[o + 1:o + ln].split(b"\0") if x])
            segs = [s for s in pages[0].split(b"\0") if s]
            if len(segs) != jn or not all(s[0] == 0x0C and s[-1] == 0x0D for s in segs):
                fail("en_choices", f"{key}: {len(segs)} options, JP {jn}")
            rows = [s[1:-1] for s in segs]
            want = [p[0] for p in blk["pages"]]
            px_cap, code_cap = T.ROW_PX - 24, T.ROW_CODES - 2
        else:
            rows = []
            for p in pages:
                lines = p.split(b"\0")
                lines = lines[:lines.index(b"")] if b"" in lines else lines
                if not 1 <= len(lines) <= (2 if blk["kind"] != "talk" else 16):    # talk: one sprite a row
                    fail("en_dialogue_rows", f"{key}: a page of {len(lines)} rows")
                rows += lines
            want = [ln for p in blk["pages"] for ln in p]
            px_cap, code_cap = T.ROW_PX, T.ROW_CODES
        if len(rows) != len(want):
            fail("en_dialogue_rows", f"{key}: {len(rows)} rows, laid out {len(want)}")
        for r, w in zip(rows, want):
            toks = tokens(r, dn, seen)
            px = row_px(toks)
            if px > px_cap or len(toks) > code_cap:
                fail("en_dialogue_rows", f"{key}: {px} px {len(toks)} codes")
            text = "".join(cell_of.get(t, "\x00") for t in toks if t != 0x01)
            if text != w:
                fail("en_dialogue_rows", f"{key}: reads back {text!r}, laid out {w!r}")
    for k in sorted(seen - set(macros)):
        fail("en_dict", f"English rows reference entry {k}, not a macro")

    # ---- Simplified text left in the stage files: every dialogue / script edit that carries a
    # two-byte Simplified line is laid out in English, or is a todo entry of data/en/stages
    res["en_stage_left"] = []
    todo = {f"{f.stem}@{e['key'].split('=')[1].rstrip(']')}"
            for f in (REPO / "data/en/stages").glob("_STG*.json")
            for e in json.loads(f.read_text())["entries"] if e["status"] == "todo"}
    for f in sorted((REPO / "data/zh/stages").glob("_STG*.json")):
        for e in json.loads(f.read_text())["edits"]:
            zb = bytes.fromhex(e["zh_hex"])
            k = f"{f.stem}@{e['jp_offset']}"
            if (e["kind"] in ("dialogue", "script") and b"\x15" in zb
                    and any(b >= 0xE0 for b in zb[zb.index(b"\x15"):])
                    and k not in lay["blocks"] and k not in todo):
                fail("en_stage_left", f"{k} ({e['kind']}) keeps its Simplified bytes")

    # ---- ID cut-ins: the offset table read back from the ROM
    res["en_cutins"] = []
    bank = bytes(rom.getFileByName("1dc.bin"))
    offs = struct.unpack_from(f"<{XL.CUTIN_OFFTAB_N}I", a, XL.CUTIN_OFFTAB)
    if offs[-1] != len(bank) or struct.unpack_from("<I", a, XL.CUTIN_RESOURCE_SIZE_WORD)[0] != len(bank):
        fail("en_cutins", "offset table / size word do not match the bank")
    zq = json.loads((REPO / "data/zh/files/battle/cutin_quotes.json").read_text())["groups"]
    for k, g in enumerate(zq):
        rec = bank[offs[k]:offs[k + 1]]
        hdr = bytes.fromhex(g["header"])
        if len(rec) > 0xFF or not rec.startswith(hdr):
            fail("en_cutins", f"record {g['group']}: {len(rec)} B / header")
            continue
        blk = lay["cutins"].get(str(g["group"]))
        if blk is None:
            continue
        body = bytes.fromhex(blk["hex"])
        if rec[len(hdr):len(hdr) + len(body) + 4] != body + b"\0\x03\0\x01":
            fail("en_cutins", f"record {g['group']}: body differs from the layout")
            continue
        want = [ln for p in blk["pages"] for ln in p]
        pages = [p.split(b"\0\x03") for p in body.split(b"\0\x02")]
        got = []
        for p in pages:
            if sum(map(len, p)) + 2 * len(p) + 2 > 0x40:
                fail("en_cutins", f"record {g['group']}: a page overflows msg[0x40]")
            for r in p:
                toks = tokens(r, dn, seen)
                px = row_px(toks)
                if px > T.ROW_PX or len(toks) > T.ROW_CODES:
                    fail("en_cutins", f"record {g['group']}: {px} px {len(toks)} codes")
                got.append("".join(cell_of.get(t, "\x00") for t in toks))
        if got != want:
            fail("en_cutins", f"record {g['group']}: reads back {got!r}, laid out {want!r}")
    for k in sorted(seen - set(macros)):
        fail("en_dict", f"English cut-ins reference entry {k}, not a macro")

    # ---- ID map-menu details: DETAIL_OFFTAB read back from the ROM
    res["en_iddetails"] = []
    for didx, want in lay["details"].items():
        o = XL.DETAIL_OFFTAB + struct.unpack_from("<I", a, XL.DETAIL_OFFTAB + 4 * int(didx))[0]
        got, i = [], o
        while a[i] and len(got) < 4:
            e = i
            while a[e]:
                e += 2 if a[e] >= 0xE0 else 1
            toks = tokens(a[i:e], dn, seen)
            px = row_px(toks)
            if px > T.DETAIL_PX or len(toks) > T.DETAIL_CODES:
                fail("en_iddetails", f"didx {didx}: a line of {px} px / {len(toks)} codes")
            got.append("".join(cell_of.get(t, "\x00") for t in toks))
            i = e + 1
        if got != want:
            fail("en_iddetails", f"didx {didx}: reads back {got!r}, laid out {want!r}")
    for k in sorted(seen - set(macros)):
        fail("en_dict", f"English details reference entry {k}, not a macro")

    # ---- the battle scene finds a unit's special defence by memcmp(name, g_SpDefNames[i], 4)
    cmp_ptrs = [struct.unpack_from("<I", a, 0x1B60DC + 4 * i)[0] for i in range(18)]
    heads = [a[p - RAM:p - RAM + 4] for p in cmp_ptrs]
    if len(set(heads)) != len(heads):
        fail("en_names", "two g_SpDefNames entries share their first 4 bytes")
    for site in range(0xE71B0, 0xEC994, 0x1C):
        p = struct.unpack_from("<I", a, site)[0]
        if RAM <= p < RAM + len(a) and f"0x{site:X}" in lay["name_sites"] and a[p - RAM:p - RAM + 4] not in heads:
            fail("en_names", f"special defence at 0x{site:X} matches no g_SpDefNames entry")

    # ---- the in-game guide and the GP02 nuke cheat in its block (their code and hooks come from the Simplified ROM, test/run_static.py)
    res["en_guide"] = []
    from utils import guide
    if bytes(rom.getFileByName(guide.FILE)) != guide.build_en(REPO / "data", bytes(jrom.arm9), face)[0]:
        fail("en_guide", "guide.bin differs from a fresh build of data/en/guide.json")
    spec = json.loads((REPO / "data" / guide.CODE).read_text())
    for p in json.loads((REPO / "data/patches/code_patches.json").read_text())["entries"]:
        o, new = int(p["file_offset"], 16), bytes.fromhex(p["new_hex"])
        if p["what"].startswith(("攻略", "金手指 GP02核弹可用")) and (p.get("edition") or a[o:o + len(new)] != new):
            fail("en_guide", f"hook at 0x{o:X}")
    if a.count(bytes.fromhex(spec["hex"])) != 1:
        fail("en_guide", "the resident code is not in the ARM9 once")

    # ---- the SELECT dialogue log (code and hooks from the Simplified ROM, gate chat_log there): its nine calls are
    # kept, the speaker plate is the JP one, which the log reads at MsgWin_DrawText's body tile base (chatlog.c)
    res["en_chat_log"] = []
    for p in json.loads((REPO / "data/patches/code_patches.json").read_text())["entries"]:
        o, new = int(p["file_offset"], 16), bytes.fromhex(p["new_hex"])
        if p["what"].startswith("对白记录") and (p.get("edition") or a[o:o + len(new)] != new):
            fail("en_chat_log", f"log call at 0x{o:X}")
        if p["what"].startswith("对白名牌") and a[o:o + len(new)] != bytes.fromhex(p["old_hex"]):
            fail("en_chat_log", f"speaker plate site 0x{o:X} is not the JP one")
    if a[0x2BD2E] != 0x14:
        fail("en_chat_log", "MsgWin_DrawText's body tile base is not the JP 0x14")
    if a.count(bytes.fromhex(json.loads((REPO / "data/patches/chat_log.json").read_text())["hex"])) != 1:
        fail("en_chat_log", "the log code is not in the ARM9 once")

    # ---- the 設定 screen: the row 游戏速度 (settings.c, Set_English), its row count, and the lines of its labels
    res["en_settings"] = []
    patches = json.loads((REPO / "data/patches/code_patches.json").read_text())["entries"]
    for p in patches:
        o = int(p["file_offset"], 16)
        if "en_hex" in p and a[o:o + len(p["en_hex"]) // 2] != bytes.fromhex(p["en_hex"]):
            fail("en_settings", f"0x{o:X} is not the English code")
        if p["what"].startswith(("設定姓名大小", "快进", "文件查找")) and "en_hex" not in p and (
                p.get("edition") or a[o:o + len(p["new_hex"]) // 2] != bytes.fromhex(p["new_hex"])):
            fail("en_settings", f"hook at 0x{o:X}")
    from utils import settings_graphics
    zt = json.loads((REPO / "data/zh/files/graphics/3e3.json").read_text())
    zt.pop("chinese_layout")
    layout = json.loads((REPO / "data/en/image_text.json").read_text())["structured"]["layout"]["3e3"]
    label = {x["id"]: x["clear"]["y"] // 8 for x in settings_graphics.apply_layout(zt, layout)["transparent_labels"]}
    at = a.find(struct.pack("<I4B", 0x0227CCDC, 0, 4, 2, 0x14), 0x509C8, 0x51370) + 12 * 9      # s_row's English rows
    lines = [a[at + 12 * i + 8] for i in range(8)]
    if lines != [label[k] for k in ("text_speed", "page_speed", "message_skip", "game_speed", "command_confirmation",
                                    "battle_instruction", "other_battle_animation", "own_battle_animation_new_game_plus")]:
        fail("en_settings", f"values on map lines {lines}, labels on {label}")

    # ---- START skip, capture reasons, repairs (battle.c, capture.c; gate battle_code checks the Simplified ROM)
    res["en_battle_code"] = []
    for p in json.loads((REPO / "data/patches/code_patches.json").read_text())["entries"]:
        o, new = int(p["file_offset"], 16), bytes.fromhex(p["new_hex"])
        if p["what"].startswith(("跳过战斗", "捕获原因", "原版修正")) and (p.get("edition") or a[o:o + len(new)] != new):
            fail("en_battle_code", f"hook at 0x{o:X}")
    for name in ("battle", "capture", "repair"):
        if a.count(bytes.fromhex(json.loads((REPO / f"data/patches/{name}.json").read_text())["hex"])) != 1:
            fail("en_battle_code", f"the {name} code is not in the ARM9 once")

    # ---- battle barks and 31e, through the English tables
    res["en_barks"] = []
    g = GameROM(str(args.jp))
    text = lambda b: "".join(cell_of.get(t, "\x00") for t in tokens(b, dn, seen))   # noqa: E731
    w31 = bytes(rom.getFileByName("31e.bin"))
    jp31 = bytes(jrom.getFileByName("31e.bin"))
    if struct.unpack_from("<I", a, XL.FILE_SIZE_TABLE + 4 * 0x31E)[0] != len(w31):
        fail("en_barks", "31e size word")
    if len(weapon_list_index(w31)) != len(weapon_list_index(jp31)):
        fail("en_barks", "31e index length differs from JP")
    wname = {}
    for o_jp, o_en in zip(weapon_list_index(jp31), weapon_list_index(w31)):
        raw = w31[o_en:w31.index(b"\0", o_en)]
        want = lay["bark_weapons"][f"0x{o_jp:X}"]
        if text(raw) != want:
            fail("en_barks", f"31e 0x{o_jp:X} reads {text(raw)!r}, laid out {want!r}")
        wname[want] = (len(raw), sum(adv(t) for t in tokens(raw, dn)), len(tokens(raw, dn)))
    wbytes = max(v[0] for v in wname.values())
    wpx = max(v[1] for v in wname.values())
    wcodes = max(v[2] for v in wname.values())
    jrecs = BK.jp_records(g, jrom)
    for f, recs in jrecs.items():
        data = bytes(rom.getFileByName(f))
        if struct.unpack_from("<I", a, XL.FILE_SIZE_TABLE + 4 * int(f[:-4], 16))[0] != len(data):
            fail("en_barks", f"{f} size word")
        if len(data) > XL.BARK_FILE_MAX.get(f, 1 << 30):
            fail("en_barks", f"{f}: {len(data)} B over its load buffer")
        offs = bark_offsets(a, f, len(data))
        if len(offs) != len(recs) + 1:
            fail("en_barks", f"{f}: {len(offs) - 1} records, JP has {len(recs)}")
            continue
        for i, ((raw, segs), o, e) in enumerate(zip(recs, offs, offs[1:])):
            rec = data[o:e]
            if (e - o) & 0xFF != e - o or e - o > XL.BARK_RECORD_MAX[f]:
                fail("en_barks", f"{f} #{i}: {e - o} B")
            if not segs:
                if rec != raw:
                    fail("en_barks", f"{f} #{i}: a textless record changed")
                continue
            # walk it as BtlLine_Next does: (face, speaker, rows) per page
            got, face_, spk, row, page, k, more = [], None, None, bytearray(), [], 0, True
            while more:
                c = rec[k]
                if c == 0:
                    op = rec[k + 1]
                    k += 2
                    if op in (1, 2):
                        got.append((face_, spk, page))
                        page, more = [], op == 2
                        if more:
                            while rec[k] == 0 and rec[k + 1] == 0:
                                k += 2
                    elif op == 3:
                        page.append(bytes(row))
                        row = bytearray()
                    elif op == 4:
                        row += b"\0\x04"
                    elif op in (5, 6):
                        v = rec[k] | rec[k + 1] << 8
                        k += 2
                        face_, spk = (v, spk) if op == 5 else (face_, v)
                else:
                    n = 2 if c >= 0xE0 else 1
                    row += rec[k:k + n]
                    k += n
            want_pages = []
            for sg in segs:
                pages = lay["barks"].get(BK.seg_key(sg), [[""]])
                want_pages.append((sg["face"], sg["speaker"], [r for p in pages for r in p]))
            gi = 0
            for fc, sp, rows in want_pages:
                acc = []
                while gi < len(got) and len(acc) < len(rows):
                    gf, gs, prow = got[gi]
                    if (gf, gs) != (fc, sp if sp is not None else gs):
                        break
                    acc += prow
                    if 2 + sum(len(r) for r in prow) + len(prow) + sum(r.count(b"\0\x04") for r in prow) * wbytes > BK.PAGE_BYTES:
                        fail("en_barks", f"{f} #{i}: a page overflows BtlLine.line")
                    if len(prow) > 2:
                        fail("en_barks", f"{f} #{i}: a page of {len(prow)} rows")
                    gi += 1
                read = [BK.W.join(text(x) for x in r.split(b"\0\x04")) for r in acc]
                if read != rows:
                    fail("en_barks", f"{f} #{i}: reads {read!r}, laid out {rows!r}")
                for r in acc:
                    parts = r.split(b"\0\x04")
                    nw = len(parts) - 1
                    px = sum(adv(t) for x in parts for t in tokens(x, dn)) + nw * wpx
                    codes = sum(len(tokens(x, dn)) for x in parts) + nw * wcodes
                    if px > T.ROW_PX or codes > T.ROW_CODES:
                        fail("en_barks", f"{f} #{i}: row {text(r)!r} is {px} px / {codes} codes")
            if gi != len(got):
                fail("en_barks", f"{f} #{i}: {len(got) - gi} pages left over")

    # ---- special TEAM chains: each combination root walked as BtlLine_Next does
    res["en_team"] = []
    for site_hex, want in lay.get("team", {}).items():
        p = struct.unpack_from("<I", a, int(site_hex, 16))[0]
        if not RAM <= p < RAM + len(a):
            fail("en_team", f"{site_hex}: pointer 0x{p:08X}"); continue
        k, face_, spk, row, page, got, head = p - RAM, None, None, bytearray(), [], [], False
        while True:
            c = a[k]
            if c == 0:
                op = a[k + 1]
                k += 2
                if op in (1, 2):
                    got.append((face_, spk, page, head))
                    head = False
                    if len(page) > 2 or 2 + sum(map(len, page)) + len(page) > BK.PAGE_BYTES:
                        fail("en_team", f"{site_hex}: a page of {len(page)} rows / over BtlLine.line")
                    page = []
                    if op == 1:
                        break
                elif op == 3:
                    page.append(bytes(row))
                    row = bytearray()
                elif op in (5, 6):
                    v = a[k] | a[k + 1] << 8
                    k += 2
                    face_, spk = (v, spk) if op == 5 else (face_, v)
                    head = True
                else:
                    fail("en_team", f"{site_hex}: control 00 {op:02X}"); break
            else:
                n = 2 if c >= 0xE0 else 1
                row += a[k:k + n]
                k += n
        segs = []
        for fc, sp, rows, new in got:
            if segs and not new:
                segs[-1][2] += [text(r) for r in rows]
            else:
                segs.append([fc, sp, [text(r) for r in rows]])
            for r in rows:
                toks = tokens(r, dn)
                if row_px(toks) > T.ROW_PX or len(toks) > T.ROW_CODES:
                    fail("en_team", f"{site_hex}: row {text(r)!r} over {T.ROW_PX} px / {T.ROW_CODES} codes")
        if segs != want:
            fail("en_team", f"{site_hex}: reads {segs!r}, laid out {want!r}")

    # ---- effect banks (1da / 1db / 1df / 1e0), through both reader tables
    res["en_effect_banks"] = []
    for f, (nlines, px_cap, code_cap, slot) in BANKS.items():
        box = bytes(rom.getFileByName(f))
        if len(box) != slot:
            fail("en_effect_banks", f"{f} is {len(box)} B, its status-screen slot 0x{slot:X}")
        for tab, base in zip(XL.EFFECT_BANK_OFFTABS[f], XL.EFFECT_BANK_BASES[f]):
            for k in range(XL.EFFECT_BANK_RECORDS[f]):
                w = struct.unpack_from("<I", a, tab + 4 * (1 + k))[0]
                if w < len(box):
                    src, o = box, w
                else:
                    ram = (base + w) % 2**32
                    if not RAM <= ram < RAM + len(a):
                        fail("en_effect_banks", f"{f} #{k} @0x{tab:X}: word 0x{w:X} lands at 0x{ram:08X}")
                        continue
                    src, o = a, ram - RAM
                got = []
                for _ in range(nlines):
                    e = o
                    while not (src[e] == 0 and src[e + 1] == 3):
                        e += 2 if src[e] >= 0xE0 else 1
                    toks = tokens(src[o:e])
                    if any(t < 0xE0 for t in toks):
                        fail("en_effect_banks", f"{f} #{k}: a one-byte code in a font0 line")
                    if toks and (sum(adv(t) for t in toks[:-1]) + 12 > px_cap or len(toks) > code_cap):
                        fail("en_effect_banks", f"{f} #{k}: a line over {px_cap} px / {code_cap} codes")
                    got.append("".join(cell_of.get(t, "?") for t in toks))
                    o = e + 2
                want = lay["effect_banks"][f].get(str(k), [""] * nlines)
                if got != want:
                    fail("en_effect_banks", f"{f} #{k}: reads back {got!r}, laid out {want!r}")

    # ---- UI labels: each re-aimed site reads back as its laid-out units within its reader
    res["en_labels"] = []
    for site_hex, (mode, text, px_cap, code_cap, want) in lay.get("label_sites", {}).items():
        p = struct.unpack_from("<I", a, int(site_hex, 16))[0]
        if not RAM <= p < NAME_BAND:
            fail("en_labels", f"{text!r} site {site_hex}: pointer 0x{p:08X}")
            continue
        e = p - RAM
        while a[e]:
            e += 2 if a[e] >= 0xE0 else 1
        got = []
        for t in tokens(a[p - RAM:e]):
            if t == 1:
                got.append(None)
            elif t >= 0xE0:
                got.append(cell_of.get(t, "?"))
            else:
                fail("en_labels", f"{text!r} site {site_hex}: one-byte code 0x{t:02X}")
        if got != want:
            fail("en_labels", f"{text!r} site {site_hex}: reads back {got!r}")
            continue
        blank, pen, end = (12 if mode == 1 else 8), 0, 0
        for t in tokens(a[p - RAM:e]):
            if t == 1:
                pen += blank
            else:
                end, pen = pen + 12, pen + adv(t)
        if end > px_cap or len(got) > code_cap:
            fail("en_labels", f"{text!r} site {site_hex}: {end} px / {len(got)} codes over {px_cap} / {code_cap}")
        if int(site_hex, 16) in BOXED_SITES and pen + blank * max(0, code_cap - len(got)) > px_cap:
            fail("en_labels", f"{text!r} site {site_hex}: pen {pen} + zero-code pads pass the {px_cap} px box")

    # ---- hangar parts: list names (b6e base) and captions (b6f base), wrapping words
    res["en_parts"] = []

    def two_byte_line(o, gate, what):
        e = o
        while a[e]:
            e += 2 if a[e] >= 0xE0 else 1
        toks = tokens(a[o:e])
        return e, toks

    for i, want in lay.get("parts", {}).items():
        i = int(i)
        w = struct.unpack_from("<I", a, XL.PART_NAME_OFFTAB + 4 * i)[0]
        p = (XL.PART_NAME_RAM + w) % 2**32
        if not RAM <= p < RAM + len(a):
            fail("en_parts", f"name {i}: 0x{p:08X}"); continue
        _e, toks = two_byte_line(p - RAM, "en_parts", "name")
        got = [None if t == 1 else cell_of.get(t, "?") for t in toks]
        if any(1 < t < 0xE0 for t in toks) or got != want["units"]:
            fail("en_parts", f"name {i}: reads back {got!r}")
        pen = end = 0
        for t in toks:
            if t == 1:
                pen += 8
            else:
                end, pen = pen + 12, pen + adv(t)
        if end > PART_NAME_PX or len(toks) > PART_NAME_CODES:
            fail("en_parts", f"name {i}: {end} px / {len(toks)} codes")
        if want["caption"] is None:
            continue
        w = struct.unpack_from("<I", a, XL.PART_CAP_OFFTAB + 4 * (i + 1))[0]
        p = (XL.PART_CAP_RAM + w) % 2**32
        if not RAM <= p < RAM + len(a):
            fail("en_parts", f"caption {i}: 0x{p:08X}"); continue
        o, rows = p - RAM, []
        for _ in range(XL.PART_CAPTION_LINES):
            e, toks = two_byte_line(o, "en_parts", "caption")
            if a[e + 1] != 3:
                fail("en_parts", f"caption {i}: a line not closed by 00 03"); break
            if any(t < 0xE0 for t in toks):
                fail("en_parts", f"caption {i}: a one-byte code")
            if toks and (sum(adv(t) for t in toks[:-1]) + 12 > PART_CAP_PX or len(toks) > PART_CAP_CODES):
                fail("en_parts", f"caption {i}: a line over {PART_CAP_PX} px / {PART_CAP_CODES} codes")
            rows.append("".join(cell_of.get(t, "?") for t in toks))
            o = e + 2
        if rows != want["caption"]:
            fail("en_parts", f"caption {i}: reads back {rows!r}")

    # ---- gallery: EV titles (440 -> 43f), library names and series (322 -> 323, b38 -> b39)
    res["en_gallery"] = []
    gal = lay.get("gallery", {})
    jgal = json.loads((REPO / "data/jp/gallery.json").read_text())

    def gal_read(bank, off, kind, ident, want):
        e = off
        while bank[e]:
            e += 2 if bank[e] >= 0xE0 else 1
        toks = tokens(bank[off:e])
        got = [None if t == 1 else cell_of.get(t, "?") for t in toks]
        if any(1 < t < 0xE0 for t in toks) or got != want[1]:
            fail("en_gallery", f"{kind} {ident}: reads back {got!r}, laid out {want[1]!r}")
        pen = end = 0
        for t in toks:
            if t == 1:
                pen += 8
            else:
                end, pen = pen + 12, pen + adv(t)
        if end > GALLERY_PX[kind] or len(toks) > GALLERY_PX[kind] // 8:
            fail("en_gallery", f"{kind} {ident}: {end} px / {len(toks)} codes")

    if gal:
        cat, bank = bytes(rom.getFileByName(XL.EV_GALLERY_CATALOG_FILE)), bytes(rom.getFileByName(XL.EV_GALLERY_TITLE_FILE))
        for i in range(XL.EV_GALLERY_COUNT):
            off = struct.unpack_from("<I", cat, len(XL.EV_GALLERY_CATALOG_HEADER) + 8 * i + 4)[0]
            gal_read(bank, off, "ev", i + 1, gal["ev"][str(i + 1)])
        for kind, section, meta_f, bank_f, id_off in (
                ("character", "characters", XL.CHAR_GALLERY_METADATA_FILE, XL.CHAR_GALLERY_STRING_FILE, XL.CHAR_GALLERY_ROSTER_ID),
                ("unit", "units", XL.UNIT_GALLERY_METADATA_FILE, XL.UNIT_GALLERY_STRING_FILE, XL.UNIT_GALLERY_ROSTER_ID)):
            meta, bank = bytes(rom.getFileByName(meta_f)), bytes(rom.getFileByName(bank_f))
            at = {struct.unpack_from("<H", meta, (j + 1) * XL.GALLERY_METADATA_STRIDE + id_off)[0]:
                  (j + 1) * XL.GALLERY_METADATA_STRIDE for j in range(len(jgal[section]["records"]))}
            for i, r in enumerate(jgal[section]["records"]):    # the lists are re-sorted A-Z
                rid = r["char_id" if kind == "character" else "utid"]
                if rid not in at:
                    fail("en_gallery", f"{meta_f}: no record for id {rid}"); continue
                rec = at[rid]
                name_off, series_off = struct.unpack_from("<II", meta, rec)
                gal_read(bank, name_off, kind, rid, gal[kind][str(rid)])
                gal_read(bank, series_off, "series", r["series_id"], gal["series"][r["series_id"]])

    # ---- image text: every structured label table rebuilt the same way, no label left Simplified
    res["en_images"] = []
    sys.path.insert(0, str(REPO / "build/en"))
    import image_text as IT
    img_files, img_chosen = IT.build_structured(face, jrom)
    for f, data in img_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English rebuild")
    for k, (zh, en, w, room) in img_chosen.items():
        if w > room or any(ord(c) > 0x7E for c in en):
            fail("en_images", f"{k}: {en!r} {w} px in {room}")
    if img_chosen != lay.get("image_labels"):
        fail("en_images", "the labels differ from the build's layout")
    import obj_text as OB
    from build_rom import image_fonts
    obj_files, obj_layout = OB.build(jrom, image_fonts(args))
    for f, data in obj_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English OBJ rebuild")
    if json.loads(json.dumps(obj_layout)) != lay.get("obj_labels"):
        fail("en_images", "the OBJ words differ from the build's layout")
    import sprite_text as SP
    sp_files, sp_layout = SP.build(jrom, image_fonts(args), obj_files["426.bin"])
    for f, data in sp_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English sprite rebuild")
    if json.loads(json.dumps(sp_layout)) != lay.get("sprite_labels"):
        fail("en_images", "the sprite words differ from the build's layout")
    import title_menu as TM
    tm_files, tm_layout = TM.build(jrom, image_fonts(args))
    for f, data in tm_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English title-menu rebuild")
    if json.loads(json.dumps(tm_layout)) != lay.get("title_menu"):
        fail("en_images", "the title-menu words differ from the build's layout")
    import icon_glyphs as IG
    ig_files, ig_layout = IG.build(jrom, image_fonts(args), lambda f: bytes(rom.getFileByName(f)))
    for f, data in ig_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English icon rebuild")
    if json.loads(json.dumps(ig_layout)) != lay.get("icon_glyphs"):
        fail("en_images", "the icon glyphs differ from the build's layout")
    import italic_titles as IT2
    it_files, it_layout = IT2.build(jrom, image_fonts(args))
    from utils import profile_index as PI
    pdoc = json.loads((REPO / "data/en/profile_index.json").read_text())
    it_files["43a.bin"] = PI.paint_tabs(it_files["43a.bin"], [pdoc["tabs"][g] for g in pdoc["groups"]])[0]
    for f, data in it_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English italic-title rebuild")

    # ---- profile lists: A-Z by the shown name, tab counts in ARM9
    res["en_profiles"] = []
    shown = {"chars": {int(c): t for c, t in lay["plates"].items()},
             "units": {u["utid"]: lay["name_sites"][f"0x{int(u['name']['ptr_site'], 16):X}"][1]
                       for u in json.loads((REPO / "data/jp/units.json").read_text())["units"]
                       if f"0x{int(u['name']['ptr_site'], 16):X}" in lay["name_sites"]}}
    for kind, f in PI.FILES.items():
        mine, jp_f = bytes(rom.getFileByName(f)), bytes(jrom.getFileByName(f))
        try:
            want, counts = PI.reorder(mine, jp_f, kind, lambda i, k=kind: PI.sort_key(shown[k][i]),
                                      pdoc["groups"])
        except (KeyError, ValueError) as e:
            fail("en_profiles", f"{f}: {e}"); continue
        if want != mine:
            fail("en_profiles", f"{f}: not in A-Z order")
        if a[PI.COUNTS[kind]:PI.COUNTS[kind] + 16] != counts:
            fail("en_profiles", f"{f}: ARM9 tab counts {list(a[PI.COUNTS[kind]:PI.COUNTS[kind] + 13])}")
    if json.loads(json.dumps(it_layout)) != lay.get("italic_titles"):
        fail("en_images", "the italic titles differ from the build's layout")
    import battle_labels as BL
    bl_files, bl_layout = BL.build(jrom, image_fonts(args))
    for f, data in bl_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English battle-label rebuild")
    if json.loads(json.dumps(bl_layout, ensure_ascii=False)) != lay.get("battle_labels"):
        fail("en_images", "the battle labels differ from the build's layout")
    import bg_menus as BG
    a9 = bytearray(rom.arm9)
    bg_files, bg_layout = BG.build(jrom, a9, image_fonts(args))
    if bytes(a9) != bytes(rom.arm9):
        fail("en_images", "the ARM9 START / command menu art differs from its English rebuild")
    for f, data in bg_files.items():
        if bytes(rom.getFileByName(f)) != data:
            fail("en_images", f"{f} differs from its English button rebuild")
    for k, v in bg_layout.items():
        for part, text in (v.get("labels", []) if isinstance(v, dict) else v):
            if any(ord(c) > 0x7E for c in text):
                fail("en_images", f"{k} part {part}: {text!r} is not English")
    if json.loads(json.dumps(bg_layout)) != lay.get("bg_menus"):
        fail("en_images", "the BG menu words differ from the build's layout")

    # en_file_sizes: g_FileSizes holds every resource's real length (else the next load overwrites its tail)
    res["en_file_sizes"] = []
    from build_rom import FILE_SIZES, hex_files
    a9 = bytes(rom.arm9)
    for n in hex_files(rom):
        if struct.unpack_from("<I", a9, FILE_SIZES + 4 * int(n[:-4], 16))[0] != len(rom.getFileByName(n)):
            fail("en_file_sizes", f"{n}: g_FileSizes says {struct.unpack_from('<I', a9, FILE_SIZES + 4 * int(n[:-4], 16))[0]}, the file has {len(rom.getFileByName(n))}")

    # en_obj_vram: a bank loads its whole tile block at a fixed base; a bigger block runs into the
    # next bank's tiles (4a2 at 219 tiles: no turn digit, the banner late)
    res["en_obj_vram"] = []
    from utils.obj_bank import ObjBank as _OB
    for n, lo, hi in PHASE_VRAM_BANKS:
        t = _OB(bytes(rom.getFileByName(n))).tile_count
        if lo + t > hi:
            fail("en_obj_vram", f"{n}: {t} tiles from 0x{lo:X} pass 0x{hi:X}")

    # en_obj_runs: a 0x4000 | t run shows tile t (ObjBank's Cell.slots says 0): 4a2's gap tile
    # painted with PLAYER, 489's band ends turned into tile 0
    res["en_obj_runs"] = []
    from utils.obj_bank import ObjBank, run_slot_faults
    for i, jf in enumerate(jrom.files):
        n = jrom.filenames.filenameOf(i)
        ef = rom.getFileByName(n) if n else None
        if ef is None or bytes(ef) == bytes(jf):
            continue
        try:
            ObjBank(bytes(jf)), ObjBank(bytes(ef))
        except Exception:
            continue
        for m in run_slot_faults(bytes(jf), bytes(ef)):
            fail("en_obj_runs", f"{n}: {m}")

    # ---- event text: each entry one 0x15 page of the Simplified length, rows inline or pointer
    # lines into pool B (the briefing hook's rule), read back as laid out
    res["en_events"] = []
    zev = {int(e["offset"], 16): e["length"] for e in json.loads((REPO / "data/zh/event_text.json").read_text())["entries"]}
    for off_s, want in lay.get("events", {}).items():
        o = int(off_s, 16)
        n = zev[o]
        blk = a[o:o + n]
        if blk[:1] != b"\x15" or blk[-2:] != b"\0\0":
            fail("en_events", f"{off_s}: not a 0x15 ... 00 00 page")
            continue
        got, i = [], 1
        while i < n - 1 and blk[i]:
            ptr = struct.unpack_from("<I", blk, i)[0] if i + 4 <= n else 0
            e = i
            if POOL_B[0] <= ptr < POOL_B[1]:
                if 0 in blk[i:i + 4]:
                    fail("en_events", f"{off_s}: pointer 0x{ptr:08X} holds a 00 byte")
                e = blk.index(0, i + 4)
                if set(blk[i + 4:e]) - {1}:
                    fail("en_events", f"{off_s}: pointer line pads are not 0x01")
                q = ptr - RAM
                qe = a.index(0, q)
                row = a[q:qe]
                if D.F_BASE - TOKEN_BASE <= max(tokens(row), default=0):
                    fail("en_events", f"{off_s}: a macro in a pool row (clears the briefing hook's saved line)")
            else:
                while blk[e]:
                    e += 2 if blk[e] >= 0xE0 else 1
                row = blk[i:e]
            toks = tokens(row, dn, seen)
            if len(toks) > T.ROW_CODES:            # the pads count: TextWork.codes holds 33
                fail("en_events", f"{off_s}: a row of {len(toks)} codes with its pad blanks")
            while toks and toks[-1] == 1:          # trailing pad blanks
                toks.pop()
            if 1 in toks or any(1 < t < 0x16 for t in toks):
                fail("en_events", f"{off_s}: control code inside a row")
            px = row_px(toks)            # the dialogue rule (en_dialogue_rows)
            if px > T.ROW_PX or len(toks) > T.ROW_CODES:
                fail("en_events", f"{off_s}: a row of {px} px / {len(toks)} codes")
            got.append("".join(cell_of.get(t, "\x00") for t in toks))
            i = e + 1
        if i != n - 1:
            fail("en_events", f"{off_s}: the page ends at +{i}, not +{n - 1}")
        if got != want:
            fail("en_events", f"{off_s}: reads back {got!r}, laid out {want!r}")
    for k in sorted(seen - set(macros)):
        fail("en_dict", f"English event rows reference entry {k}, not a macro")

    # ---- encyclopedia bios: the load literal, then every record through its offset table
    res["en_bios"] = []
    bseen: set[int] = set()
    for f, recs in lay.get("bios", {}).items():
        _key, offtab, n, size_word, lit, _jp = BIOS[f]
        if struct.unpack_from("<I", a, lit)[0] != (BIO_DST - BIO_AUX) & 0xFFFFFFFF:
            fail("en_bios", f"{f}: load literal at 0x{lit:X} is not {BIO_DST - BIO_AUX:#x}")
        data = bytes(rom.getFileByName(f))
        offs = struct.unpack_from(f"<{n + 1}I", a, offtab)
        if offs[-1] != len(data) or struct.unpack_from("<I", a, size_word)[0] != len(data):
            fail("en_bios", f"{f}: sentinel / size word differ from the file ({len(data)} B)")
        for i in range(n):
            rec = data[offs[i]:offs[i + 1]]
            if len(rec) > BIO_CAP:
                fail("en_bios", f"{f}[{i}]: {len(rec)} B over {BIO_CAP}")
            pages, page, j = [], [], 0          # Prof_DrawBioPage's own scan
            while True:
                e = j
                while rec[e]:
                    e += 2 if rec[e] >= 0xE0 else 1
                toks = tokens(rec[j:e], dn, bseen)
                px = row_px(toks)        # the dialogue rule
                if px > T.BIO_PX or len(toks) > T.BIO_CODES:
                    fail("en_bios", f"{f}[{i}]: a line of {px} px / {len(toks)} codes")
                page.append("".join(cell_of.get(t, "\x00") for t in toks))
                code, j = rec[e + 1], e + 2
                if code == 4:
                    continue
                pages.append(page)
                page = []
                if code == 1:
                    break
                if code != 7:
                    fail("en_bios", f"{f}[{i}]: control 00 {code:02x}")
                    break
            want = recs.get(str(i))
            if want is not None and pages != want:
                fail("en_bios", f"{f}[{i}]: reads back {pages!r}")
            if any(len(p) > T.BIO_LINES for p in pages):
                fail("en_bios", f"{f}[{i}]: a page over {T.BIO_LINES} lines")
    for k in sorted(bseen - set(macros)):
        fail("en_dict", f"English bios reference entry {k}, not a macro")

    # ---- system name lists (44a / b40 through their ARM9 tables, b74 through its own)
    res["en_lists"] = []
    from utils.extract.system_text import NAME_FILES
    for f, rows in lay.get("system_lists", {}).items():
        mode, px_cap, code_cap = SYS_LISTS[f]
        data = bytes(rom.getFileByName(f))
        kind_, table_off, words, _s, _l = NAME_FILES[f]
        for k, (text, want) in rows.items():
            k = int(k)
            off = (struct.unpack_from("<I", a, table_off + 4 * (k + 1))[0] if kind_ == "arm9_table"
                   else struct.unpack_from("<I", data, 4 * k)[0])
            e = off
            while data[e]:
                e += 2 if data[e] >= 0xE0 else 1
            toks = tokens(data[off:e])
            got = [None if t == 1 else cell_of.get(t, "?") for t in toks]
            if any(1 < t < 0xE0 for t in toks) or got != want:
                fail("en_lists", f"{f}[{k}]: reads back {got!r}, laid out {want!r}")
            blank, pen, end = (12 if mode == 1 else 8), 0, 0
            for t in toks:
                if t == 1:
                    pen += blank
                else:
                    end, pen = pen + 12, pen + adv(t)
            if end > px_cap or len(toks) > code_cap:
                fail("en_lists", f"{f}[{k}] {text!r}: {end} px / {len(toks)} codes")

    # ---- win / lose conditions: g_CondTexts words, two lines each
    res["en_conditions"] = []
    for i, want in lay.get("conditions", {}).items():
        p = struct.unpack_from("<I", a, COND_TABLE + 4 * int(i))[0]
        if not RAM <= p < NAME_BAND:
            fail("en_conditions", f"#{i}: pointer 0x{p:08X}"); continue
        o, got = p - RAM, []
        for _ in range(2):
            e = o
            while a[e]:
                e += 2 if a[e] >= 0xE0 else 1
            toks = tokens(a[o:e])
            if any(t < 0xE0 for t in toks):
                fail("en_conditions", f"#{i}: a one-byte code")
            if toks and (sum(adv(t) for t in toks[:-1]) + 12 > COND_PX or len(toks) > COND_CODES):
                fail("en_conditions", f"#{i}: a line over {COND_PX} px / {COND_CODES} codes")
            got.append("".join(cell_of.get(t, "?") for t in toks))
            o = e + 1
        if got != want:
            fail("en_conditions", f"#{i}: reads back {got!r}, laid out {want!r}")

    # ---- names
    res["en_names"] = []
    for site_hex, (kind, want, px_cap, code_cap) in lay["name_sites"].items():
        site = int(site_hex, 16)
        p = struct.unpack_from("<I", a, site)[0]
        if not RAM <= p < (RAM + len(a) if kind == "weapon" else NAME_BAND):
            fail("en_names", f"{kind} site {site_hex}: pointer 0x{p:08X}")
            continue
        o = e = p - RAM
        while a[e]:
            e += 2 if a[e] >= 0xE0 else 1
        toks = tokens(a[o:e])
        if any(t < 0xE0 for t in toks):
            fail("en_names", f"{kind} site {site_hex}: a one-byte code in a font0 name")
            continue
        text = "".join(cell_of.get(t, "?") for t in toks)
        # the last 12 px cell is drawn whole from its pen x on an opaque box
        px = sum(adv(t) for t in toks[:-1]) + 12
        if kind == "idname":       # every truncating surface, ～ tiles included
            if not T.id_ok([adv(t) for t in toks]):
                fail("en_names", f"idname site {site_hex}: {text!r} overruns an ID surface")
            px = 0
        if text != want or px > px_cap or len(toks) > code_cap:
            fail("en_names", f"{kind} site {site_hex}: {text!r} {px} px {len(toks)} codes")

    bad = 0
    for gate, msgs in res.items():
        print(f"{'PASS' if not msgs else 'FAIL'} {gate}" + (f" ({len(msgs)})" if msgs else ""))
        for m in msgs[:10]:
            print("    ", m)
        bad += bool(msgs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

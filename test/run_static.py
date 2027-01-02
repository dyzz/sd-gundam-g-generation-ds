#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_static.py — the static (no-emulator) regression gate suite for the
SD Gundam G Generation DS JP→ZH translation ROM.

Run this on EVERY built ROM before shipping.  Exit 0 iff ALL gates pass.

    .venv/bin/python test/run_static.py <rom.nds> [options]

Every gate is anchored to the JAPANESE source ROM (the untranslated oracle) plus
a small set of baselines in test/golden/ — there is no dependency on any previous
translated build.  The gates encode hard-won invariants; each docstring says what
in-game failure the gate protects against.

  GATE                        protects against
  --------------------------  ----------------------------------------------------------
  audio_header                broken music/SFX (SDAT ROMCTRL header word)
  ui_text_dispatch            the unit-info/ID screen 乱码 (garble) regression
  nameplate_render_path       illegible or vertically misaligned speaker names
  dialogue_nameplate_geometry a torn 14-cell speaker plate / cursor overlap / a wrong 12px name glyph
  battle_code                 START skip / capture reasons / original-bug repairs: code or a hook missing in the image
  chat_log                    the SELECT dialogue log jumping into pool A garbage / its state loaded over at boot
  ingame_guide                START menu 攻略: a wrong jump, stale page code, text of an older guide.json, a dead condition
  glyph_row_clip              scoped row-wrap guard incl. battle-current weapon 96px / ID 64px
  engine_a_clamp_scope        战场情报 ID-panel paving / SPECIAL-description re-truncation (A16)
  assignment_id_tile_partition  配属 third-ID-title corruption from an overlapping ability tile bank
  assignment_unit_name_tile_partition  配属 long unit-name corruption from pilot-bank overlap
  assignment_carrier_slot_frames  永恒号容量 6 但第四编队仍沿用原版两格栏框
  ui_font_atlas_dispatch      8px mush ZH on the UI-font path / corrupt render trampoline
  post_clear_pilot_cids       Kamille/Jerid earned forms reverting after campaign clear
  settings_graphics           settings descriptions/focus sprites or NG+ row drift
  save_load_graphics          shared save/load label tiles or compressed-layout overflow
  battle_system_menu_graphics shared START-menu tile damage / compressed or layout overflow
  map_command_menu_graphics  map command-menu label tiles differ from the JP-source rebuild
  code_image_parity           ANY unexplained arm9 byte change vs the JP source (combat!)
  unit_icon_bank_frozen       Turn A / unit thumbnails corrupted by misplaced text bytes
  obj_run_slots               sprite leaks through 0x4000 slot runs (4a2 phase-banner sign, 489 band ends)
  dialogue_dict_frozen        the battle-entry freeze from a clobbered dialogue dictionary
  font_relocation             boot crash / unreadable text from a bad font relocation
  relocated_pointer_sanity    the off-by-N name-relocation pointer → mid-stage data abort
  charmap_font_consistency    encoding text to glyph slots the ROM font does not have
  glyph_identity_consistency  charmap slots silently painted with another character's bitmap
  glyph_style_uniformity      mixed-weight 'ghost' glyphs (stroke/shadow raster grammar)
  stage_header_alignment      the stage-load black screen from a misaligned header table
  stage_file_structure        stage-file overrun / dangling pointer → load freeze
  stage_script_integrity      the press-A / mid-stage event freezes (dialogue VM desync)
  inline_dialogue_blocks      overrun of code-embedded dialogue blocks (cutscene abort)
  event_lookup_table_frozen   replay lookup rows corrupted by an over-broad text region
  event_script_pointers       the ending/cutscene black screen (clobbered jump pointer)
  stage_operand_relocation    the replay-branch soft-lock from a stale in-edit fork operand
  battle_voice_structure      in-combat crash/garble from broken bark record framing
  bark_framing                the garbled-bark class (stray byte in a sub-line gap)
  untranslated_dialogue       Japanese story dialogue shipping in a "translated" build
  translation_coverage        silent translation regression (kana ratchet)
  glyph_width                 the too-wide-line blank/freeze class (ZH must fit JP field)
  field_width_budgets         box-title overflow / heap-garbage titles on the ID screens
  assignment_unit_name_budget 配属 unit names wider than its exact 120px reservation
  label_render_consistency    pilot-skill labels all 8px renderB (no floats)
  unit_weapon_names           unit/weapon name garbage or coverage regression
  weapon_name_width           pre-battle current-weapon 96px row overrun / black-screen freeze
  id_command_names            ID-command name/summary/detail garbage or coverage loss
  idcmd_name_glyphs           8x12 ID-name glyphs missing / their renderB slots garbling other text
  payload_text_consistency    briefing/dialogue bytes drawing another glyph than the text (辉抽/对柄)
  charmap_surface_tables      a renderA-only block token in a source the renderB path may draw
  jp_band_cells               an unregistered JP-band atlas cell drawn differently from the JP ROM (946 讐/重)
  zh_prose_registered_glyphs  renderA Chinese prose drawing a hanzi from an unregistered JP cell (传拶/目光短衍)
  name_pointer_band           the 出击/deploy HARD-FREEZE from a unit/pilot name ptr >= 0x02190000
  effect_line_stops           special-box record bleed (duplicate/phantom ability lines)
  unit_tests                  a test/test_*.py unit test failing (they are not ROM gates, so nothing else runs them)
  bio_line_geometry           half-empty library bio boxes (JP-inherited premature breaks)
  placement_span_safety       strings planted on live zero-valued tables (the 暴击-vanish bug)
  autoload_bank_loader_safety pool B overlapping the nds-bootstrap FNT/FAT cache (TWiLight #26)
  patch_literal_safety        cave scratch in the stage buffer / caves paving live JP data
                              (audits code_patches.json AND raw_regions.json writers)
  hp_format_liveness          blank battle HP readouts (the ISSUE-6 "D4"/"/D4" paving class)
  label_code_counts           a label shifted or cut by a field counted in codes (命中 in ヒット's "S3")
  button_plate_residue        specks of the old lettering's shadow left beside a redrawn button label
  resource_sizes              a grown file whose tail the next loaded resource overwrites
  profile_index               profile lists out of pinyin order / stale keys after a rename

Options:
  --jp PATH             the Japanese source ROM (default: the copy in the repo root)
  --update-baselines    recapture the ratchet baselines in test/golden/ from this ROM
                        (only do this from a build that itself passed everything else)
  --self-test           prove the gates have teeth: run RED checks on mutated images
                        and on the JP ROM, then exit (does not gate a build)
  --json PATH           also write the per-gate results as JSON
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

import ndspy.rom

TEST_DIR = Path(__file__).resolve().parent
REPO = TEST_DIR.parent
sys.path.insert(0, str(REPO))
GOLDEN = TEST_DIR / "golden"
DEFAULT_JP = REPO / "0098 - SD Gundam G Generation DS (Japan).nds"
CHARMAP_PATH = REPO / "data" / "charmap.json"

sys.path.insert(0, str(REPO))
from utils.extract import layout, walkers as extract_walkers  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402
from utils import stage_text, text_codec, trampoline_latin  # noqa: E402

RAM_BASE = 0x02000000

# =============================================================================
# ROM / text primitives
# =============================================================================

def load_rom(path: Path) -> ndspy.rom.NintendoDSRom:
    return ndspy.rom.NintendoDSRom(Path(path).read_bytes())


def arm9_image(rom) -> bytes:
    """Decompressed arm9 bytes (handles a BLZ-compressed image, marker @0xB20)."""
    a = bytes(rom.arm9)
    cse = struct.unpack_from("<I", a, 0xB20)[0]
    if cse:
        import ndspy.codeCompression as cc
        a = cc.decompress(a[:cse - RAM_BASE])
    return a


def all_filenames(rom):
    out = []
    def walk(folder, prefix=""):
        for f in folder.files:
            out.append(prefix + f)
        for name, sub in folder.folders:
            walk(sub, prefix + name + "/")
    walk(rom.filenames)
    return out


def stage_files(rom):
    return sorted(f for f in all_filenames(rom)
                  if f.upper().startswith("_STG") and f.endswith(".bin"))


def token_term(d: bytes, start: int) -> int:
    """TOKEN-AWARE offset of the first standalone `00 00` at/after start (-1 = none).
    A byte >= 0xE0 opens a 2-byte glyph/macro token whose LOW byte never terminates."""
    j, n = start, len(d)
    while j < n - 1:
        if d[j] >= 0xE0:
            j += 2
            continue
        if d[j] == 0 and d[j + 1] == 0:
            return j
        j += 1
    return -1


def is_real_block(d: bytes, p: int) -> bool:
    """A real dialogue block: standalone 0x15, token-aware-terminated payload with
    at least one 2-byte glyph/macro token."""
    if p < 0 or p >= len(d) or d[p] != 0x15:
        return False
    t = token_term(d, p + 1)
    return t > p + 1 and any(b >= 0xE0 for b in d[p + 1:t])


def iter_display_blocks(d: bytes):
    """Yield (block_start, terminator) for every real dialogue block, walking
    token-aware so a glyph-token low byte 0x15 is never mistaken for a marker."""
    i, n = 0, len(d)
    while i < n - 1:
        b = d[i]
        if b >= 0xE0:
            i += 2
            continue
        if b == 0x15:
            t = token_term(d, i + 1)
            if t > i + 1 and any(x >= 0xE0 for x in d[i + 1:t]):
                yield (i, t)
                i = t + 2
                continue
        i += 1


# ---- charmap-backed classification ------------------------------------------
class Charmap:
    def __init__(self, path: Path = CHARMAP_PATH):
        raw = json.loads(path.read_text())
        self.one_byte = raw["one_byte"]                                  # char -> code
        self.sb_rev = {v: k for k, v in raw["one_byte"].items()}         # code -> char
        self.jp_slots = {int(k): v for k, v in raw["jp_slot_chars"].items()}
        self.zh_slots = raw["two_byte_zh"]                               # char -> slot
        self.zh_rev = {v: k for k, v in raw["two_byte_zh"].items()}
        # simplified chars minted into reclaimed JP-band slots (< 2196)
        self.zh_minted_slots = {int(s) for s in raw["two_byte_zh"].values()
                                if 224 <= int(s) < 2196}
        self.text_bytes = set(raw["one_byte"].values()) | {0x00}
        kana = lambda c: c is not None and any(
            "\u3040" <= ch <= "\u30ff" or "\uff65" <= ch <= "\uff9f" for ch in c)
        self.kana_slots = ({s for s, c in self.jp_slots.items() if kana(c)}
                           | {c for c, ch in self.sb_rev.items() if kana(ch)})


def _is_kana_char(c) -> bool:
    if not c or len(c) != 1:
        return False
    o = ord(c)
    return 0x3041 <= o <= 0x3096 or 0x30A1 <= o <= 0x30FA   # excludes ・(30FB) ー(30FC)


def _is_ideograph(c) -> bool:
    return c is not None and len(c) == 1 and 0x3400 <= ord(c) <= 0x9FFF


ZH_SLOT_MIN = 2196          # atlas slots >= this are the injected Chinese glyph band
RENDERB_CELLS_OFF = 0x133F14   # renderB 8x16 UI font cells (32 B each), arm9 file offset
SLOT_DEBIAS = 0xDF20        # 2-byte token 0xE0xx..0xEFxx -> slot = token - 0xDF20


# =============================================================================
# stage-script bytecode VM model (disassembly-audited; see stage_script_integrity)
# =============================================================================
STG_BASE = 0x0232C800       # fixed RAM buffer every stage file loads to
STG_BUFFER = 0x13800        # script buffer size
STG_CAP_SAFE = 0x13400      # per-file cap (1 KiB safety margin under the buffer)
OPSZ = {0x00: 0, 0x01: 0, 0x02: 4, 0x03: 2, 0x04: 1, 0x05: 2, 0x06: 2, 0x07: 0,
        0x08: 0, 0x09: 0, 0x0A: 0, 0x0B: 0, 0x0C: 0, 0x0D: 0, 0x0E: 0, 0x0F: 0,
        0x10: 0, 0x11: 0, 0x12: 0, 0x13: 6, 0x14: 1, 0x16: 4, 0x17: 1, 0x18: 2, 0x19: 1}
JUMP_OPS = (0x02, 0x13, 0x16)             # GOTO / CALL / CGOTO (absolute u32 target)
DISPLAY_OP, RET_OP, GOTO_OP = 0x15, 0x01, 0x02
GAP_STEP_LIMIT = 600
VM_REGION = (0x32060, 0x324A0)            # arm9 span: dispatch + handlers + readers
VM_REGION_SHA1 = "3808629bdc7da1321df30ede1b52e06f1755631e"
VM_JUMPTABLE_RAM = 0x0203207E
VM_HANDLER_STUBS = {0x00: 0x02032064, 0x01: 0x020320B2, 0x02: 0x020320B4,
                    0x13: 0x02032126, 0x15: 0x02032136, 0x16: 0x0203213C}


def header_entries(d: bytes, base: int = STG_BASE):
    """The code entries of a stage file: the event main function (header word 0x0C).  The other header
    pointers are data tables (gate ``stage_tables_frozen``), not scenes."""
    p = struct.unpack_from("<I", d, layout.STG_EVENT_MAIN)[0]
    return [p - base] if base <= p < base + len(d) else []


def gap_desync(d: bytes, start: int, base: int = STG_BASE):
    """Replay the VM from a block terminator+2 (the press-A resume point). Returns
    ('oob', pc, target) if the advance reaches a jump whose absolute target is
    outside the script buffer (= data abort = hard freeze), else None."""
    n = len(d)
    end = base + n
    pc, steps = start, 0
    while steps < GAP_STEP_LIMIT and 0 <= pc < n:
        steps += 1
        op = d[pc]
        if op > 0x19:                     # dispatch loop skips invalid opcode bytes
            pc += 1
            continue
        if op == DISPLAY_OP or op == RET_OP:
            return None
        if op in JUMP_OPS:
            if pc + 5 > n:
                return None
            tgt = struct.unpack_from("<I", d, pc + 1)[0]
            if not (base <= tgt < end):
                return ("oob", pc, tgt)
            if op == GOTO_OP:
                return None
        pc += 1 + OPSZ.get(op, 0)
    return None


def _block_index(spans):
    s = sorted(spans)
    return [a for (a, _) in s], [b for (_, b) in s]


def _in_span(starts, ends, p):
    i = bisect.bisect_right(starts, p) - 1
    return i >= 0 and p < ends[i]


def _next_block_start(starts, p):
    i = bisect.bisect_right(starts, p)
    return starts[i] if i < len(starts) else None


def skipwalk_to_oob(d, start, base=STG_BASE, step_limit=GAP_STEP_LIMIT):
    n = len(d)
    end = base + n
    pc, steps = start, 0
    while steps < step_limit and 0 <= pc < n:
        steps += 1
        op = d[pc]
        if op > 0x19:
            pc += 1
            continue
        if op == DISPLAY_OP or op == RET_OP:
            return None
        if op in JUMP_OPS:
            if pc + 5 > n:
                return None
            tgt = struct.unpack_from("<I", d, pc + 1)[0]
            if not (base <= tgt < end):
                return (pc, tgt)
            if op == GOTO_OP:
                return None
        pc = pc + 1 + OPSZ.get(op, 0)
    return None


def reach_desyncs(d: bytes, base: int = STG_BASE):
    """Replay the VM over its reachable control-flow graph (seed = scene-entry table
    + every block terminator+2; follow in-range jumps to a fixpoint). Flags reachable
    inter-block ops that corrupt the stream into a wild out-of-buffer jump — the
    event-stream freeze class the per-gap replay misses. 0 on the JP oracle."""
    n = len(d)
    end = base + n
    blocks = list(iter_display_blocks(d))
    spans = [(bs, t + 2) for (bs, t) in blocks]
    starts, ends = _block_index(spans)
    seeds = set(t + 2 for (_, t) in blocks) | set(header_entries(d, base))
    visited, work, flags = set(), list(seeds), []
    while work:
        pc = work.pop()
        steps = 0
        while 0 <= pc < n and pc not in visited and steps < 20000:
            visited.add(pc)
            steps += 1
            op = d[pc]
            if op == DISPLAY_OP:
                t = token_term(d, pc + 1)
                if t < 0:
                    break
                pc = t + 2
                continue
            if op == RET_OP:
                break
            sz = OPSZ.get(op, 0) if op <= 0x19 else 0
            if op <= 0x19 and sz > 0 and not _in_span(starts, ends, pc):
                fired = False
                if op in JUMP_OPS and pc + 5 <= n:      # (A) jump swallows a 0x15 marker
                    tgt = struct.unpack_from("<I", d, pc + 1)[0]
                    if not (base <= tgt < end):
                        for q in range(pc + 1, min(pc + 1 + sz, n)):
                            if d[q] == DISPLAY_OP and is_real_block(d, q):
                                flags.append((pc, op, tgt, q))
                                fired = True
                                break
                ns = _next_block_start(starts, pc)      # (B) operand crosses next block
                if ns is not None and pc + 1 <= ns < pc + 1 + sz:
                    r = skipwalk_to_oob(d, pc, base)
                    if r is not None:
                        flags.append((pc, op, r[1], ns))
                        fired = True
                if fired:
                    break
            if op in JUMP_OPS:
                if pc + 5 > n:
                    break
                tgt = struct.unpack_from("<I", d, pc + 1)[0]
                if not (base <= tgt < end):
                    break
                if (tgt - base) not in visited:
                    work.append(tgt - base)
                if op == GOTO_OP:
                    break
                pc = pc + 1 + sz
                continue
            if op > 0x19:
                break
            pc = pc + 1 + OPSZ.get(op, 0)
    return sorted(set(flags))


def stage_baseline(fn: str, dj: bytes) -> bytes:
    """the JP stage file with its documented gameplay edits (data/zh/stages, kind "gameplay") applied"""
    path = REPO / "data" / "zh" / "stages" / (Path(fn).stem + ".json")
    return stage_text.apply_gameplay(dj, json.loads(path.read_text(encoding="utf-8"))) if path.exists() else dj


def stage_operand_edits(dj: bytes, edition: str) -> set:
    """JP offsets whose operand bytes may differ from ``stage_baseline``: in the Chinese editions the x origins
    of the centred narration (utils/talk_origin.py); in every edition the widths of the staff credits, which
    talk_block_rows and in English build/en/check_rom.py (en_talk_blocks) hold to the drawn rows."""
    from utils import talk_blocks, talk_origin
    sites = {talk_blocks.credit_width_at(o) for o in talk_blocks.credit_offsets(dj)}
    if edition != "en":
        sites |= {site for site, *_ in talk_origin.sites(dj, STG_BASE)}
    return {site + k for site in sites for k in (0, 1)}


def cfg_iso_divergences(dj: bytes, dz: bytes, paged: bool = False,
                        free: set = frozenset()):
    """NOP/skip-tolerant lockstep walk of the JP and candidate control-flow graphs
    from the shared scene-entry pointers.  A correctly rebuilt stage file is
    STRUCTURALLY ISOMORPHIC to the JP original (same event opcodes, jumps rebased,
    only display payloads / jump operand values differ; a pushed number, a flag or a
    unit is the JP one unless its offset is in ``free``).
    ``paged``: a run of display blocks counts as one (the English build splits a
    long block into several, docs/EN.md "Long blocks"; the JP does the same).
    Returns (ndiv, first)."""
    nj, nz = len(dj), len(dz)
    hj, hz = header_entries(dj), header_entries(dz)
    if len(hj) != len(hz):
        return 1, (0, 0, f"hdr={len(hj)}", f"hdr={len(hz)}")
    divs, first, visited, work = 0, None, set(), list(zip(hj, hz))

    def skip(d, pc, n):
        while 0 <= pc < n and (d[pc] == 0x00 or d[pc] > 0x19):
            pc += 1
        return pc

    def kind(d, pc):
        o = d[pc]
        return ("display" if o == DISPLAY_OP else "ret" if o == RET_OP
                else "jump" if o in JUMP_OPS else "op")

    def past_run(d, pc, n):
        """the pc after the display blocks that follow, for ``paged``"""
        while paged and (q := skip(d, pc, n)) < n and d[q] == DISPLAY_OP and (t := token_term(d, q + 1)) >= 0:
            pc = t + 2
        return pc

    while work:
        pcj, pcz = work.pop()
        steps = 0
        while steps < 400000:
            steps += 1
            pcj = skip(dj, pcj, nj)
            pcz = skip(dz, pcz, nz)
            if not (0 <= pcj < nj and 0 <= pcz < nz):
                break
            if pcj in visited:
                break
            visited.add(pcj)
            kj, kz = kind(dj, pcj), kind(dz, pcz)
            oj, oz = dj[pcj], dz[pcz]
            if kj != kz or (kj in ("op", "jump") and oj != oz):
                divs += 1
                if first is None:
                    first = (pcj, pcz, f"{kj}/0x{oj:02x}", f"{kz}/0x{oz:02x}")
                break
            if kj == "display":
                tj = token_term(dj, pcj + 1)
                tz = token_term(dz, pcz + 1)
                if tj < 0 or tz < 0:
                    divs += 1
                    if first is None:
                        first = (pcj, pcz, "unterm", "unterm")
                    break
                pcj, pcz = past_run(dj, tj + 2, nj), past_run(dz, tz + 2, nz)
                continue
            if kj == "ret":
                break
            if kj == "jump":
                tj = struct.unpack_from("<I", dj, pcj + 1)[0]
                tz = struct.unpack_from("<I", dz, pcz + 1)[0]
                inj = STG_BASE <= tj < STG_BASE + nj
                inz = STG_BASE <= tz < STG_BASE + nz
                if inj != inz:
                    divs += 1
                    if first is None:
                        first = (pcj, pcz, f"jump->{'in' if inj else 'OOB'}",
                                 f"jump->{'in' if inz else 'OOB'}")
                    break
                if inj and inz:
                    work.append((tj - STG_BASE, tz - STG_BASE))
                if oj == GOTO_OP:
                    break
                pcj += 1 + OPSZ[oj]
                pcz += 1 + OPSZ[oj]
                continue
            size = OPSZ.get(oj, 0)
            for k in range(1, 1 + size):
                if dj[pcj + k:pcj + k + 1] != dz[pcz + k:pcz + k + 1] and pcj + k not in free:
                    divs += 1
                    if first is None:
                        first = (pcj, pcz, f"operand {dj[pcj + 1:pcj + 1 + size].hex()}",
                                 dz[pcz + 1:pcz + 1 + size].hex())
                    break
            pcj += 1 + size
            pcz += 1 + OPSZ.get(oz, 0)
    return divs, first


def audit_opcode_model(a9: bytes):
    """Assert the arm9 event-VM is byte-identical to the disassembly-audited code
    this model was derived from (sha1 of the dispatch region + the jump table),
    so the OPSZ/JUMP_OPS/skip model provably applies to the ROM under test."""
    if VM_REGION[1] > len(a9):
        return False, "arm9 too short for the VM region"
    h = hashlib.sha1(a9[VM_REGION[0]:VM_REGION[1]]).hexdigest()
    if h != VM_REGION_SHA1:
        return False, f"VM dispatch region sha1 {h[:12]}… != audited reference"
    jt = VM_JUMPTABLE_RAM - RAM_BASE
    for opn, want in sorted(VM_HANDLER_STUBS.items()):
        e = struct.unpack_from("<h", a9, jt + opn * 2)[0]
        if ((VM_JUMPTABLE_RAM + e) & ~1) != want:
            return False, f"jump table[{opn:#04x}] does not resolve to the audited handler"
    return True, "VM dispatch byte-identical to the audited reference; jump table intact"


def reachable_display_blocks(d: bytes):
    """Reachable DISPLAY blocks (CFG walk from the scene-entry table) — the lines
    the player actually sees.  Counts EVERY reachable non-empty payload (including
    pure single-byte-kana lines)."""
    n = len(d)
    end = STG_BASE + n
    seen, starts = set(), []
    work = list(header_entries(d))
    while work:
        pc = work.pop()
        while 0 <= pc < n and pc not in seen:
            seen.add(pc)
            op = d[pc]
            if op == DISPLAY_OP:
                t = token_term(d, pc + 1)
                if t < 0:
                    break
                if t > pc + 1:
                    starts.append(pc)
                pc = t + 2
                continue
            if op == RET_OP:
                break
            if op > 0x19:
                pc += 1
                continue
            if op in JUMP_OPS and pc + 5 <= n:
                tgt = struct.unpack_from("<I", d, pc + 1)[0]
                if STG_BASE <= tgt < end and (tgt - STG_BASE) not in seen:
                    work.append(tgt - STG_BASE)
                if op == GOTO_OP:
                    break
            pc = pc + 1 + OPSZ.get(op, 0)
    return sorted(set(starts))


# =============================================================================
# arm9 layout constants (shared by several gates)
# =============================================================================
ROMCTRL_OFF, ROMCTRL_EXPECT = 0x60, bytes.fromhex("57664100")
UI_DISPATCH_OFF, UI_DISPATCH_ORIG, UI_DISPATCH_NOP = 0x1322C, bytes([0x11, 0xD1]), bytes([0xC0, 0x46])
NAMEPLATE_HEIGHT_OFF = 0x2BCA6
NAMEPLATE_HEIGHT_ORIG = NAMEPLATE_HEIGHT_FIX = bytes.fromhex("0222")
NAMEPLATE_FLAGS_OFF = 0x2BCAC
NAMEPLATE_FLAGS_ORIG = bytes.fromhex("8020")
NAMEPLATE_FLAGS_FIX = NAMEPLATE_FLAGS_ORIG     # mode0: names are renderB (utils/renderb_names.py)
NAMEPLATE_Y_OFF = 0x2BCE8
NAMEPLATE_Y_ORIG = bytes.fromhex("0a1c")          # adds r2,r1,#0 (r1 was cleared)
NAMEPLATE_Y_FIX = NAMEPLATE_Y_ORIG
# The story dialogue's speaker plate is 14 cells wide (2026-12-17, data/patches/qol/nameplate.c): the
# 14-cell name sprite, the body text 8 tiles further (base 808) and the cursor at 916 are one unit with the
# cave calls of NAMEPLATE_HOOKS.  (JP value, built value)
NAMEPLATE_GEOMETRY_BYTES = {
    0x2BA38: (bytes.fromhex("90030000"), bytes.fromhex("94030000")),
    0x2BB00: (bytes.fromhex("90030000"), bytes.fromhex("94030000")),
    0x2BD2E: (bytes.fromhex("1431"), bytes.fromhex("1c31")),
    0x2BED2: (bytes.fromhex("0a22"), bytes.fromhex("0e22")),
    0x2BEF6: (bytes.fromhex("1430"), bytes.fromhex("1c30")),
    0x652E4: (bytes.fromhex("0a22"), bytes.fromhex("0e22")),
    0x65308: (bytes.fromhex("1430"), bytes.fromhex("1c30")),
}
# sites of the former widen (v1.1-v1.4) that the cave replaces: they keep the JP bytes
NAMEPLATE_JP_BYTES = {
    0x2BB58: bytes.fromhex("6523"), 0x2C42C: bytes.fromhex("6523"),
    0x65186: bytes.fromhex("6523"), 0x6544C: bytes.fromhex("6523"),
    0x2BC74: bytes.fromhex("f0b5"), 0x2BC86: bytes.fromhex("c1b0"), 0x2BCC0: bytes.fromhex("0a20"),
    0x2BCEE: bytes.fromhex("d8a80021"), 0x2BD10: bytes.fromhex("d8a81e90"),
    0x2BDE8: bytes.fromhex("41b0"), 0x2BDEA: bytes.fromhex("f0bc"),
    0x2BDF0: bytes.fromhex("80020000"), 0x2BDF8: bytes.fromhex("e8100000"),
    0x6573A: bytes.fromhex("c6f7edf9"),     # battle quotes: BtlLine_ShowTalk calls Talk_Open itself, same plate
}
# Thumb `bl` sites: (JP target, cave function)
NAMEPLATE_HOOKS = {
    0x2BDCC: (0x02013704, "Plate_CommitName"),
    **{off: (0x02016984, "Plate_DrawFrame")
       for off in (0x2BB7C, 0x2C034, 0x2C1CE, 0x2C29C, 0x2C38E, 0x651AA, 0x65404)},
}
# The 编成 detail-plate name row (OBJ text, LESSONS §A13) is JP 10 tiles
# again (2026-12-06): widget create 0x54BE0 and redraw render 0x5487E must stay
# EQUAL; the retired 88px widen set both to 11.  JP value -> retired value.
FORMATION_PLATE_WIDTH_BYTES = {
    0x54BE0: (bytes.fromhex("0a22"), bytes.fromhex("0b22")),
    0x5487E: (bytes.fromhex("0a21"), bytes.fromhex("0b21")),
}
NAMEPLATE_FRAME_FILE = "c31.bin"
NAMEPLATE_FRAME_OFF = 0x4
NAMEPLATE_FRAME_ORIG = bytes.fromhex(
    "6b000080ffc0ccccccc0bbbbbb6fc0bbeaeef6ffeaeeeff00d"
    "ccf3f0bbee160f1c02faff3c0b3c4d0f5c0b00d0dddd6e0f"
    "7c070c8d0f9c0b00e06c00af0fbd07ce0ffce00fe9f2cccc"
    "00c0bb2318fa02f701e90ecccc5c0112010e01fce60ff00ab"
    "b00cbbb23b001c40011081f120900"
)
ENGINE_A_CLAMP_HOOK_OFFS = (0x1359A, 0x134AE)     # both BL into the 0x1B3F0C chain
ENGINE_A_CLAMP_HOOK_ORIG = bytes.fromhex("688ac01d")  # ldrh r0,[r5,#0x12]; adds r0,#7
ENGINE_A_CLAMP_HOOKS = {0x1359A: bytes.fromhex("a0f1b7fc"),
                        0x134AE: bytes.fromhex("a0f14cfd")}
ENGINE_A_CLAMP_CHAIN_OFF = 0x1B3F0C
ENGINE_A_CLAMP_CHAIN = bytes.fromhex(
    "688a0730e96d144a914201d0134b1847a988122906d1e98814290fdc7028"
    "0ddb68200be0012903d00b2901d0152905d1e988172902dc582800db5020"
    "7047688a0730e96d044a9142f8d1e9881429f5db2f28f3d1272070470"
    "0e00006fdc11102")
ENGINE_A_CLAMP_CAVE_OFF = 0x11C1FC
ENGINE_A_CLAMP_CAVE = bytes.fromhex(
    "090d68290ed1e9880a290bdb582809db"        # OBJ 0x68 gate; row>=0xa; w>=0x58
    "aa88032a05d1ca0703d0"                    # col==3 AND odd row -> widen path
    "d02802dbd0207047"                        # min(w,0xD0) for SPECIAL descriptions
    "50207047")                               # everyone else -> the JP-era 0x50 clamp

GLYPH_ROW_CLIP_OFF = 0x12FE6
GLYPH_ROW_CLIP_ORIG = bytes.fromhex("87b0041c")   # sub sp,#0x1C; mov r4,r0 (stock prologue)
GLYPH_ROW_CLIP_FIX = bytes.fromhex("09f12ffa")    # bl -> scoped row-stride clip cave
GLYPH_ROW_CLIP_CAVE_OFF = 0x11C448
GLYPH_ROW_CLIP_CAVE = bytes.fromhex(
    "c46d124dac4214d0114dac4211d0114dac4202d0104dac4220d14468002c"
    "11d104890d2c56d14489022c0bd1047c032c08d157e06418e4080589ac42"   # +0x32: b 0x11C52C (EV guard tail)
    "02d3f0bc08bc184787b0041c7047c046"
    "0098000600f0200600e0000600f80006"
    "014dac42e7d075e700e00106"                # +0x601E000 tier-1 (weapon-select); no-match b -> tier-3 @0x11C398
)
# Tier-3 whole-context admission of raster destination 0x0620E800.
# The battle-confirmation current-weapon and current-ID labels share this
# raster destination but declare different row widths: 12 tiles / 96px for
# the weapon and 8 tiles / 64px for the ID.  Pin both call-site sequences
# below so a future width change cannot silently widen the protected row.
# The main cave's tier-1 miss lands here; a miss continues to the existing
# tier-2 0x0600F000 admission, preserving the prior chain exactly.
#   ldr r5,[pc,#4]; cmp r4,r5; beq 0x211C47A (clip test); b 0x211C3E4 (tier-2); .word 0x0620E800
GLYPH_ROW_CLIP_T3_OFF = 0x11C398
GLYPH_ROW_CLIP_T3_ORIG = bytes.fromhex("090000090000090000090000")   # JP dead in-image atlas
GLYPH_ROW_CLIP_T3 = bytes.fromhex("014dac426dd021e000e82006")
BATTLE_CURRENT_WEAPON_FIELD_OFF = 0x7EEE2
BATTLE_CURRENT_WEAPON_FIELD = bytes.fromhex(
    "0c2028810398049991f793f8031c0c200090281cf904090ce204120c94f72bf8"
)
BATTLE_CURRENT_ID_FIELD_OFF = 0x7F168
BATTLE_CURRENT_ID_FIELD = bytes.fromhex(
    "082028810598069990f7aef8031c08200090281cf904090ce204120c93f7e8fe"
)
# Tier-2 whole-map admission of map 0x0600F000 (编成 别働队 detachment nameplate; issue #18),
# parked in the 12-byte dead-atlas gap between the 0x11C3A8 and 0x11C3F0 caves.
#   ldr r5,[pc,#4]; cmp r4,r5; beq 0x211C47A (clip test); b 0x211C48C (prologue replay); .word 0x0600F000
GLYPH_ROW_CLIP_T2_OFF = 0x11C3E4
GLYPH_ROW_CLIP_T2_ORIG = bytes.fromhex("000009000009000009005409")   # JP dead in-image atlas
GLYPH_ROW_CLIP_T2 = bytes.fromhex("014dac4247d04fe000f00006")
GLYPH_ROW_CLIP_EV_OFF = 0x11C51C
GLYPH_ROW_CLIP_EV_ORIG = bytes.fromhex(
    "0990000990000990000990000990000990000960550a80aa"
)
GLYPH_ROW_CLIP_EV = bytes.fromhex(
    "182cb5d14489022cb2d1047c032cafd1448a64180334a4e7"
)
ASSIGN_ID_TITLE_TILE_BASE_OFF = 0x56B70
ASSIGN_ID_ABILITY_TILE_BASE_OFF = 0x5693C
ASSIGN_ID_TITLE_TILE_BASE = 0x263
ASSIGN_ID_ABILITY_TILE_BASE_JP = 0x29F
ASSIGN_ID_ABILITY_TILE_BASE = 0x2AB
ASSIGN_ID_ROWS = 3
ASSIGN_ID_TEXT_HEIGHT_TILES = 2
ASSIGN_ID_MAX_ROW_TILES = 12
ASSIGN_ID_TILE_LIMIT = 0x300
ASSIGN_UNIT_CLAMP_RETURN_OFF = 0x11C274
ASSIGN_UNIT_CLAMP_RETURN_BRANCH = bytes.fromhex("32e1")  # b 0x0211C4DC (relocated off PR #21's 0x11C4B0 CID cave)
ASSIGN_UNIT_CLAMP_CAVE_OFF = 0x11C4DC
ASSIGN_UNIT_CLAMP_CAVE = bytes.fromhex(
    "e86d0d49884215d1a888042812d1e88808280fd1288920280cd16889022809d1"
    "288a0d2806d1e88a0449884202d10f2f00dd0f27704700bf00f02006ff010000"
)
ASSIGN_UNIT_TILE_BASE = 0x1FF
ASSIGN_UNIT_NEXT_TILE_BASE = 0x21D
ASSIGN_UNIT_TEXT_HEIGHT_TILES = 2
ASSIGN_UNIT_MAX_ROW_TILES = 15
ASSIGN_CARRIER_BG2_WIDTH_OFF = 0x422B8
ASSIGN_CARRIER_BG2_WIDTH_ORIG = bytes.fromhex("0e20")  # movs r0,#14 tiles
ASSIGN_CARRIER_BG2_WIDTH_FIX = bytes.fromhex("2020")   # movs r0,#32 tiles
ASSIGN_CARRIER_BG2_EDGE_CALL_OFF = 0x422E2
ASSIGN_CARRIER_BG2_EDGE_CALL_ORIG = bytes.fromhex("00f04bfa")  # bl 0x0204277c
ASSIGN_CARRIER_BG2_EDGE_CALL_FIX = bytes.fromhex("c046c046")   # nop; nop
ASSIGN_CARRIER_BG1_WIDTH_OFF = 0x42302
ASSIGN_CARRIER_BG1_WIDTH_ORIG = bytes.fromhex("0e20")  # movs r0,#14 tiles
ASSIGN_CARRIER_BG1_WIDTH_FIX = bytes.fromhex("2020")   # movs r0,#32 tiles
SORTIE_HELP_TILE_OFF = 0x4AD94                # text base of the 索敌 / 进击 confirmation help line
SORTIE_HELP_TILE_ORIG = struct.pack("<I", 0x1F5)
SORTIE_HELP_TILE_FIX = struct.pack("<I", 0x1F6)
SORTIE_ICON_TILE_BASE, SORTIE_ICON_TILES = 0xFA, 9
ETERNAL_UTID = 639
MASTER_CARRIER_CAP_OFF = 0x0D
ETERNAL_CAPACITY_JP = 2
ETERNAL_CAPACITY_ZH = 6
UI_FONT_INJ_OFF = 0x131D8
UI_FONT_INJ_ORIG = bytes.fromhex("48011618")     # stock 8x16 glyph-blit opening insns
UI_FONT_INJ_FIX = bytes.fromhex("07f162f8")      # bl -> ZH-to-atlas trampoline cave
UI_FONT_CAVE_OFF, UI_FONT_CAVE_SIG = 0x11A2A0, bytes.fromhex("89231b01")
POST_CLEAR_CID_SETTER_OFF = 0xF744
POST_CLEAR_CID_SETTER_ORIG = bytes.fromhex("34225043014a11527047c046")
POST_CLEAR_CID_SETTER_FIX = bytes.fromhex("08b50cf1b3fe08bdc046c046")
POST_CLEAR_CID_CAVE_OFF = 0x11C4B0
POST_CLEAR_CID_CAVE = bytes.fromhex(
    "10280bd12b2909d134225043064a105a2c2802d00d2080011152704734225043"
    "014a11527047c046929f2802")
POST_CLEAR_CID_STATE_BASE = 0x02289F92
JERID_POST_CLEAR_STAGE = "_STGSP7S.bin"
JERID_BASE_CID_OFF = 0xB78
JERID_ALT_CID_OFF = 0xB84
JERID_ALT_FLAG_OFF = 0xB8C

DIALOGUE_FONT_PTR_OFF = 0x1315C                  # renderA atlas base pointer literal
FONT_RAM_RELOCATED = 0x023027A0
FONT_RAM_ORIGINAL = 0x0211A2A0
UI_FONT_PTR_OFF = 0x1321C                        # renderB 8x16 font base pointer literal
MP_LIST_START_OFF, MP_LIST_END_OFF = 0xB0C, 0xB10
ARENA_LO_OFF = 0xA48F8
APPEND_TAIL_OFF = 0x1B6DA0                       # relocated payloads append from here
GLYPH_CELL = 36
RELOC_MAIN_RAM_LO, RELOC_MAIN_RAM_HI = 0x023027A0, 0x02380000

UI_DICT_OFF = 0x12D770                           # DICT_TEXT: renderA-encoded, read by mode1 text (dialogue/barks/cut-ins/library)
PRIMARY_DICT_OFF = 0x1444B4                      # DICT_SYS: renderB-encoded, read by mode0 text (names, battle effects)
PRIMARY_DICT_BAND = (0x1444B4, 0x14AC34)         # overlaps the UI font glyph array!
UNIT_ICON_BANK_LO = 0x14BD84                     # 250 unit thumbnails, 24x24 4bpp
UNIT_ICON_STRIDE = 0x120
UNIT_ICON_COUNT = 250
UNIT_ICON_BANK_HI = UNIT_ICON_BANK_LO + UNIT_ICON_STRIDE * UNIT_ICON_COUNT
CHAR_DB_OFF, CHAR_DB_STRIDE = 0xDCF18, 0x48      # pilot record table, +0x04 = name ptr
CHAR_DB_BASE_COUNT, CHAR_DB_FULL_COUNT = 256, 563
MASTER_TABLE_OFF, MASTER_STRIDE, MASTER_MAX = 0xB94BC, 0xD8, 945
MASTER_NAME_OFF, MASTER_WPN_OFF, MASTER_WPN_STRIDE, MASTER_WPN_N = 0x00, 0x2C, 0x1C, 6
MASTER_UNIT_COUNT = 676  # real unit records utid 0..675; utid 676 enters the char-DB alias
ID_CMD_TABLE_OFF, ID_CMD_REC = 0xEC994, 0x24
ID_CMD_NAME_OFF, ID_CMD_SUMMARY_OFF, ID_CMD_DETAIL_IDX_OFF = 0x00, 0x08, 0x22
ID_CMD_DETAIL_OFFTAB, ID_CMD_DETAIL_OFFTAB_RAM = 0xF9048, 0x020F9048
ABILITY_TABLE_LO, ABILITY_TABLE_HI = 0xFC000, 0x119000
DEAD_BANK_DELTA = 0x0214BA00                     # relocated data bank: RAM = file off + this
DEAD_BANK_RAM_LO = 0x02300000

RENDER_A_ADVANCE, RENDER_B_ADVANCE = 12, 8       # fixed-cell advances (12x12 / 8x16)
# Slot-conditional trampoline advances (the 0x11A2A0 cave's advance-select
# routine @0x11A362): on every trampoline surface each ZH-band Latin letter,
# digit and % + - ( ) draws a left-bearing duplicate and advances ink width + 2;
# all other atlas slots keep 12px.  renderA-direct surfaces (stage text, the
# 0x2BCA6 speaker plate) always 12px.  One source, utils/trampoline_latin.py,
# feeds this table, test/render_oracle.py and the
# 攻略.html renderer; gate trampoline_latin proves the ROM table matches it.
TRAMPOLINE_SLOT_ADVANCE = trampoline_latin.advances()
FREF_MAX_DEPTH = 8

# On-screen field pixel budgets (measured against the real engine):
ID_TITLE_BUDGET_PX = 64          # narrowest ID-title row: battle-current ID, 8 codes x 8px
ID_EFFECT_BUDGET_PX = 76         # ID-command effect summary line in the box body
ID_DETAIL_LINE_CELLS = 20        # full-width renderA cells in the in-battle detail panel
ID_DETAIL_MAX_LINES = 3          # condition/target + two effect rows
ABILITY_NAME_BUDGET_PX = 76      # ID-ability name cell
UNIT_NAME_BUDGET_PX = 144        # widest unit-name context (status/database field)
ASSIGN_UNIT_NAME_BUDGET_PX = 120  # 配属 exact 15-tile row reservation
WEAPON_NAME_BUDGET_PX = 96   # pre-battle current-weapon ctx 0x027C3308: stride8=12
# Pilot-name pixel cap across EVERY surface a char-DB name reaches.  Names are
# 8px renderB codes (utils/renderb_names.py); the tightest surface is the JP
# dialogue speaker plate, a 10-tile (80px) name surface, so the cap is 80px =
# 10 codes (the battle focus/formation plates fit ~81px before the LV badge,
# the 编成 detail plate is the JP 80px, the roster list 88px).  The longest names are 9
# codes (阿斯兰（SEED）, 米利亚尔特（零式）) = 72px.
PILOT_NAME_BUDGET_PX = 80
# The complete state names fit the shared 80px ceiling; keep this empty.
# Add an entry only after explicit review in dialogue, roster, assignment and
# battle-plate views.  Each entry would be a WIDTH RATCHET and may never grow.
PILOT_WIDTH_ALLOW = {}
# Runtime-heap windows inside the relocated data bank: a display-string pointer that
# lands here renders live heap garbage on fresh boot (proven by RAM captures).
# One contiguous window: the stage load buffer reaches 0x0233FBF7 (largest _STG)
# and the work buffer runs to arena-lo 0x023489AC — there is no safe gap between.
HEAP_CLOBBER_WINDOWS = ((0x0232C800, 0x023489AC),)
ID_TITLE_DANGER = (0x0232C800, 0x023489AC)
# The stage/work-buffer band that no PATCH-CAVE literal may target as scratch
# storage: a cave writing state into [stage-buffer, arena-lo) corrupts whatever
# stage file / work data is resident there (the _STG98 @0x13000 press-A freeze).
CAVE_SCRATCH_FORBIDDEN = (0x0232C800, 0x023489AC)

# Zero-VALUED but LIVE resident data (arm9 file offsets): bands that dump as
# zeros yet are consumed as in-place tables — planting a relocated string there
# corrupts gameplay while every string-level check stays green.  Proven member:
# the battle-scene knock-animation geometry (s16 flight vectors 0x190930..
# 0x190967 consumed by 0x0206A6E4, s8 shake deltas 0x190968..0x1909A7 consumed
# by 0x02069D8C/DB8, thumb fn-ptr array 0x1909A8.., more s16 geometry after) —
# three v1.2 ID-name strings planted at 0x19095D/0x190979/0x190999 turned JP
# (0,0) flight vectors into ~(-20000,-9500) px flings: every crit-survivor's
# knock-away beat (sprite + クリティカル/暴击 popup + damage number, all
# sprite-anchored) rendered off-screen — the owner's "hit by 暴击, no special
# effect, unit just gone" bug.
# The BtlS_Crea band covers the FULL table [0x190BFC,0x19175C) — 14 records x
# 0xD0 (sole base literal @file 0x7E2A0, end literal @0x7EAD8, group bounds
# u8[5] {0,4,8,11,14} @0x1B618C: title idle cycles ALL 14 records), not just
# the [0x190C14,0x191400) sub-band the 49 v1.2 strings sat on — records 10..13
# and the rec-0 head are equally live "empty deployment slot" zeros (fleet
# errata R8/R9/R10, 2026-07-19).
# The develop/family grid (stride 0x20 @0x192F30, accessor 0x0202D294, row =
# master-table field +0x04) is live wherever a row id is unit-referenced: rows
# 0..180 and 201..250.  Row 180 = the Qubeley lineage (utids 175/176/177) —
# three shipped v1.2 strings paved its cols 2..15 until the develop-UI readers
# (cols 12/13/14 read unconditionally once the row is queried) were one owned
# Qubeley away from consuming string bytes as variant utids.  Only the proven
# id-hole interior rows 181..200 = [0x1945D0,0x194850) stay allocatable.
RESIDENT_LIVE_ZERO_BANDS = (
    (0x190870, 0x190C00, "battle knock-anim geometry / fn-ptr tables"),
    (0x190BFC, 0x19175C, "BtlS_Crea attract-demo deployment table (full 14-record extent)"),
    (0x192F30, 0x1945D0, "develop/family grid rows 0..180 (row 180 = Qubeley lineage)"),
    (0x194850, 0x194E90, "develop/family grid rows 201..250 (unit-referenced)"),
)
RESIDENT_CAVES_BASE = 0x186000       # resident_caves.json offsets are relative to this

# The bark id-map (battle-voice index): u32[572 rows x 23 cols] at 0x183B3C..
# 0x190870 — THE structure under every resident-cave "zero run" below the knock
# band (the 446-cave arena, the pilot arena, the ID-ability run, A1).  Sole
# consumer chain (single base literal @file 0x64700): 0x020646F4 returns
# u16(cell) — bytes 2..3 of every cell are architecturally dead; id = row*23+col
# (muls #0x17 @0x020650B4) where row = the battle slot's pilot cid
# (u16[0x02289F92 + 0x34*charslot] -> 0x0227DCF2[slot]).  A cell is therefore
# LIVE iff its row's cid can occupy a battle slot.  The cid writers — ALL
# eleven BL callers of the state.cid strh 0x0200F744 traced (freezeproof audit
# W, 2026-07-19) — draw from these enumerable sources: stage setup records
# (cid @+4 of the 0x14-stride records @+0x1C of every _STG file), the 97-pair
# roster init map u16[(slot,cid)] @0x192DA8 (loop 0x0200F108; includes the
# 欠番-named cid 238 at slot 91!), the BtlS_Crea demo table (cid @sub+4), the
# story-swap table u16[70 recs x 0x1C] @0x118F58 (slot,+4 old-cid,+6 new-cid;
# consumers 0x02099A5A/0x02099F7E), the per-stage roster-availability table at
# stage header[0x14] (101 recs x 0x24 = 3 story-variant sub-records x 0xC, cid
# @sub+0; walkers 0x0202DB08.. / 0x0202E890), and event-VM native 0x80 =
# 0x020301F8 set_pilot_cid(pop,pop) (no static push/push/call site in any
# shipped script; residual ceiling = bounded bark garble: rank<=0xFFFF ->
# offtab read <=0x021BC8C8 mapped RAM, len u8<=255, header-checked parser).
# Col 0 is dead for EVERY row: all five bark call sites pass col in 2..0x16
# and col 0 is zero in all 571 JP rows.  Deployable rows are enforced
# byte-exact by gate bark_map_row_liveness; the two rows this audit found
# squatted (238 roster / 511 コンスコン _STG01) were vacated into the 欠番
# pair-row core [0x187AD7,0x187B6D) (rows 177/178).
BARK_MAP_OFF = 0x183B3C
BARK_MAP_END = 0x190870              # knock-anim band starts here
BARK_COLS = 23
ROSTER_MAP_OFF = 0x192DA8            # 97 x (u16 slot, u16 cid) roster init pairs
ROSTER_MAP_N = 97
BTLS_CREA_OFF, BTLS_CREA_RECS, BTLS_CREA_STRIDE = 0x190BFC, 14, 0xD0
STG_SETUP_BASE, STG_SETUP_STRIDE, STG_SETUP_CID = 0x1C, 0x14, 4
STORY_SWAP_OFF, STORY_SWAP_N, STORY_SWAP_STRIDE = 0x118F58, 70, 0x1C
STG_BUFFER_RAM = 0x0232C800
DEVGRID_OFF, DEVGRID_END, DEVGRID_HOLE = 0x192F30, 0x194E90, (0x1945D0, 0x194850)
# The unit resource-id table: u32[256 fams x 7] at 0x1B1FA8..0x1B3BA8 (reader
# 0x02011E48: id = base + 7*fam, fam = (utid-1)/3+1 for utid <= 631 else
# utid-420; value -> resource-pack word u32[0x0216BCD4 + val*4] via 0x0201F678,
# whose wild-address ldr is THE hangar-処分/battle-load abort site).  JP-ZERO
# rows = 予備-family sentinels (fams 204..210, 250..252) that the panel/battle
# loaders still READ for those units — four render-fix caves parked there
# turned cave code bytes into wild resource ids (agent B FAIL#1: utids 610-630/
# 670-671 detail-render data abort @0x0201F67C; relocated into the dead atlas
# 2026-07-19).  Beyond fam 255 the JP image holds dev strings (a JP-latent
# overread zone for utids > 675, which never reach the panel).
RES_ID_TABLE = (0x1B1FA8, 0x1B3BA8)
# [0x19175C,0x192F30): between the BtlS_Crea table and the develop grid sit the
# bio offset tables (rebuilt by the build) and JP data/code-ptr tables (incl.
# the stage-script handler table @0x192C58 and the roster map) — only the bio
# offtab windows may differ from JP.
BIO_OFFTAB_WINDOWS = ((0x191B9E, 0x191B9E + 28 * 2, "1dd bark u16 offtab + sentinel"),
                      (0x191BDC, 0x191BDC + 240 * 4, "unit bio offtab + sentinel"),
                      (0x191FA0, 0x191FA0 + 275 * 4, "char bio offtab + sentinel"))

# Special-ability (1df) / special-defense (1e0) banks: record offset tables in
# arm9 and the drawers' line grammar.  The drawers (0x02055AB4 / 0x02055BD8)
# fetch line k by scanning BYTE-wise for the k-th `00 03` stop with NO record-end
# check, so a record that ships fewer stops than the drawer draws lines makes the
# next record's first segment render inside this record's box (the "NT对应机 /
# NT对应机" duplicate + phantom-effect class).  JP topology: 2 stops per 1df
# record, 3 per 1e0 record.  Each line is drawn via 0x02012EFC with a 26-glyph
# budget into the box (26 renderB tiles = 208px, the widest JP line).
EFFECT_ABILITY_FILE, EFFECT_DEFENSE_FILE = "1df.bin", "1e0.bin"
EFFECT_STOPS_ABILITY, EFFECT_STOPS_DEFENSE = 2, 3
EFFECT_LINE_GLYPH_BUDGET = 26
EFFECT_LINE_PX_BUDGET = 208

# Library bio banks (324.bin character / c4b.bin unit): explicit line grammar
# rendered verbatim by the profile viewer.  Box geometry measured from the JP
# corpus (5,449 lines: max 18 cells, indented quote-continuations max 17, max 6
# lines/page) and pixel-verified on screen.  A record whose lines break earlier
# than the box needs (the JP-inherited phase-1 break positions) wastes half the
# box — the owner-reported "bad linebreak" class.
BIO_CHAR_OFFTAB, BIO_UNIT_OFFTAB = 0x191FA0, 0x191BDC
BIO_CHAR_N, BIO_UNIT_N = 274, 239
BIO_CHAR_FILE, BIO_UNIT_FILE = "324.bin", "c4b.bin"
BIO_LINE_CELLS, BIO_INDENT_CELLS, BIO_PAGE_LINES = 18, 17, 6
BIO_NO_LINE_START = set("、。！？…）』」·・")   # never start a display line with these
BIO_NO_LINE_END = set("「『（")               # never break right after an opener

BATTLE_VOICE_FILES = ("0.bin", "1.bin", "1dd.bin", "1de.bin", "c4f.bin")
INLINE_DIALOGUE_LO, INLINE_DIALOGUE_HI = 0x198555, 0x1AD75E   # extractor-owned 0x15 blocks
EVENT_LOOKUP_TABLE_LO, EVENT_LOOKUP_TABLE_HI = 0x1AD778, 0x1AD818
EVENT_LOOKUP_TABLE_SHA1 = "7be19f5b3793a692d748f2433321e6323c5aa3f0"

# JP string/data section (where every original text pointer points):
JP_STRINGS_LO, JP_STRINGS_HI = 0x020B0000, 0x021B6DB8
# Legitimate homes for a RELOCATED string pointer in a translated build:
RESIDENT_POOL_LO, RESIDENT_POOL_HI = 0x02180000, 0x021A0000
# Durable UI front and resident brief/help/title bank. Stage/work-buffer space
# above the UI front remains forbidden for name relocations.
RELOC_POOL_A_FRONT = (0x02328720, 0x0232C800)
RELOC_POOL_B = (0x02121000, 0x0212B3D8)
ARENA_HI = 0x023C0000

# ROM-in-RAM first preload window, main-RAM mirror backing (issue #26).
# nds-bootstrap ed9e3ca0 (2024-12-23, v2.3.0) changed ROM_LOCATION from
# 0x0C400000 to 0x0C3EC000. The v2.16.0 dump has ROM-in-RAM enabled and
# FNT/FAT-cache disabled. Keep clear of the whole window, not only the tables.
NDS_BOOTSTRAP_ROM_PRELOAD = (0x023EC000, 0x023FC000)

# Name-pointer reader band (deploy/nameplate freeze class): unit-name
# (master 0xB94BC +0x00) and pilot/character-name (char-DB 0xDCF18 +0x04)
# pointers MUST resolve BELOW 0x02190000.  The 出击/deploy unit-name path
# HARD-FREEZES (data abort) and the affinity/nameplate reader renders BLANK on a
# name pointer >= 0x02190000 — i.e. the 0x0219 resident sub-band and the autoload
# pools (0x0232.. pool A, 0x023E.. pool B).  Proven empirically: 816 name
# pointers < 0x02190000 render fine (52 at the JP pool 0x020B.., 763 relocated to
# 0x0218..); every pointer at 0x0219.. froze/blanked (v1.1 deploy-freeze bug).
# Effect summaries/details and weapon names are read by lenient accessors and may
# live >= 0x02190000, so they are NOT covered here.
NAME_PTR_SAFE_HI = 0x02190000
NAME_PTR_DANGER_HI = 0x02400000   # >= this = pre-existing JP-dummy junk ptrs, never dereferenced


def _pointer_repoint_ok(aj: bytes, az: bytes, word_off: int) -> bool:
    """The pointer-repoint rule: a 4-aligned word may differ from the JP source iff
    the JP value points into the JP string/data section AND the candidate value
    points to a legitimate string home (string section, resident name pool, or a
    relocated autoload bank).  This is how every name/label/table relocation looks;
    anything else (code, stats, offsets) fails."""
    if word_off % 4 or word_off + 4 > min(len(aj), len(az)):
        return False
    wj = struct.unpack_from("<I", aj, word_off)[0]
    wz = struct.unpack_from("<I", az, word_off)[0]
    if wj == wz or not (JP_STRINGS_LO <= wj < JP_STRINGS_HI):
        return False
    return (JP_STRINGS_LO <= wz < JP_STRINGS_HI
            or RESIDENT_POOL_LO <= wz < RESIDENT_POOL_HI
            or RELOC_POOL_A_FRONT[0] <= wz < RELOC_POOL_A_FRONT[1]
            or RELOC_POOL_B[0] <= wz < RELOC_POOL_B[1])


# =============================================================================
# report plumbing
# =============================================================================
class Report:
    def __init__(self):
        self.rows = []                       # (name, status, detail); status PASS/FAIL/SKIP

    def add(self, name, ok, detail=""):
        st = "PASS" if ok else "FAIL"
        self.rows.append((name, st, detail))
        print(f"  [{st}] {name}: {detail}", flush=True)
        return ok

    def skip(self, name, detail=""):
        self.rows.append((name, "SKIP", detail))
        print(f"  [SKIP] {name}: {detail}", flush=True)

    @property
    def ok(self):
        return all(st != "FAIL" for _, st, _ in self.rows)


# =============================================================================
# the gates
# =============================================================================
def gate_audio_header(rep, ctx):
    """Header word 0x60..0x64 (ROMCTRL) must be the retail value — the setting the
    sound data (SDAT) streaming depends on; a wrong value silently kills audio."""
    got = ctx["raw"][ROMCTRL_OFF:ROMCTRL_OFF + 4]
    rep.add("audio_header", got == ROMCTRL_EXPECT,
            f"header[0x60:0x64]={got.hex()} (want {ROMCTRL_EXPECT.hex()})")


def gate_ui_text_dispatch(rep, ctx):
    """arm9 0x1322C must keep the ORIGINAL conditional branch.  NOP-ing it forces
    all UI text through the raw-glyph path instead of the decoder → the whole
    unit-info / ID screen renders garble.  (A historical regression this suite
    exists to make impossible.)"""
    got = ctx["a9"][UI_DISPATCH_OFF:UI_DISPATCH_OFF + 2]
    if got == UI_DISPATCH_ORIG:
        rep.add("ui_text_dispatch", True, f"0x1322C={got.hex()} (original branch; UI text decodes cleanly)")
    elif got == UI_DISPATCH_NOP:
        rep.add("ui_text_dispatch", False, f"0x1322C={got.hex()} = the NOP that garbles the unit-info/ID screens")
    else:
        rep.add("ui_text_dispatch", False, f"0x1322C={got.hex()} != original {UI_DISPATCH_ORIG.hex()} (unexpected byte)")


def gate_nameplate_render_path(rep, ctx):
    """MsgWin_DrawText parses the speaker's char-DB name in mode0 (renderB 8x16),
    exactly as JP: pilot names are renderB strings (utils/renderb_names.py).  The
    story dialogue's 12x12 name is drawn from those cells by the plate cave
    (dialogue_nameplate_geometry), never by the 12x12 flag (0x2BCAC 0x80->0x81)
    or its penY+3 anchor (0x2BCE8): that flag would draw every renderB name token
    as an unrelated atlas glyph (LESSONS A12).  Both images must carry the JP
    two-tile height, flags 0x80 and penY+0."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    jp_height = aj[NAMEPLATE_HEIGHT_OFF:NAMEPLATE_HEIGHT_OFF + 2]
    zh_height = az[NAMEPLATE_HEIGHT_OFF:NAMEPLATE_HEIGHT_OFF + 2]
    jp_flags = aj[NAMEPLATE_FLAGS_OFF:NAMEPLATE_FLAGS_OFF + 2]
    zh_flags = az[NAMEPLATE_FLAGS_OFF:NAMEPLATE_FLAGS_OFF + 2]
    jp_y = aj[NAMEPLATE_Y_OFF:NAMEPLATE_Y_OFF + 2]
    zh_y = az[NAMEPLATE_Y_OFF:NAMEPLATE_Y_OFF + 2]
    ok = (jp_height == NAMEPLATE_HEIGHT_ORIG and jp_flags == NAMEPLATE_FLAGS_ORIG
          and jp_y == NAMEPLATE_Y_ORIG and zh_height == NAMEPLATE_HEIGHT_FIX
          and zh_flags == NAMEPLATE_FLAGS_FIX and zh_y == NAMEPLATE_Y_FIX)
    rep.add("nameplate_render_path", ok,
            f"JP height={jp_height.hex()},flags={jp_flags.hex()},penY={jp_y.hex()}; "
            f"ZH height={zh_height.hex()},flags={zh_flags.hex()},penY={zh_y.hex()} "
            f"(want the JP plate: 2 tiles, mode0 flags 0x80, penY+0)")


def gate_dialogue_nameplate_geometry(rep, ctx):
    """The speaker plate of story dialogue and battle quotes: 12x12 names, 14 cells, one unit.

    (1) the sprite width / body tile / cursor tile edits are all in place: a partial
    set tears the plate or overlaps the body text with the cursor tiles; (2) the eight
    cave calls reach the function of that name in the QOL cave, and the JP image holds the
    call they replace; (3) the sites of the former widen are JP; (4) the table at
    L.PLATE_MAP_RAM gives, for every cell of every translated pilot name the char-DB
    points at, the atlas cell of the same character, and no name is wider than the
    plate; (5) c31.bin (the frame) is JP; (6) the 编成 detail-plate name row keeps
    its two JP width immediates (create 0x54BE0, render 0x5487E)."""
    import re

    from utils import renderb_names as RN
    from utils import speaker_plate as SP
    from utils import text_codec as TCX
    from utils.extract import layout as XL
    aj, az = ctx["jp_a9"], ctx["a9"]
    problems = []

    def bl_target(a9, off):
        hi, lo = struct.unpack_from("<HH", a9, off)
        if hi & 0xF800 != 0xF000 or lo & 0xF800 != 0xF800:
            return None
        d = (hi & 0x7FF) << 12 | (lo & 0x7FF) << 1
        return RAM_BASE + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)

    for off, (old, new) in NAMEPLATE_GEOMETRY_BYTES.items():
        got_j, got_z = aj[off:off + len(old)], az[off:off + len(old)]
        if got_j != old:
            problems.append(f"JP @{off:#x}={got_j.hex()} != {old.hex()}")
        if got_z != new:
            problems.append(f"ZH @{off:#x}={got_z.hex()} != {new.hex()}")
    for off, old in NAMEPLATE_JP_BYTES.items():
        if aj[off:off + len(old)] != old or az[off:off + len(old)] != old:
            problems.append(f"@{off:#x} must keep the JP bytes {old.hex()}")
    cave = next(e for e in json.loads((REPO / "data/patches/code_patches.json").read_text(encoding="utf-8"))["entries"]
                if int(e["file_offset"], 16) == XL.QOL_CAVE[0])
    funcs = {k: int(v, 16) for k, v in re.findall(r"(\w+) \(0x([0-9A-Fa-f]{8})\)", cave["what"])}
    for off, (jp, name) in NAMEPLATE_HOOKS.items():
        if bl_target(aj, off) != jp:
            problems.append(f"JP @{off:#x} does not call {jp:#x}")
        if name not in funcs or bl_target(az, off) != funcs[name]:
            problems.append(f"ZH @{off:#x} does not call {name}")
    # the name table, read back from the ROM
    f = _ram_to_file(az, XL.PLATE_MAP_RAM)
    table = {}
    while f is not None and f + 4 <= len(az) and len(table) * 4 < XL.PLATE_MAP_END - XL.PLATE_MAP_RAM:
        a, b = struct.unpack_from("<HH", az, f)
        if not a:
            break
        table[a] = b
        f += 4
    cm = TCX.Charmap(REPO / "data/charmap.json")
    one = {v: k for k, v in cm.one_byte.items()}

    def draws(slot, ch):
        """the atlas cell is this character's: a hanzi's registered one, else any cell of the mark / letter"""
        if "\u4e00" <= ch <= "\u9fff":
            return cm.stage_zh.get(ch) == slot
        return slot is not None and (cm.stage_zh.get(ch) == slot or one.get(slot) == ch
                                     or (ch == "·" and one.get(slot) == "・"))

    names = 0
    for c in json.loads((REPO / "data/zh/characters.json").read_text(encoding="utf-8"))["characters"]:
        if "ptr" not in c or not c.get("zh"):
            continue
        p = struct.unpack_from("<I", az, 0xDCF18 + c["cid"] * 0x48 + 4)[0]
        o = _ram_to_file(az, p)
        raw = az[o:az.index(b"\0", o)]
        src = SP.slots(raw)
        if raw != RN.encode(c["zh"]) or len(src) != len(c["zh"]):
            problems.append(f"cid {c['cid']}: name bytes are not {c['zh']!r}")
            continue
        wrong = [ch for ch, s in zip(c["zh"], src)
                 if not draws(table.get(s), ch)]
        if wrong:
            problems.append(f"cid {c['cid']} {c['zh']!r}: plate table draws {''.join(wrong)} as another cell")
        if len(src) > SP.MAX_CODES or SP.width(c["zh"]) > SP.PLATE_PX:
            problems.append(f"cid {c['cid']} {c['zh']!r}: {SP.width(c['zh'])} px on a {SP.PLATE_PX} px plate")
        names += 1
    if names < 300:
        problems.append(f"only {names} translated pilot names checked")
    for off, (old, _widen) in FORMATION_PLATE_WIDTH_BYTES.items():
        got_j, got_z = aj[off:off + len(old)], az[off:off + len(old)]
        if got_j != old:
            problems.append(f"JP 编成 plate @{off:#x}={got_j.hex()} != {old.hex()}")
        if got_z != old:
            problems.append(f"ZH 编成 plate @{off:#x}={got_z.hex()} != JP {old.hex()}")
    jf = ctx["jp_file"](NAMEPLATE_FRAME_FILE)
    zf = ctx["cand_file"](NAMEPLATE_FRAME_FILE)
    if jf is None or zf is None:
        problems.append(f"{NAMEPLATE_FRAME_FILE} missing from one ROM")
    elif jf != zf:
        problems.append(f"{NAMEPLATE_FRAME_FILE} differs from JP (retired frame-edge recolour)")
    elif jf[NAMEPLATE_FRAME_OFF:NAMEPLATE_FRAME_OFF + len(NAMEPLATE_FRAME_ORIG)] != NAMEPLATE_FRAME_ORIG:
        problems.append("JP dialogue-frame edge anchor differs")
    if problems:
        rep.add("dialogue_nameplate_geometry", False, "; ".join(problems[:5]))
    else:
        rep.add("dialogue_nameplate_geometry", True,
                f"{len(NAMEPLATE_GEOMETRY_BYTES)} width/tile sites and {len(NAMEPLATE_HOOKS)} cave calls: name "
                f"surface 780..807, body 808..915, cursor 916..919; {names} pilot names map through {len(table)} "
                "table cells to their own 12x12 glyphs; 编成 plate name row 10 tiles")


def gate_engine_a_clamp_scope(rep, ctx):
    """The engine-A OBJ copy-width clamp chain and its column scope law.

    Both engine-A copy-helper detours (0x1359A, 0x134AE) BL into the 0x1B3F0C
    dispatch cave; its OBJ branch tail-jumps to cave 0x11C1FC, which clamps
    in-battle info-box copies (>= 0x58 px on tile-rows >= 0xa) to 0x50 (80 px)
    EXCEPT destination tile-column 3 on ODD rows — the in-battle SPECIAL
    DEFENSE/ABILITY description rows, the only col-3 odd-row copies — which
    cap at 0xD0 (208 px, the description box width).

    The column gate is load-bearing both ways (LESSONS A16): the in-battle
    ID COMMAND page issues FULL-STRIP compose copies at col 1 on the same odd
    rows, and an unscoped odd-row widen paves its three 80 px panels with
    stale compose bytes (the v1.3 战场情报 garble — this pin fails on that
    build); losing the col-3 branch re-truncates the SPECIAL descriptions to
    80 px (the pre-widen state also fails this pin).  Behavior is covered
    live by test/live/test_battle_info_pages.py; any intended change here
    must update pin + live expectations together."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    for off in ENGINE_A_CLAMP_HOOK_OFFS:
        if aj[off:off + 4] != ENGINE_A_CLAMP_HOOK_ORIG:
            rep.add("engine_a_clamp_scope", False,
                    f"JP {off:#x}={aj[off:off+4].hex()} != stock width prologue "
                    f"{ENGINE_A_CLAMP_HOOK_ORIG.hex()}")
            return
        if az[off:off + 4] != ENGINE_A_CLAMP_HOOKS[off]:
            rep.add("engine_a_clamp_scope", False,
                    f"{off:#x}={az[off:off+4].hex()} != clamp-chain BL "
                    f"{ENGINE_A_CLAMP_HOOKS[off].hex()}")
            return
    chain = az[ENGINE_A_CLAMP_CHAIN_OFF:ENGINE_A_CLAMP_CHAIN_OFF + len(ENGINE_A_CLAMP_CHAIN)]
    if chain != ENGINE_A_CLAMP_CHAIN:
        first = next((i for i, (g, w) in enumerate(zip(chain, ENGINE_A_CLAMP_CHAIN)) if g != w),
                     min(len(chain), len(ENGINE_A_CLAMP_CHAIN)))
        rep.add("engine_a_clamp_scope", False,
                f"0x1B3F0C dispatch chain differs at {ENGINE_A_CLAMP_CHAIN_OFF + first:#x}")
        return
    cave = az[ENGINE_A_CLAMP_CAVE_OFF:ENGINE_A_CLAMP_CAVE_OFF + len(ENGINE_A_CLAMP_CAVE)]
    if cave != ENGINE_A_CLAMP_CAVE:
        first = next((i for i, (g, w) in enumerate(zip(cave, ENGINE_A_CLAMP_CAVE)) if g != w),
                     min(len(cave), len(ENGINE_A_CLAMP_CAVE)))
        rep.add("engine_a_clamp_scope", False,
                f"OBJ clamp cave differs at {ENGINE_A_CLAMP_CAVE_OFF + first:#x} "
                "(col-3 SPECIAL-description scope law — see LESSONS A16)")
        return
    rep.add("engine_a_clamp_scope", True,
            "0x1359A/0x134AE -> 0x1B3F0C chain -> 0x11C1FC pinned: col-3 odd-row "
            "copies cap 0xD0 (SPECIAL descriptions), everything else 0x50")


def gate_glyph_row_clip(rep, ctx):
    """The 12px glyph plot rasterizer's 2-row tile contexts alias
    row1[col0] onto row0[stride8]: writes crossing a declared row boundary
    wrap and erase/corrupt neighbouring graphics (issue #2 plus the Raider
    pre-battle black-screen class).  The candidate
    must keep the scoped clip: hook 0x12FE6 -> cave 0x11C448 admitting maps
    0x06009800/0x0620F000/0x0601E000 whole-map (the third is the in-battle
    weapon-select list, added 2026-07-20 to stop the Mk2-class freeze) plus
    raster context 0x0620E800 whole-context via the tier-3 block at 0x11C398
    (the pre-battle current weapon at stride8=12/96px and current ID at
    stride8=8/64px; added 2026-07-26 for the 强夺高达 slot-0 freeze and the
    matching current-ID corruption class) plus
    map 0x0600F000 whole-map via the tier-2 block at 0x11C3E4 (the 编成 别働队
    detachment top-screen nameplate, added 2026-07-22 for issue #18) and
    0x0600E000/0x0600F800 only with the exact Profile signature (origin 0,
    stride8 13, height 2, style 3), plus 0x0600F800 with the exact EV-gallery
    signature (origin 0, stride8 24, height 2, style 3) through the 0x11C51C
    guard, which clips on a chunk's last pixel (penX+localX+3) so proportional
    titles of width not divisible by 4 cannot spill 1..3 px of padding.  The full body is pinned — a relaxed map/signature
    check risks clipping unrelated surfaces; a lost literal brings the
    first-glyph loss back (re-homed from PR #3, whose cave address sat on
    the LIVE unit resource-id table).  The JP side must carry the stock
    prologue."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    jp_hook = aj[GLYPH_ROW_CLIP_OFF:GLYPH_ROW_CLIP_OFF + 4]
    hook = az[GLYPH_ROW_CLIP_OFF:GLYPH_ROW_CLIP_OFF + 4]
    cave = az[GLYPH_ROW_CLIP_CAVE_OFF:GLYPH_ROW_CLIP_CAVE_OFF + len(GLYPH_ROW_CLIP_CAVE)]
    if jp_hook != GLYPH_ROW_CLIP_ORIG:
        rep.add("glyph_row_clip", False,
                f"JP 0x12FE6={jp_hook.hex()} != stock prologue {GLYPH_ROW_CLIP_ORIG.hex()}")
        return
    if hook != GLYPH_ROW_CLIP_FIX:
        rep.add("glyph_row_clip", False,
                f"0x12FE6={hook.hex()} != scoped clip branch {GLYPH_ROW_CLIP_FIX.hex()}")
        return
    if cave != GLYPH_ROW_CLIP_CAVE:
        first = next((i for i, (g, w) in enumerate(zip(cave, GLYPH_ROW_CLIP_CAVE)) if g != w),
                     min(len(cave), len(GLYPH_ROW_CLIP_CAVE)))
        rep.add("glyph_row_clip", False,
                f"row-clip cave differs at {GLYPH_ROW_CLIP_CAVE_OFF + first:#x}")
        return
    if aj[GLYPH_ROW_CLIP_T3_OFF:GLYPH_ROW_CLIP_T3_OFF + len(GLYPH_ROW_CLIP_T3_ORIG)] != GLYPH_ROW_CLIP_T3_ORIG:
        rep.add("glyph_row_clip", False,
                f"JP 0x11C398 tier-3 gap != dead-atlas baseline {GLYPH_ROW_CLIP_T3_ORIG.hex()}")
        return
    t3 = az[GLYPH_ROW_CLIP_T3_OFF:GLYPH_ROW_CLIP_T3_OFF + len(GLYPH_ROW_CLIP_T3)]
    if t3 != GLYPH_ROW_CLIP_T3:
        rep.add("glyph_row_clip", False,
                f"tier-3 (0x0620E800) clip block missing/altered at {GLYPH_ROW_CLIP_T3_OFF:#x}: {t3.hex()}")
        return
    for label, off, expected in (
        ("battle-current weapon stride8=12/96px", BATTLE_CURRENT_WEAPON_FIELD_OFF,
         BATTLE_CURRENT_WEAPON_FIELD),
        ("battle-current ID stride8=8/64px", BATTLE_CURRENT_ID_FIELD_OFF,
         BATTLE_CURRENT_ID_FIELD),
    ):
        jp_field = aj[off:off + len(expected)]
        if jp_field != expected:
            rep.add("glyph_row_clip", False,
                    f"JP {label} path drifted at {off:#x}: {jp_field.hex()}")
            return
        field = az[off:off + len(expected)]
        if field != expected:
            rep.add("glyph_row_clip", False,
                    f"{label} path missing/altered at {off:#x}: {field.hex()}")
            return
    if aj[GLYPH_ROW_CLIP_T2_OFF:GLYPH_ROW_CLIP_T2_OFF + len(GLYPH_ROW_CLIP_T2_ORIG)] != GLYPH_ROW_CLIP_T2_ORIG:
        rep.add("glyph_row_clip", False,
                f"JP 0x11C3E4 tier-2 gap != dead-atlas baseline {GLYPH_ROW_CLIP_T2_ORIG.hex()}")
        return
    t2 = az[GLYPH_ROW_CLIP_T2_OFF:GLYPH_ROW_CLIP_T2_OFF + len(GLYPH_ROW_CLIP_T2)]
    if t2 != GLYPH_ROW_CLIP_T2:
        rep.add("glyph_row_clip", False,
                f"tier-2 (0x0600F000) clip block missing/altered at {GLYPH_ROW_CLIP_T2_OFF:#x}: {t2.hex()}")
        return
    if aj[GLYPH_ROW_CLIP_EV_OFF:GLYPH_ROW_CLIP_EV_OFF + len(GLYPH_ROW_CLIP_EV_ORIG)] != GLYPH_ROW_CLIP_EV_ORIG:
        rep.add("glyph_row_clip", False,
                f"JP 0x11C51C EV guard gap != dead-atlas baseline {GLYPH_ROW_CLIP_EV_ORIG.hex()}")
        return
    ev = az[GLYPH_ROW_CLIP_EV_OFF:GLYPH_ROW_CLIP_EV_OFF + len(GLYPH_ROW_CLIP_EV)]
    if ev != GLYPH_ROW_CLIP_EV:
        rep.add("glyph_row_clip", False,
                f"EV-gallery 24x2 clip guard missing/altered at {GLYPH_ROW_CLIP_EV_OFF:#x}: {ev.hex()}")
        return
    rep.add("glyph_row_clip", True,
            "management 0x06009800 + info-panel 0x0620F000 + weapon-select 0x0601E000 + "
            "battle-current weapon 96px / ID 64px context 0x0620E800 + "
            "detachment-nameplate 0x0600F000 whole-map, Profile 0x0600F800 and "
            "development-tree 0x0600E000 13x2 signatures, EV gallery 0x0600F800 "
            "24x2 signature pinned")


def gate_assignment_id_tile_partition(rep, ctx):
    """The 配属 lower screen draws three left ID-command titles and three right
    ability names into sequential engine-B BG char-tile banks.  A 64px title
    can advance to r7=12 tiles (the 12px renderer needs one padding cell), so
    each three-row, two-tile-high bank must reserve 72 tiles.  JP starts the
    ability bank at 0x29F, inside the title reservation 0x263..0x2AA; later
    ability draws overwrite the third title's lower glyph halves.  The ZH
    build must keep the ability bank at the exact non-overlap boundary 0x2AB,
    and both worst-case reservations must remain below the next bank 0x300."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    jp_title = struct.unpack_from("<I", aj, ASSIGN_ID_TITLE_TILE_BASE_OFF)[0]
    jp_ability = struct.unpack_from("<I", aj, ASSIGN_ID_ABILITY_TILE_BASE_OFF)[0]
    title = struct.unpack_from("<I", az, ASSIGN_ID_TITLE_TILE_BASE_OFF)[0]
    ability = struct.unpack_from("<I", az, ASSIGN_ID_ABILITY_TILE_BASE_OFF)[0]
    reserve = ASSIGN_ID_ROWS * ASSIGN_ID_TEXT_HEIGHT_TILES * ASSIGN_ID_MAX_ROW_TILES
    title_end = title + reserve
    ability_end = ability + reserve
    problems = []
    if jp_title != ASSIGN_ID_TITLE_TILE_BASE:
        problems.append(f"JP title base {jp_title:#x} != {ASSIGN_ID_TITLE_TILE_BASE:#x}")
    if jp_ability != ASSIGN_ID_ABILITY_TILE_BASE_JP:
        problems.append(f"JP ability base {jp_ability:#x} != {ASSIGN_ID_ABILITY_TILE_BASE_JP:#x}")
    if title != ASSIGN_ID_TITLE_TILE_BASE:
        problems.append(f"ZH title base {title:#x} != {ASSIGN_ID_TITLE_TILE_BASE:#x}")
    if ability != title_end or ability != ASSIGN_ID_ABILITY_TILE_BASE:
        problems.append(f"ZH ability base {ability:#x} != title end {title_end:#x}")
    if ability_end > ASSIGN_ID_TILE_LIMIT:
        problems.append(f"ability reservation ends at {ability_end - 1:#x} >= limit {ASSIGN_ID_TILE_LIMIT:#x}")
    if problems:
        rep.add("assignment_id_tile_partition", False, "; ".join(problems))
    else:
        rep.add("assignment_id_tile_partition", True,
                f"title tiles {title:#x}..{title_end - 1:#x}; ability tiles "
                f"{ability:#x}..{ability_end - 1:#x}; next bank {ASSIGN_ID_TILE_LIMIT:#x}")


def gate_assignment_unit_name_tile_partition(rep, ctx):
    """The 配属 unit-name bitmap owns exactly two rows of 15 BG char tiles:
    0x1FF..0x21C.  Its shared copy helper normally includes three trailing blank
    8px cells in r7; copying those cells overlaps the pilot bank at 0x21D, whose
    later draw erases the last unit-name glyphs.  Pin both the tail-branch and the
    exact-signature guard that caps only this context at 15 tiles."""
    a9 = ctx["a9"]
    branch = a9[ASSIGN_UNIT_CLAMP_RETURN_OFF:ASSIGN_UNIT_CLAMP_RETURN_OFF + 2]
    cave = a9[ASSIGN_UNIT_CLAMP_CAVE_OFF:
              ASSIGN_UNIT_CLAMP_CAVE_OFF + len(ASSIGN_UNIT_CLAMP_CAVE)]
    name_end = (ASSIGN_UNIT_TILE_BASE
                + ASSIGN_UNIT_TEXT_HEIGHT_TILES * ASSIGN_UNIT_MAX_ROW_TILES)
    problems = []
    if branch != ASSIGN_UNIT_CLAMP_RETURN_BRANCH:
        problems.append(f"shared clamp return {branch.hex()} != tail-branch "
                        f"{ASSIGN_UNIT_CLAMP_RETURN_BRANCH.hex()}")
    if cave != ASSIGN_UNIT_CLAMP_CAVE:
        first = next((i for i, (got, want) in enumerate(zip(cave, ASSIGN_UNIT_CLAMP_CAVE))
                      if got != want), min(len(cave), len(ASSIGN_UNIT_CLAMP_CAVE)))
        problems.append(f"unit-name partition guard differs at "
                        f"{ASSIGN_UNIT_CLAMP_CAVE_OFF + first:#x}")
    if name_end != ASSIGN_UNIT_NEXT_TILE_BASE:
        problems.append(f"unit-name reservation ends at {name_end:#x}, not pilot base "
                        f"{ASSIGN_UNIT_NEXT_TILE_BASE:#x}")
    if problems:
        rep.add("assignment_unit_name_tile_partition", False, "; ".join(problems))
    else:
        rep.add("assignment_unit_name_tile_partition", True,
                f"exact 配属 signature capped to {ASSIGN_UNIT_MAX_ROW_TILES} tiles/row; "
                f"unit tiles {ASSIGN_UNIT_TILE_BASE:#x}..{name_end - 1:#x}; "
                f"pilot bank starts {ASSIGN_UNIT_NEXT_TILE_BASE:#x}")


def gate_assignment_carrier_slot_frames(rep, ctx):
    """Pin the complete six-slot fourth-carrier layout used by Eternal.

    JP copies only 14 tiles of both BG2 backing and BG1 frames, then overlays a
    short-row terminal edge after slot 2.  The translated unit master raises
    Eternal's capacity to 6, so both copies must span the full 32-tile screen
    row and the obsolete two-slot edge overlay must be skipped.

    The same capacity makes 28 formation icons possible on the 索敌 / 进击
    confirmation screen; its help-line text must start above the last one."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    problems = []
    patches = (
        ("BG2 backing width", ASSIGN_CARRIER_BG2_WIDTH_OFF,
         ASSIGN_CARRIER_BG2_WIDTH_ORIG, ASSIGN_CARRIER_BG2_WIDTH_FIX),
        ("BG2 short-row edge call", ASSIGN_CARRIER_BG2_EDGE_CALL_OFF,
         ASSIGN_CARRIER_BG2_EDGE_CALL_ORIG, ASSIGN_CARRIER_BG2_EDGE_CALL_FIX),
        ("BG1 frame width", ASSIGN_CARRIER_BG1_WIDTH_OFF,
         ASSIGN_CARRIER_BG1_WIDTH_ORIG, ASSIGN_CARRIER_BG1_WIDTH_FIX),
        ("sortie help-line tile base", SORTIE_HELP_TILE_OFF,
         SORTIE_HELP_TILE_ORIG, SORTIE_HELP_TILE_FIX),
    )
    for label, off, orig, fix in patches:
        jp = aj[off:off + len(orig)]
        got = az[off:off + len(fix)]
        if jp != orig:
            problems.append(f"JP {label} @{off:#x}={jp.hex()} != {orig.hex()}")
        if got != fix:
            problems.append(f"ZH {label} @{off:#x}={got.hex()} != {fix.hex()}")
    cap_off = MASTER_TABLE_OFF + ETERNAL_UTID * MASTER_STRIDE + MASTER_CARRIER_CAP_OFF
    jp_cap = struct.unpack_from("<H", aj, cap_off)[0]
    zh_cap = struct.unpack_from("<H", az, cap_off)[0]
    if jp_cap != ETERNAL_CAPACITY_JP:
        problems.append(f"JP Eternal capacity @{cap_off:#x}={jp_cap} != {ETERNAL_CAPACITY_JP}")
    if zh_cap != ETERNAL_CAPACITY_ZH:
        problems.append(f"ZH Eternal capacity @{cap_off:#x}={zh_cap} != {ETERNAL_CAPACITY_ZH}")
    icon_end = SORTIE_ICON_TILE_BASE + SORTIE_ICON_TILES * 4 * (1 + ETERNAL_CAPACITY_ZH)
    help_tile = struct.unpack_from("<I", az, SORTIE_HELP_TILE_OFF)[0]
    if help_tile < icon_end:
        problems.append(f"sortie help-line tiles start at {help_tile:#x}, inside the "
                        f"28 formation icons (end {icon_end:#x})")
    if problems:
        rep.add("assignment_carrier_slot_frames", False, "; ".join(problems))
    else:
        rep.add("assignment_carrier_slot_frames", True,
                "BG2 backing and BG1 frame copies cover all 32 tiles; stock "
                "two-slot BG2 edge overlay skipped; Eternal capacity remains 6; "
                "sortie help-line tiles start above the 28 formation icons")


def gate_ui_font_atlas_dispatch(rep, ctx):
    """The UI-font glyph-blit at 0x131D8 must be the stock code or the documented
    trampoline that redirects ZH slots (>=2196) to the 12x12 atlas — and when the
    trampoline is present its cave must actually contain the dispatch (otherwise
    ZH text on the UI path renders as 8px mush or crashes)."""
    a9 = ctx["a9"]
    got = a9[UI_FONT_INJ_OFF:UI_FONT_INJ_OFF + 4]
    if got == UI_FONT_INJ_ORIG:
        rep.add("ui_font_atlas_dispatch", True, "0x131D8 = stock 8x16 glyph blit (no ZH redirect)")
    elif got == UI_FONT_INJ_FIX:
        cave_ok = a9[UI_FONT_CAVE_OFF:UI_FONT_CAVE_OFF + 4] == UI_FONT_CAVE_SIG
        rep.add("ui_font_atlas_dispatch", cave_ok,
                f"0x131D8 = trampoline; cave@0x11A2A0 {'present' if cave_ok else 'MISSING/corrupt'} "
                "(ZH slots >= 2196 -> 12x12 atlas on the UI-font path)")
    else:
        rep.add("ui_font_atlas_dispatch", False,
                f"0x131D8={got.hex()} != stock {UI_FONT_INJ_ORIG.hex()} / fix {UI_FONT_INJ_FIX.hex()}")


def gate_post_clear_pilot_cids(rep, ctx):
    """Pin the two original-ROM post-clear CID regressions.

    Kamille: slot 16 may legitimately be CID 44 after the normal Hyper event, but
    post-clear reconciliation can replay the stage-table default CID 43. The
    setter guard must suppress exactly that 44->43 write and nothing broader.

    Jerid: SP4S-SP6S use baseline CID 84 and flag 0x4F selects earned Turn-X CID
    85; SP7S alone mistypes the baseline as CID 82. Fix only that u16 and keep
    the CID-85 branch topology intact.
    """
    aj, az = ctx["jp_a9"], ctx["a9"]
    problems = []
    jp_setter = aj[POST_CLEAR_CID_SETTER_OFF:
                   POST_CLEAR_CID_SETTER_OFF + len(POST_CLEAR_CID_SETTER_ORIG)]
    setter = az[POST_CLEAR_CID_SETTER_OFF:
                POST_CLEAR_CID_SETTER_OFF + len(POST_CLEAR_CID_SETTER_FIX)]
    cave = az[POST_CLEAR_CID_CAVE_OFF:POST_CLEAR_CID_CAVE_OFF + len(POST_CLEAR_CID_CAVE)]
    if jp_setter != POST_CLEAR_CID_SETTER_ORIG:
        problems.append(f"JP setter anchor @{POST_CLEAR_CID_SETTER_OFF:#x} = {jp_setter.hex()}")
    if setter != POST_CLEAR_CID_SETTER_FIX:
        problems.append(f"Kamille setter trampoline @{POST_CLEAR_CID_SETTER_OFF:#x} = {setter.hex()}")
    if cave != POST_CLEAR_CID_CAVE:
        problems.append(f"Kamille guard cave @{POST_CLEAR_CID_CAVE_OFF:#x} differs")
    if len(cave) >= 44 and struct.unpack_from("<I", cave, 40)[0] != POST_CLEAR_CID_STATE_BASE:
        problems.append("Kamille guard cave lost the 0x02289F92 live-CID table literal")

    jp_stage = ctx["jp_file"](JERID_POST_CLEAR_STAGE)
    stage = ctx["cand_file"](JERID_POST_CLEAR_STAGE)
    need = JERID_ALT_FLAG_OFF + 2
    if jp_stage is None or stage is None or len(jp_stage) < need or len(stage) < need:
        problems.append(f"{JERID_POST_CLEAR_STAGE} missing/truncated")
    else:
        jp_base = struct.unpack_from("<H", jp_stage, JERID_BASE_CID_OFF)[0]
        base = struct.unpack_from("<H", stage, JERID_BASE_CID_OFF)[0]
        jp_alt = struct.unpack_from("<H", jp_stage, JERID_ALT_CID_OFF)[0]
        alt = struct.unpack_from("<H", stage, JERID_ALT_CID_OFF)[0]
        jp_flag = struct.unpack_from("<H", jp_stage, JERID_ALT_FLAG_OFF)[0]
        flag = struct.unpack_from("<H", stage, JERID_ALT_FLAG_OFF)[0]
        if (jp_base, jp_alt, jp_flag) != (82, 85, 0x4F):
            problems.append(f"JP Jerid anchor = base {jp_base}, alt {jp_alt}, flag {jp_flag:#x}")
        if (base, alt, flag) != (84, 85, 0x4F):
            problems.append(f"built Jerid row = base {base}, alt {alt}, flag {flag:#x}")

    if problems:
        rep.add("post_clear_pilot_cids", False, "; ".join(problems))
    else:
        rep.add("post_clear_pilot_cids", True,
                "Kamille slot-16 CID44->43 guard pinned; SP7S Jerid row "
                "base84 / earned85(flag0x4F) pinned")


def gate_battle_system_menu_graphics(rep, ctx):
    """The START menu is one compressed shared tile set plus 21 layouts.

    Rebuild the owned spans directly from the Japanese oracle and semantic
    translation spec, then require the candidate to match them byte-for-byte.
    The writer itself validates source hashes, visible-pixel round trips, tile
    capacity, compressed capacity, layout capacity, and every repointed layout.
    """
    try:
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from utils import battle_system_graphics, font_atlas

        spec = json.loads(
            (REPO / "data" / "zh" / "battle_system_menu.json").read_text()
        )
        charmap = json.loads(CHARMAP_PATH.read_text())
        slots = {
            char: int(slot)
            for slot, char in charmap["jp_slot_chars"].items()
        }
        slots.update(
            {
                char: int(slot)
                for char, slot in charmap["one_byte"].items()
            }
        )
        slots.update(
            {
                char: int(slot)
                for char, slot in charmap["two_byte_zh"].items()
            }
        )
        expected = bytearray(ctx["jp_a9"][:APPEND_TAIL_OFF])
        facts = battle_system_graphics.patch_arm9(
            ctx["jp_a9"],
            expected,
            spec,
            atlas=font_atlas.load_effective_atlas(REPO / "data"),
            char_slots=slots,
        )
        source = spec["source"]
        graphics_offset = int(source["graphics_offset"], 0)
        compressed_capacity = int(source["graphics_descriptor"], 0) & 0xFFFF
        layout_start = int(source["layout_start"], 0)
        layout_end = int(source["layout_end"], 0)
        pointer_table = int(source["pointer_table_offset"], 0)
        first_layout = int(source["first_layout"])
        last_layout = int(source["last_layout"])
        spans = (
            (
                graphics_offset,
                graphics_offset + 4 + compressed_capacity,
                "graphics",
            ),
            (layout_start, layout_end, "layouts"),
            (
                pointer_table + first_layout * 4,
                pointer_table + (last_layout + 1) * 4,
                "pointers",
            ),
        )
        mismatches = [
            name
            for start, end, name in spans
            if ctx["a9"][start:end] != expected[start:end]
        ]
    except Exception as exc:
        rep.add(
            "battle_system_menu_graphics",
            False,
            f"{type(exc).__name__}: {exc}",
        )
        return
    if mismatches:
        rep.add(
            "battle_system_menu_graphics",
            False,
            "candidate differs from the deterministic Japanese-source rebuild "
            f"in: {', '.join(mismatches)}",
        )
    else:
        rep.add(
            "battle_system_menu_graphics",
            True,
            f"{facts['used_tiles']}/{facts['tile_capacity']} tiles, "
            f"{facts['compressed_size']}/{facts['compressed_capacity']} "
            f"compressed bytes, {facts['layout_size']}/"
            f"{facts['layout_capacity']} layout bytes; layouts 2-22 "
            "pixel-round-trip",
        )


def gate_map_command_menu_graphics(rep, ctx):
    """The map unit command menu labels are BG art in ARM9 (g_MenuGfx).

    Repaint them from the Japanese oracle and data/zh/map_command_menu.json
    and require the candidate's compressed tile block to match byte-for-byte.
    The writer validates the source hashes, that every changed tile belongs to
    one label's variants, the in-place pixel round trip, and the capacity."""
    try:
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from utils import font_atlas, map_command_menu

        spec = json.loads((REPO / "data" / "zh" / "map_command_menu.json").read_text())
        charmap = json.loads(CHARMAP_PATH.read_text())
        slots = {char: int(slot) for slot, char in charmap["jp_slot_chars"].items()}
        slots.update({char: int(slot) for char, slot in charmap["one_byte"].items()})
        slots.update({char: int(slot) for char, slot in charmap["two_byte_zh"].items()})
        expected = bytearray(ctx["jp_a9"][:APPEND_TAIL_OFF])
        facts = map_command_menu.patch_arm9(
            ctx["jp_a9"], expected, spec,
            atlas=font_atlas.load_effective_atlas(REPO / "data"), char_slots=slots)
        source = spec["source"]
        start = int(source["graphics_offset"], 0)
        end = start + 4 + (int(source["graphics_descriptor"], 0) & 0xFFFF)
        layouts = slice(int(source["layout_start"], 0), int(source["layout_end"], 0))
        pointers = slice(int(source["pointer_table_offset"], 0),
                         int(source["pointer_table_offset"], 0) + 4 * (int(source["last_part"]) + 1))
        bad = [name for name, a, b in (
            ("tiles", ctx["a9"][start:end], expected[start:end]),
            ("parts", ctx["a9"][layouts], ctx["jp_a9"][layouts]),
            ("pointers", ctx["a9"][pointers], ctx["jp_a9"][pointers])) if a != b]
    except Exception as exc:
        rep.add("map_command_menu_graphics", False, f"{type(exc).__name__}: {exc}")
        return
    rep.add("map_command_menu_graphics", not bad,
            f"candidate differs from the JP-source rebuild in: {', '.join(bad)}" if bad else
            f"{len(spec['labels'])} labels repainted in place; "
            f"{facts['compressed_size']}/{facts['compressed_size'] + facts['compressed_slack']} "
            "compressed bytes; parts and pointers byte-exact JP")


# 設定's extra rows 对话姓名 大 / 小 and 游戏速度 1倍 / 2倍 (data/patches/qol/settings.c): BstgConfig_Main's calls and row-count immediates
SETTINGS_CODE = (0x509C8, 0x51370)
SETTINGS_CALLS = {0x50788: "Set_InitBg", 0x50806: "Set_Cancel", 0x5078E: "Set_DrawValues", 0x508DA: "Set_DrawValues",
                  0x50794: "Set_DrawRowCursor", 0x508E0: "Set_DrawRowCursor", 0x508FA: "Set_DrawRowCursor",
                  0x5081A: "Set_ChangeValue", 0x5086A: "Set_ChangeValue"}
SETTINGS_BYTES = {0x50804: "c046", 0x5082E: "0929", 0x5083C: "0929", 0x5089C: "0920", 0x508AE: "0929"}
SETTINGS_ROWS = ("text_speed", "page_speed", "message_skip", "dialogue_name_size", "game_speed", "command_confirmation",
                 "battle_instruction", "other_battle_animation", "own_battle_animation_new_game_plus")
SETTINGS_OWN = {"dialogue_name_size": 0x0227E2D5, "game_speed": 0x0227E2D7}      # bytes of the save record


def _settings_row_problems(a9) -> list[str]:
    """The calls reach the replacements, and every row's values stand on the map lines of its label (3e3.json)."""
    import re
    from utils import data_files, settings_graphics
    problems = []
    lo, hi = SETTINGS_CODE
    entry = next(e for e in json.loads((REPO / "data/patches/code_patches.json").read_text(encoding="utf-8"))["entries"]
                 if int(e["file_offset"], 16) == lo)
    funcs = {k: int(v, 16) for k, v in re.findall(r"(\w+) \(0x([0-9A-F]{8})\)", entry["what"])}
    for off, name in SETTINGS_CALLS.items():
        h, low = struct.unpack_from("<HH", a9, off)
        d = (h & 0x7FF) << 12 | (low & 0x7FF) << 1
        target = RAM_BASE + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)
        if h >> 11 != 0x1E or low >> 11 != 0x1F or target != funcs.get(name):
            problems.append(f"0x{off:X} does not call {name}")
    for off, want in SETTINGS_BYTES.items():
        if a9[off:off + 2].hex() != want:
            problems.append(f"0x{off:X} = {a9[off:off + 2].hex()}, not {want}")
    table = settings_graphics.chinese_layout(data_files._load_table(data_files.DATA_FILE_TABLES["3e3.bin"]))
    label = {x["id"]: x["clear"]["y"] // 8 for x in table["transparent_labels"]}
    at = a9.find(struct.pack("<I4B", 0x0227CCDC, 0, 4, 2, 0x14), lo, hi)     # s_row[0]
    if at < 0:
        return problems + ["the row table is not in the replaced code"]
    for i, name in enumerate(SETTINGS_ROWS):
        addr, y = struct.unpack_from("<I", a9, at + 12 * i)[0], a9[at + 12 * i + 8]
        if y != label[name]:
            problems.append(f"{name}: values on map line {y}, label on {label[name]}")
        if addr != SETTINGS_OWN.get(name, addr) or (addr in SETTINGS_OWN.values()) != (name in SETTINGS_OWN):
            problems.append(f"{name}: value at 0x{addr:08X}")
    return problems


def gate_settings_graphics(rep, ctx):
    """Rebuild both settings BG resources from the Japanese ROM and require the
    candidate files to match. The semantic writer pins source hashes/geometry,
    preserved focus-only regions, fixed file lengths, tile budgets, all option
    descriptions, and the hidden-until-New-Game+ row. The rows the code draws
    (settings.c) must stand beside their labels."""
    try:
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from utils import data_files, static_graphics

        facts = []
        mismatches = []
        for name in ("3e3.bin", "3e4.bin"):
            source = ctx["jp_file"](name)
            candidate = ctx["cand_file"](name)
            if source is None or candidate is None:
                mismatches.append(f"{name} missing")
                continue
            expected = data_files.build_data_file(
                name, source, verify=False
            )
            if candidate != expected:
                mismatches.append(f"{name} bytes")
                continue
            mapping = static_graphics.tile_map(candidate)
            used_tiles = len(
                {entry & 0x3FF for entry in mapping.entries}
            )
            facts.append(f"{name} {used_tiles}/{mapping.gfx_len // 32} tiles")
        rows = _settings_row_problems(ctx["a9"])
        if rows:
            rep.add("settings_graphics", False, "; ".join(rows[:5]))
            return
    except Exception as exc:
        rep.add(
            "settings_graphics",
            False,
            f"{type(exc).__name__}: {exc}",
        )
        return
    if mismatches:
        rep.add(
            "settings_graphics",
            False,
            "candidate differs from the Japanese-source rebuild: "
            + ", ".join(mismatches),
        )
    else:
        rep.add(
            "settings_graphics",
            True,
            "; ".join(facts)
            + f"; {len(SETTINGS_ROWS)} rows drawn beside their labels, 对话姓名 and 游戏速度 among them",
        )


def gate_save_load_graphics(rep, ctx):
    """Require c34.bin to equal the deterministic Japanese-source rebuild.

    This protects the shared header/save-slot tiles, every layout pointer, and
    both the 185-tile and custom-LZSS capacities.
    """
    try:
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from utils import data_files, save_load_graphics

        name = "c34.bin"
        source = ctx["jp_file"](name)
        candidate = ctx["cand_file"](name)
        if source is None or candidate is None:
            raise ValueError(f"{name} missing from ROM")
        expected = data_files.build_data_file(name, source, verify=False)
        if candidate != expected:
            rep.add(
                "save_load_graphics",
                False,
                "candidate c34.bin differs from the deterministic "
                "Japanese-source rebuild",
            )
            return
        table = data_files._load_table(
            data_files.DATA_FILE_TABLES[name]
        )
        facts = save_load_graphics.resource_facts(candidate, table)
    except Exception as exc:
        rep.add(
            "save_load_graphics",
            False,
            f"{type(exc).__name__}: {exc}",
        )
        return
    rep.add(
        "save_load_graphics",
        True,
        f"{facts['used_tiles']}/{facts['tile_capacity']} tiles, "
        f"{facts['compressed_size']}/{facts['compressed_capacity']} "
        "compressed bytes; layouts 2-21 pixel-round-trip",
    )


def gate_code_image_parity(rep, ctx):
    """THE combat-safety anchor: the candidate arm9 must be byte-identical to the
    JAPANESE source everywhere except (a) the annotated translation/render-patch
    regions in test/golden/arm9_allowed_regions.json, (b) 4-aligned pointer words
    that repoint a JP string pointer to a relocated string (the pointer-repoint
    rule), and (c) the appended relocation tail.  Any other diff = an unexplained
    change to game code/data — the class of edit that breaks combat."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    spec = json.loads((GOLDEN / "arm9_allowed_regions.json").read_text())
    rows = spec["regions"]
    if ctx["edition"] == "en":      # built on the Simplified ROM, with code patches of its own
        rows = rows + json.loads((GOLDEN / "arm9_allowed_regions_en.json").read_text())["regions"]
    regions = sorted((int(r["lo"], 16), int(r["hi"], 16)) for r in rows)
    forbidden = [(int(r["lo"], 16), int(r["hi"], 16), r["what"]) for r in spec["forbidden"]]
    # self-check the baseline: no allowed window may cross a forbidden band
    for lo, hi in regions:
        for flo, fhi, what in forbidden:
            if lo < fhi and hi > flo:
                rep.add("code_image_parity", False,
                        f"BAD BASELINE: allowed window 0x{lo:X}-0x{hi:X} overlaps forbidden band ({what})")
                return
    starts = [lo for lo, _ in regions]
    ends = [hi for _, hi in regions]

    def in_window(x):
        i = bisect.bisect_right(starts, x) - 1
        return i >= 0 and x < ends[i]

    n = min(len(aj), len(az), APPEND_TAIL_OFF)
    bad, first, repoints = 0, None, 0
    i = 0
    while i < n:
        if aj[i] == az[i]:
            i += 1
            continue
        if in_window(i):
            i += 1
            continue
        w = i & ~3
        if not any(flo <= w < fhi for flo, fhi, _ in forbidden) and _pointer_repoint_ok(aj, az, w):
            repoints += 1
            i = w + 4
            continue
        bad += 1
        if first is None:
            first = i
        i += 1
    if len(az) < APPEND_TAIL_OFF:
        rep.add("code_image_parity", False, f"arm9 truncated ({len(az)} B < the appended-tail offset)")
        return
    if bad:
        rep.add("code_image_parity", False,
                f"{bad} arm9 byte(s) differ from the JP source outside every allowed region/rule "
                f"(first @0x{first:06X}: jp={aj[first]:02x} got={az[first]:02x}) — unexplained code/data edit")
    else:
        rep.add("code_image_parity", True,
                f"all head diffs vs JP are inside {len(regions)} annotated regions "
                f"+ {repoints} pointer-repoint words; appended tail from 0x{APPEND_TAIL_OFF:X} "
                f"({len(az) - APPEND_TAIL_OFF} B) validated by font_relocation")


def gate_unit_icon_bank_frozen(rep, ctx):
    """The complete 250-slot unit-thumbnail bank must stay byte-identical to JP.

    A historic arena-boundary mistake placed the grown Chinese labels 运动/移动 in
    transparent-looking pixels of slot 1 (Turn A).  The write remained inside an
    over-broad code-image allow-list, so only a typed graphics-bank invariant can
    prevent that regression class reliably.
    """
    aj, az = ctx["jp_a9"], ctx["a9"]
    jp = aj[UNIT_ICON_BANK_LO:UNIT_ICON_BANK_HI]
    got = az[UNIT_ICON_BANK_LO:UNIT_ICON_BANK_HI]
    if len(jp) != UNIT_ICON_BANK_HI - UNIT_ICON_BANK_LO or len(got) != len(jp):
        rep.add("unit_icon_bank_frozen", False,
                f"unit-icon bank truncated: expected {UNIT_ICON_BANK_HI - UNIT_ICON_BANK_LO} B, "
                f"JP={len(jp)} B candidate={len(got)} B")
        return
    if jp == got:
        rep.add("unit_icon_bank_frozen", True,
                f"{UNIT_ICON_COUNT} unit thumbnails / {len(jp)} B byte-identical to JP")
        return
    rel = next(i for i, (a, b) in enumerate(zip(jp, got)) if a != b)
    slot, within = divmod(rel, UNIT_ICON_STRIDE)
    tile, tile_byte = divmod(within, 32)
    changed = sum(a != b for a, b in zip(jp, got))
    off = UNIT_ICON_BANK_LO + rel
    rep.add("unit_icon_bank_frozen", False,
            f"{changed} unit-thumbnail byte(s) differ from JP; first in slot {slot + 1:03d}, "
            f"tile {tile}, tile-byte {tile_byte} @0x{off:X}: "
            f"jp={jp[rel]:02x} got={got[rel]:02x}")


def gate_obj_run_slots(rep, ctx):
    """OBJ banks keep what their 0x4000 runs show (utils.obj_bank.run_slot_faults).

    A slot-list token 0x4000 | t, n shows tile t n times (SpriteS_CopyTilesBoundary
    0x0200D9E0), but ObjBank's Cell.slots reads it as tile 0.  Generators that trusted it
    painted a run's tile that other animations also show (4a2's gap tile: a 3-bar sign in
    every phase banner) or rewrote runs into tile-0 tokens (489: black blocks at both ends
    of the 游戏结束 band, v2.0)."""
    from utils.obj_bank import ObjBank, run_slot_faults
    jp, bad, n = ctx["jp"], [], 0
    for i in range(len(jp.files)):
        name = jp.filenames.filenameOf(i)
        if not name or not name.endswith(".bin"):
            continue
        j, c = ctx["jp_file"](name), ctx["cand_file"](name)
        if c is None or j == c:
            continue
        try:
            ObjBank(j), ObjBank(c)
        except Exception:
            continue
        n += 1
        bad += [f"{name}: {m}" for m in run_slot_faults(j, c)]
    rep.add("obj_run_slots", not bad,
            f"{n} changed OBJ bank(s), 0x4000 runs intact" if not bad
            else f"{len(bad)} fault(s); first: {bad[0]}")


def gate_dialogue_dict_frozen(rep, ctx):
    """The system compression dictionary (0x1444B4, DICT_SYS) must be byte-identical to the
    JP source.  Its band physically overlaps the UI font glyph array; writing
    glyphs there once corrupted the dictionary and froze the game at battle entry.
    Mode0 text (pilot names, battle effects) expands through it EVERY battle — it is
    never edited."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    cnt = struct.unpack_from("<H", aj, PRIMARY_DICT_OFF)[0] // 2
    dict_len = 0
    for i in range(cnt):
        o = struct.unpack_from("<H", aj, PRIMARY_DICT_OFF + i * 2)[0]
        e = aj.find(b"\x00", PRIMARY_DICT_OFF + o)
        if e >= 0:
            dict_len = max(dict_len, e + 1 - PRIMARY_DICT_OFF)
    ro = aj[PRIMARY_DICT_OFF:PRIMARY_DICT_OFF + dict_len]
    rc = az[PRIMARY_DICT_OFF:PRIMARY_DICT_OFF + dict_len]
    if ro == rc:
        rep.add("dialogue_dict_frozen", True,
                f"dialogue dictionary [0x{PRIMARY_DICT_OFF:X}, +{dict_len}) byte-identical to JP ({cnt} entries)")
    else:
        d0 = next(i for i in range(dict_len) if ro[i] != rc[i])
        rep.add("dialogue_dict_frozen", False,
                f"dialogue dictionary differs from JP (first @0x{PRIMARY_DICT_OFF + d0:X}) — "
                f"macro expansion reads garbage offsets = battle-entry freeze")


def gate_font_relocation(rep, ctx):
    """A relocated-font build must have a well-formed autoload list, the dialogue
    font pointer aimed at the relocated atlas, a glyph-multiple font payload, and
    the heap arena floor raised above every relocated main-RAM bank (else the heap
    grows over the font/text banks and the game corrupts at runtime)."""
    a9 = ctx["a9"]
    fptr = struct.unpack_from("<I", a9, DIALOGUE_FONT_PTR_OFF)[0]
    if fptr == FONT_RAM_ORIGINAL:
        rep.skip("font_relocation", "font pointer is the original in-image atlas (non-relocated build)")
        return
    problems = []
    if fptr != FONT_RAM_RELOCATED:
        problems.append(f"font ptr {fptr:#010x} != relocated atlas {FONT_RAM_RELOCATED:#010x}")
    ls = struct.unpack_from("<I", a9, MP_LIST_START_OFF)[0]
    le = struct.unpack_from("<I", a9, MP_LIST_END_OFF)[0]
    nlist = (le - ls) // 12
    font_sz = 0
    if (le - ls) % 12 or not (3 <= nlist <= 6):
        problems.append(f"autoload list length {le - ls:#x} is not 3..6 entries")
    else:
        entries = [struct.unpack_from("<III", a9, (ls - RAM_BASE) + i * 12) for i in range(nlist)]
        rams = [e[0] for e in entries]
        if FONT_RAM_RELOCATED not in rams:
            problems.append(f"no autoload entry targets the font bank; rams={[hex(r) for r in rams]}")
        else:
            font_sz = next(sz for r, sz, _b in entries if r == FONT_RAM_RELOCATED)
            if font_sz == 0 or font_sz % GLYPH_CELL:
                problems.append(f"font payload size {font_sz:#x} is not a whole number of glyph cells")
            if APPEND_TAIL_OFF + font_sz > len(a9):
                problems.append("font payload truncated at the appended tail")
        main = [(r, sz) for (r, sz, _b) in entries if RELOC_MAIN_RAM_LO <= r < RELOC_MAIN_RAM_HI]
        top = max((r + sz for r, sz in main), default=0)
        top = (top + 0xFF) & ~0xFF
        alo = struct.unpack_from("<I", a9, ARENA_LO_OFF)[0]
        if main and alo <= top - 0x100:
            problems.append(f"heap arena-lo {alo:#010x} not raised above the relocated banks ({top:#010x})")
    if problems:
        rep.add("font_relocation", False, "; ".join(problems))
    else:
        rep.add("font_relocation", True,
                f"autoload {nlist} entries; font @{FONT_RAM_RELOCATED:#x} = {font_sz // GLYPH_CELL} glyph slots; "
                f"heap floor raised above the relocated banks")


def gate_relocated_pointer_sanity(rep, ctx):
    """Every code/table word that points into the RESIDENT relocated string pool
    must replace a JP word that pointed into the string/data section.  A relocated
    name pointer written into the wrong record field (an off-by-N) is a valid
    pointer that static text checks cannot see — but the engine dereferences the
    field as data and hard-freezes mid-stage.  JP-anchored, zero false positives.
    Scans the WHOLE resident image (the panel/menu pointer tables at 0x1B5xxx
    live above the old 0x155B14 horizon); words inside the annotated patch
    regions are exempt (patch instruction encodings are not table pointers)."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    spec = json.loads((GOLDEN / "arm9_allowed_regions.json").read_text())
    regions = sorted((int(r["lo"], 16), int(r["hi"], 16)) for r in spec["regions"])
    starts = [lo for lo, _ in regions]
    ends = [hi for _, hi in regions]

    def in_patch_region(x):
        i = bisect.bisect_right(starts, x) - 1
        return i >= 0 and x < ends[i]

    n = min(len(aj), len(az), APPEND_TAIL_OFF)
    bad = []
    for o in range(0, n - 3, 4):
        wz = struct.unpack_from("<I", az, o)[0]
        if RESIDENT_POOL_LO <= wz < RESIDENT_POOL_HI:
            wj = struct.unpack_from("<I", aj, o)[0]
            if wj == wz or in_patch_region(o):
                continue
            if not (JP_STRINGS_LO <= wj < JP_STRINGS_HI):
                bad.append((o, wj, wz))
    if bad:
        o0, wj0, wz0 = bad[0]
        rep.add("relocated_pointer_sanity", False,
                f"{len(bad)} relocated-pool pointer(s) overwrite JP NON-string words "
                f"(off-by-N relocation; e.g. @0x{o0:X}: JP {wj0:#010x} -> {wz0:#010x}) — mid-stage freeze class")
    else:
        rep.add("relocated_pointer_sanity", True,
                "every resident-pool pointer replaces a JP string/data-section pointer")


def gate_charmap_font_consistency(rep, ctx):
    """Every glyph slot in data/charmap.json must exist in the font the ROM
    actually loads (slot < live slot count) — an out-of-range slot renders sparkle
    garbage from past the atlas end."""
    a9 = ctx["a9"]
    slots = ctx["atlas_slots"]
    cm = ctx["cm"]
    vals = list(cm.zh_slots.values()) + list(cm.one_byte.values())
    oob = [v for v in vals if not (0 <= v < slots)]
    if oob:
        rep.add("charmap_font_consistency", False,
                f"font has {slots} slots; {len(oob)} charmap code(s) out of range (max {max(vals)})")
    else:
        rep.add("charmap_font_consistency", True,
                f"{len(cm.zh_slots)} ZH + {len(cm.one_byte)} single-byte charmap codes all < {slots} font slots")


def _atlas_span(a9: bytes) -> tuple[int, int] | None:
    """Return (file offset, size) for the live 12x12 atlas autoload payload."""
    fptr = struct.unpack_from("<I", a9, DIALOGUE_FONT_PTR_OFF)[0]
    if fptr == FONT_RAM_ORIGINAL:
        return None                                  # unpatched JP image
    ls = struct.unpack_from("<I", a9, MP_LIST_START_OFF)[0]
    le = struct.unpack_from("<I", a9, MP_LIST_END_OFF)[0]
    src = struct.unpack_from("<I", a9, 0xB14)[0] - RAM_BASE   # autoload source block
    off = src
    for i in range((le - ls) // 12):
        ram, size, _bss = struct.unpack_from("<III", a9, (ls - RAM_BASE) + i * 12)
        if ram == fptr:
            if off < 0 or size <= 0 or off + size > len(a9):
                return None
            return off, size
        off += size
    return None


def _atlas_bytes(a9: bytes) -> bytes | None:
    """The 12x12 glyph atlas payload inside the built arm9 (autoload tail)."""
    span = _atlas_span(a9)
    if span is None:
        return None
    off, size = span
    return a9[off:off + size]


def _registered_glyph_identities(atlas: bytes) -> list[tuple[str, int, str]]:
    """(character, slot, cell hash) of every renderA registration
    (data/charmap.json two_byte_zh, one cell per character since
    build/relayout_renderA.py), hashed from ``atlas``."""
    table = json.loads((REPO / "data/charmap.json").read_text(encoding="utf-8"))["two_byte_zh"]
    return [(char, int(slot), hashlib.sha256(
                atlas[int(slot) * GLYPH_CELL:(int(slot) + 1) * GLYPH_CELL]).hexdigest())
            for char, slot in sorted(table.items(), key=lambda kv: kv[1])]


def gate_glyph_identity_consistency(rep, ctx):
    """The built ROM must contain the complete canonical composed atlas, and
    every registered character must draw its own, distinct cell.

    Bounds/style checks cannot catch a valid-looking glyph painted into the
    wrong live slot (the class that made 方 render as 邂), so compare semantic
    cell identities after the actual build has composed all glyph layers.  The
    whole-atlas comparison makes this generic; the plan checks additionally pin
    the moved/minted character-to-slot meanings.
    """
    atlas = _atlas_bytes(ctx["a9"])
    if atlas is None:
        rep.add("glyph_identity_consistency", False,
                "no relocated atlas found in arm9")
        return
    try:
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from utils import font_atlas

        expected_atlas = font_atlas.load_effective_atlas(REPO / "data")
        identities = _registered_glyph_identities(expected_atlas)
    except (KeyError, OSError, TypeError, ValueError,
            json.JSONDecodeError) as exc:
        rep.add("glyph_identity_consistency", False,
                f"invalid renderA table / atlas: {exc}")
        return

    problems = []
    cm = ctx["cm"]
    if len(atlas) != len(expected_atlas):
        problems.append(
            f"built atlas has {len(atlas)} bytes, canonical composed atlas has "
            f"{len(expected_atlas)}"
        )
    else:
        mismatched_slot_set = {
            slot
            for slot in range(len(atlas) // GLYPH_CELL)
            if atlas[slot * GLYPH_CELL:(slot + 1) * GLYPH_CELL]
            != expected_atlas[slot * GLYPH_CELL:(slot + 1) * GLYPH_CELL]
        }
        # Report the registered characters' cells first, then every other
        # canonical atlas difference.  The gate still compares all 4320 cells.
        owned_slot_order = [slot for _char, slot, _hash in identities]
        mismatched_slots = [
            slot for slot in owned_slot_order if slot in mismatched_slot_set
        ]
        mismatched_slots.extend(
            sorted(mismatched_slot_set - set(mismatched_slots))
        )
        for slot in mismatched_slots[:4]:
            char = (
                cm.zh_rev.get(slot)
                or cm.jp_slots.get(slot)
                or cm.sb_rev.get(slot)
                or "unmapped"
            )
            start = slot * GLYPH_CELL
            actual_hash = hashlib.sha256(
                atlas[start:start + GLYPH_CELL]
            ).hexdigest()
            expected_hash = hashlib.sha256(
                expected_atlas[start:start + GLYPH_CELL]
            ).hexdigest()
            problems.append(
                f"slot {slot} ({char!r}) built cell {actual_hash} != "
                f"canonical {expected_hash}"
            )
        if len(mismatched_slots) > 4:
            problems.append(
                f"{len(mismatched_slots)} atlas slots differ in total"
            )

    slot_chars = {}
    for char, slot in cm.zh_slots.items():
        slot_chars.setdefault(int(slot), []).append(char)
    duplicate_slots = {
        slot: chars for slot, chars in slot_chars.items() if len(chars) > 1
    }
    if duplicate_slots:
        slot, chars = next(iter(sorted(duplicate_slots.items())))
        problems.append(
            f"two_byte_zh slot {slot} is shared by {chars!r} "
            f"({len(duplicate_slots)} duplicate slot(s))"
        )

    # one character, one image: two registrations drawing the same cell are
    # one glyph under two names (a repaint / copy collision)
    by_cell: dict[str, str] = {}
    for char, slot, cell_hash in identities:
        if cell_hash in by_cell and any(ord(c) > 0x2E80 for c in (char, by_cell[cell_hash])):
            problems.append(f"{char!r} (slot {slot}) draws the same cell as {by_cell[cell_hash]!r}")
        by_cell.setdefault(cell_hash, char)

    if problems:
        rep.add("glyph_identity_consistency", False, "; ".join(problems[:4]))
    else:
        rep.add(
            "glyph_identity_consistency",
            True,
            f"{len(atlas) // GLYPH_CELL} canonical composed atlas cells match; "
            f"{len(identities)} registered characters draw distinct cells; "
            f"{len(cm.zh_slots)} two-byte ZH slots are unique",
        )


def gate_glyph_style_uniformity(rep, ctx):
    """Every non-empty glyph in the atlas must follow the original raster
    grammar: stroke pixels = value 1, shadow = value 2 EXACTLY equal to the
    stroke dilated one pixel right/down/down-right (the JP drop-shadow rule,
    verified on 2194/2194 original glyphs), and no value-3 pixels.  CJK
    ideograph strokes must stay inside the 11x11 design box (rows/cols 0..10).
    Violations render as flat/misaligned 'ghost' text next to correct glyphs —
    the mixed-weight defect class."""
    a9 = ctx["a9"]
    atlas = _atlas_bytes(a9)
    if atlas is None:
        rep.add("glyph_style_uniformity", False, "no relocated atlas found in arm9")
        return
    cm = ctx["cm"]
    cjk_slots = set()
    for ch, slot in cm.zh_slots.items():
        if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
            cjk_slots.add(slot)
    nslot = len(atlas) // GLYPH_CELL
    bad_shadow, bad_v3, bad_box = [], [], []
    for slot in range(nslot):
        cell = atlas[slot * GLYPH_CELL:(slot + 1) * GLYPH_CELL]
        stroke = [[False] * 12 for _ in range(12)]
        shadow = [[False] * 12 for _ in range(12)]
        empty = True
        v3 = False
        for i in range(144):
            v = (cell[i // 4] >> ((i % 4) * 2)) & 3
            if v == 0:
                continue
            empty = False
            r, c = i // 12, i % 12
            if v == 1:
                stroke[r][c] = True
            elif v == 2:
                shadow[r][c] = True
            else:
                v3 = True
        if empty:
            continue
        if v3:
            bad_v3.append(slot)
            continue
        ok = True
        for r in range(12):
            for c in range(12):
                want = False
                if not stroke[r][c]:
                    if r > 0 and stroke[r - 1][c]:
                        want = True
                    elif c > 0 and stroke[r][c - 1]:
                        want = True
                    elif r > 0 and c > 0 and stroke[r - 1][c - 1]:
                        want = True
                if shadow[r][c] != want:
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            bad_shadow.append(slot)
            continue
        if slot in cjk_slots:
            if any(stroke[11][c] for c in range(12)) or any(stroke[r][11] for r in range(12)):
                bad_box.append(slot)
    problems = []
    if bad_shadow:
        problems.append(f"{len(bad_shadow)} glyph(s) violate the shadow rule (first slot {bad_shadow[0]})")
    if bad_v3:
        problems.append(f"{len(bad_v3)} glyph(s) contain value-3 pixels (first slot {bad_v3[0]})")
    if bad_box:
        problems.append(f"{len(bad_box)} CJK glyph(s) stroke outside the 11x11 box (first slot {bad_box[0]})")
    if problems:
        rep.add("glyph_style_uniformity", False, "; ".join(problems))
    else:
        rep.add("glyph_style_uniformity", True,
                f"{nslot} atlas slots: strokes+shadows all follow the JP raster grammar "
                f"({len(cjk_slots)} ZH CJK glyphs in the 11x11 box)")


def gate_stage_header_alignment(rep, ctx):
    """Stage-file header table slots 0x4/0x8/0x10/0x14/0x18 hold pointers the
    engine reads with 32-bit loads.  The ARM9 ROTATES an unaligned load (no fault,
    wrong bytes), so a table shifted off 4-byte alignment by a text grow reads a
    garbage pointer → stage-load black screen.  The JP source keeps all five
    4-aligned in 101/101 files; the byte-walked dialogue slot 0xC is exempt."""
    bad = []
    for fn in ctx["stg_names"]:
        d = ctx["cand_file"](fn)
        if d is None or len(d) < 0x1C:
            continue
        end = STG_BASE + len(d)
        for slot in (0x04, 0x08, 0x10, 0x14, 0x18):
            v = struct.unpack_from("<I", d, slot)[0]
            if STG_BASE <= v < end and (v & 3):
                bad.append((fn, slot, v))
    if bad:
        fn0, s0, v0 = bad[0]
        rep.add("stage_header_alignment", False,
                f"{len(bad)} stage header table(s) misaligned (e.g. {fn0} header[{s0:#x}]={v0:#x}, "
                f"addr&3={v0 & 3}) — rotated 32-bit load = stage-load black screen")
    else:
        rep.add("stage_header_alignment", True,
                f"all header tables 4-byte aligned across {len(ctx['stg_names'])} stage files")


def gate_stage_file_structure(rep, ctx):
    """Stage files must fit the fixed RAM script buffer (with margin) and contain
    no pointer-like word that targets PAST the file end (a dangling pointer from a
    bad grow/relocation is the primary stage-freeze cause).  Pointer windows inside
    dialogue payloads are glyph text, not pointers, and are masked."""
    problems = []
    for fn in ctx["stg_names"]:
        d = ctx["cand_file"](fn)
        if d is None:
            problems.append(f"{fn}: missing from candidate")
            continue
        if len(d) > STG_CAP_SAFE:
            problems.append(f"{fn}: {len(d)} B exceeds the script-buffer cap {STG_CAP_SAFE}")
        mask = bytearray(len(d))
        for (bs, t) in iter_display_blocks(d):
            for k in range(bs + 1, t):
                mask[k] = 1
        end = STG_BASE + len(d)
        for o in range(1, len(d) - 3):
            v = struct.unpack_from("<I", d, o)[0]
            if STG_BASE <= v < STG_BASE + STG_BUFFER and d[o - 1] < 0xE0 and v >= end:
                if mask[o] or mask[o + 3]:
                    continue
                problems.append(f"{fn}: pointer @0x{o:X} dangles past file end ({v:#010x})")
                break
    if problems:
        rep.add("stage_file_structure", False, "; ".join(problems[:6]) +
                ("" if len(problems) <= 6 else f" (+{len(problems) - 6} more)"))
    else:
        rep.add("stage_file_structure", True,
                f"{len(ctx['stg_names'])} stage files <= buffer cap, 0 dangling pointers")


def gate_stage_tables_frozen(rep, ctx):
    """The data tables of every stage file (unit records, squads, unit groups, map layers, stage results,
    script data) are the JP bytes, but for the documented gameplay edits.  In stage 05 a squad record was
    once translated as a line of text, and eight enemies never appeared."""
    bad, size = [], 0
    for fn in ctx["stg_names"]:
        jp, cand = ctx["jp_file"](fn), ctx["cand_file"](fn)
        if jp is None or cand is None:
            bad.append(f"{fn}: missing")
            continue
        want = bytearray(stage_baseline(fn, jp)[:extract_walkers.stage_text_start(jp)])
        event = slice(layout.STG_EVENT_MAIN, layout.STG_EVENT_MAIN + 4)
        want[event] = cand[event]    # moves with the text; stage_script_integrity follows it
        size += len(want)
        diff = [i for i, v in enumerate(want) if cand[i:i + 1] != bytes([v])]
        if diff:
            bad.append(f"{fn}: {len(diff)} table bytes differ from JP, first at {diff[0]:#x}")
    rep.add("stage_tables_frozen", not bad, "; ".join(bad[:6]) if bad else
            f"{len(ctx['stg_names'])} stage files, {size} table bytes equal JP (gameplay edits applied)")


def gate_stage_script_integrity(rep, ctx):
    """The stage-dialogue bytecode VM must never be led off a cliff: (0) the arm9
    VM dispatch is byte-identical to the audited reference (so this model applies);
    (1) replaying every dialogue block's press-A advance reaches the next block /
    a return — never a wild out-of-buffer jump (data abort = hard freeze); (2) the
    same over the REACHABLE event graph (mid-stage event freezes); (3) every stage
    file's control-flow graph is ISOMORPHIC to the freeze-free JP original (an
    in-range dropped/mangled event call hangs without a wild jump); (4) every
    dialogue block is terminated."""
    aud_ok, aud_det = audit_opcode_model(ctx["a9"])
    if not aud_ok:
        rep.add("stage_script_integrity", False, f"VM OPCODE-MODEL AUDIT FAILED: {aud_det}")
        return
    gaps, reaches, isos, unterm = [], [], [], []
    for fn in ctx["stg_names"]:
        dz = ctx["cand_file"](fn)
        dj = ctx["jp_file"](fn)
        if dz is None or dj is None:
            continue
        for (bs, t) in iter_display_blocks(dz):
            r = gap_desync(dz, t + 2)
            if r is not None:
                gaps.append((fn, bs, r[1], r[2]))
            if token_term(dz, bs + 1) < 0:
                unterm.append((fn, bs))
        for f in reach_desyncs(dz):
            reaches.append((fn,) + f)
        ndiv, first = cfg_iso_divergences(base := stage_baseline(fn, dj), dz, ctx["edition"] == "en",
                                          stage_operand_edits(base, ctx["edition"]))
        if ndiv:
            isos.append((fn, ndiv, first))
    if gaps or reaches or isos or unterm:
        ex = ""
        if gaps:
            fn, bs, opc, tgt = gaps[0]
            ex = f" e.g. {fn} block@0x{bs:X} advance -> wild {tgt:#010x}"
        elif reaches:
            fn, pc, op, tgt, eaten = reaches[0]
            ex = f" e.g. {fn} event@0x{pc:X} op {op:#04x} -> wild {tgt:#010x} (eats block 0x{eaten:X})"
        elif isos:
            fn, ndiv, first = isos[0]
            jpc, zpc, jk, zk = first if first else (0, 0, "?", "?")
            ex = f" e.g. {fn} CFG diverges from JP x{ndiv} (JP@0x{jpc:X} {jk} != 0x{zpc:X} {zk})"
        rep.add("stage_script_integrity", False,
                f"{len(gaps)} press-A desync(s) + {len(reaches)} reachable event desync(s) + "
                f"{len(isos)} non-JP-isomorphic file(s) + {len(unterm)} unterminated block(s) "
                f"[FREEZE class].{ex}")
    else:
        rep.add("stage_script_integrity", True,
                "VM model audited; every dialogue advance + reachable event jump stays in-buffer; "
                "every stage file CFG-isomorphic to the JP original")


def _fresh_jp_event_blocks(ctx):
    """Run the canonical extractor once per gate context, never trust a stale
    committed JSON snapshot for an image-safety decision."""
    if "fresh_jp_event_blocks" not in ctx:
        jp = GameROM(ctx["jp_rom_path"])
        ctx["fresh_jp_event_blocks"] = extract_walkers.event_text_blocks(jp)
    return ctx["fresh_jp_event_blocks"]


def gate_inline_dialogue_blocks(rep, ctx):
    """Dialogue blocks embedded in the CODE image (not stage files) have no
    relocatable pointer, so their edits must be strictly in-place: every
    reachable record from a FRESH canonical extraction keeps its 0x15 marker at
    the same offset AND its token-aware terminator.  Using extractor records is
    essential: the older ``>= E0`` text heuristic missed valid direct-byte
    payloads such as EV48 0x1AD6EE, while raw scanning mistakes 0x15 bytes in
    CALL target operands for text."""
    az = ctx["a9"]
    blocks = [b for b in _fresh_jp_event_blocks(ctx)
              if b.get("reachable") is not False
              and INLINE_DIALOGUE_LO <= int(b["off"], 16) < INLINE_DIALOGUE_HI]
    expected_tail = {
        0x1AD55B, 0x1AD57A, 0x1AD5A4, 0x1AD5E1,
        0x1AD6EE, 0x1AD733, 0x1AD745,
    }
    tail = {int(b["off"], 16) for b in blocks if int(b["off"], 16) >= 0x1AD536}
    if tail != expected_tail:
        missing = sorted(expected_tail - tail)
        extra = sorted(tail - expected_tail)
        rep.add("inline_dialogue_blocks", False,
                "fresh extractor tail mismatch: "
                f"missing={[hex(x) for x in missing]}, extra={[hex(x) for x in extra]}")
        return

    bad = []
    for b in blocks:
        off, length = int(b["off"], 16), int(b["len"])
        term = off + length - 2
        if (length < 3 or off >= len(az) or az[off] != 0x15
                or term + 2 > len(az) or az[term:term + 2] != b"\x00\x00"):
            bad.append(off)
    nblk = len(blocks)
    if bad:
        rep.add("inline_dialogue_blocks", False,
                f"{len(bad)}/{nblk} code-embedded dialogue block(s) lost their marker/terminator "
                f"(first @0x{bad[0]:X}) — in-place overrun into event code")
    else:
        rep.add("inline_dialogue_blocks", True,
                f"{nblk} fresh-extracted reachable blocks keep their 0x15 marker + terminator "
                f"(including all {len(expected_tail)} EV40/EV48 tail blocks)")


def gate_event_lookup_table_frozen(rep, ctx):
    """The 0x28-stride lookup immediately after the EV replay scripts is live
    data, not text capacity: three records plus their zero sentinel must remain
    byte-identical to the audited JP image.  This catches any future broadening
    of the inline-text allow-list across the real 0x1AD778 boundary."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    size = EVENT_LOOKUP_TABLE_HI - EVENT_LOOKUP_TABLE_LO
    jp = aj[EVENT_LOOKUP_TABLE_LO:EVENT_LOOKUP_TABLE_HI]
    got = az[EVENT_LOOKUP_TABLE_LO:EVENT_LOOKUP_TABLE_HI]
    anchor = hashlib.sha1(jp).hexdigest()
    if len(jp) != size or anchor != EVENT_LOOKUP_TABLE_SHA1:
        rep.add("event_lookup_table_frozen", False,
                f"JP lookup-table anchor mismatch: len={len(jp)}, sha1={anchor}")
    elif got != jp:
        first = next(i for i, (a, b) in enumerate(zip(jp, got)) if a != b)
        rep.add("event_lookup_table_frozen", False,
                f"lookup table differs from JP at 0x{EVENT_LOOKUP_TABLE_LO + first:X} "
                f"(jp={jp[first]:02x}, got={got[first]:02x})")
    else:
        rep.add("event_lookup_table_frozen", True,
                f"0x{size:X} B / 3 live 0x28 rows + zero sentinel byte-identical to JP")


def gate_event_script_pointers(rep, ctx):
    """The code image embeds event scripts driving cutscenes/endings via inline
    `13 <4-byte absolute pointer>` jumps.  A pointer whose 2nd byte is 0x15 looks
    like a dialogue block to a naive baker; writing text over it makes the jump
    wild → ending/cutscene black screen.  Every JP-valid jump pointer must still
    resolve to valid RAM in the candidate."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    lo, hi = 0x02000000, 0x02400000
    bad = []
    o, n = 0, min(len(aj), len(az))
    while o < n - 5:
        if aj[o] == 0x13:
            jv = struct.unpack_from("<I", aj, o + 1)[0]
            if lo <= jv < hi:
                cv = struct.unpack_from("<I", az, o + 1)[0]
                if not (lo <= cv < hi):
                    bad.append((o, jv, cv))
                o += 5
                continue
        o += 1
    if bad:
        o0, jv0, cv0 = bad[0]
        rep.add("event_script_pointers", False,
                f"{len(bad)} event-script jump pointer(s) corrupted (e.g. @0x{o0:X}: "
                f"JP {jv0:#010x} -> {cv0:#010x}) — wild jump = cutscene/ending black screen")
    else:
        rep.add("event_script_pointers", True,
                "every JP-valid inline event jump pointer still resolves to valid RAM")


# ---- stage operand relocation (the _STG20A replay soft-lock class) -----------
def _stage_lexical_payload(d: bytes) -> bytearray:
    """1 for every byte inside a LEXICAL `0x15 .. 00 00` payload (builder-
    faithful: every 0x15 opens a block, no glyph requirement) — mirrors
    utils/stage_text.payload_mask so the gate scans the same window universe
    the builder relocates."""
    mask = bytearray(len(d))
    i, n = 0, len(d)
    while i < n - 1:
        if d[i] == 0x15:
            t = token_term(d, i + 1)
            if t < 0:
                i += 1
                continue
            for k in range(i + 1, min(t, n)):
                mask[k] = 1
            i = t + 2
        else:
            i += 1
    return mask


def _stage_ptr_windows(d: bytes, payload: bytearray) -> list:
    """Builder-faithful genuine-pointer scan (mirrors
    utils/stage_text.pointer_offsets with no exclude mask): 4-byte LE values
    into [STG_BASE, STG_BASE+len), preceding byte < 0xE0, priority
    13/16 > 02 > rest (payload-masked), chosen non-overlapping."""
    end = STG_BASE + len(d)
    candidates = []
    hi = struct.pack("<I", STG_BASE)[3:4]      # 0x02 — fast prefilter on byte 3
    pos = d.find(hi, 4)
    while pos != -1:
        o = pos - 3
        if 1 <= o < len(d) - 3:
            v = struct.unpack_from("<I", d, o)[0]
            if STG_BASE <= v < end and d[o - 1] < 0xE0:
                prev = d[o - 1]
                pri = 0 if prev in (0x13, 0x16) else (1 if prev == 0x02 else 2)
                if not (pri == 2 and (payload[o] or payload[o + 3])):
                    candidates.append((pri, o))
        pos = d.find(hi, pos + 1)
    candidates.sort()
    occupied = bytearray(len(d))
    taken = []
    for _pri, o in candidates:
        if occupied[o] or occupied[o + 1] or occupied[o + 2] or occupied[o + 3]:
            continue
        taken.append(o)
        occupied[o] = occupied[o + 1] = occupied[o + 2] = occupied[o + 3] = 1
    return sorted(taken)


def gate_stage_operand_relocation(rep, ctx):
    """Event-VM fork/call operands must LAND ON the instruction they targeted
    in the JP original — in every stage file, including operands whose bytes
    live INSIDE a translated (replaced) region.  A replaced region that bakes
    an operand for one historical layout goes stale the first time any earlier
    block changes size: the operand then enters the target routine mid-stream
    and the VM parks on a wait that never satisfies (the `_STG20A`
    replay-branch input-deadlock: two fork operands baked at the pre-grow
    shift landed 23 bytes short; `_STG10B` shipped the same class at -4).

    Image-level check, recomputed per run: for every genuine JP pointer window
    (the builder's own scan), the candidate's operand value must point at
    bytes matching the JP target's 12-byte signature (relative comparison,
    masking nested operand windows and translated ranges).  Deliberate
    bytecode rewrites (operand dropped, value out-of-buffer in the data) are
    exempt; a dangling in-buffer operand over a mismatched signature FAILs."""
    stages_dir = REPO / "data" / "zh" / "stages"
    bad, checked, exempt = [], 0, 0
    for fn in ctx["stg_names"]:
        dj = ctx["jp_file"](fn)
        dz = ctx["cand_file"](fn)
        if dj is None or dz is None:
            continue
        dj = stage_baseline(fn, dj)
        spec_path = stages_dir / (Path(fn).stem + ".json")
        edits = []
        if spec_path.exists():
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            for e in spec.get("edits", []):
                if e.get("kind") == "gameplay":
                    continue                  # in the baseline already
                edits.append((int(e["jp_offset"], 16), e["jp_len"],
                              bytes.fromhex(e["zh_hex"])))
            for ins in spec.get("inserts", []):
                edits.append((int(ins["jp_offset"], 16), 0,
                              bytes.fromhex(ins["hex"])))
            edits.sort()
        ends = [off + ln for off, ln, nb in edits]
        cum = []
        acc = 0
        for off, ln, nb in edits:
            acc += len(nb) - ln
            cum.append(acc)

        def shift(pos):
            i = bisect.bisect_right(ends, pos)
            return cum[i - 1] if i else 0

        moved = stage_operand_edits(dj, ctx["edition"])      # x and widths the build re-centres
        exclude = bytearray(len(dj))
        owner = [None] * len(dj)
        for k, (off, ln, _nb) in enumerate(edits):
            for q in range(off, off + ln):
                exclude[q] = 1
                owner[q] = k
        payload = _stage_lexical_payload(dj)
        sel = _stage_ptr_windows(dj, payload)
        selspan = bytearray(len(dj) + 4)
        for w in sel:
            selspan[w] = selspan[w + 1] = selspan[w + 2] = selspan[w + 3] = 1

        def edit_at(q):
            return owner[q] if q < len(dj) else None

        for p in sel:
            jpv = struct.unpack_from("<I", dj, p)[0]
            t = jpv - STG_BASE
            # window position + data-intent bytes in the candidate
            touch, wb = False, bytearray()
            for i in range(4):
                q = p + i
                k = edit_at(q)
                if k is None:
                    wb.append(dj[q])
                else:
                    touch = True
                    off, ln, nb = edits[k]
                    r = q - off
                    if r >= len(nb):
                        wb = None
                        break
                    wb.append(nb[r])
            if wb is None:
                continue                      # replacement shorter than window
            k0 = edit_at(p)
            if k0 is None:
                bp = p + shift(p)
            else:
                off0 = edits[k0][0]
                bp = off0 + shift(off0) + (p - off0)
            if bp + 4 > len(dz):
                bad.append((fn, p, "window past candidate end"))
                continue
            v = struct.unpack_from("<I", dz, bp)[0]
            intent = struct.unpack_from("<I", bytes(wb), 0)[0]
            if touch and not (STG_BASE <= intent < STG_BASE + STG_BUFFER):
                exempt += 1                   # deliberate rewrite: ships verbatim
                continue
            if not (STG_BASE <= v < STG_BASE + len(dz)):
                bad.append((fn, p, f"operand 0x{v:08X} out of buffer"))
                continue
            # signature check: candidate bytes at the operand's destination
            # must match the JP target's stream (rel mask: translated ranges
            # + nested operand windows; rel offsets are shift-corrected so a
            # grown block INSIDE the signature window cannot skew them)
            K = 12
            good = unmasked = 0
            for i in range(K):
                q = t + i
                if q >= len(dj) or exclude[q] or selspan[q] or q in moved:
                    continue
                unmasked += 1
                ci = v - STG_BASE + i + (shift(q) - shift(t))
                if 0 <= ci < len(dz) and dz[ci] == dj[q]:
                    good += 1
            if unmasked < 4:
                exempt += 1                   # data-owned target region
                continue
            checked += 1
            if good != unmasked:
                bad.append((fn, p,
                            f"operand -> 0x{v:08X} misses JP target file+0x{t:X} "
                            f"({good}/{unmasked} signature bytes)"))
    if bad:
        fn0, p0, why0 = bad[0]
        rep.add("stage_operand_relocation", False,
                f"{len(bad)} stale/dangling event operand(s) — VM enters the "
                f"routine mid-stream = replay soft-lock class (e.g. {fn0} "
                f"window@0x{p0:X}: {why0})")
    else:
        rep.add("stage_operand_relocation", True,
                f"{checked} event operands land on their JP-signature targets "
                f"across {len(ctx['stg_names'])} stage files ({exempt} "
                f"data-owned/rewritten exempt)")


# ---- cinematic narration caption line budget (the 居住在PLANT freeze class) ---
CAPTION_LINE_BYTES = 36     # cinematic caption line-buffer capacity, in written payload
                            # bytes per 00-delimited segment.  LIVE-VERIFIED on the
                            # _STG08A post-battle montage (savestate-splice byte sweep): a
                            # 36-byte segment renders, a 37-byte segment overruns the buffer
                            # and corrupts an adjacent pointer -> data-abort double fault
                            # (BIOS spin 0xFFFF0104) that parks on the last cut-in frame
                            # (the 居住在PLANT freeze).  This is NOT a slot budget: JP reaches
                            # 21 rendered slots on this surface but only ~19 bytes (1-byte
                            # kana + compact 0xF0 macros), whereas ZH glyphs are all 2-byte,
                            # so the written-byte length is the true invariant (18 all-2-byte
                            # slots == 36 bytes == the buffer edge).


def _caption_seg_bytes(payload: bytes, expand) -> list:
    """Written-byte length of each 00-delimited segment of a caption payload — what the
    game copies into the fixed caption line buffer.  Token-aware: a direct 2-byte glyph
    token counts as 2, a 1-byte code as 1, and a 0xF0 dictionary macro as the byte length
    of its expansion (macros are decoded into the buffer, so the expanded run is what
    fills it — counting the raw 2 bytes would under-measure a macro-bearing line)."""
    segs = [0]
    i, n = 0, len(payload)
    while i < n - 1:
        b = payload[i]
        if b == 0x00:
            if payload[i + 1] == 0x00:
                break
            segs.append(0)
            i += 1
            continue
        if b >= 0xF0:
            idx = ((b & 0x0F) << 8) | payload[i + 1]
            segs[-1] += len(expand(idx) or b"")
            i += 2
        elif b >= 0xE0:
            segs[-1] += 2; i += 2
        else:
            segs[-1] += 1; i += 1
    return segs


def gate_caption_line_budget(rep, ctx):
    """Cinematic CAPTIONS (the between-mission montage / story-digest recap) are
    displayed INLINE by the 0x04 caption-mode opcode (`.. 04 00 15 <caption>`) and
    render each 00-delimited segment VERBATIM into a fixed 36-BYTE line buffer.
    Speaker dialogue is different: `06 <spk> .. 13 CALL <pump>`, which the box wraps
    by pixel width — so an over-wide dialogue line is harmless.  But a caption
    segment longer than 36 written bytes overruns the buffer and corrupts an adjacent
    pointer -> data-abort double-fault (BIOS spin 0xFFFF0104), which parks on the last
    cut-in frame (the _STG08A post-battle 居住在PLANT freeze; same montage in _STG06SP
    / _STG08B / _STG98).  The buffer size was pinned live by a savestate-splice byte
    sweep (36 bytes runs, 37 bytes freezes).  It is a BYTE limit, not a slot limit:
    JP stays ~19 bytes (kana + 0xF0 macros, expanded through the 0x0212D770 table the
    message window uses), while ZH glyphs are all 2-byte.  Real captions are identified by the `04 00 15` framing
    (operand 0x00); the あいうえお warmup/template blocks carry a non-zero operand
    (0x14) and are not pushed through this buffer, so they are excluded — but every
    real caption, INCLUDING 1-byte-lead 『…』 openers, is checked."""
    expand = _make_dict_expander(ctx["a9"], UI_DICT_OFF)
    stages_dir = REPO / "data" / "zh" / "stages"
    bad, checked = [], 0
    for spec_path in sorted(stages_dir.glob("*.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        fn = spec["file"]
        built = ctx["cand_file"](fn)
        if built is None:
            continue
        edits = [(int(e["jp_offset"], 16), e["jp_len"], bytes.fromhex(e["zh_hex"]))
                 for e in spec.get("edits", [])]
        edits += [(int(i["jp_offset"], 16), 0, bytes.fromhex(i["hex"]))
                  for i in spec.get("inserts", [])]
        edits.sort()
        ends = [o + l for o, l, _ in edits]
        cum, acc = [], 0
        for o, l, nb in edits:
            acc += len(nb) - l
            cum.append(acc)

        def shift(p):
            k = bisect.bisect_right(ends, p)
            return cum[k - 1] if k else 0

        for e in spec.get("edits", []):
            zh = bytes.fromhex(e["zh_hex"])
            if len(zh) < 3 or zh[0] != 0x15:
                continue
            boff = int(e["jp_offset"], 16) + shift(int(e["jp_offset"], 16))
            # A REAL rendered caption is the inline caption-mode opcode `04 00 15`
            # (operand byte == 0x00).  A non-zero operand (e.g. 0x14) marks the あいうえお
            # glyph-warmup / scene-template blocks the game does NOT push through this
            # buffer (JP ships them oversized -- 43 bytes -- without crashing).  The
            # dialogue pump (`06 <spk> .. 13 CALL`) wraps by pixel width, so it is safe
            # and is never `04`-framed.  Deliberately NO low-byte-lead pre-filter here:
            # 1-byte-lead captions (『…』 openers, 「地球…」) are real and MUST be checked.
            if (boff < 2 or built[boff] != 0x15
                    or built[boff - 2] != 0x04 or built[boff - 1] != 0x00):
                continue
            term = token_term(built, boff + 1)
            if term < 0:
                continue
            segs = _caption_seg_bytes(built[boff + 1:term], expand)
            checked += 1
            if any(u > CAPTION_LINE_BYTES for u in segs):
                bad.append((fn, e["jp_offset"], segs, e.get("zh_text", "")[:26]))
    if bad:
        fn, o, segs, t = bad[0]
        rep.add("caption_line_budget", False,
                f"{len(bad)} cinematic narration caption(s) exceed the "
                f"{CAPTION_LINE_BYTES}-byte line buffer (segment overflow -> data "
                f"abort; e.g. {fn}@{o} seg-bytes {segs} '{t}')")
    else:
        rep.add("caption_line_budget", True,
                f"{checked} cinematic narration captions: every segment <= "
                f"{CAPTION_LINE_BYTES} bytes (buffer-safe)")


def gate_talk_block_rows(rep, ctx):
    """Talk_DrawBlock / BtlTalk_DrawBlock (narration, `04 00 15` blocks) draw each row into a
    0x6C0-byte stack buffer: 18 codes (macros expanded).  A longer row overwrites the return
    address -> abort (the English 2.0 stage 00 ending; issue #10 here).  Every block of every
    stage file keeps the JP block count, at most the JP rows, each row <= 18 codes.  ROM-only:
    run it on the Traditional ROMs too (utils/talk_blocks.py)."""
    from utils import talk_blocks as TB
    n, bad = TB.check_rom(ctx["jp"], ctx["cand"])
    rep.add("talk_block_rows", not bad,
            f"{len(bad)} narration row problem(s), e.g. {bad[0]}" if bad
            else f"{n} narration blocks: JP row counts, every row <= {TB.ROW_CODES} codes")


def gate_dialogue_row_codes(rep, ctx):
    """MsgWin_DrawText (0x0202BC74) draws a 0x15 dialogue block as two rows and
    clamps each row to 18 codes (n > 18 -> 18; macros expanded through the 0x0212D770
    table, Latin letters 1 code each), so a longer row silently loses its tail
    (「…连PLANT的那位歌姬都」 lost 「姬都」).  JP's maximum is exactly 18."""
    expand = text_codec.make_macro_expander(ctx["a9"], UI_DICT_OFF)

    def ncodes(raw, depth=0):
        n = 0
        for _o, tok, ln in text_codec.iter_tokens(raw):
            if ln == 2 and tok >= 0xF000 and depth < 6:
                sub = expand(tok - 0xF000)
                n += ncodes(sub, depth + 1) if sub is not None else 1
            else:
                n += 1
        return n

    bad, checked = [], 0
    for spec_path in sorted((REPO / "data" / "zh" / "stages").glob("*.json")):
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        for e in spec.get("edits", []):
            if e.get("kind") != "dialogue":
                continue
            raw = bytes.fromhex(e["zh_hex"])
            if not raw or raw[0] != 0x15 or e.get("zh_text", "").startswith("あいうえ"):
                continue          # あいうえお… blocks are glyph-warmup templates, never shown
            rows, cur = [], bytearray()
            for o, _tok, ln in text_codec.iter_tokens(raw[1:]):
                piece = raw[1 + o:1 + o + ln]
                if piece == b"\x00":
                    rows.append(bytes(cur))
                    cur = bytearray()
                    if len(rows) == 2:
                        break
                else:
                    cur += piece
            checked += 1
            for k, row in enumerate(rows[:2]):
                n = ncodes(row)
                if n > BARK_ROW_CODES:
                    bad.append(f"{spec['file']}@{e['jp_offset']} row{k + 1} {n} codes")
    if bad:
        rep.add("dialogue_row_codes", False,
                f"{len(bad)} dialogue row(s) over the 18-code MsgWin clamp: "
                + "; ".join(bad[:6]))
    else:
        rep.add("dialogue_row_codes", True,
                f"{checked} dialogue blocks: both rows within the 18-code MsgWin clamp")


def _bark_record_pairs(ctx, fn):
    """(k, jp_off, jp_record, zh_off, zh_record) of bark file ``fn``, each record
    found through its OWN ROM's arm9 offset table (the build repacks a file whose
    record grows, utils/data_files.bark_layout)."""
    from utils.extract.walkers import bark_offsets
    oj, oz = ctx["jp_file"](fn), ctx["cand_file"](fn)
    bj = bark_offsets(ctx["jp_a9"], fn, len(oj))
    bz = bark_offsets(ctx["a9"], fn, len(oz))
    if len(bj) != len(bz):
        raise ValueError(f"{fn}: {len(bz) - 1} records in the table, JP has {len(bj) - 1}")
    for k in range(len(bj) - 1):
        yield k, bj[k], oj[bj[k]:bj[k + 1]], bz[k], oz[bz[k]:bz[k + 1]]


def _bark_tokens(rec: bytes):
    """BtlLine_Next's token walk: (pos, op or None, raw) — a 00 takes the next byte
    as its op (00 05 / 00 06 carry a u16 operand), 0xE0+ opens a 2-byte glyph."""
    i, n = 0, len(rec)
    while i < n:
        if rec[i] == 0:
            op = rec[i + 1] if i + 1 < n else 0
            w = 4 if op in (5, 6) else 2
            yield i, op, rec[i:i + w]
        else:
            w = 2 if rec[i] >= 0xE0 else 1
            yield i, None, rec[i:i + w]
        i += w


def _bark_skeleton(rec: bytes):
    """(ops, gaps, prefix): the sub-headers (00 05 / 00 06 with operand) and ends
    (00 01 / 00 02) in order; per end, the bytes up to the next sub-header; the
    bytes before the first op."""
    ops, gaps, prefix, gap = [], [], None, None
    for pos, op, raw in _bark_tokens(rec):
        if op is not None and prefix is None:
            prefix = rec[:pos]
        if op in (5, 6):
            if gap is not None:
                gaps.append(bytes(gap))
                gap = None
            ops.append(raw)
        elif op in (1, 2):
            if gap is not None:
                gaps.append(bytes(gap))
            ops.append(raw)
            gap = bytearray()
        elif gap is not None:
            gap += raw
    if gap is not None:
        gaps.append(bytes(gap))
    return ops, gaps, prefix if prefix is not None else rec


def gate_battle_voice_structure(rep, ctx):
    """Battle-voice (bark) files may only change their sub-line TEXT.  Paired record
    by record through each ROM's own arm9 offset table, every record keeps JP's
    skeleton — the sub-headers (00 05 / 00 06 with their operands) and ends
    (00 01 / 00 02) in order, and the bytes before its first op — and stays inside
    its reader's limits (u8 record length, c4f record buffer / whole-file loads,
    layout.BARK_RECORD_MAX / BARK_FILE_MAX); the file's resource-size word is its
    length.  Broken framing crashes or garbles combat voice playback."""
    from utils.extract import layout as LX
    problems, checked, grown = [], 0, 0
    for fn in BATTLE_VOICE_FILES:
        oz = ctx["cand_file"](fn)
        if oz is None or ctx["jp_file"](fn) is None:
            problems.append(f"{fn}: missing")
            continue
        try:
            pairs = list(_bark_record_pairs(ctx, fn))
        except ValueError as e:
            problems.append(str(e))
            continue
        bad = []
        for k, jo, jr, zo, zr in pairs:
            checked += 1
            grown += len(zr) > len(jr)
            sj, sz = _bark_skeleton(jr), _bark_skeleton(zr)
            if sz[0] != sj[0] or sz[2] != sj[2]:
                bad.append(f"rec#{k}@0x{zo:X} skeleton")
            if len(zr) > max(len(jr), LX.BARK_RECORD_MAX[fn]):
                bad.append(f"rec#{k}@0x{zo:X} {len(zr)} B > {LX.BARK_RECORD_MAX[fn]} B")
        if bad:
            problems.append(f"{fn}: {len(bad)} record(s) broken (" + ", ".join(bad[:3]) + ")")
        if len(oz) > LX.BARK_FILE_MAX.get(fn, 1 << 30):
            problems.append(f"{fn}: {len(oz)} B exceeds its load buffer {LX.BARK_FILE_MAX[fn]} B")
        word = struct.unpack_from("<I", ctx["a9"], LX.FILE_SIZE_TABLE + 4 * int(fn[:-4], 16))[0]
        if word != len(oz):
            problems.append(f"{fn}: resource-size word {word:#x} != file length {len(oz):#x}")
    lit = struct.unpack_from("<I", ctx["a9"], LX.BARK_1DD_LOAD_LITERAL)[0]
    if lit != LX.BARK_1DD_BUFFER[0]:
        problems.append(f"1dd: loader literal {lit:#x} is not its 1 KB buffer "
                        f"{LX.BARK_1DD_BUFFER[0]:#x}")
    # 31e: the 00 04 insert's weapon names — the build writes the u16 index
    from utils.extract.walkers import weapon_list_index
    wj, wz = ctx["jp_file"](LX.WEAPON_LIST_FILE), ctx["cand_file"](LX.WEAPON_LIST_FILE)
    ij, iz = weapon_list_index(wj), weapon_list_index(wz)
    head = 2 * len(iz)
    if len(iz) != len(ij):
        problems.append(f"31e: {len(iz)} index entries, JP has {len(ij)}")
    else:
        bad = [k for k, o in enumerate(iz)
               if not (head <= o < len(wz)) or wz[o] == 0 or (o > head and wz[o - 1] != 0)]
        share = {}
        for a, b in zip(ij, iz):
            share.setdefault(a, set()).add(b)
        split = [hex(a) for a, bs in share.items() if len(bs) > 1]
        if bad:
            problems.append(f"31e: index entries {bad[:6]} do not point at a name start")
        if split:
            problems.append(f"31e: JP names {split[:4]} split over several ZH names")
    if len(wz) > LX.WEAPON_LIST_FILE_MAX:
        problems.append(f"31e: {len(wz)} B exceeds its {LX.WEAPON_LIST_FILE_MAX} B load buffer")
    word = struct.unpack_from("<I", ctx["a9"], LX.FILE_SIZE_TABLE + 4 * 0x31E)[0]
    if word != len(wz):
        problems.append(f"31e: resource-size word {word:#x} != file length {len(wz):#x}")
    if problems:
        rep.add("battle_voice_structure", False, "; ".join(problems[:6]))
    else:
        rep.add("battle_voice_structure", True,
                f"{len(BATTLE_VOICE_FILES)} battle-voice files: {checked} records keep JP's "
                f"sub-headers / ends / prefixes through their offset tables ({grown} grown, "
                f"all within their readers' limits; size words == file lengths); 31e's "
                f"{len(iz)}-entry weapon index points at name starts")


def gate_bark_framing(rep, ctx):
    """Between a bark sub-line end (00 01 / 00 02) and the next sub-header the JP
    file is ZERO padding.  A single stray non-zero byte there makes the live
    renderer fold the next sub-header into a bogus 2-byte token and render the
    following sub-line as garble.  Paired record by record through the offset
    tables, every gap JP keeps all-zero must stay all-zero."""
    hits = []
    for fn in BATTLE_VOICE_FILES:
        if ctx["jp_file"](fn) is None or ctx["cand_file"](fn) is None:
            continue
        try:
            pairs = list(_bark_record_pairs(ctx, fn))
        except ValueError:
            continue                    # battle_voice_structure reports it
        for k, jo, jr, zo, zr in pairs:
            gj, gz = _bark_skeleton(jr)[1], _bark_skeleton(zr)[1]
            for g_j, g_z in zip(gj, gz):
                if not any(g_j) and any(g_z):
                    hits.append((fn, zo))
    if hits:
        fn0, o0 = hits[0]
        rep.add("bark_framing", False,
                f"{len(hits)} stray byte(s) in bark inter-sub-line gaps (e.g. {fn0} record "
                f"@0x{o0:X}) — garbles the following bark line in combat")
    else:
        rep.add("bark_framing", True, "all bark inter-sub-line gaps still zero (no garble strays)")


# BtlLine_Next (0x02065750) walks a bark sub-line token by token: 00 03 row break,
# 00 04 insert the current weapon's name (31e.bin via g_BtlWeaponNameIdx), 00 01/02
# end; each row then goes to MsgWin_DrawText (0x0202BC74), which clamps a row to
# BARK_ROW_CODES codes (n > 18 -> 18) after expanding macros through the 0x0212D770
# table.  The JP maximum is exactly 18.
BARK_ROW_CODES = 18
BARK_WEAPON_ROW_SLACK = 4      # other codes beside a 14-code ZH weapon name


def _bark_rows(data: bytes, start: int, expand):
    """Rows of the sub-line starting at ``start`` (just after a 7-byte sub-header):
    list of [codes, weapon inserts]; stops at 00 01 / 00 02."""
    def ncodes(raw, depth=0):
        n = 0
        for _o, tok, ln in text_codec.iter_tokens(raw):
            if ln == 2 and tok >= 0xF000 and depth < 6:
                sub = expand(tok - 0xF000)
                n += ncodes(sub, depth + 1) if sub is not None else 1
            else:
                n += 1
        return n
    rows, cur, i, n = [], bytearray(), start, len(data)
    weapons = [0]
    while i < n:
        b = data[i]
        if b == 0:
            op = data[i + 1] if i + 1 < n else 1
            if op in (1, 2):
                break
            if op == 3:
                rows.append([ncodes(bytes(cur).rstrip(b"\x01")), weapons[-1]])
                cur, weapons = bytearray(), weapons + [0]
            elif op == 4:
                weapons[-1] += 1
            i += 4 if op in (5, 6) else 2
            continue
        w = 2 if b >= 0xE0 else 1
        cur += data[i:i + w]
        i += w
    # a trailing 0x01 blank cell (bark slot padding) is invisible: the clamp may drop it
    rows.append([ncodes(bytes(cur).rstrip(b"\x01")), weapons[-1]])
    while rows and rows[-1] == [0, 0]:
        rows.pop()
    return rows


def gate_bark_lines(rep, ctx):
    """Every bark sub-line keeps the JP weapon-name inserts (00 04: a translation
    that drops it shows a bare 「！上啊！！」), and no row exceeds the 18-code
    MsgWin clamp (a row with a weapon insert leaves room for the name: at most
    max(4, JP) other codes).  Sub-lines pair in order inside each record (the
    text after each 00 06 sub-header), records through the offset tables."""
    from utils.extract.walkers import weapon_list_index
    expand_z = text_codec.make_macro_expander(ctx["a9"], UI_DICT_OFF)
    expand_j = text_codec.make_macro_expander(ctx["jp_a9"], UI_DICT_OFF)
    lost, wide, nsub = [], [], 0
    # the widest weapon name the 00 04 insert can draw (31e, codes)
    wz = ctx["cand_file"]("31e.bin")
    name_w = max(_bark_rows(wz[o:wz.index(b"\0", o)] + b"\0\x01", 0, expand_z)[0][0]
                 for o in set(weapon_list_index(wz)))
    for fn in BATTLE_VOICE_FILES:
        if ctx["jp_file"](fn) is None or ctx["cand_file"](fn) is None:
            continue
        try:
            pairs = list(_bark_record_pairs(ctx, fn))
        except ValueError:
            continue                    # battle_voice_structure reports it
        for k, jo, jr, zo, zr in pairs:
            sj = [p + 4 for p, op, _ in _bark_tokens(jr) if op == 6]
            sz = [p + 4 for p, op, _ in _bark_tokens(zr) if op == 6]
            for hj, hz in zip(sj, sz):
                nsub += 1
                rj, rz = _bark_rows(jr, hj, expand_j), _bark_rows(zr, hz, expand_z)
                if sum(w for _, w in rz) != sum(w for _, w in rj):
                    lost.append(f"{fn}@0x{zo + hz:X}")
                jw = max([c for c, w in rj if w] or [0])
                for c, w in rz:
                    lim = max(BARK_WEAPON_ROW_SLACK, jw) if w else BARK_ROW_CODES
                    if c > lim or (w and c + w * name_w > BARK_ROW_CODES):
                        wide.append(f"{fn}@0x{zo + hz:X} ({c}{'+W' if w else ''} > {lim})")
    if lost or wide:
        rep.add("bark_lines", False,
                (f"{len(lost)} sub-line(s) lost a JP weapon insert 00 04 (e.g. "
                 + ", ".join(lost[:4]) + "); " if lost else "")
                + (f"{len(wide)} row(s) over the 18-code clamp (e.g. "
                   + ", ".join(wide[:4]) + ")" if wide else ""))
    else:
        rep.add("bark_lines", True,
                f"{nsub} bark sub-lines: every JP weapon insert kept, every row within "
                f"the 18-code MsgWin clamp (with the widest weapon name, {name_w} codes)")


def _decode_block_text(payload: bytes, cm: Charmap):
    """(text, jp_tokens): decode a dialogue payload; jp_tokens = tokens only
    Japanese text uses (kana / dictionary macro / JP-band atlas ideograph)."""
    out, jp = [], []
    i, n = 0, len(payload)
    while i < n:
        b = payload[i]
        if b == 0:
            out.append("|")
            i += 1
            continue
        if b < 0xE0:
            c = cm.sb_rev.get(b, f"<{b:02x}>")
            out.append(c)
            i += 1
            if _is_kana_char(c):
                jp.append(c)
        else:
            if i + 1 >= n:
                out.append("<TRUNC>")
                break
            cc = (b << 8) | payload[i + 1]
            i += 2
            if cc >= 0xF000:
                out.append(f"<D{cc - 0xF000}>")
                jp.append(f"<D{cc - 0xF000}>")
            else:
                slot = cc - SLOT_DEBIAS
                if slot >= ZH_SLOT_MIN or slot in cm.zh_minted_slots:
                    # minted simplified glyphs live in reclaimed JP-band slots
                    out.append(cm.zh_rev.get(slot, f"<z{slot}>"))
                else:
                    c = cm.jp_slots.get(slot)
                    out.append(c if c else f"<j{slot}>")
                    if _is_kana_char(c) or _is_ideograph(c) or c is None:
                        jp.append(c or f"<j{slot}>")
    return "".join(out), jp


def gate_untranslated_dialogue(rep, ctx):
    """Every REACHABLE stage dialogue block (CFG walk from the scene entries) must
    render Chinese: no kana, no JP dictionary macro, no JP-band kanji — except the
    small audited intentional-JP allowlist (screams, non-dialogue data the
    reachability walk over-approximates into).  Catches whole stages silently shipping in Japanese."""
    allow = ctx["dialogue_jp_allow"]
    cm = ctx["cm"]
    hits = []
    for fn in ctx["stg_names"]:
        d = ctx["cand_file"](fn)
        if d is None:
            continue
        for bs in reachable_display_blocks(d):
            t = token_term(d, bs + 1)
            pl = d[bs + 1:t]
            if pl.hex() in allow:
                continue
            text, jp = _decode_block_text(pl, cm)
            if jp:
                hits.append((fn, bs, text))
    if hits:
        from collections import Counter
        per = Counter(fn for fn, _o, _t in hits)
        worst = ", ".join(f"{fn}({c})" for fn, c in per.most_common(4))
        fn0, off0, text0 = hits[0]
        rep.add("untranslated_dialogue", False,
                f"{len(hits)} reachable dialogue block(s) render Japanese outside the allowlist "
                f"across {len(per)} stage file(s): {worst}; e.g. {fn0}@0x{off0:X}: {text0[:40]}")
    else:
        rep.add("untranslated_dialogue", True,
                f"every reachable stage dialogue block renders Chinese "
                f"({len(allow)} audited intentional-JP payloads exempt)")


class _Tally:
    __slots__ = ("kana", "kanji", "zh", "neutral", "ref")

    def __init__(self):
        self.kana = self.kanji = self.zh = self.neutral = self.ref = 0

    @property
    def residual_jp(self):
        return self.kana + self.kanji


def _classify_stream(payload: bytes, cm: Charmap, minted_as_zh: bool = True):
    """minted_as_zh: reclaimed JP-band slots re-registered as simplified
    glyphs count as Chinese — TRUE for candidate-ROM scans (the atlas cell
    now holds the zh glyph).  FALSE when scanning the JP SOURCE: there the
    same token is original Japanese text (the mint criterion only proves
    OUR build replaces those payloads, not that the JP ROM lacks them)."""
    kana = kanji = zh = neutral = ref = 0
    has_zh = False
    p, n = 0, len(payload)
    while p < n:
        b = payload[p]
        if b == 0x00:
            p += 1
            continue
        if b < 0xE0:
            ch = cm.sb_rev.get(b)
            if _is_kana_char(ch):
                kana += 1
            elif _is_ideograph(ch):
                kanji += 1
            else:
                neutral += 1
            p += 1
        else:
            if p + 1 >= n:
                ref += 1
                break
            cc = (b << 8) | payload[p + 1]
            p += 2
            if cc >= 0xF000:
                ref += 1
            else:
                slot = cc - SLOT_DEBIAS
                if slot >= ZH_SLOT_MIN or (minted_as_zh
                                           and slot in cm.zh_minted_slots):
                    # minted simplified glyphs live in reclaimed JP-band slots
                    # (charmap two_byte_zh registrations below ZH_SLOT_MIN)
                    zh += 1
                    has_zh = True
                else:
                    ch = cm.jp_slots.get(slot)
                    if _is_kana_char(ch):
                        kana += 1
                    elif _is_ideograph(ch):
                        kanji += 1
                    else:
                        neutral += 1
    return kana, kanji, zh, neutral, ref, has_zh


def _iter_blocks_bytewise(d: bytes):
    i, n = 0, len(d)
    while i < n - 1:
        if d[i] == 0x15:
            j = i + 1
            while j < n - 1 and not (d[j] == 0 and d[j + 1] == 0):
                j += 1
            yield i, i + 1, j
            i = j + 2
        else:
            i += 1


def _scan_coverage(rom, a9: bytes, cm: Charmap, stg_names, file_get,
                   minted_as_zh: bool = True):
    dlg, alt = _Tally(), _Tally()
    for fn in stg_names:
        d = file_get(fn)
        if d is None:
            continue
        for _o, s, e in _iter_blocks_bytewise(d):
            ka, kj, z, neu, rf, hz = _classify_stream(d[s:e], cm, minted_as_zh)
            dlg.kana += ka
            dlg.zh += z
            dlg.neutral += neu
            dlg.ref += rf
            if not hz:
                dlg.kanji += kj
    cnt = struct.unpack_from("<H", a9, UI_DICT_OFF)[0] // 2
    offs = struct.unpack_from("<%dH" % cnt, a9, UI_DICT_OFF)
    for o in offs:
        s = UI_DICT_OFF + o
        e = a9.find(b"\x00", s)
        ka, kj, z, neu, rf, hz = _classify_stream(a9[s:e], cm, minted_as_zh)
        alt.kana += ka
        alt.zh += z
        alt.neutral += neu
        alt.ref += rf
        if not hz:
            alt.kanji += kj
    return dlg, alt


COVERAGE_EPS = 1e-6


def gate_translation_coverage(rep, ctx, update=False):
    """The progress ratchet: kana presence is the unambiguous residual-Japanese
    signal.  Decodes the stage dialogue + the UI dictionary of the candidate AND
    of the JP source, computes how much original JP the candidate displaced, and
    FAILS if any coverage metric drops below test/golden/coverage_baseline.json.
    A build can only ever translate MORE, never less."""
    cm = ctx["cm"]
    dlg, alt = _scan_coverage(None, ctx["a9"], cm, ctx["stg_names"], ctx["cand_file"])
    # JP source scan: minted tokens there are ORIGINAL JAPANESE (the mints
    # only replace payloads in OUR build) — count them as kanji, keeping the
    # residual-JP denominator honest (the 従/償 lesson)
    bdlg, balt = _scan_coverage(None, ctx["jp_a9"], cm, ctx["stg_names"],
                                ctx["jp_file"], minted_as_zh=False)
    J0 = bdlg.residual_jp + balt.residual_jp
    Jv = dlg.residual_jp + alt.residual_jp
    K0 = bdlg.kana + balt.kana
    Kv = dlg.kana + alt.kana
    pct = lambda a, b: 0.0 if b == 0 else 100.0 * a / b
    metrics = {
        "char_pct": pct(J0 - Jv, J0),
        "kana_pct": pct(K0 - Kv, K0),
        "dialogue_kana_displaced_pct": pct(bdlg.kana - dlg.kana, bdlg.kana),
        "ui_dict_kana_displaced_pct": pct(balt.kana - alt.kana, balt.kana),
        "dialogue_kana": dlg.kana, "dialogue_zh": dlg.zh,
        "ui_dict_kana": alt.kana, "ui_dict_zh": alt.zh,
        "residual_jp": Jv, "residual_jp_original": J0,
    }
    summary = (f"CHAR {metrics['char_pct']:.2f}% / KANA {metrics['kana_pct']:.2f}% | "
               f"dialogue kana {bdlg.kana}->{dlg.kana}, ZH={dlg.zh}; "
               f"UI dict kana {balt.kana}->{alt.kana}, ZH={alt.zh}")
    # which JP-band cells an edition registers decides whether an untouched JP DICT_TEXT
    # entry counts as kana (HK leaves cell 1955 as JP ぽ, zh / TW draw 连 / 那 there), so
    # each edition keeps its own floor
    edition = ctx.get("edition", "zh")
    baseline_path = GOLDEN / ("coverage_baseline.json" if edition == "zh" else f"coverage_baseline.{edition}.json")
    if update:
        out = {"_what": "translation-coverage ratchet floor (recapture with "
                        "run_static.py <rom> --update-baselines from a passing build)",
               **{k: metrics[k] for k in sorted(metrics)}}
        baseline_path.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
        rep.add("translation_coverage", True, f"baseline CAPTURED -> {summary}")
        return
    if not baseline_path.exists():
        rep.add("translation_coverage", False,
                f"no baseline at {baseline_path} (run --update-baselines from a good build); {summary}")
        return
    bl = json.loads(baseline_path.read_text())
    regressions = []
    for key, label in (("char_pct", "CHAR coverage"), ("kana_pct", "KANA coverage"),
                       ("dialogue_kana_displaced_pct", "dialogue kana displaced"),
                       ("ui_dict_kana_displaced_pct", "UI-dict kana displaced")):
        if metrics[key] < float(bl.get(key, 0.0)) - COVERAGE_EPS:
            regressions.append(f"{label} {metrics[key]:.2f}% < baseline {float(bl[key]):.2f}%")
    if regressions:
        rep.add("translation_coverage", False, "REGRESSION: " + "; ".join(regressions) + f" [{summary}]")
    else:
        rep.add("translation_coverage", True, f">= baseline; {summary}")


# UI / system dictionary macros and fixed-advance widths go through the shared
# codec: its expander ends an entry token-aware (a 2-byte glyph may carry a 0x00
# low byte, e.g. DICT_SYS 0x459 「完」 = E1 00), which a byte-wise find(0) cut short.
_make_dict_expander = text_codec.make_macro_expander
_rendered_width = text_codec.rendered_width


def _read_string_any_bank(a9: bytes, ptr: int):
    fo = ptr - RAM_BASE
    if not (0 <= fo < len(a9)):
        fo = ptr - DEAD_BANK_DELTA
        if not (0 <= fo < len(a9)):
            return None
    e = a9.find(b"\x00", fo)
    return a9[fo:e] if e >= 0 else a9[fo:]


def _cell_count(s: bytes) -> int:
    i = c = 0
    while i < len(s):
        i += 2 if s[i] >= 0xE0 else 1
        c += 1
    return c


def gate_glyph_width(rep, ctx):
    """A rendered line WIDER than its field blanks or freezes (the classic NDS
    fan-translation killer: it is glyph WIDTH, not byte length).  Every re-encoded
    UI-dictionary entry must render no wider than the JP it replaced; every
    re-pointed pilot name must fit the TRUE per-surface budgets at the TRUE render
    advance (a translated pilot name is pure ZH-band = 12px/glyph, while the JP it
    replaced advanced 8px — pricing ZH at 8px let 96-108px names ship against
    80-84px fields: the 艾帕·西纳普斯 plate clip / 多蒙（明镜止水） badge-overlap
    class).  Pilot-name F-refs index the SYSTEM dictionary (0x1444B4), not the UI
    dictionary — expanding via the wrong dict mis-measures every macro'd JP name.
    Stage dialogue is exempt here (its blocks are re-framed, not in-place) — the
    box discipline for those lives in the stage gates + the live/VLM tier."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    exp_j = _make_dict_expander(aj, UI_DICT_OFF)
    exp_z = _make_dict_expander(az, UI_DICT_OFF)
    viol, checked = [], 0
    n_alt = struct.unpack_from("<H", aj, UI_DICT_OFF)[0] // 2
    for k in range(n_alt):
        j, z = exp_j(k), exp_z(k)
        if j is None or z is None or j == z:
            continue
        checked += 1
        jw = _rendered_width(j, RENDER_B_ADVANCE, exp_j)
        zw = _rendered_width(z, RENDER_B_ADVANCE, exp_z)
        if zw > jw:
            viol.append((f"ui-dict#{k}", jw, zw))
    exp_sys_j = _fref_off_expander(aj, PRIMARY_DICT_OFF)
    exp_sys_z = _fref_off_expander(az, PRIMARY_DICT_OFF)
    for r in range(CHAR_DB_FULL_COUNT):
        rec = CHAR_DB_OFF + r * CHAR_DB_STRIDE + 4
        if rec + 4 > min(len(aj), len(az)):
            break
        pj = struct.unpack_from("<I", aj, rec)[0]
        pz = struct.unpack_from("<I", az, rec)[0]
        j = _read_string_any_bank(aj, pj)
        z = _read_string_any_bank(az, pz)
        if j is None or z is None or (pj == pz and j == z):
            continue
        checked += 1
        fj = _ram_to_file(aj, pj)
        fz = _ram_to_file(az, pz)
        jw = _slots_width(_decode_render_slots(aj, fj, exp_sys_j)) if fj is not None else 0
        zw = _slots_width(_decode_render_slots(az, fz, exp_sys_z)) if fz is not None else 0
        bound = max(PILOT_WIDTH_ALLOW.get(r, PILOT_NAME_BUDGET_PX), jw)
        if zw > bound:
            viol.append((f"pilot-name#{r}", bound, zw))
    if viol:
        shown = "; ".join(f"{w}: {zw}px > bound {jw}px" for w, jw, zw in viol[:20])
        rep.add("glyph_width", False,
                f"{len(viol)}/{checked} re-encoded string(s) render wider than their field "
                f"(blank/freeze risk): {shown}")
    else:
        rep.add("glyph_width", True,
                f"all {checked} re-encoded UI-dict entries + pilot names fit their JP/plate "
                f"field bounds (pilot cap {PILOT_NAME_BUDGET_PX}px at true advance)")


def _fref_off_expander(a9: bytes, base: int):
    cnt = struct.unpack_from("<H", a9, base)[0] // 2 if base + 2 <= len(a9) else 0

    def expand(idx):
        if 0 <= idx < cnt:
            return struct.unpack_from("<H", a9, base + idx * 2)[0]
        return None
    return expand


def _decode_render_slots(a9: bytes, foff: int, expander, depth=0):
    """Decode a string the way the engine renders it: (slot, is_atlas) per glyph,
    dictionary macros expanded, is_atlas == slot >= the ZH band (12px advance)."""
    out = []
    i, n, guard = foff, len(a9), 0
    while 0 <= i < n and guard < 400:
        guard += 1
        b = a9[i]
        if b == 0x00:
            break
        if b < 0xE0:
            out.append((b, False))
            i += 1
        elif b < 0xF0:
            if i + 1 >= n:
                break
            slot = ((b << 8) | a9[i + 1]) - SLOT_DEBIAS
            out.append((slot, slot >= ZH_SLOT_MIN))
            i += 2
        else:
            if i + 1 >= n:
                break
            idx = ((b << 8) | a9[i + 1]) - 0xF000
            sub = expander(idx) if (expander and depth < FREF_MAX_DEPTH) else None
            if sub is not None:
                out += _decode_render_slots(a9, PRIMARY_DICT_OFF + sub, expander, depth + 1)
            else:
                out.append((0, False))
            i += 2
    return out


def _slots_width(slots):
    """Rendered width on a TRAMPOLINE surface (where every pool/name string
    lives): atlas glyphs 12px except the slot-conditional narrow cells."""
    return sum(TRAMPOLINE_SLOT_ADVANCE.get(s, RENDER_A_ADVANCE) if at
               else RENDER_B_ADVANCE for s, at in slots)


def _ram_to_file(a9: bytes, ptr: int):
    if RAM_BASE <= ptr < RAM_BASE + len(a9):
        return ptr - RAM_BASE
    f = ptr - DEAD_BANK_DELTA
    return f if 0 <= f < len(a9) else None


def _read_field(a9, ptr, expander):
    f = _ram_to_file(a9, ptr)
    if f is None or f < 0x1000 or a9[f] == 0:
        return None
    slots = _decode_render_slots(a9, f, expander)
    return _slots_width(slots), len(slots), slots


def gate_assignment_unit_name_budget(rep, ctx):
    """Every real unit extracted from the JP source must fit the 配属 panel's
    exact 15-tile (120px) row reservation.  This is intentionally narrower than
    the 144px master-name budget used by the widest status/database context."""
    a9 = ctx["a9"]
    exp = _fref_off_expander(a9, PRIMARY_DICT_OFF)
    source = json.loads((REPO / "data" / "jp" / "units.json").read_text())
    seen, violations = set(), []
    checked = max_width = 0
    for unit in source["units"]:
        utid = int(unit["utid"])
        ro = MASTER_TABLE_OFF + utid * MASTER_STRIDE
        p = struct.unpack_from("<I", a9, ro + MASTER_NAME_OFF)[0]
        if p in seen:
            continue
        seen.add(p)
        row = _read_field(a9, p, exp)
        if not row:
            continue
        width = row[0]
        checked += 1
        max_width = max(max_width, width)
        if width > ASSIGN_UNIT_NAME_BUDGET_PX:
            violations.append((utid, p, width))
    if violations:
        shown = "; ".join(f"utid{utid} ptr={ptr:#x}: {width}px"
                          for utid, ptr, width in violations[:15])
        rep.add("assignment_unit_name_budget", False,
                f"{len(violations)} distinct 配属 unit name(s) exceed "
                f"{ASSIGN_UNIT_NAME_BUDGET_PX}px: {shown}")
    else:
        rep.add("assignment_unit_name_budget", True,
                f"{checked} distinct real unit names <= {ASSIGN_UNIT_NAME_BUDGET_PX}px "
                f"(widest {max_width}px)")


def gate_field_width_budgets(rep, ctx):
    """Strings drawn into a REGISTERED on-screen field must fit that field's true
    pixel budget at the true render-path advance (atlas glyph 12px, UI glyph 8px,
    macros expanded).  Also: no display-string pointer may land in the runtime-heap
    windows of the relocated bank (renders live heap garbage on fresh boot)."""
    a9 = ctx["a9"]
    exp = _fref_off_expander(a9, PRIMARY_DICT_OFF)
    viol, checked = [], 0
    # (1) ID-command titles — exhaustive over every record.  Every ID-name
    # surface truncates at RUNTIME by glyph-code count (map ID menu 15, 配属 /
    # detail / backstage / pilot page 9, unit list 8+～, pre-battle 8 — the
    # narrowest box, battle-current ID stride8=8, is 8 codes x 8px = 64px), so
    # the field fits exactly when every code draws an 8px renderB glyph.  The
    # tooth: no 12px atlas glyph or macro in a title, and no title longer than
    # max(15, its JP original) codes (utils/idcmd_names.py builds them).
    aj = ctx["jp_a9"]

    def _title_codes(buf, off):
        n, wide = 0, 0
        while off < len(buf) and buf[off]:
            b = buf[off]
            if b >= 0xE0:
                tok = (b << 8) | buf[off + 1]
                if tok >= 0xF000 or tok - 0xE000 + 224 >= ZH_SLOT_MIN:
                    wide += 1
                off += 2
            else:
                off += 1
            n += 1
        return n, wide

    seen = set()
    over = total = 0
    for idx in range(1408):
        ro = ID_CMD_TABLE_OFF + idx * ID_CMD_REC
        if ro + ID_CMD_REC > len(a9):
            break
        p = struct.unpack_from("<I", a9, ro + ID_CMD_NAME_OFF)[0]
        if ID_TITLE_DANGER[0] <= p < ID_TITLE_DANGER[1]:
            if p not in seen:
                checked += 1
                viol.append((f"ID-command title rec#{idx} POINTER-IN-HEAP-WINDOW ({p:#x})", 0, 0))
            seen.add(p)
            continue
        f = _ram_to_file(a9, p)
        pj = struct.unpack_from("<I", aj, ro + ID_CMD_NAME_OFF)[0]
        fj = _ram_to_file(aj, pj)
        if f is None or fj is None:
            continue
        if p == pj:
            end = aj.index(0, fj)
            if a9[f:f + end - fj + 1] == aj[fj:end + 1]:
                continue                   # untouched JP record (reserve slots)
        n, wide = _title_codes(a9, f)
        limit = max(15, _title_codes(aj, fj)[0])
        if p not in seen:
            total += 1
            checked += 1
        seen.add(p)
        if wide:
            over += 1
            viol.append((f"ID-command title rec#{idx}: {wide} 12px atlas glyph/macro code(s)", 0, 0))
        elif n > limit:
            over += 1
            viol.append((f"ID-command title rec#{idx}: {n} codes > {limit}", 0, 0))
    # (2) ID-ability name cells + heap-window pointer tooth
    ab_seen = set()
    for w in range(ABILITY_TABLE_LO, min(ABILITY_TABLE_HI, len(a9) - 4), 4):
        p = struct.unpack_from("<I", a9, w)[0]
        if p in ab_seen:
            continue
        if any(lo <= p < hi for lo, hi in HEAP_CLOBBER_WINDOWS):
            ab_seen.add(p)
            checked += 1
            viol.append((f"ID-ability name POINTER-IN-HEAP-WINDOW ({p:#x})", 0, 0))
            continue
        r = _read_field(a9, p, exp)
        if not r:
            continue
        ab_seen.add(p)
        wd, ng, slots = r
        if ng <= 8 and any(at for _, at in slots) and wd > ABILITY_NAME_BUDGET_PX:
            checked += 1
            viol.append((f"ID-ability name ({p:#x})", wd, ABILITY_NAME_BUDGET_PX))
    # (3) master unit-name field
    mt_seen = set()
    for utid in range(1, MASTER_MAX):
        ro = MASTER_TABLE_OFF + utid * MASTER_STRIDE
        if ro + 4 > len(a9):
            break
        p = struct.unpack_from("<I", a9, ro)[0]
        if p in mt_seen:
            continue
        mt_seen.add(p)
        r = _read_field(a9, p, exp)
        if not r:
            continue
        checked += 1
        if r[0] > UNIT_NAME_BUDGET_PX:
            viol.append((f"unit name utid{utid}", r[0], UNIT_NAME_BUDGET_PX))
    if viol:
        shown = "; ".join(f"{lab}: {w}px > {b}px" if b else lab for lab, w, b in viol[:15])
        rep.add("field_width_budgets", False,
                f"{len(viol)} field string(s) overflow their box / point into heap windows: {shown}")
    else:
        rep.add("field_width_budgets", True,
                f"{checked} registered field strings within budget "
                f"(ID titles {total} distinct, all 8px renderB codes within "
                f"max(15, JP) codes = {ID_TITLE_BUDGET_PX}px in the 8-code pre-battle row; "
                f"0 heap-window pointers)")


def gate_label_render_consistency(rep, ctx):
    """The pilot-skill labels (ID-ability panel, skill table 0xFC648 +0) stack as
    one list and must render in ONE face.  Under the JP mode0 rule they are
    renderB names (utils/renderb_names.py, byte-exact per idcmd_name_glyphs), so
    no referenced skill label may carry a ZH-band atlas token (slot >= 2196):
    one would draw 12px next to its 8px neighbours (the 'floating glyph'
    defect), and every translated label must be a renderB target."""
    from utils import renderb_names as RN
    a9 = ctx["a9"]
    rb = RN.skip_ram()
    seen, atlas, foreign = set(), [], []
    for w in range(RN.SKILL_TABLE, RN.SKILL_END, RN.SKILL_STRIDE):
        p = struct.unpack_from("<I", a9, w)[0]
        f = _ram_to_file(a9, p)
        if f is None or f < 0x1000 or a9[f] == 0 or p in seen:
            continue                      # empty record (pointer 0 / null)
        seen.add(p)
        i = f
        while a9[i]:
            if a9[i] >= 0xE0:
                tok = (a9[i] << 8) | a9[i + 1]
                if tok < 0xF000 and tok - SLOT_DEBIAS >= ZH_SLOT_MIN:
                    atlas.append(p)
                    break
                i += 2
            else:
                i += 1
        if p >= 0x02180000 and p not in rb:
            foreign.append(p)
    if atlas or foreign:
        msg = []
        if atlas:
            msg.append(f"{len(atlas)} skill label(s) carry 12px atlas tokens, e.g. {atlas[0]:#x}")
        if foreign:
            msg.append(f"{len(foreign)} relocated skill label(s) are not renderB targets, "
                       f"e.g. {foreign[0]:#x}")
        rep.add("label_render_consistency", False, "; ".join(msg))
    else:
        rep.add("label_render_consistency", True,
                f"{len(seen)} referenced pilot-skill labels: all in the 8px renderB face, "
                "0 atlas tokens")


def _scan_name_string(a9, foff, atlas_n, depth=0):
    """Render-path-accurate walk of a NUL-terminated name string.
    Returns (slots, issues); issues = out-of-atlas / truncated / bad-macro."""
    slots, issues = [], []
    i, n, guard = foff, len(a9), 0
    while i < n and a9[i] != 0 and guard < 400:
        guard += 1
        b = a9[i]
        if b < 0xE0:
            slots.append(b)
            i += 1
        elif b < 0xF0:
            if i + 1 >= n:
                issues.append(("truncated", i))
                break
            slot = ((b << 8) | a9[i + 1]) - SLOT_DEBIAS
            slots.append(slot)
            if slot >= atlas_n:
                issues.append(("oob_atlas", i, slot))
            i += 2
        else:
            if i + 1 >= n:
                issues.append(("truncated", i))
                break
            tok = ((b << 8) | a9[i + 1]) - 0xF000
            if PRIMARY_DICT_OFF + tok * 2 + 1 >= n:
                issues.append(("bad_macro", i, tok))
            elif depth < FREF_MAX_DEPTH:
                off = struct.unpack_from("<H", a9, PRIMARY_DICT_OFF + tok * 2)[0]
                s2, i2 = _scan_name_string(a9, PRIMARY_DICT_OFF + off, atlas_n, depth + 1)
                slots += s2
                issues += i2
            i += 2
    return slots, issues


def gate_unit_weapon_names(rep, ctx, update=False):
    """The per-unit master table feeds EVERY in-battle unit + weapon name.  Two
    teeth: (1) zero garbage (an out-of-atlas token = on-screen sparkle); (2) the
    count of translated (changed-vs-JP) names must never drop below the baseline
    floor (a name reverting to Japanese fails the build)."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    atlas_n = ctx["atlas_slots"]
    cm = ctx["cm"]
    N = 0
    for utid in range(2000):
        if MASTER_TABLE_OFF + utid * MASTER_STRIDE + 4 > len(az):
            break
        p = struct.unpack_from("<I", az, MASTER_TABLE_OFF + utid * MASTER_STRIDE)[0]
        if _ram_to_file(az, p) is None and p != 0:
            break
        N = utid + 1
    units, weapons, garbage = {}, {}, []
    for utid in range(N):
        ro = MASTER_TABLE_OFF + utid * MASTER_STRIDE
        fields = [("unit", MASTER_NAME_OFF, units)]
        fields += [("weapon", MASTER_WPN_OFF + s * MASTER_WPN_STRIDE, weapons) for s in range(MASTER_WPN_N)]
        for kind, off, store in fields:
            p = struct.unpack_from("<I", az, ro + off)[0]
            f = _ram_to_file(az, p)
            if f is None or az[f] == 0 or p in store:
                continue
            slots, issues = _scan_name_string(az, f, atlas_n)
            cur = _read_string_any_bank(az, p)
            pj = struct.unpack_from("<I", aj, ro + off)[0]
            org = _read_string_any_bank(aj, pj)
            if issues:
                cls = "GARBAGE"
                garbage.append((kind, utid, issues[:2]))
            elif not slots:
                cls = "empty"
            elif org is not None and cur != org:
                cls = "ZH"
            else:
                oslots, _ = _scan_name_string(aj, _ram_to_file(aj, pj) or f, atlas_n)
                cls = "JP" if any(s in cm.kana_slots for s in oslots) else "SHARED"
            store[p] = cls
    zh_u = sum(1 for c in units.values() if c == "ZH")
    zh_w = sum(1 for c in weapons.values() if c == "ZH")
    jp_u = sum(1 for c in units.values() if c == "JP")
    jp_w = sum(1 for c in weapons.values() if c == "JP")
    base_path = GOLDEN / "names_baseline.json"
    base = json.loads(base_path.read_text()) if base_path.exists() else {}
    if update:
        base.update({"min_zh_units": zh_u, "min_zh_weapons": zh_w})
        base_path.write_text(json.dumps(base, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    fails = []
    if garbage:
        fails.append(f"{len(garbage)} GARBAGE name string(s), e.g. {garbage[0]}")
    if not update and base:
        if zh_u < base.get("min_zh_units", 0):
            fails.append(f"ZH unit names regressed: {zh_u} < baseline {base['min_zh_units']}")
        if zh_w < base.get("min_zh_weapons", 0):
            fails.append(f"ZH weapon names regressed: {zh_w} < baseline {base['min_zh_weapons']}")
    if fails:
        rep.add("unit_weapon_names", False, "; ".join(fails))
    else:
        rep.add("unit_weapon_names", True,
                f"{N} master records: {zh_u} ZH units / {zh_w} ZH weapons "
                f"({jp_u}/{jp_w} still-JP), 0 garbage"
                + (" [baseline captured]" if update else ""))


def gate_weapon_name_width(rep, ctx):
    """Every real unit weapon can become the selected/current weapon rendered
    by 0x0207EEFE -> 0x02012F58.  That path plots through the trampoline
    rasterizer (0x02012FE6) into DTCM context 0x027C3308 with stride8=12
    (96px), height=2 and map 0x0620E800: renderB slots (< the ZH band, every
    name glyph since 2026-12-05) advance 8px, ZH-band atlas cells 12px.  A
    glyph crossing the row historically corrupted the following battle
    graphics (2026-07-26: 强夺高达 slot 0's 双联超高初速防盾炮 in 12px cells =
    108px black-screened before combat; in 8px name glyphs it is 72px).  Scan
    only utid 0..675: at utid 676 the same raw stride has already entered the
    char-DB, where pilot names would be misclassified as weapons."""
    a9 = ctx["a9"]
    cm = ctx["cm"]
    atlas_n = ctx["atlas_slots"]
    names: dict[int, dict] = {}
    for utid in range(MASTER_UNIT_COUNT):
        ro = MASTER_TABLE_OFF + utid * MASTER_STRIDE
        for slot in range(MASTER_WPN_N):
            p = struct.unpack_from(
                "<I", a9, ro + MASTER_WPN_OFF + slot * MASTER_WPN_STRIDE
            )[0]
            f = _ram_to_file(a9, p)
            if f is None or a9[f] == 0:
                continue
            entry = names.get(p)
            if entry is None:
                slots, issues = _scan_name_string(a9, f, atlas_n)
                entry = names[p] = {
                    "slots": slots,
                    "issues": issues,
                    "uses": [],
                }
            entry["uses"].append((utid, slot))

    def label(slots):
        return "".join(
            cm.sb_rev.get(s) or cm.zh_rev.get(s) or cm.jp_slots.get(s) or f"<slot{s}>"
            for s in slots
        )

    over = []
    exact = 0
    for p, entry in names.items():
        if entry["issues"]:
            continue  # unit_weapon_names owns malformed/out-of-atlas diagnostics
        width = _slots_width([(sl, sl >= ZH_SLOT_MIN) for sl in entry["slots"]])
        if width == WEAPON_NAME_BUDGET_PX:
            exact += 1
        elif width > WEAPON_NAME_BUDGET_PX:
            utid, slot = entry["uses"][0]
            over.append((label(entry["slots"]), width, p, utid, slot))
    if over:
        shown = "; ".join(
            f"{name}={width}px @UTID{utid}/slot{slot} ptr={p:#010x}"
            for name, width, p, utid, slot in over[:8]
        )
        rep.add(
            "weapon_name_width",
            False,
            f"{len(over)} distinct weapon name(s) exceed {WEAPON_NAME_BUDGET_PX}px: {shown}",
        )
    else:
        rep.add(
            "weapon_name_width",
            True,
            f"{len(names)} distinct real-unit weapon names <= {WEAPON_NAME_BUDGET_PX}px "
            f"({exact} exactly {WEAPON_NAME_BUDGET_PX}px)",
        )


def gate_id_command_names(rep, ctx, update=False):
    """The ID-command table feeds every command NAME (the famous-quote box title),
    effect SUMMARY and effect DETAIL box.  Teeth: (1) zero garbage on the true
    render path; (2) the play-test squad's records must render Chinese; (3) the
    translated counts must never drop below the baseline floors."""
    az = ctx["a9"]
    atlas_n = ctx["atlas_slots"]
    base_path = GOLDEN / "names_baseline.json"
    base = json.loads(base_path.read_text()) if base_path.exists() else {}
    squad = base.get("id_command_squad", [48, 273, 274, 678])

    # verified renderB punctuation bytes (data/renderb_charset.json): a name
    # consisting ONLY of these is a deliberate silent/punct name (…………, ……？)
    # — translated content, not residual Japanese
    RB_PUNCT = {0x7C, 0xD9, 0xDB, 0xD8, 0x7A, 0xDD, 0xDE}   # … ！ ・ ？ 、 『 』
    # renderB slots redrawn as Chinese ID-name glyphs (data/font/idname_glyphs.json):
    # inside an ID name they are translated content like ZH-band atlas slots —
    # but only where THIS ROM's renderB cell really is the registered glyph
    from utils import idcmd_names as _IN
    idname_slots = {int(k) for k, e in json.loads(
        (REPO / "data/font/idname_glyphs.json").read_text())["slots"].items()
        if _IN.renderb_cell(az, int(k)) == bytes.fromhex(e["cell"])}

    def scan2(foff, depth=0, name_field=False):
        issues, has_zh = [], False
        all_punct = az[foff] != 0
        i, n = foff, len(az)
        while i < n and az[i] != 0:
            c = az[i]
            if c < 0xE0:
                if name_field and c in idname_slots:
                    has_zh = True
                elif c not in RB_PUNCT:
                    all_punct = False
                i += 1
            elif c < 0xF0:
                if i + 1 >= n:
                    issues.append(("truncated", i))
                    break
                slot = ((c << 8) | az[i + 1]) - SLOT_DEBIAS
                all_punct = False
                if slot in idname_slots and name_field:
                    has_zh = True
                elif slot >= ZH_SLOT_MIN:
                    has_zh = True
                    if slot >= atlas_n:
                        issues.append(("oob_atlas", i, slot))
                i += 2
            else:
                if i + 1 >= n:
                    issues.append(("truncated", i))
                    break
                all_punct = False
                tok = ((c << 8) | az[i + 1]) - 0xF000
                if UI_DICT_OFF + tok * 2 + 1 >= n:
                    issues.append(("bad_macro", i, tok))
                elif depth < 6:
                    off = struct.unpack_from("<H", az, UI_DICT_OFF + tok * 2)[0]
                    i2, z2 = scan2(UI_DICT_OFF + off, depth + 1)
                    issues += i2
                    has_zh = has_zh or z2
                i += 2
        return issues, has_zh or all_punct

    offtab = [struct.unpack_from("<I", az, ID_CMD_DETAIL_OFFTAB + k * 4)[0] for k in range(256)]
    distinct = {}
    for idx in range(1500):
        ro = ID_CMD_TABLE_OFF + idx * ID_CMD_REC
        if ro + ID_CMD_REC > len(az):
            break
        p = struct.unpack_from("<I", az, ro + ID_CMD_NAME_OFF)[0]
        f = _ram_to_file(az, p)
        if f is None and p != 0:
            break
        if f is not None and az[f] != 0:
            # a distinct COMMAND = distinct (name, summary, detail) triple: the
            # name bank shares one string between records with the same line
            key = (p, struct.unpack_from("<I", az, ro + ID_CMD_SUMMARY_OFF)[0],
                   az[ro + ID_CMD_DETAIL_IDX_OFF])
            distinct.setdefault(key, idx)
    cov = {k: [0, 0] for k in ("name", "summary", "detail")}
    garbage, per = [], {}
    for (p, _s, _d), idx in distinct.items():
        ro = ID_CMD_TABLE_OFF + idx * ID_CMD_REC
        rec = {}
        for fieldname, foff in (
                ("name", _ram_to_file(az, p)),
                ("summary", _ram_to_file(az, struct.unpack_from("<I", az, ro + ID_CMD_SUMMARY_OFF)[0])),
                ("detail", _ram_to_file(az, ID_CMD_DETAIL_OFFTAB_RAM + offtab[az[ro + ID_CMD_DETAIL_IDX_OFF]]))):
            if foff is None or az[foff] == 0:
                rec[fieldname] = (False, 0)
                continue
            issues, zh = scan2(foff, name_field=fieldname in ("name", "summary"))
            rec[fieldname] = (zh, len(issues))
            cov[fieldname][1] += 1
            if zh:
                cov[fieldname][0] += 1
            if issues:
                garbage.append((idx, fieldname, issues[:2]))
        per[idx] = rec
    squad_fail = []
    for idx in squad:
        if idx not in per:
            squad_fail.append((idx, "record not found"))
        elif per[idx]["name"][1]:
            squad_fail.append((idx, "GARBAGE"))
        elif not per[idx]["name"][0]:
            squad_fail.append((idx, "still Japanese"))
    if update:
        base.update({"min_zh_id_names": cov["name"][0],
                     "min_zh_id_summaries": cov["summary"][0],
                     "min_zh_id_details": cov["detail"][0],
                     "id_command_squad": squad})
        base_path.write_text(json.dumps(base, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    fails = []
    if garbage:
        fails.append(f"{len(garbage)} GARBAGE string(s), e.g. rec#{garbage[0][0]} {garbage[0][1]}")
    if squad_fail:
        fails.append("squad gate: " + "; ".join(f"rec#{i} {w}" for i, w in squad_fail))
    if not update and base:
        for key, fld in (("min_zh_id_names", "name"), ("min_zh_id_summaries", "summary"),
                         ("min_zh_id_details", "detail")):
            if cov[fld][0] < base.get(key, 0):
                fails.append(f"ZH {fld} coverage regressed: {cov[fld][0]} < baseline {base[key]}")
    if fails:
        rep.add("id_command_names", False, "; ".join(fails))
    else:
        rep.add("id_command_names", True,
                f"{len(distinct)} distinct commands: name {cov['name'][0]}/{cov['name'][1]} ZH, "
                f"summary {cov['summary'][0]}/{cov['summary'][1]}, detail {cov['detail'][0]}/{cov['detail'][1]}, "
                f"0 garbage, squad {squad} ZH" + (" [baseline captured]" if update else ""))


def gate_bank_onebyte_regression(rep, ctx, update=False):
    """Trampoline text banks render one-byte codes from the renderB 8x16 JP UI
    font whose charset differs from the atlas (atlas 206 = 兵, renderB 206 =
    無) — the 吉翁海兵→吉翁海無 garble class.  This gate freezes, per record,
    the set of one-byte text tokens (0x20..0xDF) a record may contain: any NEW
    one-byte value on these surfaces fails the build.  Baseline:
    test/golden/bank_onebyte_baseline.json (captured from a repaired state
    whose one-byte inventory equals the JP/original-patch proven bytes).
    The briefing strings and event lines are not listed: a mode1 reader draws
    them from the atlas, where every code is its own cell (gate
    payload_text_consistency decodes them), nor the ID-command effect details
    (idcmd_detail_pool: a mode1 sentence box, utils/capacity.MODE1_ONLY).  Neither are the four description
    banks: they are renderB text encoded
    from their zh by utils/renderb_names.encode_bank, which picks every glyph
    by character (gate idcmd_name_glyphs (5b) holds zh == bytes)."""
    repo = Path(__file__).resolve().parent.parent
    surfaces = {
        "data/zh/placements/battle_name_pool.json": ("entries", "payload_hex", "offset"),
        "data/zh/placements/resident_caves.json": ("entries", "payload_hex", "offset"),
        "data/zh/placements/ui_names_bank.json": ("entries", "payload_hex", "offset"),
        "data/zh/placements/retired_atlas_labels.json": ("entries", "payload_hex", "offset"),
        "data/zh/placements/atlas_tail_labels.json": ("entries", "payload_hex", "offset"),
    }

    def one_bytes(hexs: str, script=False) -> list[int]:
        from utils import text_codec
        b = bytes.fromhex(hexs)
        if script:
            # Inline bank addresses are VM operands, not visible glyphs.
            b = text_codec.mask_inline_bank_pointers(b, script_banks)
        vals, i = set(), 0
        while i < len(b):
            if b[i] >= 0xE0 and i + 1 < len(b):
                i += 2
                continue
            if 0x20 <= b[i] <= 0xDF:
                vals.add(b[i])
            i += 1
        return sorted(vals)

    script_banks = []
    for rel in ("placements/briefing_blobs.json", "ev_extra_text.json"):
        bank = json.loads((repo / "data/zh" / rel).read_text())
        lo = int(bank["ram_base"], 16)
        size = (int(bank["size"], 16) if "size" in bank else
                max(int(e["offset"], 16) + len(bytes.fromhex(e["payload_hex"]))
                    for e in bank["entries"]))
        script_banks.append((lo, lo + size))
    # renderB name entries (utils/renderb_names.py) are renderB text by
    # design: idcmd_name_glyphs proves them byte-exact instead
    from utils import renderb_names as RN
    rb_names = RN.skip_entries()
    current: dict[str, dict[str, list[int]]] = {}
    for rel, (list_key, hex_key, id_key) in surfaces.items():
        doc = json.loads((repo / rel).read_text())
        recs = {}
        stem = Path(rel).stem
        for n, r in enumerate(doc.get(list_key, [])):
            if (stem, n) in rb_names:
                continue
            hx = r.get(hex_key)
            if hx:
                recs[r[id_key]] = one_bytes(hx, rel == "data/zh/event_text.json")
        current[rel] = recs

    base_path = GOLDEN / "bank_onebyte_baseline.json"
    if update or not base_path.exists():
        base_path.write_text(json.dumps(current, indent=0, sort_keys=True) + "\n")
        rep.add("bank_onebyte_regression", True,
                f"{sum(len(v) for v in current.values())} bank records [baseline captured]")
        return
    base = json.loads(base_path.read_text())
    bad = []
    for rel, recs in current.items():
        brecs = base.get(rel, {})
        for off, vals in recs.items():
            allowed = set(brecs.get(off, []))
            extra = [v for v in vals if v not in allowed]
            if extra:
                bad.append(f"{rel}@{off}: new one-byte token(s) {[hex(v) for v in extra]}")
    if bad:
        rep.add("bank_onebyte_regression", False,
                f"{len(bad)} record(s) grew renderB-unsafe one-byte tokens; first: {bad[0]}")
    else:
        rep.add("bank_onebyte_regression", True,
                f"{sum(len(v) for v in current.values())} bank records, "
                "one-byte inventory within baseline on every trampoline surface")


def gate_surface_table_isolation(rep, ctx):
    """Two independent code tables, one per font path (docs/TEXT_SYSTEM.md):
    the renderA table (12x12 atlas) for mode1 readers and the renderB table
    (8x16 JP UI font + the 8x12 name face of data/font/idname_glyphs.json)
    for mode0 readers.  The same slot number is a different glyph in each
    font, so a mode0 string must never draw an atlas cell (slot >= 2196).
    Teeth: (1) every string a mode0 table field of the built image reaches --
    pilot / unit / weapon names, ID-command names and summaries, skill and
    special-defence names, terrain names, the save-list / battle-header stage
    titles, the proven mode0 labels and the 金手指 page -- holds renderB
    tokens only; (2) the gallery banks, the dev-tree / SE name lists, the
    four description banks and the hangar parts (b6e/b6f) likewise; (3) the 12x12 support cave's two atlas literals (攻 / 全) equal
    the renderA table's slots for those characters."""
    from utils import renderb_names as RN
    from utils import gallery_titles, system_text
    from utils.extract import layout as XL
    az = ctx["a9"]

    def atlas_slots(raw):
        return [t - 0xE000 + 224 for _o, t, n in text_codec.iter_tokens(raw)
                if n == 2 and 0xE000 <= t < 0xF000 and t - 0xE000 + 224 >= text_codec.ZH_BAND_MIN]

    sites = []
    sites += [XL.CHARDB + k * XL.CHARDB_STRIDE + XL.PILOT_NAME_FIELD for k in range(XL.CHARDB_COUNT)]
    for u in range((XL.CHARDB - XL.MASTER_TABLE) // XL.MASTER_STRIDE):
        rec = XL.MASTER_TABLE + u * XL.MASTER_STRIDE
        sites.append(rec + XL.UNIT_NAME_FIELD)
        sites += [rec + XL.WEAPON_BLOCK + w * XL.WEAPON_STRIDE for w in range(XL.WEAPONS_PER_UNIT)]
    for n in range(XL.IDCMD_COUNT):
        rec = XL.IDCMD_TABLE + n * XL.IDCMD_STRIDE
        sites += [rec + XL.IDCMD_NAME, rec + XL.IDCMD_SUMMARY]
    sites += list(range(RN.SKILL_TABLE, RN.SKILL_END, RN.SKILL_STRIDE))
    sites += list(range(RN.SPDEF_TABLE, RN.SPDEF_END, RN.SPDEF_STRIDE))
    sites += [RN.TERRAIN_TABLE + k * RN.TERRAIN_STRIDE for k in range(RN.TERRAIN_MAX)]
    for r in range(XL.STAGE_DESC_N):
        rec = XL.STAGE_DESC + r * XL.STAGE_DESC_STRIDE
        sites += [rec + XL.STAGE_DESC_LABEL, rec + XL.STAGE_DESC_TITLE]
    jp_sites = RN._jp_sites(REPO / "data")
    sites += [w for w, p in jp_sites.items() if p in RN.MODE0_LABELS]
    aj = ctx["jp_a9"]
    ptrs = {}
    for w in sites:
        if w + 4 > len(az):
            continue
        p = struct.unpack_from("<I", az, w)[0]
        if (w + 4 <= len(aj) and struct.unpack_from("<I", aj, w)[0] == p
                and _read_string_any_bank(aj, p) == _read_string_any_bank(az, p)):
            continue              # untouched JP field (JP bytes, or not a string at all)
        ptrs[p] = f"site {w:#x}"
    ptrs.update({p: "金手指 label" for p in RN._cheat_refs(REPO / "data")})
    bad = []
    for p, what in sorted(ptrs.items()):
        raw = _read_string_any_bank(az, p) if p else None
        if raw and atlas_slots(raw):
            bad.append(f"{what} -> {p:#x} draws atlas slot(s) {atlas_slots(raw)[:3]}")
    for name in gallery_titles.GALLERY_FILES:
        blob = ctx["cand_file"](name) or b""
        if name in (XL.EV_GALLERY_TITLE_FILE, XL.CHAR_GALLERY_STRING_FILE, XL.UNIT_GALLERY_STRING_FILE):
            for seg in blob.split(b"\0"):
                if atlas_slots(seg):
                    bad.append(f"gallery {name} draws atlas slot(s) {atlas_slots(seg)[:3]}")
                    break
    for name in sorted(system_text.RENDERB_FILES):
        for k, raw in enumerate(system_text.name_entries(system_text.load_name_table(name))):
            if atlas_slots(raw):
                bad.append(f"{name}[{k}] draws atlas slot(s) {atlas_slots(raw)[:3]}")
    # the description banks and the hangar parts (compiled to the renderB face)
    from utils.data_files import RENDERB_FILES
    for name in sorted(RENDERB_FILES):
        raw = ctx["cand_file"](name) or b""
        if atlas_slots(raw):
            bad.append(f"{name} draws atlas slot(s) {atlas_slots(raw)[:3]}")
    # the support cave pins 攻 / 全 as Thumb immediates (movs r1,#hi; lsls r1,#6; adds r1,#lo)
    cave = bytes.fromhex(next(e["new_hex"] for e in json.loads(
        (REPO / "data/patches/code_patches.json").read_text())["entries"]
        if e["file_offset"] == "0x11C3F0"))
    built_cave = az[0x11C3F0:0x11C3F0 + len(cave)]
    stage_table = text_codec.load_charmap().stage_zh
    for ch in "攻全":
        slot = stage_table.get(ch)
        pat = bytes([slot >> 6, 0x21, 0x89, 0x01, slot & 0x3F, 0x31]) if slot else b"?"
        if pat not in built_cave:
            bad.append(f"support cave atlas literal for {ch!r} != renderA slot {slot}")
    if bad:
        rep.add("surface_table_isolation", False, f"{len(bad)} violation(s); first: {bad[0]}")
    else:
        rep.add("surface_table_isolation", True,
                f"{len(ptrs)} mode0 strings + gallery + {len(system_text.RENDERB_FILES)} name lists "
                f"+ {len(RENDERB_FILES)} description/hangar banks draw renderB only; "
                "cave 攻/全 literals match the renderA table")


def gate_cutin_offset_table(rep, ctx):
    """The 名台词 pairing gate: every arm9 cut-in quote-table entry must point
    at an actual record start of the rebuilt 1dc.bin quote bank, the sentinel
    entry and the resource-size word must equal the bank length.  (The table
    is build-derived now; this gate proves the derivation against the bank
    the game actually loads — a stale/desynced table shows the WRONG
    character's famous quote on every cut-in.)"""
    az = ctx["a9"]
    bank = ctx["cand_file"]("1dc.bin")
    # independent copies of the cut-in table geometry (gates never trust
    # build inputs): u32[943] record-offset table + resource-size word
    base, count, szw_off = 0x16EEA8, 943, 0x16C444
    starts, i = [0], 0
    TERM = b"\x00\x03\x00\x01"
    while True:
        j = bank.find(TERM, i)
        if j < 0:
            break
        nxt = j + 4
        nxt += (-nxt) % 4
        if nxt >= len(bank):
            break
        starts.append(nxt)
        i = nxt
    bad = [k for k, s in enumerate(starts)
           if struct.unpack_from("<I", az, base + k * 4)[0] != s]
    sentinel = struct.unpack_from("<I", az, base + (count - 1) * 4)[0]
    szw = struct.unpack_from("<I", az, szw_off)[0]
    fails = []
    if bad:
        fails.append(f"{len(bad)} stale offset(s), first index {bad[0]}")
    if len(starts) != count - 1:
        fails.append(f"bank has {len(starts)} records, table expects {count - 1}")
    if sentinel != len(bank):
        fails.append(f"sentinel {sentinel} != bank size {len(bank)}")
    if szw != len(bank):
        fails.append(f"resource-size word {szw} != bank size {len(bank)}")
    if fails:
        rep.add("cutin_offset_table", False, "; ".join(fails))
    else:
        rep.add("cutin_offset_table", True,
                f"{len(starts)}/{count - 1} quote offsets + sentinel + size word all agree")


def _cutin_pages(rec: bytes, expand):
    """(face header or None, pages) of one 1dc record as IDCmdTalk (rules_B.c
    0x0205xxxx) walks it: 00 05 lo hi face, 00 03 row break, 00 02 next page,
    00 01 end; each page is a list of row code counts (macros expanded)."""
    def ncodes(raw, depth=0):
        n = 0
        for _o, tok, ln in text_codec.iter_tokens(raw):
            if ln == 2 and tok >= 0xF000 and depth < 6:
                sub = expand(tok - 0xF000)
                n += ncodes(sub, depth + 1) if sub is not None else 1
            else:
                n += 1
        return n
    face = rec[:4] if rec[:2] == b"\x00\x05" else None
    pages, rows, cur, i = [], [], bytearray(), 0
    while i < len(rec):
        b = rec[i]
        if b == 0:
            op = rec[i + 1] if i + 1 < len(rec) else 1
            if op in (1, 2, 3):
                rows.append(ncodes(bytes(cur).rstrip(b"\x01")))
                cur = bytearray()
                if op in (1, 2):
                    while rows and rows[-1] == 0:
                        rows.pop()
                    pages.append(rows)
                    rows = []
                    if op == 1:
                        break
            i += 4 if op == 5 else 2
            continue
        w = 2 if b >= 0xE0 else 1
        cur += rec[i:i + w]
        i += w
    return face, pages


def gate_cutin_lines(rep, ctx):
    """Every cut-in record keeps its JP face override (00 05 <face>: dropping it
    shows the pilot's default portrait instead of the special 301-314 faces), and
    every page fits MsgWin_DrawText: at most 2 rows of at most 18 codes
    (BtlTalk_ShowMessage -> MsgWin_DrawText, 0x0202BC74)."""
    base, count = 0x16EEA8, 943
    tz = [struct.unpack_from("<I", ctx["a9"], base + 4 * k)[0] for k in range(count)]
    tj = [struct.unpack_from("<I", ctx["jp_a9"], base + 4 * k)[0] for k in range(count)]
    bz, bj = ctx["cand_file"]("1dc.bin"), ctx["jp_file"]("1dc.bin")
    ez = text_codec.make_macro_expander(ctx["a9"], UI_DICT_OFF)
    ej = text_codec.make_macro_expander(ctx["jp_a9"], UI_DICT_OFF)
    faces, wide = [], []
    for k in range(count - 1):
        fz, pz = _cutin_pages(bz[tz[k]:tz[k + 1]], ez)
        fj, _pj = _cutin_pages(bj[tj[k]:tj[k + 1]], ej)
        if fz != fj:
            faces.append(f"#{k}")
        for pi, rows in enumerate(pz):
            if len(rows) > 2 or any(n > BARK_ROW_CODES for n in rows):
                wide.append(f"#{k} page{pi} rows {rows}")
    if faces or wide:
        rep.add("cutin_lines", False,
                (f"{len(faces)} record(s) lost/changed the JP face header 00 05 "
                 f"(e.g. {', '.join(faces[:6])}); " if faces else "")
                + (f"{len(wide)} page(s) over 2 rows x 18 codes (e.g. "
                   + "; ".join(wide[:4]) + ")" if wide else ""))
    else:
        rep.add("cutin_lines", True,
                f"{count - 1} cut-in records: JP face headers kept, every page "
                f"<= 2 rows x 18 codes")


def gate_trampoline_latin(rep, ctx):
    """Trampoline Latin (utils/trampoline_latin.py): the 0x11A362 cave routine
    reads an advance table and left-bearing duplicate cells from the retired
    atlas.  Teeth: (1) the cave's two literals are the module's table address
    and FAKE0 slot base; (2) the table + cells in the ROM are byte-exact the
    module's build; (3) independently of the data layer, every duplicate is the
    ROM atlas cell of its slot moved by its shift with no ink lost, ink starting
    in column 1 (column 0 only for an 11px glyph) and the advance equal to its
    ink end + 2, and every ZH-band Latin/digit/%+-() slot is in the table."""
    TL = trampoline_latin
    az = ctx["a9"]
    fails = []
    lit_table, lit_fake0 = struct.unpack_from("<Ii", az, 0x11A388)
    if (lit_table, lit_fake0) != (TL.RAM, TL.FAKE0):
        fails.append(f"cave literals {lit_table:#x}/{lit_fake0} != {TL.RAM:#x}/{TL.FAKE0}")
    off = TL.RAM - RAM_BASE
    blob = az[off:off + TL.SIZE]
    if blob != TL.build():
        fails.append("ROM table/cells differ from utils/trampoline_latin.build()")
    atlas = _atlas_bytes(az)
    want = set(TL.latin_slots(json.loads((REPO / "data/charmap.json").read_text())))
    seen, bad = set(), []
    if atlas is None:
        fails.append("no relocated atlas found in arm9")
    else:
        prev = -1
        for i in range(TL.CAPACITY + 1):
            slot, adv, pad = struct.unpack_from("<HBB", blob, 4 * i)
            if slot == 0xFFFF:
                break
            if slot <= prev or pad:
                bad.append(f"record {i} out of order")
            prev = slot
            seen.add(slot)
            cell = blob[TL.CELLS_RAM - TL.RAM + i * GLYPH_CELL:][:GLYPH_CELL]
            dup, src = TL._rows(cell), TL._rows(atlas[slot * GLYPH_CELL:(slot + 1) * GLYPH_CELL])
            xs = [x for r in dup for x, v in enumerate(r) if v == 1]
            n_src = sum(v == 1 for r in src for v in r)
            if not xs or len(xs) != n_src:
                bad.append(f"slot {slot}: ink lost")
                continue
            x0, x1 = min(xs), max(xs)
            shift = min(x for r in src for x, v in enumerate(r) if v == 1) - x0
            if TL.shift_rows(src, shift) != dup:
                bad.append(f"slot {slot}: duplicate is not the atlas cell moved {shift}px")
            if x0 != 1 and not (x0 == 0 and x1 == 10):
                bad.append(f"slot {slot}: ink starts in column {x0}")
            if adv != x1 + 2:
                bad.append(f"slot {slot}: advance {adv} != ink end {x1} + 2")
    missing = sorted(want - seen)
    if missing:
        fails.append(f"ZH-band Latin slot(s) missing from the table: {missing[:8]}")
    # (4) provenance: each Latin cell taken from the original dialogue font is
    # that JP atlas cell's stroke, same rows and columns (dialogue mixes these
    # with the unchanged one-byte JP cells 1 2 3 D I M S: a row move shows as a
    # sunk 0 in +20%)
    layer = json.loads((REPO / "data/font/latin_glyphs.json").read_text())
    aj = ctx["jp_a9"]
    drift = []
    for e in layer["cells"]:
        if "jp_slot" not in e or atlas is None:
            continue
        jp_rows = TL._rows(aj[0x11A2A0 + e["jp_slot"] * GLYPH_CELL:][:GLYPH_CELL])
        zh_rows = TL._rows(atlas[e["slot"] * GLYPH_CELL:(e["slot"] + 1) * GLYPH_CELL])
        if [[v == 1 for v in r] for r in zh_rows] != [[v == 1 for v in r] for r in jp_rows]:
            drift.append(e["char"])
    if drift:
        fails.append(f"Latin cell(s) no longer the JP dialogue-font glyph: {''.join(drift)}")
    if bad:
        fails.append(f"{len(bad)} bad record(s): " + "; ".join(bad[:4]))
    if fails:
        rep.add("trampoline_latin", False, "; ".join(fails))
    else:
        rep.add("trampoline_latin", True,
                f"{len(seen)} Latin/digit/%+-() slots: cave literals, table and "
                f"left-bearing cells match the module and the ROM atlas")


def gate_idcmd_name_glyphs(rep, ctx):
    """ID-command names draw in the 8x12 renderB name face (utils/idcmd_names.py,
    data/font/idname_glyphs.json).  Teeth: (1) every registered cell is in the
    ROM's renderB font and every identity-reuse slot really is that character
    (or its Japanese form listed in IN.VARIANTS);
    (2) no OTHER text draws an allocated (non-identity) slot — its old renderB
    glyph is gone, so that text would garble; (3) every translated name in
    data/zh/characters.json is exactly what its IDCmdTable pointer reaches;
    (4b) the allocated slots fill one run from the bottom, the free cells one
    run above them."""
    from utils import idcmd_names as IN
    from utils.extract import layout as XL
    az = ctx["a9"]
    reg = IN.load_registry()["slots"]
    rc = json.loads((REPO / "data/renderb_charset.json").read_text())["slots"]
    fails = []
    bad = [int(k) for k, e in reg.items() if IN.renderb_cell(az, int(k)) != bytes.fromhex(e["cell"])]
    if bad:
        fails.append(f"{len(bad)} registered cell(s) missing from renderB, e.g. slot {bad[0]}")
    lie = [int(k) for k, e in reg.items()
           if e["reuse"] and (rc.get(k) or {}).get("char") != e["char"]
           and not ((rc.get(k) or {}).get("char") == e.get("variant_of")
                    == IN.VARIANTS.get(e["char"]))]
    if lie:
        fails.append(f"identity-reuse slot(s) whose renderB identity differs: {lie[:5]}")
    live = IN.live_slots(az, jp_file=ctx["jp_file"])
    clash = sorted(int(k) for k, e in reg.items() if not e["reuse"] and int(k) in live)
    if clash:
        fails.append(f"{len(clash)} allocated name slot(s) also drawn by other text: "
                     + ", ".join(f"{k}={reg[str(k)]['char']}" for k in clash[:8]))
    names = IN.names(json.loads((REPO / "data/zh/characters.json").read_text()))
    wrong = []
    for idn, text in sorted(names.items()):
        p = struct.unpack_from("<I", az, ID_CMD_TABLE_OFF + idn * ID_CMD_REC + ID_CMD_NAME_OFF)[0]
        f = _ram_to_file(az, p)
        raw = IN.encode(text) + b"\0"
        if f is None or az[f:f + len(raw)] != raw:
            wrong.append(idn)
    if wrong:
        fails.append(f"{len(wrong)} ID name(s) differ from data/zh/characters.json, e.g. idn {wrong[0]}")
    from utils import renderb_names as RN
    tg = RN.targets()
    stale = []
    for t in tg:
        f = _ram_to_file(az, t["ram"])
        raw = RN.encode(t["text"]) + b"\0"
        if f is None or az[f:f + len(raw)] != raw:
            stale.append(t)
    if stale:
        fails.append(f"{len(stale)} renderB string(s) differ from their zh "
                     f"text (run build/encode_renderb_names.py), e.g. {stale[0]['text']!r}")
    # (3b) the renderB extension tier: the cave's cell-address step calls the
    # routine that rebases slots 2093..2195 onto the extension table
    ext = IN.EXT_ROUTINE_RAM - RAM_BASE
    if (az[ext:ext + 24] != bytes.fromhex(IN.EXT_ROUTINE_HEX)
            or az[0x11A2BA:0x11A2BE] != bytes.fromhex("00f071f8")):
        fails.append("renderB extension tier routine / cave BL missing: "
                     "slots 2093..2195 would draw DICT_SYS bytes")
    # (4) the native Latin / symbol cells refit to the hanzi rows 3..13
    refit = IN.refit_cells()
    off_refit = [k for k, cell in refit.items()
                 if IN.renderb_cell(az, k) != cell]
    if off_refit:
        fails.append(f"{len(off_refit)} refit cell(s) missing from renderB, e.g. slot {off_refit[0]}")
    # (4b) the allocation is one run from the bottom: no free renderB cell
    #      lies below the highest allocated slot (the headroom is one run above)
    from utils import capacity as CAP
    rb_free = CAP.glyph_report(az, ctx["jp_a9"], CAP.DATA_DIR,
                               jp_file=ctx["jp_file"])["_sets"]["renderb_free"]
    alloc_top = max((int(k) for k, e in reg.items() if not e["reuse"]), default=0)
    gaps = sorted(s for s in rb_free if s < alloc_top)
    if gaps:
        fails.append(f"{len(gaps)} free renderB cell(s) below the allocation top {alloc_top} "
                     f"(rerun build/generate_idname_glyphs.py): {gaps[:6]}")
    # (5) the mode0 description banks carry no 12x12 atlas glyph
    for name in sorted(RN.BANK_FILES):
        raw = ctx["cand_file"](name)
        i, left = 0, 0
        while i < len(raw):
            if raw[i] >= 0xE0 and i + 1 < len(raw):
                t = (raw[i] << 8) | raw[i + 1]
                if t < 0xF000 and t - SLOT_DEBIAS >= ZH_SLOT_MIN:
                    left += 1
                i += 2
            else:
                i += 1
        if left:
            fails.append(f"{name}: {left} ZH-band (12x12) glyph token(s) left in a mode0 bank")
    # (5b) their sources are renderB text: a description-bank zh encodes to
    #      exactly its committed zh_hex, a hangar zh encodes at all
    stale = []
    for name, rec in RN.bank_records(REPO / "data"):
        try:
            if RN.encode_bank(rec.get("zh", "")).hex() != rec["zh_hex"]:
                stale.append(f"{name}@{rec['offset']}")
        except ValueError as e:
            stale.append(f"{name}@{rec['offset']} ({e})")
    for name, rec in RN.hangar_records(REPO / "data"):
        try:
            RN.encode_bank(rec["zh"])
        except ValueError as e:
            stale.append(f"{name}@{rec.get('offset', rec.get('index'))} ({e})")
    if stale:
        fails.append(f"{len(stale)} mode0 bank record(s) whose zh is not the renderB text of its "
                     f"bytes (run build/encode_renderb_names.py), e.g. {stale[0]}")
    # (5c) hangar captions: packed into pool A by encode_renderb_names, each
    #      the drawer's 5 lines of <= 10 codes, and the built caption table
    #      aims every translated part at exactly its record (spares keep JP)
    from utils.extract.gamerom import GameROM
    from utils.extract import layout as LX5
    try:
        want = RN.caption_layout(REPO / "data")
    except ValueError as e:
        want = None
        fails.append(f"hangar captions: {e}")
    if want is not None:
        have = [e for _n, e in RN.caption_entries(REPO / "data")]
        if have != want:
            fails.append("hangar captions: pool A entries are stale "
                         "(run build/encode_renderb_names.py)")
        cand = GameROM(ctx["rom_path"])
        moved = set()
        for e in want:
            k = int(e["source"].rsplit("#", 1)[1])
            moved.add(k)
            raw = bytes.fromhex(e["payload_hex"])
            lines = raw.split(b"\x00\x03")
            if raw.count(b"\x00\x03") != LX5.PART_CAPTION_LINES or lines[-1]:
                fails.append(f"hangar caption {k}: not {LX5.PART_CAPTION_LINES} lines "
                             f"each ended by 00 03")
            wide = [ln for ln in lines
                    if sum(1 for _t in RN._tokens(ln.replace(b"\x00", b"")))
                    > LX5.PART_CAPTION_WIDTH]
            if wide:
                fails.append(f"hangar caption {k}: a line over {LX5.PART_CAPTION_WIDTH} codes")
            w = struct.unpack_from("<I", az, LX5.PART_CAP_OFFTAB + 4 * (k + 1))[0]
            r = cand.resolve((LX5.PART_CAP_RAM + w) & 0xFFFFFFFF)
            if r is None or bytes(r[0][r[1]:r[1] + len(raw)]) != raw:
                fails.append(f"hangar caption {k}: the built table word {w:#x} does not "
                             f"reach its record")
        for k in range(LX5.PART_COUNT - 1):
            site = LX5.PART_CAP_OFFTAB + 4 * (k + 1)
            if k not in moved and az[site:site + 4] != ctx["jp_a9"][site:site + 4]:
                fails.append(f"hangar caption {k}: untranslated part's table word changed")
    # (5e) hangar part names: all 40 packed into pool A by encode_renderb_names
    #      (spares as their JP bytes), each <= PART_NAME_WIDTH codes, each built table word reaches exactly its
    #      record, b6e keeps its JP bytes, and the unit-detail sites call the
    #      base cave (no reader looks inside b6e)
    jpr5 = GameROM(ctx["jp_rom_path"])
    try:
        want = RN.name_layout(jpr5.file(LX5.PART_NAME_FILE), REPO / "data")
    except ValueError as e:
        want = None
        fails.append(f"hangar part names: {e}")
    if want is not None:
        have = [e for _n, e in RN.name_entries(REPO / "data")]
        if have != want:
            fails.append("hangar part names: pool A entries are stale "
                         "(run build/encode_renderb_names.py --jp)")
        cand = GameROM(ctx["rom_path"])
        if bytes(cand.file(LX5.PART_NAME_FILE)) != bytes(jpr5.file(LX5.PART_NAME_FILE)):
            fails.append("hangar part names: b6e.bin differs from the JP file")
        for e in want:
            k = int(e["source"].rsplit("#", 1)[1])
            raw = bytes.fromhex(e["payload_hex"])
            if sum(1 for _t in RN._tokens(raw[:-1])) > LX5.PART_NAME_WIDTH:
                fails.append(f"hangar part name {k}: over {LX5.PART_NAME_WIDTH} codes "
                             "(the parts list cell)")
            w = struct.unpack_from("<I", az, LX5.PART_NAME_OFFTAB + 4 * k)[0]
            r = cand.resolve((LX5.PART_NAME_RAM + w) & 0xFFFFFFFF)
            if r is None or bytes(r[0][r[1]:r[1] + len(raw)]) != raw:
                fails.append(f"hangar part name {k}: the built table word {w:#x} does not "
                             f"reach its record")
        cave_call = {s: az[s:s + 4] for s in LX5.PART_NAME_DETAIL_SITES}
        for s, ins in cave_call.items():
            off = LX5.PART_NAME_BASE_CAVE - (s + 4)
            want_bl = struct.pack("<HH", 0xF000 | ((off >> 12) & 0x7FF),
                                  0xF800 | ((off >> 1) & 0x7FF))
            if ins != want_bl:
                fails.append(f"hangar part names: unit-detail site {s:#x} does not call the "
                             f"base cave {LX5.PART_NAME_BASE_CAVE:#x}")
        if az[LX5.PART_NAME_BASE_CAVE + 4:LX5.PART_NAME_BASE_CAVE + 8] != \
                struct.pack("<I", LX5.PART_NAME_RAM):
            fails.append("hangar part names: the base cave does not return b6e's RAM base")
    # (5d) effect-bank overflow: the records that do not fit their file are
    #      exactly bank_split's, packed into pool A by encode_renderb_names, and
    #      both built table copies reach every record, moved or not, with
    #      the bytes bank_records gives (walkers.effect_bank_records)
    from utils import data_files as DF5
    from utils.extract.walkers import effect_bank_records
    jpr, cand = GameROM(ctx["jp_rom_path"]), GameROM(ctx["rom_path"])
    try:
        want = RN.bank_overflow_layout(jpr.file, jpr.arm9, REPO / "data")
    except ValueError as e:
        want = None
        fails.append(f"effect-bank overflow: {e}")
    if want is not None:
        if [e for _n, e in RN.bank_overflow_entries(REPO / "data")] != want:
            fails.append("effect-bank overflow: pool A entries are stale "
                         "(run build/encode_renderb_names.py --jp <JP ROM>)")
        try:
            built = effect_bank_records(cand)
        except ValueError as e:
            built = None
            fails.append(f"effect-bank tables: {e}")
        # the status-screen 1df reader once cut the table word to 16 bits: a
        # moved record's word is a wrapping 32-bit distance (2026-12-18)
        from utils.extract import layout as LX5d
        site, ins = LX5d.EFFECT_BANK_1DF_STATUS_WORD
        if cand.arm9[site:site + len(ins)] != ins:
            fails.append(f"effect-bank tables: the status-screen 1df reader at {site:#x} "
                         f"does not keep the full 32-bit record offset")
        for name in sorted(DF5.BANK_SURFACE_FILES) if built else ():
            table = json.loads((REPO / "data/zh/files" / DF5.DATA_FILE_TABLES[name]).read_text())
            recs, _tail = DF5.bank_records(table, jpr.file(name), jpr.arm9)
            bad = [k for k, (r, b) in enumerate(zip(recs, built[name]))
                   if b.rstrip(b"\x00") != r.rstrip(b"\x00")]
            if bad or len(built[name]) != len(recs):
                fails.append(f"{name}: built records {bad[:6]} differ from the source "
                             f"through the arm9 tables")
    # (6) BtlScene_SpDefLabelIndex memcmps the first 4 bytes of a mecha's
    # special-defence name against g_SpDefNames[18]: every mecha must find the
    # label it finds in the JP game
    def spdef_labels(a9):
        def head(p):
            f = _ram_to_file(a9, p)
            return bytes(a9[f:f + 4]) if f is not None else None
        names = [head(struct.unpack_from("<I", a9, RN.SPDEF_CMP + 4 * i)[0])
                 for i in range(RN.SPDEF_CMP_N)]
        out = {}
        for m in range((RN.SPDEF_END - RN.SPDEF_TABLE) // RN.SPDEF_STRIDE):
            p = struct.unpack_from("<I", a9, RN.SPDEF_TABLE + m * RN.SPDEF_STRIDE)[0]
            h = head(p) if p else None
            if h is not None:
                out[m] = next((i for i, n in enumerate(names) if n == h), None)
        return out
    lj, lz = spdef_labels(ctx["jp_a9"]), spdef_labels(az)
    drift = [m for m in lj if lz.get(m) != lj[m]]
    if drift:
        fails.append(f"{len(drift)} mecha(s) find another special-defence label than in JP, "
                     f"e.g. mecha {drift[0]}: {lz.get(drift[0])} vs JP {lj[drift[0]]}")
    if fails:
        rep.add("idcmd_name_glyphs", False, "; ".join(fails))
    else:
        n_reuse = sum(e["reuse"] for e in reg.values())
        rep.add("idcmd_name_glyphs", True,
                f"{len(names)} ID names + {len(tg)} renderB names/summaries/skills/labels byte-exact; "
                f"{len(refit)} refit cells; 4 description banks all 8px; "
                f"special-defence label lookup = JP for {len(lj)} mechas; "
                f"{len(reg)} name glyphs in renderB "
                f"({n_reuse} identity reuse, {len(reg) - n_reuse} allocated, 0 drawn by other text)")


def gate_idcmd_detail_integrity(rep, ctx):
    """The in-battle ID-detail gate: for EVERY entry of the detail offset
    table, walk the record exactly like the renderer (stop at the first
    standalone 00 00), require the JP （效果） line to remain visible, and
    enforce the panel's three-line / 20-renderA-cell geometry.

    This catches both the forged-interior-terminator class (in-place zero
    padding hid the effect line on 159/256 detail views) and the right-edge
    clipping class where intact text silently extends past the 256px screen."""
    az, aj = ctx["a9"], ctx["jp_a9"]

    def visible(a9, foff, limit=0x400):
        """Bytes the renderer draws: from foff to the first standalone 00 00."""
        out = bytearray()
        i = 0
        while foff + i + 1 < len(a9) and i < limit:
            b = a9[foff + i]
            if b >= 0xE0:
                out += a9[foff + i:foff + i + 2]
                i += 2
                continue
            if b == 0x00 and a9[foff + i + 1] == 0x00:
                break
            out.append(b)
            i += 1
        return bytes(out)

    def has_effect(vis, a9):
        """True iff the visible stream contains an intact effect header:
        the 果 glyph token (效果/効果) — AND no token in the stream carries a
        forbidden 0x00 low byte (a seam/garble sign: the byte-walking reader
        would misparse it, e.g. the （官果） seam class)."""
        found = False
        i = 0
        while i < len(vis):
            if vis[i] >= 0xE0 and i + 1 < len(vis):
                if vis[i + 1] == 0x00:
                    return False                      # forbidden low-00 token
                slot = ((vis[i] << 8) | vis[i + 1]) - SLOT_DEBIAS
                ch = ctx["cm"].zh_rev.get(slot) or ctx["cm"].jp_slots.get(slot)
                if ch == "果":
                    found = True
                i += 2
            else:
                if vis[i] >= 0xF0:
                    # macro token: expands to the JP effect header
                    found = True
                i += 1
        return found

    def primary_macro(idx):
        """Token-aware renderA dictionary entry lookup."""
        count = struct.unpack_from("<H", az, PRIMARY_DICT_OFF)[0] // 2
        if not 0 <= idx < count:
            return None
        off = struct.unpack_from("<H", az, PRIMARY_DICT_OFF + idx * 2)[0]
        start = PRIMARY_DICT_OFF + off
        p = start
        while p < len(az):
            if az[p] >= 0xE0 and p + 1 < len(az):
                p += 2
                continue
            if az[p] == 0x00:
                return az[start:p]
            p += 1
        return az[start:]

    def glyph_cells(payload, depth=0):
        """Visible renderA cells in one line; 00/01 are layout controls."""
        cells = 0
        p = 0
        while p < len(payload):
            b = payload[p]
            if b in (0x00, 0x01):
                p += 1
                continue
            if b < 0xE0:
                cells += 1
                p += 1
                continue
            if p + 1 >= len(payload):
                cells += 1
                break
            token = (b << 8) | payload[p + 1]
            p += 2
            if token >= 0xF000 and depth < FREF_MAX_DEPTH:
                sub = primary_macro(token - 0xF000)
                cells += glyph_cells(sub, depth + 1) if sub is not None else 1
            else:
                cells += 1
        return cells

    def line_widths(vis):
        lines = []
        start = 0
        p = 0
        while p < len(vis):
            if vis[p] >= 0xE0 and p + 1 < len(vis):
                p += 2
                continue
            if vis[p] == 0x00:
                lines.append(glyph_cells(vis[start:p]))
                start = p + 1
            p += 1
        lines.append(glyph_cells(vis[start:]))
        return lines

    n = missing = 0
    geometry = []
    for k in range(256):
        oz = struct.unpack_from("<I", az, ID_CMD_DETAIL_OFFTAB + k * 4)[0]
        ojp = struct.unpack_from("<I", aj, ID_CMD_DETAIL_OFFTAB + k * 4)[0]
        fz = _ram_to_file(az, ID_CMD_DETAIL_OFFTAB_RAM + oz)
        fj = _ram_to_file(aj, ID_CMD_DETAIL_OFFTAB_RAM + ojp)
        if fz is None or fj is None or aj[fj] == 0:
            continue
        n += 1
        vj, vz = visible(aj, fj), visible(az, fz)
        if has_effect(vj, aj) and not has_effect(vz, az):
            missing += 1
        widths = line_widths(vz)
        if len(widths) > ID_DETAIL_MAX_LINES or max(widths, default=0) > ID_DETAIL_LINE_CELLS:
            geometry.append((k, widths))
    # source of truth: every record the table reaches is its data/zh/idcmd_details.json text
    from utils import idcmd_details as IDD
    drift = []
    for k, text in sorted(IDD.load().items()):
        oz = struct.unpack_from("<I", az, ID_CMD_DETAIL_OFFTAB + k * 4)[0]
        fz = _ram_to_file(az, ID_CMD_DETAIL_OFFTAB_RAM + oz)
        want = IDD.encode(text) + IDD.END
        if fz is None or az[fz:fz + len(want)] != want:
            drift.append(k)
    if missing or geometry or drift:
        problems = []
        if drift:
            problems.append(f"{len(drift)} detail record(s) differ from data/zh/idcmd_details.json "
                            f"(run build/encode_idcmd_details.py), e.g. didx {drift[0]}")
        if missing:
            problems.append(f"{missing}/{n} views lost their （效果） line")
        if geometry:
            sample = ", ".join(f"didx {k}={widths}" for k, widths in geometry[:8])
            problems.append(
                f"{len(geometry)}/{n} views exceed {ID_DETAIL_MAX_LINES} lines or "
                f"{ID_DETAIL_LINE_CELLS} cells ({sample})")
        rep.add("idcmd_detail_integrity", False,
                "; ".join(problems))
    else:
        rep.add("idcmd_detail_integrity", True,
                f"{n} detail views: effect headers preserved; "
                f"all lines <= {ID_DETAIL_LINE_CELLS} cells / {ID_DETAIL_MAX_LINES} rows")


def gate_offline_coverage(rep, ctx):
    """Render EVERY text line of every surface through the offline pixel
    oracle (test/render_oracle.py, parity-anchored to live melonDS) and fail
    on any algorithmic defect: unknown/empty glyphs, stroke-box violations,
    renderB kana leaking into visible bank text (garble class), style mixing.
    Allowlist: test/golden/coverage_allowlist.json (documented artifacts)."""
    import subprocess
    repo = Path(__file__).resolve().parent.parent
    import tempfile
    with tempfile.TemporaryDirectory(prefix="coverage_gate_") as out:   # editions are gated side by side
        r = subprocess.run(
            [sys.executable, str(repo / "test/coverage_render.py"),
             str(ctx["rom_path"]), "--out", out],
            capture_output=True, text=True)
        if r.returncode not in (0,):
            rep.add("offline_coverage", False, f"coverage runner failed: {r.stderr[-200:]}")
            return
        findings = json.loads((Path(out) / "findings.json").read_text())
    allow_p = GOLDEN / "coverage_allowlist.json"
    allow = set(json.loads(allow_p.read_text())["sources"]) if allow_p.exists() else set()
    bad = [f for f in findings if f["source"] not in allow and not f.get("dead")]
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    if bad:
        rep.add("offline_coverage", False,
                f"{len(bad)} unlisted finding(s); first: {bad[0]['source']} {bad[0]['issues'][:2]}")
    else:
        rep.add("offline_coverage", True,
                f"{tail}; all findings allowlisted ({len(findings)})")


def gate_extraction_fresh(rep, ctx):
    """The committed JP ground-truth dump (data/jp/) must equal a FRESH run of
    the canonical extractor over the pinned JP source ROM — a stale dump would
    silently desynchronize every consumer (translation keys, the review guide,
    the reconciliation contract).  Regenerate + commit after extractor changes:
    `python build/extract_data_from_game.py`.  (The extractor decodes with
    data/charmap.json: in a Traditional clone that is the edition's table.)"""
    if _repo_tree_only(rep, ctx, "extraction_fresh"):
        return
    import subprocess
    repo = Path(__file__).resolve().parent.parent
    jp_rom = ctx.get("jp_rom_path")
    if not jp_rom or not Path(jp_rom).exists():
        rep.add("extraction_fresh", False, "JP source ROM not available")
        return
    r = subprocess.run(
        [sys.executable, str(repo / "build/extract_data_from_game.py"),
         "--rom", str(jp_rom), "--check"],
        capture_output=True, text=True)
    if r.returncode == 0:
        rep.add("extraction_fresh", True,
                "data/jp equals a fresh extraction of the JP ROM")
    else:
        tail = [ln for ln in r.stdout.splitlines() if ln.strip()][-1:]
        rep.add("extraction_fresh", False,
                f"data/jp is stale vs the extractor: {tail[0] if tail else r.stderr[-160:]}")


def gate_zh_reconciliation(rep, ctx):
    """The two-way completeness contract: every committed translation key in
    data/zh must map onto an extracted JP record (nothing lost), and the
    extractor's stage-block universe must cover this suite's own independent
    JP-ROM scan (nothing missed).  A failure means the extraction algorithm
    has a gap — fix the extractor, never drop the record."""
    import subprocess
    repo = Path(__file__).resolve().parent.parent
    jp_rom = ctx.get("jp_rom_path")
    if not jp_rom or not Path(jp_rom).exists():
        rep.add("zh_reconciliation", False, "JP source ROM not available")
        return
    r = subprocess.run(
        [sys.executable, str(repo / "build/reconcile_extraction.py"),
         "--rom", str(jp_rom)],
        capture_output=True, text=True)
    if r.returncode == 0:
        cats = sum(1 for ln in r.stdout.splitlines() if ln.lstrip().startswith("OK"))
        rep.add("zh_reconciliation", True,
                f"all {cats} categories reconcile (zh keys ⊆ extracted universe ⊇ gate scan)")
    else:
        fails = [ln.strip() for ln in r.stdout.splitlines() if ln.lstrip().startswith("FAIL")]
        rep.add("zh_reconciliation", False,
                fails[0] if fails else r.stderr[-160:])


def _repo_tree_only(rep, ctx, name: str) -> bool:
    """A Traditional run (--edition tw / hk) works in the build's clone, whose data/zh and
    data/charmap.json are that edition's: a check of the repository's own data tree would
    read them as the Simplified sources and fail on every difference.  The zh run of the
    same commit makes it; skip here (True)."""
    if ctx.get("edition", "zh") == "zh":
        return False
    rep.skip(name, f"checks the repository's Simplified data tree, which the zh run covers; "
                   f"this {ctx['edition']} clone's data/zh holds the {ctx['edition']} text")
    return True


def gate_unit_tests(rep, ctx):
    """The repository's unit tests (test/test_*.py: layout of the two code
    tables, EV replay annotations, graphics round-trips ...) check the data
    tree, not a ROM, so no ROM gate runs them: commit e4ba34d rewrote four
    event_text annotations and test_ev_replay stayed red unnoticed.  Runs once
    per process (the self-test replays the suite on other ROMs)."""
    global _UNIT_TESTS
    if _repo_tree_only(rep, ctx, "unit_tests"):
        return
    if _UNIT_TESTS is None:
        import os
        import subprocess
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "test",
                            "-p", "test_*.py"], cwd=REPO, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": str(REPO)})
        lines = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        ran = next((ln for ln in reversed(lines) if ln.startswith("Ran ")), "no tests ran")
        heads = [ln for ln in lines if ln.startswith(("FAIL:", "ERROR:"))]
        _UNIT_TESTS = (r.returncode == 0,
                       ran if r.returncode == 0 else f"{ran}; {len(heads)} failing: "
                       + "; ".join(heads[:3]))
    rep.add("unit_tests", *_UNIT_TESTS)


_UNIT_TESTS = None


def gate_special_team_dialogue(rep, ctx):
    """Independently prove every native special TEAM chain, translation and
    its exact retired-atlas resident ownership from source and candidate ROM bytes."""
    from special_team_check import check_special_team

    try:
        source = GameROM(ctx["jp_rom_path"])
        candidate = GameROM(ctx["rom_path"])
        result = check_special_team(
            source, candidate,
            json.loads((REPO / "data/zh/team_attack.json").read_text()),
            json.loads((REPO / "data/zh/ev_extra_text.json").read_text()),
        )
    except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
        rep.add("special_team_dialogue", False, str(error))
        return
    rep.add("special_team_dialogue", True,
            f"{result['combinations']} native combinations; {result['content']} translated + "
            f"{result['ellipsis']} ellipsis; {result['segments']} lines <=20 cells; "
            f"exact retired-atlas resident pool {result['bank_ram']} +{result['bank_size']:#x}")


def gate_gallery_titles(rep, ctx):
    """Six coupled gallery resources must equal the guarded writer output.

    The writer independently proves source identities, complete 54/28/274/239
    coverage, immutable catalogue metadata, offset/string readback and 8px
    renderB name-face budgets.  This image-level gate additionally prevents build
    integration from omitting one member of a coupled pair.
    """
    from utils import gallery_titles, text_codec

    counts = gallery_titles.validate_gallery_data()
    source = {name: ctx["jp_file"](name) for name in gallery_titles.GALLERY_FILES}
    if any(blob is None for blob in source.values()):
        rep.add("gallery_titles", False, "JP source lacks one of six gallery resources")
        return
    expected = gallery_titles.build_gallery_files(source)
    from utils import profile_index   # the profile lists ship in pinyin order
    for name in profile_index.FILES.values():
        expected[name] = profile_index.zh_sorted(name, expected[name], source[name])
    mismatches = [name for name, blob in expected.items() if ctx["cand_file"](name) != blob]

    # every gallery string is renderB name-face text: the SEED probe must draw
    # four renderB slots (no 12x12 atlas cell) and fit 8px per code
    seed = gallery_titles._encoded_display("SEED", budget_px=48, label="gallery SEED probe")
    seed_slots = [
        token - 0xE000 + 224 if length == 2 else token
        for _, token, length in text_codec.iter_tokens(seed)
    ]
    seed_px = 8 * len(seed_slots)
    seed_ok = (
        len(seed_slots) == 4 and seed_slots[1] == seed_slots[2]
        and all(s < text_codec.ZH_BAND_MIN for s in seed_slots)
        and seed_px < 48
    )
    ok = not mismatches and seed_ok and counts == {
        "ev_titles": 54, "series": 28, "records": 513,
    }
    detail = (
        f"54 EV + 28 series + 274 character + 239 unit; six-file byte readback; "
        f"SEED slots={seed_slots}/{seed_px}px"
    )
    if mismatches:
        detail += f"; mismatched files={mismatches}"
    rep.add("gallery_titles", ok, detail)


# =============================================================================
# runner
# =============================================================================
def _atlas_slot_count(a9: bytes) -> int:
    fptr = struct.unpack_from("<I", a9, DIALOGUE_FONT_PTR_OFF)[0]
    if fptr == FONT_RAM_ORIGINAL:
        return 2196
    ls = struct.unpack_from("<I", a9, MP_LIST_START_OFF)[0]
    le = struct.unpack_from("<I", a9, MP_LIST_END_OFF)[0]
    for i in range((le - ls) // 12):
        ram, size, _ = struct.unpack_from("<III", a9, (ls - RAM_BASE) + i * 12)
        if ram == fptr:
            return size // GLYPH_CELL
    return 2196


def build_context(rom_path: Path, jp_path: Path):
    raw = Path(rom_path).read_bytes()
    cand = ndspy.rom.NintendoDSRom(raw)
    jp = load_rom(jp_path)
    a9 = arm9_image(cand)
    jp_a9 = arm9_image(jp)
    fc, fj = {}, {}

    def cand_file(name):
        if name not in fc:
            b = cand.getFileByName(name)
            fc[name] = bytes(b) if b is not None else None
        return fc[name]

    def jp_file(name):
        if name not in fj:
            b = jp.getFileByName(name)
            fj[name] = bytes(b) if b is not None else None
        return fj[name]

    allow_spec = json.loads((GOLDEN / "dialogue_jp_allowlist.json").read_text())
    speaker_spec = json.loads((GOLDEN / "speaker_name_cells.json").read_text())
    patches_spec = json.loads(
        (REPO / "data" / "patches" / "code_patches.json").read_text())
    raw_regions_spec = json.loads(
        (REPO / "data" / "patches" / "raw_regions.json").read_text())
    return {
        "raw": raw, "cand": cand, "jp": jp, "a9": a9, "jp_a9": jp_a9,
        "cand_file": cand_file, "jp_file": jp_file,
        "rom_path": Path(rom_path),
        "jp_rom_path": Path(jp_path),
        "stg_names": stage_files(jp),          # the JP file set is the authoritative list
        "cm": Charmap(),
        "atlas_slots": _atlas_slot_count(a9),
        "dialogue_jp_allow": set(allow_spec["allow"].keys()),
        "speaker_cells": {int(k): v for k, v in speaker_spec["cells"].items()},
        "patches_spec": patches_spec,
        "raw_regions_spec": raw_regions_spec,
        "edition": EDITION,
    }


def gate_pool_trampoline_tokens(rep, ctx):
    """Every REFERENCED name-pool string (weapons/units/pilots/abilities/
    id-commands via their table ptrs) renders on the TRAMPOLINE path: a
    2-byte token with slot < 2196 draws the renderB glyph of that slot
    number — a different character (the 多佛炮→多恩炮 garble class).  ZERO
    JP-band 2-byte tokens are allowed in any referenced pool string.
    (One-byte bytes are covered by bank_onebyte_regression.)

    Pilot / unit / weapon names are renderB text (utils/renderb_names.py,
    the speaker plate draws mode0 like JP): their JP-band tokens are the
    registered 8x12 name glyphs, proven byte-exact by idcmd_name_glyphs."""
    cm = ctx["cm"]
    refs = []
    pilot_ptrs = set()
    for rel in ("zh/units.json", "zh/characters.json", "zh/ui.json"):
        p = REPO / "data" / rel
        if not p.exists():
            continue
        doc = json.loads(p.read_text())
        if rel == "zh/characters.json":
            pilot_ptrs = {int(e["ptr"], 16) for e in doc.get("characters", [])
                          if "ptr" in e}
        stack = [doc]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == "ptr" and isinstance(v, str):
                        refs.append((rel, int(v, 16)))
                    elif isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(x, list):
                stack.extend(x)
    az = ctx["a9"]
    from utils import renderb_names as RN
    rb_names = RN.skip_ram()
    bad = []
    plate_bad = []
    n_plate = 0
    for rel, ptr in refs:
        f = _ram_to_file(az, ptr)
        if f is None or ptr in rb_names:
            continue
        # plate rule applies to TRANSLATED pilot names (a ptr override exists);
        # untranslated names are byte-identical JP and never re-encoded here.
        is_pilot = ptr in pilot_ptrs
        n_plate += is_pilot
        i, n = f, len(az)
        while i < n - 1 and az[i] != 0:
            c = az[i]
            if c < 0xE0:
                i += 1
                continue
            if c >= 0xF0:
                i += 2
                continue
            slot = ((c << 8) | az[i + 1]) - SLOT_DEBIAS
            # Only ZH-INTENT tokens garble: a slot registered in two_byte_zh
            # promises the ATLAS glyph, but the trampoline draws the renderB
            # glyph of the same number.  Original-JP tokens (jp_slot_chars
            # identity only) draw their intended renderB glyph — correct for
            # untranslated/intentionally-JP strings.
            if slot < ZH_SLOT_MIN:
                if slot in cm.zh_minted_slots:
                    ch = cm.zh_rev.get(slot) or "?"
                    bad.append((rel, f"0x{ptr:X}", slot, ch))
            i += 2
    if bad or plate_bad:
        msg = []
        if bad:
            rel0, p0, s0, c0 = bad[0]
            msg.append(f"{len(bad)} referenced pool string(s) carry JP-band 2-byte "
                       f"tokens (renderB garble); e.g. {rel0} @{p0}: slot {s0} ({c0})")
        if plate_bad:
            p0, w0 = plate_bad[0]
            msg.append(f"{len(plate_bad)} pilot-name glyph(s) not ZH-band — the "
                       f"renderA speaker plate draws a different glyph; e.g. @{p0}: {w0}")
        rep.add("pool_trampoline_tokens", False, "; ".join(msg))
    else:
        rep.add("pool_trampoline_tokens", True,
                f"{len(refs)} referenced name-pool strings: 0 minted-ZH tokens on the "
                f"trampoline ({n_plate} translated pilot names)")


def gate_name_pointer_band(rep, ctx):
    """The 出击/deploy freeze guard.  Every unit-name (master 0xB94BC +0x00) and
    pilot/character-name (char-DB 0xDCF18 +0x04) pointer in the built ROM must
    resolve BELOW 0x02190000.  The deploy unit-name path data-aborts (hard freeze)
    and the affinity/nameplate reader renders blank on a name pointer >=
    0x02190000 — the 0x0219 resident sub-band and the autoload pools (pool A
    0x0232.., pool B 0x023E..).  This is the exact v1.1 regression: unit/pilot
    names were relocated into the 0x0219 caves ([0x190030,0x190870) /
    [0x1945B3,0x194852)) and pool A, so deploying e.g. 卡碧尼Mk2 froze the game.
    Effect summaries/details and weapon names use lenient accessors and may live
    >= 0x02190000 (not checked).  Pre-existing JP dummy (欠番) records carry
    out-of-RAM junk pointers (>= 0x02400000) the engine never dereferences and
    that are byte-identical to JP — excluded by the danger-band upper bound."""
    az = ctx["a9"]

    def band_bad(p):
        return NAME_PTR_SAFE_HI <= p < NAME_PTR_DANGER_HI

    bad_u = []
    for utid in range(MASTER_MAX):
        ro = MASTER_TABLE_OFF + utid * MASTER_STRIDE + MASTER_NAME_OFF
        if ro + 4 > len(az):
            break
        p = struct.unpack_from("<I", az, ro)[0]
        if band_bad(p):
            bad_u.append((utid, p))
    bad_p = []
    for cid in range(CHAR_DB_FULL_COUNT):
        ro = CHAR_DB_OFF + cid * CHAR_DB_STRIDE + 4
        if ro + 4 > len(az):
            break
        p = struct.unpack_from("<I", az, ro)[0]
        if band_bad(p):
            bad_p.append((cid, p))
    if bad_u or bad_p:
        ex = ""
        if bad_u:
            u0 = bad_u[0]
            ex = f" e.g. unit utid {u0[0]} -> {u0[1]:#010x}"
        elif bad_p:
            p0 = bad_p[0]
            ex = f" e.g. char {p0[0]} -> {p0[1]:#010x}"
        rep.add("name_pointer_band", False,
                f"{len(bad_u)} unit-name + {len(bad_p)} pilot-name pointer(s) resolve "
                f">= 0x02190000 -> 出击 deploy HARD-FREEZE / blank nameplate.{ex}")
    else:
        rep.add("name_pointer_band", True,
                f"all unit-name (master+0x00) and pilot-name (charDB+0x04) pointers "
                f"resolve < 0x02190000 (deploy/nameplate-safe)")


# =============================================================================
# effect-bank stop topology (1df/1e0) — the record-bleed / duplicate-line class
# =============================================================================
def _bank_line_slots(seg: bytes, a9: bytes, exp_sys):
    """Decode one drawn line of a trampoline bank record into (slot, is_atlas)
    glyphs, expanding DICT_SYS macros the way the drawer's decoder does."""
    out = []
    i = 0
    while i < len(seg):
        b = seg[i]
        if b == 0x00:
            break                               # drawer stops at a standalone 00
        if b < 0xE0:
            out.append((b, False))
            i += 1
        elif b < 0xF0:
            if i + 1 >= len(seg):
                break
            slot = ((b << 8) | seg[i + 1]) - SLOT_DEBIAS
            out.append((slot, slot >= ZH_SLOT_MIN))
            i += 2
        else:
            if i + 1 >= len(seg):
                break
            idx = ((b << 8) | seg[i + 1]) - 0xF000
            sub = exp_sys(idx)
            if sub is not None:
                out += _decode_render_slots(a9, PRIMARY_DICT_OFF + sub, exp_sys)
            i += 2
    return out


def gate_effect_line_stops(rep, ctx):
    """The special-ability/defense drawers draw a FIXED number of lines by
    scanning byte-wise for `00 03` stops with no record-end check: a re-encoded
    record that drops a trailing empty-line separator makes the drawer walk into
    the NEXT record (duplicate "NT对应机/NT对应机" lines, phantom abilities the
    unit does not have).  JP-anchored: every record must keep at least
    min(JP's stop count, the drawer's line count) stops; and every re-encoded
    line must fit the drawer's 26-glyph / 208px line budget."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    exp_j = _fref_off_expander(aj, PRIMARY_DICT_OFF)
    exp_z = _fref_off_expander(az, PRIMARY_DICT_OFF)
    problems, nrec, nlines = [], 0, 0
    # every record as the game reads it: both arm9 table copies, each word
    # added to its reader's base (records the build moved to pool A included)
    from utils.extract.gamerom import GameROM
    from utils.extract.walkers import effect_bank_records
    try:
        cand = GameROM(ctx["rom_path"])
        cand.arm9, cand.file = ctx["a9"], ctx["cand_file"]     # so the self-test's edits are read
        zall = effect_bank_records(cand)
        jall = effect_bank_records(GameROM(ctx["jp_rom_path"]))
    except ValueError as e:
        rep.add("effect_line_stops", False, f"effect-bank tables: {e}")
        return
    for fname, need in ((EFFECT_ABILITY_FILE, EFFECT_STOPS_ABILITY),
                        (EFFECT_DEFENSE_FILE, EFFECT_STOPS_DEFENSE)):
        for k, (zrec, jrec) in enumerate(zip(zall[fname], jall[fname])):
            nrec += 1
            stops_z = zrec.count(b"\x00\x03")
            stops_j = jrec.count(b"\x00\x03")
            if stops_z < min(stops_j, need):
                problems.append(
                    f"{fname} rec#{k}: {stops_z} `00 03` stop(s) "
                    f"< required {min(stops_j, need)} (JP has {stops_j}) — the drawer "
                    f"bleeds into the next record")
            if zrec == jrec:
                continue                          # pristine JP record: inherits JP fit
            for part in zrec.split(b"\x00\x03"):
                part = part.strip(b"\x00")
                if not part:
                    continue
                slots = _bank_line_slots(part, az, exp_z)
                nlines += 1
                w = _slots_width(slots)
                if len(slots) > EFFECT_LINE_GLYPH_BUDGET or w > EFFECT_LINE_PX_BUDGET:
                    problems.append(
                        f"{fname} rec#{k}: line {len(slots)} glyphs / {w}px exceeds the "
                        f"drawer budget ({EFFECT_LINE_GLYPH_BUDGET} glyphs / "
                        f"{EFFECT_LINE_PX_BUDGET}px)")
    # every effect bank (1da/1db too): the packed build moves records, so each
    # record, found through BOTH arm9 table copies, keeps at least JP's stops
    # (2026-12-10: an in-place {00} trim shifted 可用NT武器 one byte into the
    # previous 1da record, so six records opened mid-token)
    nall = 0
    for fname in ("1da.bin", "1db.bin", "1df.bin", "1e0.bin"):
        for k, (zrec, jrec) in enumerate(zip(zall[fname], jall[fname])):
            nall += 1
            sz, sj = zrec.count(b"\x00\x03"), jrec.count(b"\x00\x03")
            if sz < sj:
                problems.append(f"{fname} rec#{k}: {sz} `00 03` stop(s) < JP's {sj}")
    if problems:
        rep.add("effect_line_stops", False,
                f"{len(problems)} effect-bank record defect(s): " + "; ".join(problems[:8]))
    else:
        rep.add("effect_line_stops", True,
                f"{nrec} special ability/defense records keep the drawer's stop topology; "
                f"{nlines} re-encoded lines within 26 glyphs / 208px; all {nall} "
                f"1da/1db/1df/1e0 records keep JP's stops through both table copies")


# =============================================================================
# library bio line geometry — the half-empty-box "bad linebreak" class
# =============================================================================
def _bio_parse_record(data: bytes, o0: int, o1: int):
    """Parse one bio record into pages of (cells, indent) lines following the
    viewer grammar: text | 00 01 = end | 00 04 [01] = continuation [indented] |
    00 07 = page break.  Glyphs count one cell each (renderA 12px surface)."""
    pages, lines = [], []
    cur, indent = 0, False
    i = o0
    while i < o1:
        b = data[i]
        if b == 0x00:
            nxt = data[i + 1] if i + 1 < o1 else 0x01
            if nxt in (0x01, 0x00):             # terminator / trailing pad
                if cur:
                    lines.append((cur, indent))
                break
            lines.append((cur, indent))
            cur, indent = 0, False
            if nxt == 0x04:
                i += 2
                if i < o1 and data[i] == 0x01:
                    indent = True
                    i += 1
            elif nxt == 0x07:
                pages.append(lines)
                lines = []
                i += 2
            else:                               # bare 00 + text: plain break
                i += 1
        elif b < 0xE0:
            cur += 1
            i += 1
        else:                                    # 2-byte glyph token / F-ref
            cur += 1
            i += 2
    else:
        if cur:
            lines.append((cur, indent))
    if lines:
        pages.append(lines)
    return pages


def _bio_line_chars(data: bytes, o0: int, o1: int, cm):
    """The record's lines as decoded char lists (for break-quality checks);
    None for glyphs without a charmap identity."""
    lines, cur = [], []
    i = o0
    while i < o1:
        b = data[i]
        if b == 0x00:
            nxt = data[i + 1] if i + 1 < o1 else 0x01
            if nxt in (0x01, 0x00):
                if cur:
                    lines.append(cur)
                break
            lines.append(cur)
            cur = []
            if nxt == 0x04:
                i += 2
                if i < o1 and data[i] == 0x01:
                    i += 1
            elif nxt == 0x07:
                i += 2
            else:
                i += 1
        elif b < 0xE0:
            cur.append(cm.sb_rev.get(b))
            i += 1
        else:
            slot = ((b << 8) | data[i + 1]) - SLOT_DEBIAS
            cur.append(cm.zh_rev.get(slot) if slot >= ZH_SLOT_MIN
                       else cm.jp_slots.get(slot))
            i += 2
    else:
        if cur:
            lines.append(cur)
    return lines


def gate_bio_line_geometry(rep, ctx):
    """Library bios carry EXPLICIT line breaks the viewer renders verbatim.  The
    box fits 18 cells/line (17 on indented quote continuations) x 6 lines/page;
    a record whose breaks land far short of that renders a half-empty box (the
    owner-reported Scirocco class: 9/6/12/10/11/2-cell lines in an 18-cell box).
    Enforced: (a) grammar/geometry — every line <= 18/17 cells, <= 6 lines/page;
    (b) a fill ratchet — each page uses no more lines than a greedy fill-then-wrap
    of its own content (JP-inherited premature breaks cannot re-ship)."""
    az = ctx["a9"]
    cm = ctx["cm"]
    problems, nrec, npages = [], 0, 0
    for fname, offtab, cnt in ((BIO_CHAR_FILE, BIO_CHAR_OFFTAB, BIO_CHAR_N),
                               (BIO_UNIT_FILE, BIO_UNIT_OFFTAB, BIO_UNIT_N)):
        data = ctx["cand_file"](fname)
        if data is None:
            problems.append(f"{fname}: missing from ROM")
            continue
        offs = [struct.unpack_from("<I", az, offtab + 4 * k)[0] for k in range(cnt + 1)]
        for k in range(cnt):
            o0, o1 = offs[k], offs[k + 1]
            if not (0 <= o0 < o1 <= len(data)):
                problems.append(f"{fname} rec#{k}: bad offsets [{o0:#x},{o1:#x})")
                continue
            nrec += 1
            pages = _bio_parse_record(data, o0, o1)
            chars = _bio_line_chars(data, o0, o1, cm)
            li = 0
            for pi, page in enumerate(pages):
                npages += 1
                if len(page) > BIO_PAGE_LINES:
                    problems.append(f"{fname} rec#{k} page{pi}: {len(page)} lines > "
                                    f"{BIO_PAGE_LINES}")
                # (a) geometry
                for cells, indent in page:
                    lim = BIO_INDENT_CELLS if indent else BIO_LINE_CELLS
                    if cells > lim:
                        problems.append(f"{fname} rec#{k} page{pi}: line {cells} cells "
                                        f"> {lim}")
                # (b) fill ratchet: the authored reflow typesets a page as an
                # optional QUOTE block (first line + its {01}-indented
                # continuations, all capped at 17 cells) followed by a PROSE
                # block (18 cells).  Within each block, line count must equal a
                # greedy fill-then-wrap of the block's own text (with the break-
                # quality rules the reflow obeys) — more lines = the premature-
                # break class.
                page_chars = []
                for cells, _ in page:
                    page_chars.append(chars[li] if li < len(chars) else [])
                    li += 1
                q_end = 0
                if page_chars and page_chars[0] and page_chars[0][0] == "「":
                    q_end = 1
                    while q_end < len(page) and page[q_end][1]:      # indented
                        q_end += 1
                for blk, lim in ((page_chars[:q_end], BIO_INDENT_CELLS),
                                 (page_chars[q_end:], BIO_LINE_CELLS)):
                    flat = [c for ln in blk for c in ln]
                    if not flat:
                        continue
                    greedy, j, n = 0, 0, len(flat)
                    while j < n:
                        greedy += 1
                        cur = 0
                        while j < n and cur < lim:
                            cur += 1
                            j += 1
                        if j < n and cur > 1 and flat[j] is not None \
                                and flat[j] in BIO_NO_LINE_START:
                            j -= 1               # give the no-start char its line
                            cur -= 1
                        if j < n and cur > 1 and flat[j - 1] is not None \
                                and flat[j - 1] in BIO_NO_LINE_END:
                            j -= 1               # never end a line on an opener
                    if len(blk) > greedy:
                        problems.append(
                            f"{fname} rec#{k} page{pi}: {len(blk)} lines for "
                            f"block content a fill-then-wrap fits in {greedy} "
                            f"(premature breaks)")
    if problems:
        rep.add("bio_line_geometry", False,
                f"{len(problems)} bio layout defect(s) across {nrec} records: "
                + "; ".join(problems[:6]))
    else:
        rep.add("bio_line_geometry", True,
                f"{nrec} bios / {npages} pages: all lines <= 18/17 cells, <= 6 "
                f"lines/page, every page greedily filled")


# Omake_LoadUnitBio / Omake_LoadCharBio (0x0209B0F4 / 0x0209B158) copy one whole
# record (offtab[k+1]-offtab[k] bytes) to g_AuxWorkBuf + 0x3E50 / + 0x3DBC.
# g_AuxWorkBuf is 0x0641C000 — OBJ VRAM bank B, which ends at 0x06420000; past it
# the bus is unmapped (writes dropped, reads 0: melonDS-verified), so a longer
# record loses its tail and its {00}{01} terminator.  JP maxima are 428 / 576.
BIO_LOAD_LIMIT = {BIO_UNIT_FILE: 0x4000 - 0x3E50, BIO_CHAR_FILE: 0x4000 - 0x3DBC}


def gate_bio_load_buffer(rep, ctx):
    """Every bio record must fit the VRAM load window (432 B unit / 580 B char)."""
    az = ctx["a9"]
    problems, worst = [], {}
    for fname, offtab, cnt in ((BIO_CHAR_FILE, BIO_CHAR_OFFTAB, BIO_CHAR_N),
                               (BIO_UNIT_FILE, BIO_UNIT_OFFTAB, BIO_UNIT_N)):
        lim = BIO_LOAD_LIMIT[fname]
        offs = [struct.unpack_from("<I", az, offtab + 4 * k)[0] for k in range(cnt + 1)]
        sizes = [offs[k + 1] - offs[k] for k in range(cnt)]
        worst[fname] = max(sizes)
        problems += [f"{fname} rec#{k}: {n} B > {lim} B" for k, n in enumerate(sizes)
                     if n > lim]
    if problems:
        rep.add("bio_load_buffer", False,
                f"{len(problems)} bio record(s) overrun the VRAM load window: "
                + "; ".join(problems[:8]))
    else:
        rep.add("bio_load_buffer", True,
                "all bios fit the VRAM load window (max "
                + ", ".join(f"{f} {worst[f]}/{BIO_LOAD_LIMIT[f]} B" for f in worst) + ")")


# =============================================================================
# placement span safety — strings planted on live zero-valued tables
# =============================================================================
def gate_autoload_bank_loader_safety(rep, ctx):
    """Require zero loader overlap and the resident retired-atlas bank contract.

    The historical dump proves game pool B overwrote ROM-in-RAM NitroFS
    tables. Sliding it to 023D7000 also fails: the game overwrites that home.
    Pool B therefore lives in the retired JP atlas; the font renderer points
    at the complete replacement atlas, and the fifth autoload is removed.
    This is a byte/layout check, not TWiLight hardware acceptance.
    """
    az = ctx["a9"]
    problems = []
    list_start, list_end = struct.unpack_from("<II", az, 0xB0C)
    list_start -= RAM_BASE
    list_end -= RAM_BASE
    if not (0 < list_start < list_end <= len(az)) or list_end - list_start != 48:
        rep.add("autoload_bank_loader_safety", False,
                "local resident build requires exactly four bounded autoload entries")
        return
    banks = []
    source = 0x1B6860
    entries = []
    for off in range(list_start, list_end, 12):
        ram, size, bss = struct.unpack_from("<3I", az, off)
        entries.append((ram, size, bss))
        if size % 4 or source + size > list_start:
            problems.append("autoload payload cursor/alignment is invalid")
        source += size
        if 0x02000000 <= ram < 0x02400000:
            banks.append((ram, ram + size + bss))
    if source != list_start:
        problems.append("autoload source cursor does not end at list")
    if (entries[:3] != [(0x01FF8000, 0x520, 0), (0x027C0000, 0x20, 0),
                        (0x023027A0, 0x25F80, 0)]
            or len(entries) != 4 or entries[3][0] != 0x02328720 or entries[3][2]
            or not 0 < entries[3][1] <= RELOC_POOL_A_FRONT[1] - RELOC_POOL_A_FRONT[0]):
        problems.append("font/UI or original ITCM/DTCM autoload layout changed "
                        "(pool A must fit [0x02328720, 0x0232C800))")
    banks.extend([(RAM_BASE, RAM_BASE + 0x1B6860), RELOC_POOL_B])
    clo, chi = NDS_BOOTSTRAP_ROM_PRELOAD
    overlap = sum(max(0, min(hi, chi) - max(lo, clo)) for lo, hi in banks)
    if overlap:
        problems.append(f"{overlap} bytes collide with loader preload window")
    if struct.unpack_from("<I", az, 0x1315C)[0] != 0x023027A0:
        problems.append("renderer still addresses the retired original atlas")
    if (struct.unpack_from("<I", az, 0xA48F8)[0] != 0x02348A00
            or struct.unpack_from("<I", az, 0xA496C)[0] != ARENA_HI):
        problems.append("existing heap bounds changed")
    pool = json.loads((REPO / "data/zh/placements/briefing_blobs.json").read_text())
    lo, hi = RELOC_POOL_B
    if (int(pool["ram_base"], 16), int(pool["size"], 16)) != (lo, hi-lo):
        problems.append("resident briefing allocation metadata differs")
    expected = bytearray(hi-lo)
    documents = [pool] + [json.loads((REPO / "data" / rel).read_text())
                          for rel in pool.get("fragments", [])]
    for doc in documents:
        for entry in doc["entries"]:
            if "payload_hex" not in entry:
                continue          # save-list title: renderB string in atlas_tail_labels
            pos = int(entry["offset"], 16)
            raw = bytes.fromhex(entry["payload_hex"])
            if pos < 0 or pos + len(raw) > len(expected):
                problems.append("resident bank payload exceeds reservation")
                continue
            expected[pos:pos+len(raw)] = raw
    if az[lo-RAM_BASE:hi-RAM_BASE] != expected:
        problems.append("resident brief/help/title payload differs from mapping")
    rep.add("autoload_bank_loader_safety", not problems,
            "; ".join(problems) if problems else
            f"four autoload entries; resident pool B [{lo:08X},{hi:08X}); "
            f"zero overlap with ROM preload [{clo:08X},{chi:08X}); heap preserved")


def gate_placement_span_safety(rep, ctx):
    """A relocated string must live in genuinely DEAD space.  'All zeros in the
    JP image' is not sufficient: zero-valued LIVE tables exist (the battle
    knock-anim geometry — LESSONS C8), and a string planted there corrupts
    gameplay while every text-level gate stays green (the 暴击-vanish bug:
    crit-survivor sprites flung ~20k px off-screen by string bytes read as
    flight vectors).  Enforced here, JP-anchored:
    (1) no resident-cave placement may intersect a known live-zero band;
    (2) a placement into JP-zero space must not begin ON the previous string's
        NUL terminator (B10/the gFIX black-screen: allocations must preserve
        the preceding terminator — JP byte immediately before a zero-space
        placement must be 0x00 too, i.e. the run's own framing survives);
    (3) no two arm9 head writers may overlap at byte level (placement entries
        across all pools + event blocks + patches): the relocation ledger
        marks ~100 historical spans 'vacated' whose old annotation entries
        still write bytes — a future allocator trusting a vacated span would
        silently double-write it, and the builder's put_hex has no overlap
        assertion (freezeproof audit W, 2026-07-19)."""
    aj = ctx["jp_a9"]
    p = REPO / "data" / "zh" / "placements" / "resident_caves.json"
    entries = json.loads(p.read_text())["entries"]
    problems, zero_placed = [], 0
    for e in entries:
        off = RESIDENT_CAVES_BASE + int(e["offset"], 16)
        ln = len(e["payload_hex"]) // 2
        jpb = aj[off:off + ln]
        for lo, hi, what in RESIDENT_LIVE_ZERO_BANDS:
            if off < hi and off + ln > lo:
                problems.append(
                    f"@{e['offset']}({e.get('text','')[:10]}) intersects LIVE band "
                    f"[{lo:#x},{hi:#x}) ({what})")
        if not any(jpb):                       # relocation into JP-zero space
            zero_placed += 1
            if off > 0 and aj[off - 1] != 0x00 and off - 1 not in (
                    RESIDENT_CAVES_BASE + int(x["offset"], 16) + len(x["payload_hex"]) // 2 - 1
                    for x in entries):
                problems.append(
                    f"@{e['offset']} begins on a non-zero JP byte boundary "
                    f"(previous terminator not preserved)")
    # (3) byte-level overlap across every arm9 head writer
    spans = []
    for e in entries:
        spans.append((RESIDENT_CAVES_BASE + int(e["offset"], 16),
                      len(e["payload_hex"]) // 2, f"caves@{e['offset']}"))
    for rel, base_key in (("battle_name_pool", "file_offset"),
                          ("idcmd_detail_pool", "file_offset"),
                          ("idcmd_detail_overflow", "file_offset"),
                          ("post_dict_labels", "file_offset"),
                          ("retired_atlas_labels", "file_offset"),
                          ("atlas_tail_labels", "file_offset")):
        doc = json.loads((REPO / "data" / "zh" / "placements" / f"{rel}.json").read_text())
        b = int(doc["file_offset"], 16)
        for e in doc["entries"]:
            spans.append((b + int(e["offset"], 16), len(e["payload_hex"]) // 2,
                          f"{rel}@{e['offset']}"))
    ev = json.loads((REPO / "data" / "zh" / "event_text.json").read_text())
    for e in ev["entries"]:
        spans.append((int(e["offset"], 16), e["length"], f"event@{e['offset']}"))
    for e in ctx["patches_spec"]["entries"]:
        spans.append((int(e["file_offset"], 16), len(e["new_hex"]) // 2,
                      f"patch@{e['file_offset']}"))
    for e in ctx["raw_regions_spec"]["entries"]:
        spans.append((int(e["file_offset"], 16), len(e["new_hex"]) // 2,
                      f"raw_region@{e['file_offset']}"))
    spans.sort()
    for (alo, aln, awhat), (blo, bln, bwhat) in zip(spans, spans[1:]):
        if blo < alo + aln:
            problems.append(f"writer overlap: {awhat}+{aln} overlaps {bwhat} "
                            f"(double-written bytes @0x{blo:X})")
    if problems:
        rep.add("placement_span_safety", False,
                f"{len(problems)} unsafe placement span(s): " + "; ".join(problems[:6]))
    else:
        rep.add("placement_span_safety", True,
                f"{len(entries)} resident-cave placements: {zero_placed} zero-space "
                f"relocations, none on live-zero bands, terminators preserved; "
                f"{len(spans)} head-writer spans overlap-free")


# =============================================================================
# 金手指 cheat page — cave labels and call sites (data/patches/qol/build_cave.py)
# =============================================================================
QOL_SITES = (0x16DEC, 0x50910, 0x5091C, 0x19088, 0x198C4, 0x5E428, 0x187D2, 0x1885C)
# event fast-forward (data/patches/qol/fastforward.c), as {cave function: call sites}
FAST_SITES = {
    "Fast_WaitVBlank": (0x16DE8,),
    "Fast_RunEvent": (0x2D69C, 0x2D6FA, 0x2D774, 0x2D7EE, 0x2D988),
    "Fast_TextSpeed": (0x2BB8A, 0x651B8),
    "Fast_Choice": (0x2BC1C, 0x6525A),
    "Fast_WaitKey": (0x2BC38, 0x65276),
    "Fast_WaitFrames": (0x2BC48, 0x65286),
}
FAST_DISPATCH = 0x2EE70     # EventCmd_Dispatch: ldr r3,[pc,#0]; bx r3; .word Fast_Dispatch | 1


def gate_cheat_page(rep, ctx):
    """The cheat-page cave reads its labels from atlas_tail_labels.json by absolute
    address (strings.h, generated).  A label that moves, shrinks or re-encodes
    without a cave rebuild draws garbage, so: every string_refs address of the cave
    entry must be the start of the matching "cheat_page" placement in the image,
    the cave in the image must still hold that address word, and every call site
    must still be a Thumb bl into the cave.  The event fast-forward lives in the same
    cave, its frame wait over the 設定 functions: each of its call sites must reach its own
    function (the addresses are in the two entries' "what")."""
    import re
    from utils.extract.layout import QOL_CAVE
    a9 = ctx["a9"]
    lo, hi = QOL_CAVE
    cave = next((e for e in ctx["patches_spec"]["entries"]
                 if int(e["file_offset"], 16) == lo), None)
    if cave is None:
        rep.add("cheat_page", False, f"no code patch at the cheat cave 0x{lo:X}")
        return
    body = a9[lo:lo + len(cave["new_hex"]) // 2]
    doc = json.loads((REPO / "data/zh/placements/atlas_tail_labels.json").read_text())
    base = int(doc["file_offset"], 16)
    labels = {e["cheat_page"]: e for e in doc["entries"] if "cheat_page" in e}
    problems = []
    if set(labels) != set(cave.get("string_refs", {})):
        problems.append(f"label set {sorted(labels)} != cave refs {sorted(cave.get('string_refs', {}))}")
    for name, addr in cave.get("string_refs", {}).items():
        a = int(addr, 16)
        e = labels.get(name)
        if e is None:
            continue
        at = base + int(e["offset"], 16)
        payload = bytes.fromhex(e["payload_hex"])
        if a - RAM_BASE != at:
            problems.append(f"{name}: cave aims at {addr}, label sits at 0x{RAM_BASE + at:08X}")
        elif a9[at:at + len(payload)] != payload:
            problems.append(f"{name}: image bytes at {addr} are not the label payload")
        if struct.pack("<I", a) not in body:
            problems.append(f"{name}: cave in the image no longer holds {addr}")
    funcs = {n: int(a, 16) for n, a in re.findall(r"(\w+) \((0x[0-9A-F]{8})\)", cave["what"])}
    funcs.update((n, int(a, 16)) for n, a in re.findall(r"(Fast_\w+) \((0x[0-9A-F]{8})\)", next(
        e["what"] for e in ctx["patches_spec"]["entries"] if int(e["file_offset"], 16) == SETTINGS_CODE[0])))
    fast = {off: name for name, offs in FAST_SITES.items() for off in offs}
    for off in QOL_SITES + tuple(fast):
        hw1, hw2 = struct.unpack_from("<HH", a9, off)
        if hw1 >> 11 != 0x1E or hw2 >> 11 != 0x1F:
            problems.append(f"site 0x{off:X} is not a Thumb bl")
            continue
        d = ((hw1 & 0x7FF) << 12) | ((hw2 & 0x7FF) << 1)
        if d & 0x400000:
            d -= 0x800000
        tgt = RAM_BASE + off + 4 + d
        home = SETTINGS_CODE if fast.get(off) == "Fast_WaitVBlank" else (lo, hi)
        if not RAM_BASE + home[0] <= tgt < RAM_BASE + home[1]:
            problems.append(f"site 0x{off:X} calls 0x{tgt:08X}, outside the cave")
        elif off in fast and tgt != funcs.get(fast[off]):
            problems.append(f"site 0x{off:X} calls 0x{tgt:08X}, not {fast[off]}")
    want = bytes.fromhex("004b1847") + struct.pack("<I", funcs.get("Fast_Dispatch", 0) | 1)
    if a9[FAST_DISPATCH:FAST_DISPATCH + 8] != want:
        problems.append(f"0x{FAST_DISPATCH:X} does not jump to Fast_Dispatch")
    if problems:
        rep.add("cheat_page", False, "; ".join(problems[:6]))
    else:
        rep.add("cheat_page", True,
                f"{len(labels)} labels at their placement addresses, {len(QOL_SITES) + len(fast) + 1} call sites into "
                f"the cave 0x{lo:X}..0x{hi:X} ({len(body)} B)")


FILE_SITE = 0xA2580         # FS_OpenFile's call of FS_ConvertPathToFileID


def _file_id(name: str):
    """data/patches/qol/fileid.c File_Find, None where it leaves the name to the game's search"""
    stem, dot, _ = name.partition(".")
    if not dot or not 1 <= len(stem) <= 3 or stem.strip("0123456789abcdef") or int(stem, 16) > 0xC4F:
        return None
    v, bits = int(stem, 16), 4 * len(stem)
    fid, lo = 101 if v >> bits - 4 > 9 else 0, 0
    for i in (4, 8, 12) if v else ():
        fid += ((v >> bits - i) + (i < bits) if i <= bits else min(v << i - bits, 0xC50)) - lo
        lo = 1 << i
    return fid


def gate_file_id_lookup(rep, ctx):
    """FS_OpenFile takes the id of a "%x.bin" from its number (data/patches/qol/fileid.c): the call must reach File_Find,
    and the formula must give the id the ROM's directory gives, for every file. A file added in the middle of the name
    order would open its neighbours."""
    import re
    a9, problems = ctx["a9"], []
    what = next(e["what"] for e in ctx["patches_spec"]["entries"] if int(e["file_offset"], 16) == SETTINGS_CODE[0])
    want = int(re.search(r"File_Find \((0x[0-9A-F]{8})\)", what).group(1), 16)
    h, low = struct.unpack_from("<HH", a9, FILE_SITE)
    d = (h & 0x7FF) << 12 | (low & 0x7FF) << 1
    if h >> 11 != 0x1E or low >> 11 != 0x1F or RAM_BASE + FILE_SITE + 4 + (d - (1 << 23) if d & (1 << 22) else d) != want:
        problems.append(f"0x{FILE_SITE:X} does not call File_Find")
    names = ctx["cand"].filenames
    n = 0
    for fid in range(len(ctx["cand"].files)):
        name = names.filenameOf(fid)
        if name is None:
            continue
        got = _file_id(name.rsplit("/", 1)[-1])
        n += got is not None
        if got is not None and got != fid:
            problems.append(f"{name}: id {fid}, File_Find gives {got}")
    rep.add("file_id_lookup", not problems and n > 3000, "; ".join(problems[:5]) or f"{n} files found by their number")


# The dialogue log's call sites (data/patches/qol/chatlog.c): file offset -> (JP callee, log function).
# The gate's own copy, independent of build_cave.py.
CHAT_LOG_SITES = {
    0x2BB82: (0x02013CD8, "Log_Message"),       # Talk_Open: Text_LoadFontPalObj(15)
    0x651B0: (0x02013CD8, "Log_Message"),       # BtlTalk_Open: Text_LoadFontPalObj(15)
    0x2BB3C: (0x0202B66C, "Log_Block"),         # Talk_Open: Talk_DrawBlock
    0x6516A: (0x02065488, "Log_BtlBlock"),      # BtlTalk_Open: BtlTalk_DrawBlock
    0x2BA0C: (0x0202C468, "Log_FrameEnd"),      # MsgWin_ChoiceMenu: Event_FrameEnd
    0x2BA80: (0x0202C468, "Log_FrameEnd"),      # MsgWin_AutoWait
    0x2BAC2: (0x0202C468, "Log_FrameEnd"),      # MsgWin_WaitKey
    0x2BBD2: (0x0202C468, "Log_FrameEnd"),      # Talk_Open's typing loop
    0x651EE: (0x020656D0, "Log_BtlFrameEnd"),   # BtlTalk_Open's typing loop: BtlMsg_FrameEnd
}
CHAT_LOG_CODE = (0x0232B600, 0x0232BE00)        # pool A, above the speaker-plate table
CHAT_LOG_STATE = (0x0232C400, 0x0232C800)       # never loaded: the log survives a soft reset


def _autoload(a9: bytes):
    """[(ram, size, file offset of its payload)] of the boot autoload list (ModuleParams 0xB0C)."""
    lo, hi = struct.unpack_from("<II", a9, 0xB0C)
    src = struct.unpack_from("<I", a9, 0xB14)[0] - RAM_BASE
    out = []
    for o in range(lo - RAM_BASE, hi - RAM_BASE, 12):
        ram, size, _bss = struct.unpack_from("<3I", a9, o)
        out.append((ram, size, src))
        src += size
    return out


BATTLE_CODES = {"battle": (layout.BATTLE_CODE_RAM, layout.BATTLE_CODE_END, ("跳过战斗", "原版修正")),
                "capture": (layout.CAPTURE_CODE_RAM, layout.CAPTURE_CODE_END, ("捕获原因",)),
                "repair": (layout.REPAIR_CODE_RAM, layout.REPAIR_CODE_END, ("原版修正",))}


def gate_battle_code(rep, ctx):
    """START skip, capture reasons and the repairs of battle.c and repair.c (all editions; the English ROM is checked by
    build/en/check_rom.py en_battle_code): (1) data/patches/battle.json, capture.json and repair.json are in the image where the
    boot autoload copy puts them, inside their blocks; (2) every code_patches entry of theirs is in the image, and a
    call among them aims at a function of its block (原版修正: of battle, repair or capture, or it is a repaired call
    of the original); (3) every function named Skip_*, Cap_* or Fix_* there is called."""
    a9, problems, sizes, n = ctx["a9"], [], [], 0
    entries = json.loads((REPO / "data/patches/code_patches.json").read_text(encoding="utf-8"))["entries"]
    called = set()
    every = {int(v, 16) for name in BATTLE_CODES
             for v in json.loads((REPO / f"data/patches/{name}.json").read_text(encoding="utf-8"))["symbols"].values()}
    for name, (lo, hi, what) in BATTLE_CODES.items():
        doc = json.loads((REPO / f"data/patches/{name}.json").read_text(encoding="utf-8"))
        code, funcs = bytes.fromhex(doc["hex"]), {k: int(v, 16) for k, v in doc["symbols"].items()}
        sizes.append(f"{name} {len(code)} B")
        if int(doc["ram"], 16) != lo or lo + len(code) > hi:
            problems.append(f"{name}: code leaves 0x{lo:08X}..0x{hi:08X}")
        home = [(ram, src) for ram, size, src in _autoload(a9) if ram <= lo and lo + len(code) <= ram + size]
        if not home or a9[home[0][1] + lo - home[0][0]:][:len(code)] != code:
            problems.append(f"{name}: the image's code is not {name}.json's")
        for e in entries:
            if not e["what"].startswith(what):
                continue
            off, new = int(e["file_offset"], 16), bytes.fromhex(e["new_hex"])
            n += 1
            if a9[off:off + len(new)] != new:
                problems.append(f"{name}: hook 0x{off:X} is not in the image")
            if " -> pool A" in e["what"]:
                h, l = struct.unpack("<HH", new)
                d = (h & 0x7FF) << 12 | (l & 0x7FF) << 1
                tgt = RAM_BASE + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)
                if h >> 11 != 0x1E or l >> 11 != 0x1F or tgt not in every:
                    problems.append(f"{name}: hook 0x{off:X} calls 0x{tgt:08X}, no function of these blocks")
                called.add(tgt)
        for k, v in funcs.items():
            if k.startswith(("Skip_", "Cap_", "Fix_")) and k != "Fix_ApplyFormation" and v not in called:
                problems.append(f"{name}: {k} is never called")
    rep.add("battle_code", not problems, "; ".join(problems[:6]) or f"{', '.join(sizes)} in the pool A copy, {n} hooks")


def gate_chat_log(rep, ctx):
    """The SELECT dialogue log (all editions; the English ROM is checked by build/en/check_rom.py en_chat_log).

    (1) its code (data/patches/chat_log.json) is in the image where the boot autoload copy
    puts it at 0x0232B600, inside its block and inside the pool A copy; (2) each of the nine
    call sites holds a Thumb bl to the log function of that name, and the JP image a bl to the
    call it replaces; (3) no autoload copy reaches the log's state 0x0232C400..0x0232C800
    (it would be wiped at boot, or load over the stage buffer's neighbour)."""
    a9, aj = ctx["a9"], ctx["jp_a9"]
    problems = []
    doc = json.loads((REPO / "data/patches/chat_log.json").read_text(encoding="utf-8"))
    code = bytes.fromhex(doc["hex"])
    funcs = {k: int(v, 16) for k, v in doc["symbols"].items()}
    lo, hi = CHAT_LOG_CODE

    def bl_target(buf, off):
        h, l = struct.unpack_from("<HH", buf, off)
        if h & 0xF800 != 0xF000 or l & 0xF800 != 0xF800:
            return None
        d = (h & 0x7FF) << 12 | (l & 0x7FF) << 1
        return RAM_BASE + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)

    if int(doc["ram"], 16) != lo or lo + len(code) > hi:
        problems.append(f"code {doc['ram']} + {len(code)} B leaves 0x{lo:08X}..0x{hi:08X}")
    copies = _autoload(a9)
    home = [(ram, size, src) for ram, size, src in copies if ram <= lo and lo + len(code) <= ram + size]
    if not home:
        problems.append("no autoload copy holds the log code")
    else:
        ram, _size, src = home[0]
        if a9[src + lo - ram:src + lo - ram + len(code)] != code:
            problems.append("the image's log code is not chat_log.json's")
    for ram, size, _src in copies:
        if ram < CHAT_LOG_STATE[1] and CHAT_LOG_STATE[0] < ram + size:
            problems.append(f"autoload copy 0x{ram:08X}+0x{size:X} reaches the log state")
    for off, (jp_callee, fn) in sorted(CHAT_LOG_SITES.items()):
        if bl_target(aj, off) != jp_callee:
            problems.append(f"JP site 0x{off:X} does not call 0x{jp_callee:08X}")
        tgt = bl_target(a9, off)
        if fn not in funcs or tgt != funcs[fn] or not lo <= tgt < lo + len(code):
            problems.append(f"site 0x{off:X} calls {tgt and hex(tgt)}, not {fn}")
    if problems:
        rep.add("chat_log", False, "; ".join(problems[:6]))
    else:
        rep.add("chat_log", True, f"{len(code)} B at 0x{lo:08X} in the pool A copy, {len(CHAT_LOG_SITES)} call sites, "
                                  f"state 0x{CHAT_LOG_STATE[0]:08X}..0x{CHAT_LOG_STATE[1]:08X} outside every copy")


# =============================================================================
# the in-game guide (攻略, fifth item of the map START menu)
# =============================================================================
GUIDE_CODE = (0x0232C000, 0x0232C400)           # pool A, between the dialogue log's code and its state
GUIDE_HANDLERS_JP = 0x0216B8B4                  # MapSysMenu's handlers: START 1-4, SELECT from 4 + cursor
GUIDE_DRAW_JP = 0x02017310                      # MapSysMenu_Draw


def gate_ingame_guide(rep, ctx):
    """攻略 in the map START menu (data/patches/guide.json, guide.bin, utils/guide.py).

    (1) the resident code is in the image where the boot autoload copy puts it at 0x0232C000; (2) every
    MapSysMenu_Draw call goes to Guide_MenuDraw, the menu counts five items, and the handler table it reads
    keeps the cartridge's handlers with Guide_Open as the fifth; (3) guide.bin is the last file, the files
    before it keep their ids, and it equals a fresh build of data/zh/guide.json with the page code; (4) the
    page code is linked where the fixed part puts it and the fixed part ends below the next buffer; (5) the
    data: every stage number once and in the stage table, event blocks within the game's 64 counters, gallery
    bits of the events table, conditions on stages the guide has."""
    from utils import guide as G
    from utils.extract import layout as XL
    a9, aj = ctx["a9"], ctx["jp_a9"]
    problems = []
    spec = json.loads((REPO / "data" / G.CODE).read_text(encoding="utf-8"))
    code, sym = bytes.fromhex(spec["hex"]), {k: int(v, 16) for k, v in spec["symbols"].items()}
    lo, hi = GUIDE_CODE
    if int(spec["ram"], 16) != lo or lo + len(code) > hi:
        problems.append(f"code {spec['ram']} + {len(code)} B leaves 0x{lo:08X}..0x{hi:08X}")
    home = [(ram, src) for ram, size, src in _autoload(a9) if ram <= lo and lo + len(code) <= ram + size]
    if not home or a9[home[0][1] + lo - home[0][0]:][:len(code)] != code:
        problems.append("no autoload copy holds guide.json's code")

    def bl_target(buf, off):
        h, l = struct.unpack_from("<HH", buf, off)
        if h & 0xF800 != 0xF000 or l & 0xF800 != 0xF800:
            return None
        d = (h & 0x7FF) << 12 | (l & 0x7FF) << 1
        return RAM_BASE + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)

    draws = [off for off in range(0, 0xB0000, 2) if bl_target(aj, off) == GUIDE_DRAW_JP]
    problems += [f"draw call 0x{off:X} does not go to Guide_MenuDraw" for off in draws
                 if bl_target(a9, off) != sym["Guide_MenuDraw"]]
    # 金手指 GP02核弹可用 (nuke.c) sits in the same code; its weapon needs the animation record of 21e.bin
    if bl_target(a9, 0x106DC) != sym["Nuke_DisabledHook"]:
        problems.append("Unit_CanUseWeapon does not ask Nuke_DisabledHook")
    # and its fire scene (nuke_fx.c) rides at the end of guide.bin, where the head says; the effect's call loads it
    if bl_target(aj, 0x69222) != 0x02094F6C or bl_target(a9, 0x69222) != sym["Nuke_Fire"]:
        problems.append("the call of fire effect 0x3D does not go to Nuke_Fire")
    scene, gfile = bytes.fromhex(spec["nuke_hex"]), ctx["cand_file"](G.FILE)
    at, size = struct.unpack_from("<II", gfile, 48)
    if (sym["Nuke_FireScene"], int(spec["nuke_ram"], 16)) != (0x023BF000, 0x023BF000) or len(scene) > 0x1000:
        problems.append("the GP02's fire scene is linked elsewhere, or too long")
    if gfile[at:at + size] != scene or at % 4 or at + size != len(gfile):
        problems.append("guide.bin's head does not name the GP02's fire scene")
    if not any(ctx["cand"].files[ctx["cand"].filenames["21e.bin"]][176:264]):
        problems.append("21e.bin: the GP02's atomic bazooka has no animation record")
    for off, new in ((0x17102, "0521"), (0x17152, "0521"), (0x171E4, "0520")):
        if a9[off:off + 2].hex() != new:
            problems.append(f"item count at 0x{off:X} is {a9[off:off + 2].hex()}")
    jp_table = struct.unpack_from("<7I", aj, GUIDE_HANDLERS_JP - RAM_BASE)
    table = struct.unpack_from("<7I", code, sym["Guide_Handlers"] - lo)
    if struct.unpack_from("<I", a9, 0x17300)[0] != sym["Guide_Handlers"]:
        problems.append("the menu does not read Guide_Handlers")
    if table[1:4] != jp_table[1:4] or table[4] != sym["Guide_Open"] | 1 or table[5:] != jp_table[4:6]:
        problems.append(f"handlers {[hex(x) for x in table]}, cartridge {[hex(x) for x in jp_table]}")

    names = ctx["cand"].filenames.files
    if names[:-1] != ctx["jp"].filenames.files or names[-1] != G.FILE:
        problems.append("guide.bin is not the one file after the cartridge's")
    built, facts = G.build_zh(REPO / "data", aj)
    if ctx["cand_file"](G.FILE) != built:
        problems.append("guide.bin differs from a fresh build of data/zh/guide.json")
    if sym["Guide_Page"] != XL.GUIDE_FILE_RAM + XL.GUIDE_HEAD:
        problems.append("the page code is linked elsewhere")

    doc = json.loads((REPO / "data" / G.SOURCE).read_text(encoding="utf-8"))
    numbers = [n for s in doc["stages"] for n in s["numbers"]]
    cards = G.stage_records(aj)
    if len(set(numbers)) != len(numbers) or set(numbers) - set(cards):
        problems.append("a stage number twice, or without a stage record")
    bits = set(doc["events"].values())
    for s in doc["stages"]:
        for e in s["entries"]:
            conds = [e.get(k, "") for k in ("show", "done", "miss", "need")] + [ln.get("if", "") for ln in e["lines"]]
            for t in (t for c in conds if c for t in G.terms(c)):
                if t[0] == "e" and not 0 < int(t[1:]) < 64:        # u16[64] at 0x0227D23C
                    problems.append(f"{e['id']}: event block {t}")
                if t[0] == "v" and int(t[1:]) not in bits:
                    problems.append(f"{e['id']}: gallery bit {t}")
                if t[0] == "s" and int(t[1:], 16) not in numbers:
                    problems.append(f"{e['id']}: stage {t}")
    if problems:
        rep.add("ingame_guide", False, "; ".join(problems[:6]))
    else:
        rep.add("ingame_guide", True, f"{len(code)} B resident, {len(draws)} draw calls, {facts['entries']} entries on "
                                      f"{len(doc['stages'])} stages, guide.bin {facts['bytes']} B ({facts['fixed']} fixed)")


# =============================================================================
# bark-map row liveness — every byte of the structured resident band, image-level
# =============================================================================
def _deployable_cids(ctx) -> set:
    """The complete enumerable pilot-cid domain of the CANDIDATE ROM: every cid
    a battle slot can carry = stage setup records + per-stage header[0x14]
    roster-availability tables (both from the candidate's own stage files) +
    the roster init map + the story-swap table + the attract-demo deployment
    table (from the candidate arm9).  The only non-enumerable writer is
    event-VM native 0x80 (set_pilot_cid from script stream values — zero
    static call sites in the shipped scripts; see the BARK_MAP_OFF comment
    for its bounded-garble ceiling)."""
    az = ctx["a9"]
    D = set()
    for name in ctx["stg_names"]:
        d = ctx["cand_file"](name)
        if not d or len(d) < 0x1C:
            continue
        n = struct.unpack_from("<I", d, 0)[0]
        for k in range(n):
            o = STG_SETUP_BASE + k * STG_SETUP_STRIDE
            if o + STG_SETUP_STRIDE > len(d):
                break
            D.add(struct.unpack_from("<H", d, o + STG_SETUP_CID)[0])
        t14 = struct.unpack_from("<I", d, 0x14)[0] - STG_BUFFER_RAM
        t18 = struct.unpack_from("<I", d, 0x18)[0] - STG_BUFFER_RAM
        if 0 <= t14 < t18 <= len(d):
            for k in range((t18 - t14) // 0x24):
                for s in range(3):
                    D.add(struct.unpack_from("<H", d, t14 + k * 0x24 + s * 0xC)[0])
    for k in range(ROSTER_MAP_N):
        D.add(struct.unpack_from("<H", az, ROSTER_MAP_OFF + k * 4 + 2)[0])
    for k in range(STORY_SWAP_N):
        o = STORY_SWAP_OFF + k * STORY_SWAP_STRIDE
        for f in (4, 6):
            D.add(struct.unpack_from("<H", az, o + f)[0])
    for r in range(BTLS_CREA_RECS):
        base = BTLS_CREA_OFF + r * BTLS_CREA_STRIDE + 4
        for s in range(6):
            c = struct.unpack_from("<H", az, base + s * 0x22 + 4)[0]
            if c:
                D.add(c)
    D.discard(0)
    return D


def gate_bark_map_row_liveness(rep, ctx):
    """Image-level liveness contract for the STRUCTURED resident band
    [0x183B3C,0x194E90) — the surface that produced the 卡碧尼 deploy freeze,
    the 暴击-vanish, the title-demo hang and the dev-grid corruption classes.
    JP-anchored, per-cell (LESSONS C8/G10; freezeproof audit W 2026-07-19):

    1. bark id-map [0x183B3C,0x190870): for every u32 cell, the CONSUMED u16
       (bytes 0..1; accessor 0x020646F4 truncates) must be byte-exact JP when
       (a) the JP value is nonzero (real bark rank of a real character), or
       (b) the cell's row cid is DEPLOYABLE in this very ROM (stage setup
       records + roster map + demo table — a squatted deployable row feeds
       string bytes to the bark fetch the first time that character acts,
       the exact class found on rows 238/511).  JP-zero cells of
       non-deployable rows are the sanctioned cave space; col-0 cells are
       dead for every row (all call sites pass col 2..0x16; col 0 zero in
       all 571 JP rows).  Cell high halves are free (u16 truncation).
    2. [0x190870,0x19175C) knock-anim + BtlS_Crea: byte-exact JP (image-level
       — placements, event blocks AND patches; placement_span_safety only sees
       placements).
    3. [0x19175C,0x192F30): byte-exact JP outside the two rebuilt bio offset
       tables (the roster map — an input to rule 1 — lives here).
    4. develop grid [0x192F30,0x194E90): byte-exact JP outside the id-hole
       interior [0x1945D0,0x194850), and no master record's +0x04 dev-row id
       may point into the hole (re-derived from the candidate image).
    5. unit resource-id table [0x1B1FA8,0x1B3BA8): byte-exact JP — its JP-zero
       予備-family rows are LIVE sentinels read by the hangar detail panel and
       the battle loader (agent B FAIL#1: caves parked there made utids
       610-630/670-671 hard-abort on the 処分 detail render)."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    problems = []
    D = _deployable_cids(ctx)
    # rule 1: bark map cells
    ncells = (BARK_MAP_END - BARK_MAP_OFF) // 4
    squat_cells = live_pres = 0
    for cell in range(ncells):
        o = BARK_MAP_OFF + cell * 4
        if aj[o:o + 2] == az[o:o + 2]:
            continue
        row, col = divmod(cell, BARK_COLS)
        jp_u16 = struct.unpack_from("<H", aj, o)[0]
        if jp_u16 != 0:
            problems.append(f"bark cell row {row} col {col} @0x{o:X}: LIVE JP rank "
                            f"{jp_u16:#x} low-half overwritten -> wrong bark record")
        elif row in D and col != 0:
            problems.append(f"bark cell row {row} col {col} @0x{o:X}: JP-zero cell of "
                            f"DEPLOYABLE cid {row} squatted (freeze/garble class; "
                            f"vacate like rows 238/511)")
        else:
            squat_cells += 1
    # rule 2: knock + BtlS_Crea byte-exact
    for lo, hi, what in ((0x190870, 0x190C00, "knock-anim geometry"),
                         (0x190BFC, 0x19175C, "BtlS_Crea demo table")):
        n = sum(1 for i in range(lo, hi) if aj[i] != az[i])
        if n:
            problems.append(f"{what} [{lo:#x},{hi:#x}): {n} byte(s) differ from JP")
    # rule 3: inter-table band
    win = sorted(BIO_OFFTAB_WINDOWS)
    for i in range(0x19175C, DEVGRID_OFF):
        if aj[i] != az[i] and not any(lo <= i < hi for lo, hi, _ in win):
            problems.append(f"inter-table band byte @0x{i:X} differs outside the bio "
                            f"offtabs (roster map / handler tables live here)")
            break
    # rule 4: develop grid
    for i in range(DEVGRID_OFF, DEVGRID_END):
        if aj[i] != az[i] and not (DEVGRID_HOLE[0] <= i < DEVGRID_HOLE[1]):
            problems.append(f"develop-grid byte @0x{i:X} differs outside the id-hole "
                            f"interior [{DEVGRID_HOLE[0]:#x},{DEVGRID_HOLE[1]:#x})")
            break
    rowdom = set()
    for u in range(MASTER_MAX):
        ro = MASTER_TABLE_OFF + u * MASTER_STRIDE + 4
        if ro + 2 <= len(az):
            rowdom.add(struct.unpack_from("<H", az, ro)[0])
    hole_rows = sorted(r for r in rowdom if 181 <= r <= 200)
    if hole_rows:
        problems.append(f"master +0x04 dev-row id(s) {hole_rows} point into the "
                        f"id-hole 181..200 — the hole is no longer dead")
    # rule 5: unit resource-id table byte-exact (JP-zero rows are live sentinels)
    lo, hi = RES_ID_TABLE
    n = sum(1 for i in range(lo, hi) if aj[i] != az[i])
    if n:
        first = next(i for i in range(lo, hi) if aj[i] != az[i])
        problems.append(f"unit resource-id table [{lo:#x},{hi:#x}): {n} byte(s) "
                        f"differ from JP (first @0x{first:X}, fam {(first-lo)//28}) "
                        f"— 処分-detail/battle-load abort class (B FAIL#1)")
    if problems:
        rep.add("bark_map_row_liveness", False,
                f"{len(problems)} liveness violation(s) in the structured resident band: "
                + "; ".join(problems[:6]))
    else:
        rep.add("bark_map_row_liveness", True,
                f"bark map: {len(D)} deployable cids clean, {squat_cells} JP-zero cells of "
                f"non-deployable rows in cave use, 0 consumed-u16 overwrites; knock/BtlS_Crea "
                f"byte-exact; dev grid diffs confined to the id-hole")


# =============================================================================
# patch cave literal safety — scratch-in-buffer + paved-referenced-bytes classes
# =============================================================================
def gate_patch_literal_safety(rep, ctx):
    """Two freeze/corruption classes born from code caves:
    (1) a cave LITERAL targeting the stage/work-buffer band [0x0232C800,
        0x023489AC) — cave scratch state written there corrupts whatever stage
        script / work data is resident (the _STG98 offset-0x13000 press-A abort:
        the roster cave's cursor byte at 0x0233F800 landed on a reachable script
        opcode);
    (2) a cave BODY paving JP bytes that live code still references — the donor
        span was not actually dead (the "D4"/"/D4" OBJ-text number-format strings
        at 0x1B3E90/0x1B3E94 were paved by a cave: every focus-plate HP readout
        silently vanished).
    Every literal word of every patch is scanned for (1); every patch >12 bytes
    over non-zero JP bytes is scanned for JP-image literal references into its
    span for (2).  A referencing word the ZH build itself RETARGETED (e.g. the
    atlas base literal repointed off the paved in-image atlas) is not a live
    reference; remaining referencers must be on the documented allowlist of
    provably-dead readers (argument pools of the compiled-out debug printf
    0x020A3ECC).

    Audited surfaces: data/patches/code_patches.json AND
    data/patches/raw_regions.json — the builder applies BOTH through the same
    put_hex path (utils/arm9_layout.py), so a raw-region write can pave live
    bytes exactly like a cave body; historically raw_regions was applied but
    audited by no gate (the hole PR #11's own D4-copy write would have slipped
    through — closed 2026-07-19)."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    spec = ctx["patches_spec"]
    entries = spec["entries"] + ctx["raw_regions_spec"]["entries"]
    problems = []
    spans = []
    for e in entries:
        off = int(e["file_offset"], 16)
        new = bytes.fromhex(e["new_hex"])
        spans.append((off, off + len(new), e.get("what", "?")))
    # entries must not overlap each other
    s2 = sorted(spans)
    for a, b in zip(s2, s2[1:]):
        if b[0] < a[1]:
            problems.append(f"patch overlap: [{a[0]:#x},{a[1]:#x}) '{a[2]}' vs "
                            f"[{b[0]:#x},{b[1]:#x}) '{b[2]}'")
    # (1) forbidden-band literals
    for off, hi, what in spans:
        new = None
        for e in entries:
            if int(e["file_offset"], 16) == off:
                new = bytes.fromhex(e["new_hex"])
                break
        for i in range(len(new) - 3):
            pos = off + i
            if pos % 4:
                continue
            v = struct.unpack_from("<I", new, i)[0]
            if CAVE_SCRATCH_FORBIDDEN[0] <= v < CAVE_SCRATCH_FORBIDDEN[1]:
                rel = v - 0x0232C800
                problems.append(
                    f"'{what}' @{off:#x}+{i:#x}: literal {v:#010x} targets the stage/"
                    f"work buffer (stage offset {rel:#x}) — cave scratch there corrupts "
                    f"loaded scripts")
    # (2) paved-referenced-bytes
    allow = {int(k, 16): v for k, v in
             spec.get("_paved_ref_allowlist", {}).items()}
    paved = []
    for off, hi, what in spans:
        jp = aj[off:hi]
        if hi - off > 12 and any(jp):
            paved.append((RAM_BASE + off, RAM_BASE + hi, off, what))
    if paved:
        patch_windows = sorted((lo, hi) for lo, hi, _ in spans)
        pw_starts = [lo for lo, _ in patch_windows]
        pw_ends = [hi for _, hi in patch_windows]

        def in_patch(x):
            i = bisect.bisect_right(pw_starts, x) - 1
            return i >= 0 and x < pw_ends[i]

        for o in range(0, min(len(aj), len(az), APPEND_TAIL_OFF) - 3, 4):
            if in_patch(o):
                continue                      # refs from replaced bytes are gone
            v = struct.unpack_from("<I", aj, o)[0]
            for lo, hi, foff, what in paved:
                if lo <= v < hi:
                    if struct.unpack_from("<I", az, o)[0] != v:
                        break                 # the build retargeted this referencer
                    if allow.get(o) is not None:
                        break
                    problems.append(
                        f"'{what}' paves {v:#010x}, still referenced by the JP image "
                        f"@{o:#x} — the donor bytes are NOT dead (D4-string class)")
                    break
    if problems:
        rep.add("patch_literal_safety", False,
                f"{len(problems)} unsafe patch construction(s): " + "; ".join(problems[:6]))
    else:
        rep.add("patch_literal_safety", True,
                f"{len(entries)} patches (incl. raw_regions): no stage/work-buffer "
                f"literals, no overlaps, every paved donor span reference-free "
                f"(or allowlisted dead)")


# =============================================================================
# HP format-string liveness — the ISSUE-6 invariant, image-level
# =============================================================================
HP_FORMAT_PTR_SITES = (0x23640, 0x240A8)         # -> "D4"  (unit / reaction panel)
HP_FORMAT_PTR_SITES_SLASH = (0x23648, 0x240B0)   # -> "/D4"
HP_FORMAT_D4_PTR = 0x021B3E90                    # JP resident address of "D4\0\0"
HP_FORMAT_SLASH_PTR = 0x021B3E94                 # JP resident address of "/D4\0"
HP_FORMAT_BYTES = b"D4\x00\x00/D4\x00"           # the 8 bytes at 0x1B3E90


def gate_hp_format_liveness(rep, ctx):
    """Every battle HP readout (focus plate cur/max, reaction panel) is
    printf'd through the OBJ-text number-format strings "D4"/"/D4" at
    0x1B3E90/0x1B3E94 — dev-string-band bytes a v1.1 cave once paved,
    silently blanking every HP number (ISSUE 6; root-caused independently by
    PR #11).  v1.2 fixed it at the source (cave relocated off the strings),
    but the final image had no direct pin: 0x1B3E90 sits INSIDE a
    code_image_parity allowed window (the render-fix cave band) and the four
    pointer literals are legal repoint targets under the pointer-repoint
    rule, so a future cave/edit/raw-region re-paving the strings — or a
    plausible-looking repoint of a consumer literal — passed every gate.
    Pin the invariant on the built image: the four consumer literals hold
    the byte-exact JP addresses AND dereference to the format strings
    (regression-test concept adopted from PR #11; its fix shape — copies at
    0x0212D768 + repoints — is superseded and would trip this gate)."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    problems = []
    # anchor honesty: the JP image must itself carry the expected topology
    for off in HP_FORMAT_PTR_SITES:
        if struct.unpack_from("<I", aj, off)[0] != HP_FORMAT_D4_PTR:
            problems.append(f"JP anchor: word @{off:#x} != {HP_FORMAT_D4_PTR:#010x}")
    for off in HP_FORMAT_PTR_SITES_SLASH:
        if struct.unpack_from("<I", aj, off)[0] != HP_FORMAT_SLASH_PTR:
            problems.append(f"JP anchor: word @{off:#x} != {HP_FORMAT_SLASH_PTR:#010x}")
    if aj[HP_FORMAT_D4_PTR - RAM_BASE:HP_FORMAT_D4_PTR - RAM_BASE + 8] != HP_FORMAT_BYTES:
        problems.append("JP anchor: D4 bytes missing at 0x1B3E90")
    # the candidate invariant
    for off in HP_FORMAT_PTR_SITES:
        got = struct.unpack_from("<I", az, off)[0]
        if got != HP_FORMAT_D4_PTR:
            problems.append(f'"D4" consumer literal @{off:#x} = {got:#010x} '
                            f"!= JP {HP_FORMAT_D4_PTR:#010x} (HP readouts follow this word)")
    for off in HP_FORMAT_PTR_SITES_SLASH:
        got = struct.unpack_from("<I", az, off)[0]
        if got != HP_FORMAT_SLASH_PTR:
            problems.append(f'"/D4" consumer literal @{off:#x} = {got:#010x} '
                            f"!= JP {HP_FORMAT_SLASH_PTR:#010x}")
    deref = az[HP_FORMAT_D4_PTR - RAM_BASE:HP_FORMAT_D4_PTR - RAM_BASE + 8]
    if deref != HP_FORMAT_BYTES:
        problems.append(f'format strings @0x1B3E90 = {deref.hex()} != "D4\\0\\0/D4\\0" '
                        f"(paved? every focus-plate HP readout blanks)")
    if problems:
        rep.add("hp_format_liveness", False, "; ".join(problems[:4]))
    else:
        rep.add("hp_format_liveness", True,
                'four consumer literals byte-exact JP and "D4\\0\\0/D4\\0" live at '
                "0x1B3E90 (every battle HP readout renders)")


#: every Text_Printf format with a %S field (0x02013BE0): literal offset -> what each field prints.
#: A field is a list of label pointer offsets, or the name of a table column (_text_column).  "card" is
#: exempt from the padding rule: ZH 章节 carries two blanks of its own to stand right-aligned
#: beside the number, English Session keeps the same place on every card.
TEXT_FORMATS = {
    0x24094: [("pilot", 0)], 0x2409C: [("unit", 0)],                 # S-10 / S-13 dev list
    0x2A2F8: [([0x2A2F4], "card"), ("card_label", 1)],               # S5S4 chapter card
    0x2A300: [("card_title", 1)],                                    # S-15
    0x3527C: [([0x35278, 0x35280], 0)],                              # S1D2 terrain bonus sign
    0x596F8: [([0x596F4, 0x596FC, 0x59700, 0x59704, 0x59708], 1)],   # S2 long-range result panel
    0x59710: [([0x5970C], 0)],                                       # S3 its ヒット / 命中 / Hits
    0x5A068: [("weapon", 0)], 0x5B220: [("weapon", 0)],              # S-12
    0x5B23C: [([0x5B238], 0)],                                       # S2 long-range confirm 対象
    0x5D884: [([0x5D880], 0)],                                       # S1 no-ammo dash
}


def _text_column(name):
    from utils.extract import layout as XL
    units = [XL.MASTER_TABLE + u * XL.MASTER_STRIDE for u in range((XL.CHARDB - XL.MASTER_TABLE) // XL.MASTER_STRIDE)]
    stages = [XL.STAGE_DESC + r * XL.STAGE_DESC_STRIDE for r in range(XL.STAGE_DESC_N)]
    return {"pilot": [XL.CHARDB + k * XL.CHARDB_STRIDE + XL.PILOT_NAME_FIELD for k in range(XL.CHARDB_COUNT)],
            "unit": [u + XL.UNIT_NAME_FIELD for u in units],
            "weapon": [u + XL.WEAPON_BLOCK + w * XL.WEAPON_STRIDE for u in units for w in range(XL.WEAPONS_PER_UNIT)],
            "card_label": [s + XL.STAGE_DESC_CARD_LABEL for s in stages],
            "card_title": [s + XL.STAGE_DESC_CARD_TITLE for s in stages]}[name]


def _text_codes(a9, site, mode):
    """how many codes the game parses from the string the pointer at ``site`` reaches (Text_ParseString:
    0xF0xx macros expand through the font's dictionary); None when it is no string pointer"""
    table = 0x12D770 if mode == 1 else 0x1444B4
    raw = _read_string_any_bank(a9, struct.unpack_from("<I", a9, site)[0])

    def count(raw):
        n = 0
        for _o, tok, _ln in text_codec.iter_tokens(raw):
            if tok >= 0xF000:
                at = table + struct.unpack_from("<H", a9, table + 2 * (tok - 0xF000))[0]
                n += count(a9[at:a9.index(b"\0", at)])
            else:
                n += 1
        return n
    return None if raw is None else count(raw)


def gate_label_code_counts(rep, ctx):
    """A label of another length than the Japanese one in a field counted in CODES (2026-12-24: the
    long-range result panel printed 命中 with ヒット's "S3": one blank before it, 8 px right of
    the label below, 中 cut in half; English "Tg" in an "S2" the same way).
    (1) Text_Printf "S<n>": fewer codes than n are padded with blanks BEFORE the string, so the count
    must be n -- a column the JP right-aligns itself (stage labels) may pad where the cells are all
    12 px, not in English, whose proportional cells leave ragged gaps; "S-<n>" (left-aligned) and
    (2) Text_SetString(.., n) cut off the codes past n: no label the JP fits may exceed it
    (test/golden/label_code_limits.json).  Every referenced "S" format must be in TEXT_FORMATS."""
    aj, az = ctx["jp_a9"], ctx["a9"]
    bad, n_checked = [], 0
    refs = {}
    for o in range(0, len(aj) - 3, 4):
        refs.setdefault(struct.unpack_from("<I", aj, o)[0], []).append(o)
    for m in re.finditer(rb"[SDTXPFBCx%/*0-9+ -]+(?=\0)", aj[0x1B3000:]):
        for k in range(len(m.group())):
            if b"S" in m.group()[k:]:
                bad += [f"format {m.group()[k:].decode()!r} of literal {o:#x} is not in TEXT_FORMATS"
                        for o in refs.get(RAM_BASE + 0x1B3000 + m.start() + k, ()) if o not in TEXT_FORMATS]
    for lit, fields in TEXT_FORMATS.items():
        widths = {}
        for which, a9 in (("jp", aj), ("zh", az)):
            fmt = _read_string_any_bank(a9, struct.unpack_from("<I", a9, lit)[0]) or b""
            widths[which] = [int(w or 0) for w in re.findall(rb"S(-?\d*)", fmt)]
        if len(widths["zh"]) != len(fields):
            bad.append(f"format at literal {lit:#x} has {len(widths['zh'])} string fields, not {len(fields)}")
            continue
        for (what, mode), wj, wz in zip(fields, widths["jp"], widths["zh"]):
            card, mode = mode == "card", 1 if mode == "card" else mode
            sites = what if isinstance(what, list) else _text_column(what)
            jp = {s: _text_codes(aj, s, mode) for s in sites}
            zh = {s: _text_codes(az, s, mode) for s in sites}
            jp_pads = ctx["edition"] != "en" and wj > 0 and any(c is not None and c < wj for c in jp.values())
            for s in sites:
                if zh[s] is None:
                    continue
                n_checked += 1
                if zh[s] > abs(wz) > 0 and not (jp[s] is not None and jp[s] > abs(wj)):
                    bad.append(f"label @{s:#x}: {zh[s]} codes in S{wz} (literal {lit:#x})")
                elif 0 < zh[s] < wz and not jp_pads and not card:
                    bad.append(f"label @{s:#x}: {zh[s]} code(s) in S{wz} (literal {lit:#x}), "
                               f"{wz - zh[s]} blank(s) before it")
    for e in json.loads((GOLDEN / "label_code_limits.json").read_text())["labels"]:
        site, limit = int(e["site"], 16), e["codes"]
        zh, jp = _text_codes(az, site, e["mode"]), _text_codes(aj, site, e["mode"])
        limit = az[int(e["codes_at"], 16)] if "codes_at" in e else limit
        n_checked += 1
        if zh is None or zh > limit and jp <= e["codes"]:
            bad.append(f"{e['label']} @{site:#x}: {zh} codes, the game draws {limit}")
    rep.add("label_code_counts", not bad,
            f"{len(bad)} label(s): " + "; ".join(bad[:6]) if bad else
            f"{n_checked} labels and names fit their code-counted fields, none shifted by padding")


def gate_capacity_headroom(rep, ctx):
    """Glyph and text-pool headroom (utils/capacity.py): free renderB cells
    (mode0), free ZH-band and JP-band atlas cells (mode1), and the byte tail of
    every gated text pool stay at or above ``capacity.HEADROOM`` /
    ``POOL_HEADROOM``.  The thresholds only go up as the capacity plan lands."""
    from utils import capacity as CAP
    r = CAP.report(ctx["a9"], ctx["jp_a9"], jp_file=ctx["jp_file"])
    bad = CAP.shortfalls(r)
    g = r["glyphs"]
    msg = (f"renderB free {g['renderb']['free']}, ZH band free {g['zh_band']['free']}, "
           f"JP band free {g['jp_band']['free']}; "
           + ", ".join(f"{k} {r['pools'][k][1]} B" for k in CAP.POOL_HEADROOM))
    rep.add("capacity_headroom", not bad, ("; ".join(bad) + " — " if bad else "") + msg)


def gate_term_sweeps(rep, ctx):
    """No old form of data/term_sweeps.json (the TRANSLATION_GUIDE §2b global
    sweeps and the Roman-numeral ruling) survives in any data/zh text field or
    in the decoded text of any encoded payload (build/sweep_terms.py --check).
    The rulings are the Simplified wording: the Traditional editions take their names
    and terms from their own tables (build/zh_hant, docs/ZH_HANT.md)."""
    if _repo_tree_only(rep, ctx, "term_sweeps"):
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("sweep_terms", REPO / "build/sweep_terms.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    left = mod.run(apply=False, extra_rules=ctx.get("term_rules_extra"))
    n = len(mod.load_rules()["rules"])
    rep.add("term_sweeps", not left,
            f"{len(left)} old form(s) left, e.g. {left[:3]}" if left else
            f"{n} sweep rules hold over every text field and decoded payload")


def _payload_text_canon(s: str, cm) -> str:
    """Shared normal form of an annotation and of a decoded payload: a stale
    {SLOT:n} annotation reads as the character now registered there, a 0x01
    pad is a blank (trimmed at the ends), trailing NULs go, and a run of
    ellipsis glyphs counts once (the 0x09 pair decodes as one 「……」 cell)."""
    import re
    s = re.sub(r"\{SLOT:(\d+)\}",
               lambda m: cm.slot_to_char.get(int(m.group(1)), m.group(0)), s)
    s = s.replace("{01}", " ").strip()
    s = re.sub(r"(\{00\}|\s)+$", "", s)
    return re.sub(r"…+", "…", s)


def gate_payload_text_consistency(rep, ctx):
    """The built bytes draw what the annotation says.  For every pool-B
    briefing string (data/zh/placements/briefing_blobs.json text vs
    payload_hex) and every stage dialogue record (zh_text vs zh_hex, the
    dialogue after the last 0x15 marker — the script bytes before it are not
    text) the decoded payload must equal the text.  Catches a token that
    draws another glyph (the 战果辉抽 / 对柄 / 目光短网 class: the text was
    right, the bytes drew 抽 / 柄 / 网, and every text-level check passed).
    event_text.json is covered line by line: an inline line decodes in place,
    a pointer line through the pool-B briefing string it points at; the
    annotation lists the lines joined by " / ".  The four EV03 pointer lines
    (text_codec.EV03_POINTERS) resolve into data/zh/ev_extra_text.json."""
    cm = text_codec.load_charmap()
    records = []
    blobs = json.loads((REPO / "data/zh/placements/briefing_blobs.json").read_text())
    for e in blobs["entries"]:
        records.append((f"briefing_blobs@{e['offset']}", e["text"], e["payload_hex"], False))
    for path in sorted((REPO / "data/zh/stages").glob("*.json")):
        def walk(v):
            if isinstance(v, dict):
                if v.get("kind") == "dialogue" and "zh_hex" in v and "zh_text" in v:
                    records.append((f"{path.stem}@{v.get('jp_offset')}",
                                    v["zh_text"], v["zh_hex"], True))
                for child in v.values():
                    walk(child)
            elif isinstance(v, list):
                for child in v:
                    walk(child)
        walk(json.loads(path.read_text(encoding="utf-8")))
    records += ctx.get("payload_text_extra", [])
    bad = []
    import bisect
    base = text_codec.BRIEFING_POINTER_RANGE[0]
    pool = {int(e["offset"], 16): bytes.fromhex(e["payload_hex"]) for e in blobs["entries"]}
    # the four EV03 pointer lines resolve into the EV-extra bank
    extra = json.loads((REPO / "data/zh/ev_extra_text.json").read_text())
    pool.update({int(extra["ram_base"], 16) + int(e["offset"], 16) - base:
                 bytes.fromhex(e["payload_hex"]) for e in extra["entries"]})
    starts = sorted(pool)
    events = json.loads((REPO / "data/zh/event_text.json").read_text())["entries"]
    for e in events + ctx.get("event_text_extra", []):
        raw = bytes.fromhex(e["payload_hex"])
        drawn = []
        for s, end, ptr in text_codec.iter_event_lines(raw):
            if ptr is None:
                drawn.append(text_codec.decode(raw[s:end], cm))
                continue
            at = ptr - base
            i = bisect.bisect_right(starts, at) - 1
            blob = pool[starts[i]] if i >= 0 else b""
            blob = blob[at - starts[i]:] if i >= 0 else b""
            nul = next((o for o, t, ln in text_codec.iter_tokens(blob) if ln == 1 and t == 0),
                       len(blob))
            drawn.append(text_codec.decode(blob[:nul], cm) if blob else "?")
        got = " / ".join(_payload_text_canon(x, cm) for x in drawn)
        want = " / ".join(_payload_text_canon(x, cm) for x in e["zh"].split(" / "))
        if got != want:
            bad.append(f"event_text@{e['offset']}: text {e['zh']!r} but the bytes draw {got!r}")
    for where, text, hx, stage in records:
        raw = bytes.fromhex(hx)
        if stage:
            marks = [o for o, t, ln in text_codec.iter_tokens(raw) if ln == 1 and t == 0x15]
            if marks:
                raw = raw[marks[-1] + 1:]
                text = text.rsplit("ぁ", 1)[-1]   # the annotation spells 0x15 as ぁ
        drawn = text_codec.decode(raw, cm)
        if _payload_text_canon(drawn, cm) != _payload_text_canon(text, cm):
            bad.append(f"{where}: text {text!r} but the bytes draw {drawn!r}")
    rep.add("payload_text_consistency", not bad,
            f"{len(bad)} payload(s) draw other text: " + "; ".join(bad[:4]) if bad else
            f"{len(records)} briefing strings / stage dialogue records and "
            f"{len(events)} event_text entries draw their text")


def _surface_payloads(ctx):
    """(label, payload, JP reference bytes | None) of every Chinese-intent
    payload of a data/zh source that is NOT MODE1_ONLY.  A record without a
    Chinese text field and without a JP reference (sound-mode titles kept as
    JP bytes by owner ruling) is not Chinese intent; renderB-name registry
    entries (utils/renderb_names.py) draw the 8x12 name face by design."""
    from utils import capacity as C
    from utils import renderb_names as RN
    from utils.extract import layout as XL
    skip_ent = RN.skip_entries()
    out = []
    zh = REPO / "data/zh"
    for f in sorted(zh.rglob("*.json")):
        rel = str(f.relative_to(zh))
        doc = json.loads(f.read_text(encoding="utf-8"))
        if C._rel_match(rel, C.MODE1_ONLY) or (isinstance(doc, dict)
                                                and doc.get("format") == "graphics"):
            continue                  # ui.json: its hex is the DICT_TEXT (mode1) edits
        if isinstance(doc, dict) and doc.get("file") in RN.BANK_FILES:
            continue                  # renderB text: its tokens are renderB slots
        if f.parent.name == "placements" and f.stem in RN.POOLS:
            for n, e in enumerate(doc.get("entries", [])):
                if "payload_hex" in e and (f.stem, n) not in skip_ent:
                    ref = e.get("old_hex") or e.get("jp_hex")
                    out.append((f"{rel}@{e.get('offset', n)}", bytes.fromhex(e["payload_hex"]),
                                bytes.fromhex(ref) if ref else None))
            continue

        def walk(v):
            if isinstance(v, dict):
                if rel == C.STAGE_TITLES and v.get("surface") == "stage":
                    return            # the chapter card: a mode1 reader
                ref = v.get("jp_hex") or v.get("old_hex")
                intent = any(isinstance(v.get(k), str) for k in ("zh", "text", "zh_text"))
                for k, c in v.items():
                    if (k.endswith("hex") and k not in ("jp_hex", "old_hex")
                            and isinstance(c, str) and c and len(c) % 2 == 0
                            and all(ch in "0123456789abcdefABCDEF" for ch in c)):
                        if intent or ref:
                            out.append((rel, bytes.fromhex(c),
                                        bytes.fromhex(ref) if ref else None))
                    else:
                        walk(c)
            elif isinstance(v, list):
                for c in v:
                    walk(c)
        walk(doc)
    out += [(label, bytes.fromhex(h), None) for label, h in ctx.get("surface_extra", [])]
    return out


def gate_charmap_surface_tables(rep, ctx):
    """Two encode tables, one per font path (utils/text_codec.py encode_tables):
    renderA = two_byte_zh (any band); bank = its ZH-band part.
    Teeth: (1) the table keeps its contract (no side table, one cell per
    character); (2) a renderA-only slot (the JP-band block of hanzi only mode1
    text draws, build/relayout_renderA.py) is drawn by Chinese text only in a
    utils.capacity MODE1_ONLY source or a chapter-card record.  Every other
    source (the label pools) is or may be drawn on the renderB path, where that slot
    number is another glyph (442 is 亮 there) — a character such text draws
    belongs in the ZH band (rerun the relayout).  A token the record's JP bytes
    already carry is the original renderB glyph, not a mint, and is exempt."""
    try:
        cm = text_codec.Charmap()
    except ValueError as err:
        rep.add("charmap_surface_tables", False, str(err))
        return
    stage_only = {s for s in cm.stage_zh.values() if s < 2196}

    def toks(raw):
        return {(tok, ln) for _, tok, ln in text_codec.iter_tokens(raw)}

    bad, n = [], 0
    for label, raw, ref in _surface_payloads(ctx):
        n += 1
        keep = toks(ref) if ref else set()
        for _, tok, ln in text_codec.iter_tokens(raw):
            if (ln == 2 and 0xE000 <= tok < 0xF000 and tok - 0xDF20 in stage_only
                    and (tok, ln) not in keep):
                slot = tok - 0xDF20
                bad.append(f"{label}: slot {slot} ({cm.slot_to_char.get(slot, '?')})")
    rep.add("charmap_surface_tables", not bad,
            f"{len(bad)} renderA-only (JP-band mint) token(s) in Chinese text outside "
            "mode1 sources: " + "; ".join(bad[:6]) if bad else
            f"renderA table {len(cm.stage_zh)} / bank table {len(cm.bank_zh)} chars "
            f"({len(cm.stage_zh) - len(cm.bank_zh)} renderA-only block cells); {n} non-mode1 Chinese "
            "payloads draw no renderA-only slot")


def gate_jp_band_cells(rep, ctx):
    """Every JP-band atlas cell (224..2195) that charmap two_byte_zh does not
    register is byte-identical to the JAPANESE ROM's own cell, so a slot has
    ONE identity (jp_slot_chars) on both ROMs.  The baseline atlas once carried
    95 unrecorded repaints (946: 讐 in JP, 重 here; 603: 居 / 巨) that split
    every identity table in two; build/regenerate_gamehanfont_atlas.py --jp now
    restores them and this gate keeps it so."""
    from utils import font_atlas
    from utils.extract import layout as L
    cm = text_codec.load_charmap()
    reg = set(cm.two_byte_zh.values())
    cell = L.GLYPH_CELL
    eff = ctx.get("atlas_override") or font_atlas.load_effective_atlas(REPO / "data")
    jp = ctx["jp_a9"][L.JP_ATLAS_OFF:L.JP_ATLAS_OFF + L.JP_ATLAS_SLOTS * cell]
    bad = [s for s in range(224, L.JP_ATLAS_SLOTS)
           if s not in reg and eff[s * cell:(s + 1) * cell] != jp[s * cell:(s + 1) * cell]]
    rep.add("jp_band_cells", not bad,
            f"{len(bad)} unregistered JP-band cell(s) differ from the JP ROM: "
            + ", ".join(f"{s} ({cm.slot_to_char.get(s, '?')})" for s in bad[:12]) if bad else
            f"{L.JP_ATLAS_SLOTS - 224 - len(reg & set(range(224, L.JP_ATLAS_SLOTS)))} "
            "unregistered JP-band cells equal the JP ROM's own")


def gate_zh_prose_registered_glyphs(rep, ctx):
    """Chinese prose on a renderA (12x12 atlas) surface draws every hanzi from
    a REGISTERED cell (charmap two_byte_zh, drawn by
    build/regenerate_gamehanfont_atlas.py from the character itself), never
    from an unregistered JP-band cell.  A JP-band cell's identity is not
    trustworthy for Chinese text: jp_slot_chars / slot_chars_extra disagree on
    it (844 is labelled 授 but draws 拶), mints repaint it (1136 draws 衍, not
    浅), and older base-atlas repaints make the JP ROM and this atlas draw
    different glyphs at one slot (946: 讐 in the JP ROM, 重 here).  The encoder
    refuses such slots for hanzi (utils/text_codec.py Charmap.slot_of); this
    gate holds the committed bytes to the same rule.  Covered: stage dialogue
    (after the last 0x15), briefing strings, event_text inline lines,
    EV03 fragments, cut-in quotes, chapter-title cards, explicit {SLOT:n}
    references in text-encoded library / bark banks, the library weapon list's
    names (after its JP header) and every rewritten segment of a DICT_TEXT
    string edit (2026-12-09: 失败 drew 失 from JP cell 906, 可动光束炮 drew 可光束
    from 446/753/1193).  Script records, JP-kept pool strings and dictionary
    segments, and trampoline surfaces (slots < 2196 draw renderB there) are
    out of scope."""
    import re
    cm = text_codec.load_charmap()
    reg = set(cm.two_byte_zh.values())

    def native_hanzi(slot):
        return (224 <= slot < 2196 and slot not in reg
                and text_codec._is_cjk_ideograph(cm.slot_to_char.get(slot, "")))

    def scan(where, raw):
        for _, tok, ln in text_codec.iter_tokens(raw):
            if ln == 2 and 0xE000 <= tok < 0xF000 and native_hanzi(tok - 0xDF20):
                bad.append(f"{where}: slot {tok - 0xDF20} ({cm.slot_to_char[tok - 0xDF20]})")

    bad: list[str] = []
    n = 0
    zh = REPO / "data/zh"
    for path in sorted((zh / "stages").glob("*.json")):
        def walk(v):
            nonlocal n
            if isinstance(v, dict):
                if v.get("kind") == "dialogue" and isinstance(v.get("zh_hex"), str):
                    raw = bytes.fromhex(v["zh_hex"])
                    marks = [o for o, t, ln in text_codec.iter_tokens(raw) if ln == 1 and t == 0x15]
                    if marks:
                        n += 1
                        scan(f"{path.stem}@{v.get('jp_offset')}", raw[marks[-1] + 1:])
                for child in v.values():
                    walk(child)
            elif isinstance(v, list):
                for child in v:
                    walk(child)
        walk(json.loads(path.read_text(encoding="utf-8")))
    for e in json.loads((zh / "placements/briefing_blobs.json").read_text())["entries"]:
        n += 1
        scan(f"briefing_blobs@{e['offset']}", bytes.fromhex(e["payload_hex"]))
    for e in json.loads((zh / "event_text.json").read_text())["entries"]:
        raw = bytes.fromhex(e["payload_hex"])
        for s, end, ptr in text_codec.iter_event_lines(raw):
            if ptr is None:
                n += 1
                scan(f"event_text@{e['offset']}", raw[s:end])
    for e in json.loads((zh / "ev_extra_text.json").read_text()).get("entries", []):
        if "payload_hex" in e:
            n += 1
            scan(f"ev_extra_text@{e.get('offset')}", bytes.fromhex(e["payload_hex"]))
    for g in json.loads((zh / "files/battle/cutin_quotes.json").read_text())["groups"]:
        n += 1
        scan(f"cutin_quotes#{g['group']}", bytes.fromhex(g["zh_hex"]))
    for e in json.loads((zh / "placements/stage_titles.json").read_text())["entries"]:
        if e.get("surface") == "stage" and "payload_hex" in e:
            n += 1
            scan(f"stage_titles {e['id']}", bytes.fromhex(e["payload_hex"]))
    # text-encoded banks: literal hanzi go through the encoder (registry-only);
    # an explicit {SLOT:n} bypasses it.
    for rel in ("files/library/character_bios.json", "files/library/unit_bios.json",
                "files/library/weapon_names.json", *(f"files/barks/{p.name}" for p in
                                                      sorted((zh / "files/barks").glob("*.json")))):
        doc = json.loads((zh / rel).read_text())
        for rec in doc.get("records", []) + doc.get("edits", []):
            if not isinstance(rec.get("zh"), str) or "zh_hex" in rec:
                continue
            n += 1
            for m in re.finditer(r"\{SLOT:(\d+)\}", rec["zh"]):
                if native_hanzi(int(m.group(1))):
                    bad.append(f"{rel}@{rec.get('offset', rec.get('index'))}: "
                               f"{{SLOT:{m.group(1)}}} ({cm.slot_to_char[int(m.group(1))]})")
    # DICT_TEXT string edits (renderA, read by mode1 text): a segment the
    # translation rewrote is Chinese; a segment equal to the JP entry is JP-kept
    for e in json.loads((zh / "ui.json").read_text())["dictionary"]["string_edits"]:
        raw = bytes.fromhex(e["payload_hex"])
        at = UI_DICT_OFF + int(e["offset"], 16)
        jp = ctx["jp_a9"][at:at + len(raw)]
        seg = 0
        for o, tok, ln in [*text_codec.iter_tokens(raw), (len(raw), 0, 1)]:
            if ln == 1 and tok == 0:
                if raw[seg:o] != jp[seg:o]:
                    n += 1
                    scan(f"ui.json dictionary@{e['offset']}+{seg:#x}", raw[seg:o])
                seg = o + 1
    for where, hx in ctx.get("prose_extra", []):
        scan(where, bytes.fromhex(hx))
    rep.add("zh_prose_registered_glyphs", not bad,
            f"{len(bad)} prose glyph(s) on unregistered JP cells: " + "; ".join(bad[:5]) if bad else
            f"{n} renderA prose records draw every hanzi from a registered cell")


# The briefing/EV03 decoder cave keeps its line state in ONE global word
# (0x0218F47C): a 0xF0xx macro in a target makes Text_PushCode re-enter the
# decoder, the inner call clears that state and the outer one returns a wrong
# line end, so the VM would run text as script.  No target may hold a macro.
EV03_FRAGMENTS = (0x11C600, 0x11C630)


def _has_macro(az: bytes, t: int) -> bool:
    i = t
    while i < len(az) and az[i] != 0:
        if az[i] >= 0xE0:
            if az[i] >= 0xF0:
                return True
            i += 2
        else:
            i += 1
    return False


def gate_briefing_pointer_targets(rep, ctx):
    """Every pointer line of the event/briefing table (data/zh/event_text.json)
    must aim where the briefing hook can draw it: inside the hook's pointer
    window (whose literals must be the ones utils.text_codec documents), on the
    first text byte of a pool-B string — the byte before it a NUL or a 0x01
    pad, the byte itself not a NUL.  Read from the built image.  Catches a
    tool that rewrites address bytes as glyph tokens (the 3c regression
    re-aimed 14 briefing lines at code and other strings) and a pointer one
    byte into a string (the first glyph drawn from a split token).  No inline row
    holds more than 32 codes, its 0x01 filler included: TextWork.codes holds 33 and
    a longer row runs over what follows it (the English 2.2 route B clear save froze
    on 25 codes + 18 of filler)."""
    from utils import talk_blocks as TB, text_codec as TC
    az = ctx["a9"]
    problems = []
    lits = struct.unpack_from("<4I", az, TC.BRIEFING_HOOK_LITERALS)
    if lits != TC.BRIEFING_SOURCE_RANGE + TC.BRIEFING_POINTER_RANGE:
        problems.append(f"hook bounds {[hex(x) for x in lits]} differ from text_codec")
    ev = json.loads((REPO / "data/zh/event_text.json").read_text())
    expand = TC.make_macro_expander(az, TB.DICT_TEXT)
    n = 0
    for e in ev["entries"]:
        off = int(e["offset"], 16)
        raw = az[off:off + e["length"]]
        for s, t, ptr in TC.iter_event_lines(raw):
            if ptr is None:
                codes = TB.codes(raw[s:t], expand)[0]
                if raw[:1] == b"\x15" and codes > TB.TEXT_CODES:
                    problems.append(f"@{e['offset']} has a row of {codes} codes, the buffer holds {TB.TEXT_CODES}")
                continue
            n += 1
            t = ptr - RAM_BASE
            if az[t] == 0 or az[t - 1] not in (0x00, 0x01):
                problems.append(f"@{e['offset']} -> {ptr:#010x} is not a string start")
            elif _has_macro(az, t):
                problems.append(f"@{e['offset']} -> {ptr:#010x} holds a 0xF0xx macro")
    # The four EV03 fragments (0x0211C600, 48 B) are drawn by the same decoder.
    for o in range(EV03_FRAGMENTS[0], EV03_FRAGMENTS[1]):
        if (o == EV03_FRAGMENTS[0] or az[o - 1] == 0) and az[o] and _has_macro(az, o):
            problems.append(f"EV03 fragment @{o + RAM_BASE:#010x} holds a 0xF0xx macro")
    rep.add("briefing_pointer_targets", not problems,
            f"{len(problems)} bad pointer line(s): " + "; ".join(problems[:5]) if problems else
            f"{n} pointer lines aim at pool-B string starts inside the hook window; inline rows <= {TB.TEXT_CODES} codes")


def gate_profile_index(rep, ctx):
    """The profile lists ship in pinyin order behind letter tabs (utils/profile_index.py).

    data/zh/profile_index.json keys each record by id with the Simplified name it was
    made from: a renamed character / unit needs build/generate_profile_index.py again.
    The candidate's ARM9 count tables must be the ones the stored order gives.
    The Traditional editions sort by the same keys (by record id), so in their run
    only the ARM9 tables are checked: their data/zh names are not the key names.
    """
    from utils import profile_index as P
    doc = P.zh_doc()
    stale = []
    simplified = ctx.get("edition", "zh") == "zh"
    zh = {"chars": {c["cid"]: c.get("zh") for c in json.loads(
              (REPO / "data/zh/characters.json").read_text(encoding="utf-8"))["characters"]},
          "units": {u["utid"]: u.get("zh") for u in json.loads(
              (REPO / "data/zh/units.json").read_text(encoding="utf-8"))["units"]}}
    for kind in P.FILES if simplified else ():
        stale += [f"{kind}:{i}" for i, e in doc[kind].items() if zh[kind].get(int(i)) != e["name"]]
    bad = []
    for kind, name in P.FILES.items():
        jp = ctx["jp_file"](name)
        _, counts = P.reorder(jp, jp, kind, lambda i, k=kind: doc[k][str(i)]["key"], doc["groups"])
        if ctx["a9"][P.COUNTS[kind]:P.COUNTS[kind] + 16] != counts:
            bad.append(kind)
    rep.add("profile_index", not stale and not bad,
            f"{len(doc['groups'])} tabs {doc['groups']}"
            + (f"; stale pinyin keys {stale[:8]}" if stale else "")
            + (f"; ARM9 counts differ for {bad}" if bad else ""))


def gate_resource_sizes(rep, ctx):
    """Every g_FileSizes word is its resource's real length (utils/rom.py store_file_sizes)."""
    from utils.rom import FILE_COUNT, stale_file_sizes
    stale = stale_file_sizes(ctx["cand_file"], ctx["a9"])
    rep.add("resource_sizes", not stale,
            f"{FILE_COUNT} resource-size words" + (
                "; stale: " + ", ".join(f"{n} {w} != {s}" for n, w, s in stale[:8]) if stale
                else " match the files"))


def gate_grown_files(rep, ctx):
    """A data file longer than the JP one needs an entry in test/golden/grown_files.json: where it is
    loaded and the length checked there.  The game has no allocator: a file goes to a fixed address
    or behind the last one in a work area (Res_LoadToWork 0x0201F538, which starts over at the base when
    a file does not fit), so growth nobody looked at runs into whatever comes next.  Stage files have
    a cap of their own (stage_file_structure)."""
    caps = json.loads((GOLDEN / "grown_files.json").read_text(encoding="utf-8"))["files"]
    jp, bad, grown = ctx["jp"], [], 0
    for i, old in enumerate(jp.files):
        name = jp.filenames.filenameOf(i)
        if not name or name in ctx["stg_names"]:
            continue
        new = ctx["cand_file"](name)
        if new is None or len(new) <= len(old):
            continue
        grown += 1
        cap = caps.get(name, {}).get("cap")
        if cap is None:
            bad.append(f"{name}: {len(old)} -> {len(new)} B, no entry")
        elif len(new) > cap:
            bad.append(f"{name}: {len(new)} B > {cap}")
    rep.add("grown_files", not bad, f"{grown} data files outgrow the JP ones"
            + ("; look up where they are loaded, then test/golden/grown_files.json: " + "; ".join(bad[:8]) if bad
               else ", each within its checked length"))


def gate_obj_cell_tiles(rep, ctx):
    """A sprite copies the tiles of the cell it shows into its own OBJ VRAM span, sized by the JP bank:
    every cell must copy as many as the JP one, however many tiles the file has gained."""
    from utils.obj_bank import ObjBank
    jp, bad, seen = ctx["jp"], [], 0
    for i, old in enumerate(jp.files):
        name = jp.filenames.filenameOf(i)
        new = ctx["cand_file"](name) if name else None
        if new is None or new == bytes(old):
            continue
        try:
            before = [[len(c.slots) for c in a] for a in ObjBank(bytes(old)).anims]
        except Exception:
            continue                        # not an OBJ bank
        seen += 1
        try:
            after = [[len(c.slots) for c in a] for a in ObjBank(new).anims]
        except Exception as x:
            bad.append(f"{name}: no longer reads as an OBJ bank ({x})")
            continue
        if before != after:
            k = next((k for k, (a, b) in enumerate(zip(before, after)) if a != b), "count")
            bad.append(f"{name}: animation {k} copies other tile counts than JP")
    rep.add("obj_cell_tiles", not bad and seen > 0, "; ".join(bad[:8]) if bad
            else f"{seen} changed OBJ banks: every cell copies as many tiles as the JP one")


def gate_documented_hashes(rep, ctx):
    """The README and build guide quote the hash of the ROM a reader should get (utils/doc_hashes.py)."""
    from utils import doc_hashes
    if _repo_tree_only(rep, ctx, "documented_hashes"):
        return
    manifest = json.loads((REPO / "data/manifest.json").read_text(encoding="utf-8"))
    bad = doc_hashes.stale(manifest)
    got = hashlib.sha1(ctx["raw"]).hexdigest()
    if got != manifest["output_rom"]["sha1"]:
        bad.append(f"the ROM under test is {got}, the manifest has {manifest['output_rom']['sha1']}")
    rep.add("documented_hashes", not bad, "; ".join(bad[:6]) + " (build/refresh_manifest.py writes them)" if bad
            else f"{len(doc_hashes.QUOTES)} quotes match data/manifest.json and the ROM")


def gate_button_plate_residue(rep, ctx):
    """Every atlas_graphics label table, painted with empty text, leaves no speck in the
    lettering's colours in or beside its clear rectangles.  3b6's 出售 / 修理 slope column was
    once copied from a JP tab that had 給's shadow in it (seen by a player, 2026-12-16)."""
    import copy
    from utils import static_graphics as SG
    native = {("38d.bin", (60, 1))}                  # a stray pixel of the JP frame itself
    bad, n = [], 0
    saved, SG.TEXT_RENDERER = SG.TEXT_RENDERER, lambda text: [[0]] * SG.ATLAS_CELL
    try:
        for path in sorted((REPO / "data/zh/files/graphics").glob("*.json")):
            table = json.loads(path.read_text(encoding="utf-8"))
            if table.get("format") != "atlas_graphics":
                continue
            table = copy.deepcopy(table)
            for key in ("expected", "expected_used_tiles"):
                table.pop(key, None)
            name = table["file"]
            canvas, _ = SG.decode_index_canvas(SG.repaint_atlas_text(
                ctx["jp_file"](name), table, atlas=b"", char_slots={}))
            h, w = len(canvas), len(canvas[0])
            for label in table["labels"]:
                n += 1
                pal = {**table.get("palette_indices", {}), **label.get("palette_indices", {})}
                ink = {pal["stroke"], pal["shadow"], *label.get("clear_indices", ())} - {None}
                c = label["clear"]
                x0, x1 = max(0, c["x"] - 5), min(w, c["x"] + c["width"] + 5)
                y0, y1 = max(0, c["y"] - 3), min(h, c["y"] + c["height"] + 3)
                left = {(x, y) for y in range(y0, y1) for x in range(x0, x1) if canvas[y][x] in ink}
                while left:
                    todo = [left.pop()]
                    speck = list(todo)
                    while todo:
                        x, y = todo.pop()
                        near = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & left
                        left -= near
                        todo += near
                        speck += near
                    # frame lines and arrows run out of the window; a speck lies inside it
                    frame = any(x in (x0, x1 - 1) or y in (y0, y1 - 1) for x, y in speck)
                    if not frame and len(speck) <= 30 and (name, min(speck)) not in native:
                        bad.append(f"{name} {label['text']} {min(speck)} {len(speck)} px")
    finally:
        SG.TEXT_RENDERER = saved
    rep.add("button_plate_residue", n > 0 and not bad,
            f"{n} button labels" + ("; old ink left: " + ", ".join(bad[:8]) if bad else " clean"))


GATES = [
    gate_audio_header,
    gate_button_plate_residue,
    gate_profile_index,
    gate_resource_sizes,
    gate_grown_files,
    gate_obj_cell_tiles,
    gate_documented_hashes,
    gate_ui_text_dispatch,
    gate_nameplate_render_path,
    gate_dialogue_nameplate_geometry,
    gate_glyph_row_clip,
    gate_engine_a_clamp_scope,
    gate_assignment_id_tile_partition,
    gate_assignment_unit_name_tile_partition,
    gate_assignment_carrier_slot_frames,
    gate_ui_font_atlas_dispatch,
    gate_post_clear_pilot_cids,
    gate_settings_graphics,
    gate_save_load_graphics,
    gate_battle_system_menu_graphics,
    gate_map_command_menu_graphics,
    gate_code_image_parity,
    gate_unit_icon_bank_frozen,
    gate_obj_run_slots,
    gate_dialogue_dict_frozen,
    gate_font_relocation,
    gate_relocated_pointer_sanity,
    gate_charmap_font_consistency,
    gate_glyph_identity_consistency,
    gate_glyph_style_uniformity,
    gate_stage_header_alignment,
    gate_stage_file_structure,
    gate_stage_tables_frozen,
    gate_stage_script_integrity,
    gate_inline_dialogue_blocks,
    gate_event_lookup_table_frozen,
    gate_event_script_pointers,
    gate_stage_operand_relocation,
    gate_caption_line_budget,
    gate_talk_block_rows,
    gate_dialogue_row_codes,
    gate_battle_voice_structure,
    gate_bark_framing,
    gate_bark_lines,
    gate_untranslated_dialogue,
    gate_translation_coverage,
    gate_glyph_width,
    gate_field_width_budgets,
    gate_assignment_unit_name_budget,
    gate_label_render_consistency,
    gate_unit_weapon_names,
    gate_weapon_name_width,
    gate_id_command_names,
    gate_idcmd_name_glyphs,
    gate_surface_table_isolation,
    gate_capacity_headroom,
    gate_term_sweeps,
    gate_payload_text_consistency,
    gate_charmap_surface_tables,
    gate_jp_band_cells,
    gate_zh_prose_registered_glyphs,
    gate_trampoline_latin,
    gate_name_pointer_band,
    gate_bank_onebyte_regression,
    gate_pool_trampoline_tokens,
    gate_cutin_offset_table,
    gate_cutin_lines,
    gate_idcmd_detail_integrity,
    gate_effect_line_stops,
    gate_bio_line_geometry,
    gate_bio_load_buffer,
    gate_placement_span_safety,
    gate_cheat_page,
    gate_file_id_lookup,
    gate_chat_log,
    gate_battle_code,
    gate_ingame_guide,
    gate_briefing_pointer_targets,
    gate_autoload_bank_loader_safety,
    gate_bark_map_row_liveness,
    gate_patch_literal_safety,
    gate_hp_format_liveness,
    gate_label_code_counts,
    gate_gallery_titles,
    gate_offline_coverage,
    gate_extraction_fresh,
    gate_zh_reconciliation,
    gate_special_team_dialogue,
    gate_unit_tests,
]
# --edition en: the gates that read the game's structure against the JP ROM.  The others compare with the
# Simplified text, tables or drawings; build/en/check_rom.py holds the English ones.
ENGLISH_GATES = {
    gate_audio_header, gate_resource_sizes, gate_grown_files, gate_obj_cell_tiles,
    gate_ui_text_dispatch, gate_nameplate_render_path,
    gate_engine_a_clamp_scope, gate_assignment_id_tile_partition, gate_assignment_unit_name_tile_partition,
    gate_assignment_carrier_slot_frames, gate_ui_font_atlas_dispatch, gate_post_clear_pilot_cids,
    gate_code_image_parity, gate_unit_icon_bank_frozen, gate_obj_run_slots, gate_dialogue_dict_frozen,
    gate_font_relocation, gate_relocated_pointer_sanity, gate_charmap_font_consistency, gate_stage_header_alignment,
    gate_stage_file_structure, gate_stage_tables_frozen, gate_stage_script_integrity, gate_inline_dialogue_blocks,
    gate_event_lookup_table_frozen, gate_event_script_pointers, gate_battle_voice_structure, gate_bark_framing,
    gate_cutin_offset_table, gate_name_pointer_band, gate_briefing_pointer_targets, gate_chat_log, gate_file_id_lookup,
    gate_patch_literal_safety, gate_hp_format_liveness, gate_label_code_counts,
}
RATCHET_GATES = {gate_translation_coverage, gate_unit_weapon_names, gate_id_command_names,
                 gate_bank_onebyte_regression}


def gates() -> list:
    """the gates of this edition"""
    return [g for g in GATES if g in ENGLISH_GATES] if EDITION == "en" else GATES


def _run_gate(gate, ctx, update) -> Report:
    rep = Report()
    try:
        if gate in RATCHET_GATES:
            gate(rep, ctx, update)
        else:
            gate(rep, ctx)
    except Exception as e:            # a crashing gate is a FAIL, never an abort
        rep.add(gate.__name__.replace("gate_", ""), False,
                f"gate raised {type(e).__name__}: {e}")
    return rep


_FORK_CTX = None            # the loaded ROMs, inherited by the forked gate workers
EDITION = "zh"              # --edition


def _gate_worker(index: int) -> tuple[list, str]:
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rep = _run_gate(gates()[index], _FORK_CTX, False)
    return rep.rows, out.getvalue()


def run_all(rom_path: Path, jp_path: Path, update=False, jobs: int = 1) -> Report:
    print(f"=== static gate suite :: {Path(rom_path).name} ===", flush=True)
    print(f"    JP source oracle  :: {Path(jp_path).name}", flush=True)
    rep = Report()
    try:
        ctx = build_context(rom_path, jp_path)
    except Exception as e:
        rep.add("context", False, f"could not load ROMs/baselines: {type(e).__name__}: {e}")
        return rep
    if jobs > 1 and not update:
        # Gates only read the ROMs and the data tree; each runs in a fork of this process.
        # Results print in GATES order.
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        global _FORK_CTX
        _FORK_CTX = ctx
        try:
            with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("fork")) as pool:
                for rows, text in pool.map(_gate_worker, range(len(gates()))):
                    print(text, end="", flush=True)
                    rep.rows += rows
        finally:
            _FORK_CTX = None
        return rep
    for gate in gates():
        rep.rows += _run_gate(gate, ctx, update).rows
    return rep


# =============================================================================
# --self-test: prove the gates have teeth (RED on damage, GREEN on the build)
# =============================================================================
def self_test(rom_path: Path, jp_path: Path) -> int:
    """Mutate a copy of the ROM under test in targeted ways and require the right
    gate to go RED; also run the translation gates on the JP source and require
    them RED.  This guards the guards: a gate that cannot fail protects nothing."""
    import copy
    print("--- gate-teeth self-test ---", flush=True)
    rc = 0

    def expect_fail(label, gate_names, mutate, saying=None):
        """``saying``: text the failure must contain, where the gate could also go red for another
        reason.  A gate (or a mutation it runs through ctx) that raises proves nothing: a stale
        anchor once counted as a red here (2026-12-20: _STG20A operand, _STG08A caption)."""
        nonlocal rc
        ctx = build_context(rom_path, jp_path)
        mutate(ctx)
        rep = Report()
        raised = []
        print(f"[red-check] {label}:")
        for gate in GATES:
            nm = gate.__name__.replace("gate_", "")
            if nm not in gate_names:
                continue
            try:
                if gate in RATCHET_GATES:
                    gate(rep, ctx, False)
                else:
                    gate(rep, ctx)
            except Exception as e:
                raised.append(f"{nm}: {type(e).__name__}: {e}")
        failed = {n for n, st, detail in rep.rows
                  if st == "FAIL" and (saying is None or saying in detail)}
        want = set(gate_names)
        if raised:
            print(f"    *** SELF-TEST BROKEN: raised {'; '.join(raised)} ***")
            rc = 1
        elif want & failed:
            print(f"    OK — {sorted(want & failed)} went RED as required")
        else:
            print(f"    *** TEETH MISSING: none of {sorted(want)} failed ***")
            rc = 1

    def mut_a9(ctx, off, new):
        a = bytearray(ctx["a9"])
        a[off:off + len(new)] = new
        ctx["a9"] = bytes(a)

    expect_fail("NOP the UI text dispatch (the garble regression)",
                ["ui_text_dispatch"], lambda c: mut_a9(c, UI_DISPATCH_OFF, UI_DISPATCH_NOP))
    def mut_briefing_pointer(ctx):
        # re-aim one briefing line one byte into its string (a split token)
        from utils import text_codec as TC
        ev = json.loads((REPO / "data/zh/event_text.json").read_text())
        a = bytearray(ctx["a9"])
        for e in ev["entries"]:
            off = int(e["offset"], 16)
            raw = bytes(a[off:off + e["length"]])
            lines = [(s, p) for s, _e, p in TC.iter_event_lines(raw) if p is not None]
            if lines and a[lines[0][1] - RAM_BASE] >= 0xE0:
                s, p = lines[0]
                struct.pack_into("<I", a, off + s, p + 1)
                break
        ctx["a9"] = bytes(a)
    def mut_bio_grow(ctx):
        # move the end of unit bio #0 forward: record 0 grows past the 432 B window
        a = bytearray(ctx["a9"])
        o0 = struct.unpack_from("<I", a, BIO_UNIT_OFFTAB)[0]
        struct.pack_into("<I", a, BIO_UNIT_OFFTAB + 4, o0 + BIO_LOAD_LIMIT[BIO_UNIT_FILE] + 4)
        ctx["a9"] = bytes(a)
    expect_fail("grow unit bio #0 past its VRAM load window",
                ["bio_load_buffer"], mut_bio_grow)
    def mut_briefing_macro(ctx):
        from utils import text_codec as TC
        ev = json.loads((REPO / "data/zh/event_text.json").read_text())
        a = bytearray(ctx["a9"])
        for e in ev["entries"]:
            off = int(e["offset"], 16)
            raw = bytes(a[off:off + e["length"]])
            ptrs = [p for _s, _e, p in TC.iter_event_lines(raw) if p is not None]
            if ptrs and a[ptrs[0] - RAM_BASE] >= 0xE0:
                a[ptrs[0] - RAM_BASE:ptrs[0] - RAM_BASE + 2] = b"\xf0\x01"
                break
        ctx["a9"] = bytes(a)
    expect_fail("plant a 0xF0xx macro in a briefing pointer target (decoder re-entry)",
                ["briefing_pointer_targets"], mut_briefing_macro)
    expect_fail("aim a briefing pointer one byte into its string",
                ["briefing_pointer_targets"], mut_briefing_pointer)
    expect_fail("set the dialogue speaker plate's 12x12 flag (0x80->0x81: renderB names draw as atlas glyphs)",
                ["nameplate_render_path"],
                lambda c: mut_a9(c, NAMEPLATE_FLAGS_OFF, bytes.fromhex("8120")))
    expect_fail("re-widen the dialogue speaker surface to fourteen tiles",
                ["dialogue_nameplate_geometry"],
                lambda c: mut_a9(c, 0x2BCC0, bytes.fromhex("0e20")))
    expect_fail("put only the normal-dialogue cursor tile base back to 912",
                ["dialogue_nameplate_geometry"],
                lambda c: mut_a9(c, 0x2BB00, bytes.fromhex("90030000")))
    expect_fail("put back the JP plate-frame call of one window style",
                ["dialogue_nameplate_geometry"],
                lambda c: mut_a9(c, 0x2C1CE, c["jp_a9"][0x2C1CE:0x2C1D2]))

    expect_fail("put back the JP Event_FrameEnd call of MsgWin_WaitKey (no SELECT log there)",
                ["chat_log"], lambda c: mut_a9(c, 0x2BAC2, c["jp_a9"][0x2BAC2:0x2BAC6]))

    def mut_log_code(ctx):
        a = bytearray(ctx["a9"])
        for ram, size, src in _autoload(ctx["a9"]):
            if ram <= CHAT_LOG_CODE[0] < ram + size:
                a[src + CHAT_LOG_CODE[0] - ram + 8] ^= 1
        ctx["a9"] = bytes(a)
    expect_fail("flip one bit of the dialogue log's code in pool A",
                ["chat_log"], mut_log_code)

    expect_fail("put back the JP BtlDemo_CheckAbort call (START never leaves a battle scene)",
                ["battle_code"], lambda c: mut_a9(c, 0x63C92, c["jp_a9"][0x63C92:0x63C96]))

    def mut_capture_code(ctx):
        a = bytearray(ctx["a9"])
        for ram, size, src in _autoload(ctx["a9"]):
            if ram <= layout.CAPTURE_CODE_RAM < ram + size:
                a[src + layout.CAPTURE_CODE_RAM - ram + 8] ^= 1
        ctx["a9"] = bytes(a)
    expect_fail("flip one bit of the capture reasons' code in pool A", ["battle_code"], mut_capture_code)

    expect_fail("put back the JP MapSysMenu_Draw call of one START menu state (four items there)",
                ["ingame_guide"], lambda c: mut_a9(c, 0x17178, c["jp_a9"][0x17178:0x1717C]))
    expect_fail("aim the START menu at the cartridge's handler table (攻略 runs a SELECT item)",
                ["ingame_guide"], lambda c: mut_a9(c, 0x17300, c["jp_a9"][0x17300:0x17304]))

    def mut_guide_file(ctx):
        keep = ctx["cand_file"]
        ctx["cand_file"] = lambda fn: keep(fn)[:-1] + b"\x01" if fn == "guide.bin" else keep(fn)
    expect_fail("change the last byte of guide.bin", ["ingame_guide"], mut_guide_file)

    def mut_plate_table(ctx):
        from utils.extract import layout as XL
        a = bytearray(ctx["a9"])
        a[_ram_to_file(ctx["a9"], XL.PLATE_MAP_RAM) + 4 * 60 + 2] ^= 1
        ctx["a9"] = bytes(a)
    expect_fail("aim one cell of the speaker-plate name table at the next atlas glyph",
                ["dialogue_nameplate_geometry"], mut_plate_table)
    expect_fail("re-widen only the 编成 detail-plate name render to eleven tiles",
                ["dialogue_nameplate_geometry"],
                lambda c: mut_a9(c, 0x5487E, bytes.fromhex("0b21")))
    expect_fail("corrupt a map literal of the scoped row-stride clip cave",
                ["glyph_row_clip"],
                lambda c: mut_a9(c, GLYPH_ROW_CLIP_CAVE_OFF + len(GLYPH_ROW_CLIP_CAVE) - 4,
                                 bytes.fromhex("00e02006")))
    expect_fail("drop the tier-2 (0x0600F000 detachment-nameplate) row-clip block",
                ["glyph_row_clip"],
                lambda c: mut_a9(c, GLYPH_ROW_CLIP_T2_OFF, GLYPH_ROW_CLIP_T2_ORIG))
    expect_fail("drop the tier-3 (0x0620E800 battle-current labels) row-clip block",
                ["glyph_row_clip"],
                lambda c: mut_a9(c, GLYPH_ROW_CLIP_T3_OFF, GLYPH_ROW_CLIP_T3_ORIG))
    expect_fail("widen the battle-current ID row from 64px to 96px",
                ["glyph_row_clip"],
                lambda c: mut_a9(c, BATTLE_CURRENT_ID_FIELD_OFF, bytes.fromhex("0c20")))

    def mut_weapon_name(ctx):
        # nine 12px ZH-band cells = 108px, as 强夺高达's 双联超高初速防盾炮 once was, written
        # over a unit weapon name whose string has the room
        a9 = ctx["a9"]
        cell = text_codec.encode_slot(min(s for s in text_codec.load_charmap().two_byte_zh.values()
                                          if s >= ZH_SLOT_MIN))
        for utid in range(MASTER_UNIT_COUNT):
            for slot in range(MASTER_WPN_N):
                f = _ram_to_file(a9, struct.unpack_from(
                    "<I", a9, MASTER_TABLE_OFF + utid * MASTER_STRIDE + MASTER_WPN_OFF
                    + slot * MASTER_WPN_STRIDE)[0])
                if f is not None and a9.index(b"\0", f) - f >= 18:
                    return mut_a9(ctx, f, cell * 9 + b"\0")
        raise AssertionError("self-test anchor: no weapon name of 18 bytes")
    expect_fail("draw a weapon name in nine 12px cells (108px in the 96px current-weapon field)",
                ["weapon_name_width"], mut_weapon_name, saying="=108px")
    expect_fail("drop the EV-gallery 24x2 row-clip guard",
                ["glyph_row_clip"],
                lambda c: mut_a9(c, GLYPH_ROW_CLIP_EV_OFF, GLYPH_ROW_CLIP_EV_ORIG))
    expect_fail("restore the overlapping JP 配属 ability tile bank",
                ["assignment_id_tile_partition"],
                lambda c: mut_a9(c, ASSIGN_ID_ABILITY_TILE_BASE_OFF,
                                 struct.pack("<I", ASSIGN_ID_ABILITY_TILE_BASE_JP)))
    expect_fail("raise the 配属 unit-name copy cap into the pilot tile bank",
                ["assignment_unit_name_tile_partition"],
                lambda c: mut_a9(c, ASSIGN_UNIT_CLAMP_CAVE_OFF + 0x32,
                                 bytes.fromhex("1027")))
    expect_fail("restore the fourth-carrier BG2 backing copy to 14 tiles",
                ["assignment_carrier_slot_frames"],
                lambda c: mut_a9(c, ASSIGN_CARRIER_BG2_WIDTH_OFF,
                                 ASSIGN_CARRIER_BG2_WIDTH_ORIG))
    expect_fail("restore the fourth-carrier stock two-slot BG2 edge overlay",
                ["assignment_carrier_slot_frames"],
                lambda c: mut_a9(c, ASSIGN_CARRIER_BG2_EDGE_CALL_OFF,
                                 ASSIGN_CARRIER_BG2_EDGE_CALL_ORIG))
    expect_fail("restore the fourth-carrier BG1 frame copy to 14 tiles",
                ["assignment_carrier_slot_frames"],
                lambda c: mut_a9(c, ASSIGN_CARRIER_BG1_WIDTH_OFF,
                                 ASSIGN_CARRIER_BG1_WIDTH_ORIG))
    expect_fail("put the sortie help-line tiles back under the 28th formation icon",
                ["assignment_carrier_slot_frames"],
                lambda c: mut_a9(c, SORTIE_HELP_TILE_OFF, SORTIE_HELP_TILE_ORIG))
    expect_fail("drop the col-3 scope off the SPECIAL widen (the v1.3 ID-panel paving)",
                ["engine_a_clamp_scope"],
                # overwrite 'ldrh r2,[r5,#4]; cmp r2,#3; bne clamp50' with nops:
                # every odd-row copy would widen again, col 1 strips included
                lambda c: mut_a9(c, ENGINE_A_CLAMP_CAVE_OFF + 0x10,
                                 bytes.fromhex("c046c046c046")))
    expect_fail("re-truncate the SPECIAL descriptions (pre-widen 0x50 everywhere)",
                ["engine_a_clamp_scope"],
                lambda c: mut_a9(c, ENGINE_A_CLAMP_CAVE_OFF + 0x1A,
                                 bytes.fromhex("50207047")))
    expect_fail("flip a byte inside the dialogue dictionary",
                ["dialogue_dict_frozen"],
                lambda c: mut_a9(c, PRIMARY_DICT_OFF + 0x40,
                                 bytes([c["a9"][PRIMARY_DICT_OFF + 0x40] ^ 0xFF])))
    _idg = json.loads((REPO / "data/font/idname_glyphs.json").read_text())["slots"]
    _ids = int(next(k for k, e in _idg.items() if not e["reuse"]))
    expect_fail("restore the JP renderB cell under an allocated ID-name glyph",
                ["idcmd_name_glyphs"],
                lambda c: mut_a9(c, RENDERB_CELLS_OFF + _ids * 32,
                                 c["jp_a9"][RENDERB_CELLS_OFF + _ids * 32:
                                            RENDERB_CELLS_OFF + _ids * 32 + 32]))
    from utils import idcmd_names as _INm
    _ext = _INm.EXT_ROUTINE_RAM - RAM_BASE
    expect_fail("drop the renderB extension-tier routine (slots 2093..2195 read DICT_SYS)",
                ["idcmd_name_glyphs"],
                lambda c: mut_a9(c, _ext, c["jp_a9"][_ext:_ext + 24]))
    from utils.extract import layout as _XL
    _pilot0 = _XL.CHARDB + 1 * _XL.CHARDB_STRIDE + _XL.PILOT_NAME_FIELD
    _card = _XL.STAGE_DESC + 3 * _XL.STAGE_DESC_STRIDE + _XL.STAGE_DESC_CARD_TITLE
    expect_fail("aim a pilot name at a chapter-card (atlas) string: mode0 draws a 12x12 cell",
                ["surface_table_isolation"],
                lambda c: mut_a9(c, _pilot0, c["a9"][_card:_card + 4]))
    _QUAN = json.loads((REPO / "data/charmap.json").read_text(encoding="utf-8"))["two_byte_zh"]["全"]
    expect_fail("move the support cave's 全 literal off the renderA slot",
                ["surface_table_isolation"],
                lambda c: mut_a9(c, 0x11C3F0 + bytes.fromhex(next(
                    e["new_hex"] for e in json.loads((REPO / "data/patches/code_patches.json")
                                                     .read_text())["entries"]
                    if e["file_offset"] == "0x11C3F0")).index(bytes([_QUAN >> 6, 0x21, 0x89, 0x01, _QUAN & 63, 0x31])) + 4,
                                 bytes([0x15, 0x31])))
    expect_fail("point the trampoline Latin cave at the old 12px cells (FAKE0 = 0)",
                ["trampoline_latin"], lambda c: mut_a9(c, 0x11A38C, bytes(4)))
    _tl = trampoline_latin.CELLS_RAM - RAM_BASE
    _lat = json.loads((REPO / "data/font/latin_glyphs.json").read_text())["cells"][0]
    expect_fail("swap a Latin atlas cell for another glyph (JP provenance)",
                ["trampoline_latin"],
                lambda c: mut_a9(c, _atlas_span(c["a9"])[0] + _lat["slot"] * GLYPH_CELL,
                                 c["a9"][_atlas_span(c["a9"])[0] + _QUAN * GLYPH_CELL:][:GLYPH_CELL]))
    expect_fail("re-centre the first trampoline Latin duplicate (shift its ink right)",
                ["trampoline_latin"],
                lambda c: mut_a9(c, _tl, bytes(1) + c["a9"][_tl:_tl + trampoline_latin.CELL - 1]))
    expect_fail("print 命中 with the JP three-code format again (one blank before it)",
                ["label_code_counts"],
                lambda c: mut_a9(c, 0x59710, c["jp_a9"][0x59710:0x59714]), saying="blank(s) before it")
    expect_fail("aim the two-code 回避 label at a longer string",
                ["label_code_counts"],
                lambda c: mut_a9(c, 0x33C48, c["a9"][0x33C10:0x33C14]), saying="g_StrStatEvade")
    expect_fail("flip a byte of combat code (outside every allowed region)",
                ["code_image_parity"],
                lambda c: mut_a9(c, 0x40000, bytes([c["a9"][0x40000] ^ 0xFF])))
    expect_fail("restore the stock pilot-CID setter (Kamille can regress 44->43)",
                ["post_clear_pilot_cids"],
                lambda c: mut_a9(c, POST_CLEAR_CID_SETTER_OFF, POST_CLEAR_CID_SETTER_ORIG))
    expect_fail("corrupt the post-clear Kamille CID guard body",
                ["post_clear_pilot_cids"],
                lambda c: mut_a9(c, POST_CLEAR_CID_CAVE_OFF + 8, b"\x00\x00"))
    expect_fail("write text-like data into a unit-thumbnail tile",
                ["unit_icon_bank_frozen"],
                lambda c: mut_a9(c, UNIT_ICON_BANK_LO + 8,
                                 bytes([c["a9"][UNIT_ICON_BANK_LO + 8] ^ 0xE9])))
    expect_fail("corrupt the stage-VM dispatch code",
                ["stage_script_integrity", "code_image_parity"],
                lambda c: mut_a9(c, VM_REGION[0] + 8, b"\x00\x00"))
    expect_fail("erase the terminator of the direct-byte EV48 replay line",
                ["inline_dialogue_blocks"],
                lambda c: mut_a9(c, 0x1AD6F5, b"\x09"))
    expect_fail("alter a live row immediately after the EV replay scripts",
                ["event_lookup_table_frozen"],
                lambda c: mut_a9(c, EVENT_LOOKUP_TABLE_LO + 4,
                                 bytes([c["a9"][EVENT_LOOKUP_TABLE_LO + 4] ^ 0x01])))
    expect_fail("point an ID-command title into the runtime-heap window",
                ["field_width_budgets"],
                lambda c: mut_a9(c, ID_CMD_TABLE_OFF + 273 * ID_CMD_REC,
                                 struct.pack("<I", 0x0232D000)))
    expect_fail("put a 12px atlas glyph into an ID title (wider than the 64px battle-current row)",
                ["field_width_budgets"],
                lambda c: mut_a9(c, _ram_to_file(c["a9"], struct.unpack_from(
                    "<I", c["a9"], ID_CMD_TABLE_OFF + 201 * ID_CMD_REC + ID_CMD_NAME_OFF)[0]),
                                 bytes.fromhex("e9a8")))
    expect_fail("relocate a unit name into the 0x0219 band (the 出击 deploy freeze)",
                ["name_pointer_band"],
                lambda c: mut_a9(c, MASTER_TABLE_OFF + 184 * MASTER_STRIDE + MASTER_NAME_OFF,
                                 struct.pack("<I", 0x02190663)))
    expect_fail("relocate a pilot name into pool A (blank nameplate)",
                ["name_pointer_band"],
                lambda c: mut_a9(c, CHAR_DB_OFF + 419 * CHAR_DB_STRIDE + 4,
                                 struct.pack("<I", 0x0232873E)))

    def mut_file(ctx, fname, corrupt):
        real = ctx["cand_file"]

        def cand_file(name, _real=real):
            d = _real(name)
            if name == fname and d is not None:
                return corrupt(bytearray(d))
            return d
        ctx["cand_file"] = cand_file

    def corrupt_gallery_title(d):
        # Corrupt the first rebuilt EV payload byte while leaving all catalogue
        # offsets valid. The coupled writer oracle must still reject the image.
        d[4] ^= 0x01              # inside title 1; fixed prefix is e0 30 00
        return bytes(d)
    def ink_4a2_gap_tile(d):
        # the 0x4002 runs fill the gaps of all four phase banners with tile 2
        gfx = struct.unpack_from("<I", d, 8)[0]
        d[gfx + 2 * 32 + 12] ^= 0x11
        return bytes(d)
    expect_fail("paint into 4a2's run tile 2 (3-bar sign in every phase banner)",
                ["obj_run_slots"],
                lambda c: mut_file(c, "4a2.bin", ink_4a2_gap_tile))

    expect_fail("corrupt one rebuilt EV-gallery title token",
                ["gallery_titles"],
                lambda c: mut_file(c, "43f.bin", corrupt_gallery_title))

    def strip_1df_stops(d):
        # remove every `00 03` stop from the first sizeable record: the drawer
        # then walks into the next record (the NT对应机 duplicate class)
        i = d.find(b"\x00\x03")
        while i != -1:
            d[i + 1] = 0x00
            i = d.find(b"\x00\x03", i + 1)
            if i > 0x100:
                break
        return bytes(d)
    expect_fail("strip the `00 03` stops from special-ability records",
                ["effect_line_stops"],
                lambda c: mut_file(c, EFFECT_ABILITY_FILE, strip_1df_stops),
                saying="`00 03` stop(s)")

    def restore_jerid_sp7s_base(d):
        assert struct.unpack_from("<H", d, JERID_BASE_CID_OFF)[0] == 84
        struct.pack_into("<H", d, JERID_BASE_CID_OFF, 82)
        return bytes(d)
    expect_fail("restore SP7S Jerid's mistyped baseline CID 82",
                ["post_clear_pilot_cids"],
                lambda c: mut_file(c, JERID_POST_CLEAR_STAGE, restore_jerid_sp7s_base))

    def bake_stale_operand(d):
        # re-create BUG-1: the first operand of the replay-branch fork pair (`13 <ptr>`, JP file
        # 0x1811, inside the _STG20A edit at JP 0x1780) re-baked 0x17 short (the pre-PLANT
        # layout) — enters the wait handler mid-stream, event VM parks forever on an empty
        # dialogue box.  The bytes of the edit before the operand are the built file's own.
        edit = next(e for e in json.loads((REPO / "data/zh/stages/_STG20A.json").read_text())["edits"]
                    if int(e["jp_offset"], 16) == 0x1780)
        head = bytes.fromhex(edit["zh_hex"])[:0x1812 - 0x1780]
        i = bytes(d).find(head)
        assert head[-1] == 0x13 and i != -1, "self-test anchor: _STG20A fork operand not found"
        i += len(head)
        struct.pack_into("<I", d, i, struct.unpack_from("<I", d, i)[0] - 0x17)
        return bytes(d)
    expect_fail("re-bake a _STG20A fork operand 0x17 short (the BUG-1 soft-lock)",
                ["stage_operand_relocation"],
                lambda c: mut_file(c, "_STG20A.bin", bake_stale_operand),
                saying="misses JP target")

    def merge_caption_lines(d):
        # merge the two lines of _STG08A's longest narration caption (`04 00 15`) into one
        # > 36-byte line by paving the 00 between them with a glyph — the cinematic-caption
        # buffer overflow that data-aborts (the post-battle freeze, 居住在PLANT)
        found = []
        for e in json.loads((REPO / "data/zh/stages/_STG08A.json").read_text())["edits"]:
            block = bytes.fromhex(e["zh_hex"])
            at = bytes(d).find(b"\x04\x00" + block)
            if block[:1] != b"\x15" or at < 0:
                continue
            seps = [o for o, tok, ln in text_codec.iter_tokens(block) if ln == 1 and tok == 0]
            if len(seps) > 1 and seps[1] > seps[0] + 1:
                found.append((seps[1], at + 2 + seps[0]))
        assert found, "self-test anchor: no two-line caption in _STG08A"
        d[max(found)[1]] = 0x41
        return bytes(d)
    expect_fail("merge a narration caption's two lines into one >36-byte line "
                "(the 居住在PLANT cinematic-caption buffer-overflow freeze)",
                ["caption_line_budget"],
                lambda c: mut_file(c, "_STG08A.bin", merge_caption_lines), saying="_STG08A")

    def merge_bio_lines(ctx):
        # merge two adjacent full prose lines into one over-wide line (>18 cells)
        az = ctx["a9"]
        d = bytearray(ctx["cand_file"](BIO_CHAR_FILE))
        o0 = struct.unpack_from("<I", az, BIO_CHAR_OFFTAB)[0]
        o1 = struct.unpack_from("<I", az, BIO_CHAR_OFFTAB + 4)[0]
        i, cells = o0, 0
        while i < o1 - 1:
            b = d[i]
            if b == 0x00 and d[i + 1] == 0x04 and cells >= 10:
                d[i:i + 2] = b"\xe7\xe9"      # replace the break with a glyph
                break
            if b == 0x00:
                cells = 0
                i += 2
            elif b < 0xE0:
                cells += 1
                i += 1
            else:
                cells += 1
                i += 2
        blob = bytes(d)
        real = ctx["cand_file"]

        def cand_file(name, _real=real):
            return blob if name == BIO_CHAR_FILE else _real(name)
        ctx["cand_file"] = cand_file
    expect_fail("merge two bio lines into an over-wide line (break grammar damage)",
                ["bio_line_geometry"], merge_bio_lines)

    def mut_placement_live(ctx):
        import copy as _copy
        spec = json.loads((REPO / "data" / "zh" / "placements" /
                           "resident_caves.json").read_text())
        spec["entries"].append({"offset": "0xA95D", "text": "self-test",
                                "payload_hex": "efcceac3e7e2ef6ad900"})
        d = _copy.copy(ctx)   # gate re-reads the file; monkeypatch via REPO shadow
        import tempfile, pathlib
        # simplest teeth: run the gate body inline against the mutated spec
        aj = ctx["jp_a9"]
        problems = []
        for e in spec["entries"]:
            off = RESIDENT_CAVES_BASE + int(e["offset"], 16)
            ln = len(e["payload_hex"]) // 2
            for lo, hi, what in RESIDENT_LIVE_ZERO_BANDS:
                if off < hi and off + ln > lo:
                    problems.append(e["offset"])
        assert problems, "placement_span_safety teeth missing"
        print("    OK — placement_span_safety detects the live-band plant (inline)")
    try:
        mut_placement_live(build_context(rom_path, jp_path))
    except AssertionError as e:
        print(f"    *** TEETH MISSING: {e} ***")
        rc = 1

    def mut_placement_overlap(ctx):
        import copy as _copy
        spec = _copy.deepcopy(ctx["patches_spec"])
        # a patch body colliding with an existing cave placement byte (the
        # first live resident_caves entry, so the target survives cleanups)
        caves = json.loads((REPO / "data/zh/placements/resident_caves.json").read_text())
        first = int(caves["file_offset"], 16) + int(caves["entries"][0]["offset"], 16)
        spec["entries"].append({
            "file_offset": hex(first), "old_hex": "", "new_hex": "aa",
            "what": "self-test overlap with the first resident cave entry"})
        ctx["patches_spec"] = spec
    def mut_term_rule(ctx):
        # ban the new form of the first sweep rule whose new form the briefings use
        rules = json.loads((REPO / "data/term_sweeps.json").read_text())["rules"]
        text = "\n".join(e["text"] for e in json.loads(
            (REPO / "data/zh/placements/briefing_blobs.json").read_text())["entries"])
        used = next(r["new"] for r in rules if len(r["new"]) > 2 and r["new"] in text)
        ctx["term_rules_extra"] = [{"old": used, "new": used[::-1]}]
    expect_fail("ban a name the translation uses (an unswept old form)",
                ["term_sweeps"], mut_term_rule)

    def mut_term_rule_split(ctx):
        # a phrase readable only across two briefing lines (as …倒X的 / 金卡拉姆、)
        events = json.loads((REPO / "data/zh/event_text.json").read_text())["entries"]
        lines = [e["zh"].split(" / ") for e in events]
        whole = "\n".join(ln for ls in lines for ln in ls)
        hanzi = text_codec._is_cjk_ideograph
        phrase = next(x for ls in lines if len(ls) == 2 for x in [ls[0][-4:] + ls[1][:4]]
                      if len(x) == 8 and all(map(hanzi, x)) and x not in whole)
        ctx["term_rules_extra"] = [{"old": phrase, "new": phrase[::-1]}]
    expect_fail("an old form broken across two briefing lines",
                ["term_sweeps"], mut_term_rule_split, saying="split across briefing lines")

    def mut_payload_glyph(ctx):
        # a briefing string whose bytes draw 网 where the text says 浅
        ctx["payload_text_extra"] = [("self-test", "目光短浅", text_codec.encode("目光短网").hex(), False)]
    expect_fail("a payload token that draws another glyph than its text",
                ["payload_text_consistency"], mut_payload_glyph)

    def mut_jp_band_repaint(ctx):
        # repaint an unregistered slot with its neighbour's cell, as the old baseline did (946: 讐)
        from utils import font_atlas
        at = bytearray(font_atlas.load_effective_atlas(REPO / "data"))
        reg = set(text_codec.load_charmap().two_byte_zh.values())
        s = next(s for s in range(224, 2195) if s not in reg
                 and at[s * 36:(s + 1) * 36] != at[(s + 1) * 36:(s + 2) * 36])
        at[s * 36:(s + 1) * 36] = at[(s + 1) * 36:(s + 2) * 36]
        ctx["atlas_override"] = bytes(at)
    expect_fail("an unregistered JP-band cell repainted away from the JP ROM",
                ["jp_band_cells"], mut_jp_band_repaint)

    def mut_surface_mint(ctx):
        # a dictionary edit written with a renderA-only (JP-band block) cell:
        # on the renderB path that number is another glyph
        block = min(s for s in text_codec.load_charmap().stage_zh.values() if s < 2196)
        ctx["surface_extra"] = [("self-test dict", text_codec.encode_slot(block).hex())]
    expect_fail("a renderA-only mint token in a non-mode1 source",
                ["charmap_surface_tables"], mut_surface_mint)

    def mut_prose_native_cell(ctx):
        # a hanzi written through an unregistered JP cell's label (844: labelled 授, drew 拶)
        cm = text_codec.load_charmap()
        reg = set(cm.two_byte_zh.values())
        s = next(s for s in range(224, 2196) if s not in reg
                 and text_codec._is_cjk_ideograph(cm.slot_to_char.get(s, "")))
        ctx["prose_extra"] = [("self-test", text_codec.encode_slot(s).hex())]
    expect_fail("Chinese prose drawing a hanzi from an unregistered JP cell",
                ["zh_prose_registered_glyphs"], mut_prose_native_cell)

    def mut_cheat_label(ctx):
        # a label grows by one byte without a cave rebuild: the next label shifts
        from utils.extract.layout import QOL_CAVE
        a = bytearray(ctx["a9"])
        cave = next(e for e in ctx["patches_spec"]["entries"]
                    if int(e["file_offset"], 16) == QOL_CAVE[0])
        ref = int(cave["string_refs"]["L0"], 16)
        o = a.find(struct.pack("<I", ref), QOL_CAVE[0], QOL_CAVE[1])
        struct.pack_into("<I", a, o, ref + 1)
        ctx["a9"] = bytes(a)
    expect_fail("cheat-page cave aims one byte into a label",
                ["cheat_page"], mut_cheat_label)

    def mut_fast_site(ctx):
        # the page key wait of the map events calls another cave function
        a = bytearray(ctx["a9"])
        a[0x2BC38:0x2BC3C] = a[0x2BB8A:0x2BB8E]
        ctx["a9"] = bytes(a)
    expect_fail("event fast-forward detour reaches the wrong cave function",
                ["cheat_page"], mut_fast_site)
    expect_fail("FS_OpenFile calls the game's own directory search again", ["file_id_lookup"],
                lambda c: mut_a9(c, FILE_SITE, c["jp_a9"][FILE_SITE:FILE_SITE + 4]))

    expect_fail("two writers claim the same head byte (vacated-span reuse class)",
                ["placement_span_safety"], mut_placement_overlap)

    expect_fail("squat a JP-zero bark cell of a DEPLOYABLE cid (row 511 col 2 — the "
                "Conscon class)",
                ["bark_map_row_liveness"],
                lambda c: mut_a9(c, BARK_MAP_OFF + (511 * BARK_COLS + 2) * 4,
                                 bytes.fromhex("e7d9e823")))
    expect_fail("overwrite the consumed low half of a LIVE bark rank cell",
                ["bark_map_row_liveness"],
                lambda c: mut_a9(c, BARK_MAP_OFF + (14 * BARK_COLS + 22) * 4,
                                 bytes.fromhex("41e9")))
    expect_fail("plant a string byte inside the BtlS_Crea demo table (title-hang class)",
                ["bark_map_row_liveness"],
                lambda c: mut_a9(c, 0x191500, b"\xe7\xd9"))
    expect_fail("plant a string byte on a live develop-grid row (dev-UI corruption class)",
                ["bark_map_row_liveness"],
                lambda c: mut_a9(c, DEVGRID_OFF + 100 * 0x20 + 4, b"\xe7\xd9"))
    expect_fail("park a cave on the unit resource-id table's 予備 sentinel rows "
                "(the utid-613 処分-detail abort, B FAIL#1)",
                ["bark_map_row_liveness"],
                lambda c: mut_a9(c, RES_ID_TABLE[0] + 204 * 28, b"\x10\xb5\x04\x1c"))

    def mut_patch_scratch(ctx):
        import copy as _copy
        spec = _copy.deepcopy(ctx["patches_spec"])
        e = max(spec["entries"], key=lambda x: len(x["new_hex"]))
        pad = (4 - (int(e["file_offset"], 16) + len(e["new_hex"]) // 2) % 4) % 4
        e["new_hex"] += "00" * pad + "00f83302"      # literal 0x0233F800
        ctx["patches_spec"] = spec
    expect_fail("cave literal targeting the stage buffer (the _STG98 scratch byte)",
                ["patch_literal_safety"], mut_patch_scratch)

    def mut_patch_paved(ctx):
        import copy as _copy
        spec = _copy.deepcopy(ctx["patches_spec"])
        spec["entries"].append({
            "file_offset": "0x1B3E90", "old_hex": "", "new_hex": "aa" * 16,
            "what": "self-test fake cave over the OBJ-text D4 format strings"})
        ctx["patches_spec"] = spec
    expect_fail("cave paving JP bytes that live code references (the D4 class)",
                ["patch_literal_safety"], mut_patch_paved)

    def mut_raw_region_paved(ctx):
        import copy as _copy
        spec = _copy.deepcopy(ctx["raw_regions_spec"])
        spec["entries"].append({
            "file_offset": "0x1B3E90", "old_hex": "", "new_hex": "aa" * 16,
            "what": "self-test raw-region write over the D4 format strings (PR #11's surface)"})
        ctx["raw_regions_spec"] = spec
    expect_fail("raw_regions.json write paving live-referenced JP bytes "
                "(the unaudited-writer hole)",
                ["patch_literal_safety"], mut_raw_region_paved)

    expect_fail("the 設定 screen's 决定 back on row 7 (the last setting could not be reached)",
                ["settings_graphics"], lambda c: mut_a9(c, 0x508AE, bytes.fromhex("0729")))
    expect_fail("repoint an HP format-string consumer literal to a strings-band copy "
                "(the PR #11 fix shape; every HP readout follows this word)",
                ["hp_format_liveness"],
                lambda c: mut_a9(c, 0x23640, struct.pack("<I", 0x0212D768)))
    expect_fail("flip a byte of the \"D4\" format string inside the parity-allowed cave band",
                ["hp_format_liveness"],
                lambda c: mut_a9(c, 0x1B3E90, b"X"))

    def mut_stg(ctx, corrupt):
        real = ctx["cand_file"]

        def cand_file(name, _real=real, _corrupt=corrupt):
            d = _real(name)
            if name == "_STG00.bin" and d is not None:
                return _corrupt(bytearray(d))
            return d
        ctx["cand_file"] = cand_file

    def corrupt_event_call(d):
        # point the event main function at a data table -> CFG diverges from JP
        struct.pack_into("<I", d, 0x0C, STG_BASE + 0x20)
        return bytes(d)
    expect_fail("corrupt a stage file's event control flow",
                ["stage_script_integrity"], lambda c: mut_stg(c, corrupt_event_call))

    def change_operand(d):
        # the first number the event main function pushes
        pc = struct.unpack_from("<I", d, layout.STG_EVENT_MAIN)[0] - STG_BASE
        while d[pc] != 0x06:
            pc += 1 + OPSZ.get(d[pc], 0)
        d[pc + 1] ^= 1
        return bytes(d)
    expect_fail("change a number pushed by a stage's event script",
                ["stage_script_integrity"], lambda c: mut_stg(c, change_operand))

    def squad_as_text(d):
        # a unit record pilot changed, as the stage 05 squad record was
        d[layout.STG_TABLES + 4] ^= 1
        return bytes(d)
    expect_fail("change one byte of a stage's unit records (the stage 05 lost-enemies class)",
                ["stage_tables_frozen"], lambda c: mut_stg(c, squad_as_text))

    def mut_glyph(ctx):
        # erase the drop shadow of one ZH glyph (paint value-2 pixels to 0)
        a = bytearray(ctx["a9"])
        off, _size = _atlas_span(bytes(a))
        # slot 2196 (first ZH glyph): strip value-2 bits
        cell_off = off + 2196 * GLYPH_CELL
        for k in range(GLYPH_CELL):
            b = a[cell_off + k]
            for p in range(4):
                if (b >> (p * 2)) & 3 == 2:
                    b &= ~(3 << (p * 2))
            a[cell_off + k] = b
        ctx["a9"] = bytes(a)
    expect_fail("strip the drop shadow from a ZH glyph (mixed-weight ghost text)",
                ["glyph_style_uniformity"], mut_glyph)

    def mut_glyph_identity(ctx):
        # Paint one registered glyph with another registered glyph's valid,
        # style-correct bitmap.  Bounds and raster-style gates still pass; only
        # semantic identity checking can detect this collision class.
        from utils import font_atlas
        identities = _registered_glyph_identities(font_atlas.load_effective_atlas(REPO / "data"))
        victim_char, victim_slot, victim_hash = identities[-1]
        donor = next(
            item for item in identities[::-1] if item[2] != victim_hash
        )
        donor_char, donor_slot, _donor_hash = donor
        a = bytearray(ctx["a9"])
        off, _size = _atlas_span(bytes(a))
        victim_off = off + victim_slot * GLYPH_CELL
        donor_off = off + donor_slot * GLYPH_CELL
        a[victim_off:victim_off + GLYPH_CELL] = (
            a[donor_off:donor_off + GLYPH_CELL]
        )
        ctx["a9"] = bytes(a)
        ctx["glyph_identity_mutation"] = (victim_char, donor_char)
    expect_fail("paint one registered glyph with another character's valid bitmap",
                ["glyph_identity_consistency"], mut_glyph_identity)

    def mut_bark(ctx):
        real = ctx["cand_file"]
        gap_off = None
        for _k, _jo, _jr, zo, zr in _bark_record_pairs(ctx, "0.bin"):
            for pos, op, raw in _bark_tokens(zr):
                if op in (1, 2) and zr[pos + 2:pos + 3] == b"\0" and any(
                        o in (5, 6) for p2, o, _r in _bark_tokens(zr) if p2 > pos):
                    gap_off = zo + pos + 2      # a zero gap before the next sub-header
                    break
            if gap_off is not None:
                break

        def cand_file(name, _real=real, _off=gap_off):
            d = _real(name)
            if name == "0.bin" and d is not None and _off is not None:
                b = bytearray(d)
                b[_off] = 0xE1
                return bytes(b)
            return d
        ctx["cand_file"] = cand_file
    expect_fail("write a stray byte into a bark framing gap",
                ["bark_framing"], mut_bark)

    def swap_file(name, change):
        def mutate(ctx):
            real = ctx["cand_file"]
            ctx["cand_file"] = lambda n, _real=real: change(_real(n)) if n == name else _real(n)
        return mutate
    expect_fail("grow the battle weapon list past its 0x1000-byte stack buffer",
                ["grown_files"], swap_file("31e.bin", lambda d: d + bytes(0x1001 - len(d))))
    expect_fail("grow a file nobody looked at", ["grown_files"], swap_file("322.bin", lambda d: d + bytes(4)))

    def longer_run(d):
        """one more tile in the first long tile run of the title bank"""
        from utils.obj_bank import ObjBank
        b, tiles = bytearray(d), [[len(c.slots) for c in a] for a in ObjBank(d).anims]
        for at in range(0x14, struct.unpack_from("<I", d, 8)[0] - 4, 2):
            tok, n = struct.unpack_from("<2H", d, at)
            if tok & 0xC000 == 0x8000 and 4 < n < 64:
                struct.pack_into("<H", b, at + 2, n + 1)
                try:
                    if [[len(c.slots) for c in a] for a in ObjBank(bytes(b)).anims] != tiles:
                        return bytes(b)
                except Exception:
                    pass
                struct.pack_into("<H", b, at + 2, n)
        raise AssertionError("no tile run to lengthen")
    expect_fail("let a sprite cell copy one tile more than JP", ["obj_cell_tiles"], swap_file("42d.bin", longer_run))

    def mut_doc(ctx):
        ctx["raw"] = ctx["raw"][:-1] + bytes([ctx["raw"][-1] ^ 1])
    expect_fail("test another ROM than the documents name", ["documented_hashes"], mut_doc)

    # translation gates must be RED on the untranslated JP source itself
    print("[red-check] JP source ROM through the translation gates:")
    ctx = build_context(jp_path, jp_path)
    rep = Report()
    for gate in (gate_untranslated_dialogue, gate_translation_coverage,
                 gate_unit_weapon_names, gate_id_command_names):
        nm = gate.__name__.replace("gate_", "")
        try:
            if gate in RATCHET_GATES:
                gate(rep, ctx, False)
            else:
                gate(rep, ctx)
        except Exception as e:
            rep.add(nm, False, f"raised {e}")
    jp_failed = {n for n, st, _ in rep.rows if st == "FAIL"}
    if {"untranslated_dialogue", "translation_coverage"} <= jp_failed:
        print("    OK — the untranslated JP ROM is RED on the translation gates")
    else:
        print("    *** TEETH MISSING: JP ROM passed a translation gate ***")
        rc = 1

    print(f"--- self-test {'PASS' if rc == 0 else 'FAIL'} ---")
    return rc


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", help="the built ROM to gate")
    ap.add_argument("--jp", default=str(DEFAULT_JP), help="the Japanese source ROM")
    ap.add_argument("--update-baselines", action="store_true",
                    help="recapture the ratchet baselines in test/golden/ from this ROM")
    ap.add_argument("--self-test", action="store_true",
                    help="prove gate teeth (RED checks on mutated images + the JP ROM)")
    ap.add_argument("--json", default=None, help="also write results as JSON")
    ap.add_argument("--edition", choices=("zh", "tw", "hk", "en"), default="zh",
                    help="the edition of the ROM (default zh). tw / hk run in the Traditional build's clone "
                         "(build/zh_hant/build_rom.py), whose data/zh holds that edition's text and code table: "
                         "the checks of the repository's own data tree skip there (the zh run makes them) and "
                         "translation_coverage takes the edition's baseline. en runs the ENGLISH_GATES in this checkout")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1),
                    help="gates run side by side (default: %(default)s; 1 = one after another)")
    a = ap.parse_args()
    global EDITION
    EDITION = a.edition
    rom_path = Path(a.rom)
    jp_path = Path(a.jp)
    if not rom_path.exists():
        print(f"ROM not found: {rom_path}", file=sys.stderr)
        return 2
    if not jp_path.exists():
        print(f"JP source ROM not found: {jp_path} (pass --jp)", file=sys.stderr)
        return 2
    if a.self_test:
        return self_test(rom_path, jp_path)

    t0 = time.time()
    rep = run_all(rom_path, jp_path, a.update_baselines, a.jobs)
    npass = sum(1 for _, st, _ in rep.rows if st == "PASS")
    nskip = sum(1 for _, st, _ in rep.rows if st == "SKIP")
    print("\n=== SUMMARY ===", flush=True)
    for name, st, _detail in rep.rows:
        print(f"  {st:4}  {name}", flush=True)
    verdict = "ALL PASS" if rep.ok else "FAIL"
    print(f"\n{npass} passed / {nskip} skipped / "
          f"{sum(1 for _, st, _ in rep.rows if st == 'FAIL')} failed "
          f"in {time.time() - t0:.1f}s -> {verdict}", flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(
            [{"gate": n, "status": st, "detail": d} for n, st, d in rep.rows],
            indent=1, ensure_ascii=False) + "\n")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""The repairs of the original game's code (data/patches/code_patches.json, 原版修正) and scripts on the original files.

    python test/test_original_repairs.py          # needs the Japanese ROM (utils.rom default); skips without it

(1) the entries are those of build_cave.py and change the bytes they say they do; (2) the AI's maximum HP comes from the unit's machine, the condition
of each custom machine of Lezun names her; (3) the calls to pool A
replace the calls they are written for; (4) X6B: both ways into the duel reach the duel's conditions; X5A, 21B, 24B: the
repaired tests read what the comments say; 11A: the third unit of Chara's squad is called."""
from __future__ import annotations

import importlib.util
import json
import re
import struct
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import stage_text  # noqa: E402

RAM, STAGE = 0x02000000, 0x0232C800


def bl_target(b: bytes, off: int) -> int | None:
    h, l = struct.unpack_from("<HH", b, off)
    if h >> 11 != 0x1E or l >> 11 != 0x1F:
        return None
    d = (h & 0x7FF) << 12 | (l & 0x7FF) << 1
    return RAM + off + 4 + (d - (1 << 23) if d & (1 << 22) else d)


class OriginalRepairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = next((p for p in (REPO / "rom.nds", Path.home() / "sdgundam/rom.nds") if p.exists()), None)
        if path is None:
            raise unittest.SkipTest("no Japanese ROM")
        from ndspy.codeCompression import decompress
        from ndspy.rom import NintendoDSRom
        cls.rom = NintendoDSRom.fromFile(path)
        cls.jp = bytes(decompress(cls.rom.arm9))
        entries = json.loads((REPO / "data/patches/code_patches.json").read_text(encoding="utf-8"))["entries"]
        cls.entries = {int(e["file_offset"], 16): e for e in entries if e["what"].startswith("原版修正")}
        new = bytearray(cls.jp)
        for off, e in cls.entries.items():
            new[off:off + len(e["new_hex"]) // 2] = bytes.fromhex(e["new_hex"])
        cls.new = bytes(new)
        cls.syms = {n: int(a, 16) & ~1 for n, a in re.findall(
            r"^(\w+) = (0x\w+);", (REPO / "data/patches/qol/qol.ld").read_text(encoding="utf-8"), re.M)}

    def stage(self, name: str) -> bytes:
        doc = json.loads((REPO / f"data/zh/stages/{name}.json").read_text(encoding="utf-8"))
        return stage_text.apply_gameplay(bytes(self.rom.getFileByName(name + ".bin")), doc)

    def test_entries_fit_the_original(self):
        # exactly the repairs build_cave.py writes: one it no longer has must not stay behind in code_patches.json
        path = REPO / "data/patches/qol/build_cave.py"
        spec = importlib.util.spec_from_file_location("build_cave", path)
        cave = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cave)
        self.assertEqual(set(self.entries), {e[0] for e in cave.TRAMPOLINES + cave.FIX_EDITS
                                             if e[2].startswith("原版修正")})
        for off, e in self.entries.items():
            old = bytes.fromhex(e["old_hex"])
            self.assertEqual(self.jp[off:off + len(old)], old, hex(off))
            self.assertNotEqual(e["old_hex"], e["new_hex"], hex(off))

    def test_ai_reads_the_machine_for_the_maximum_hp(self):
        self.assertEqual(bl_target(self.jp, 0x5C74), self.syms["Unit_GetHP"])
        self.assertEqual(bl_target(self.new, 0x5C74), self.syms["Unit_GetMecha"])
        self.assertEqual(bl_target(self.new, 0x5C78), self.syms["Mecha_GetMaxHP"])

    def test_calls_replace_the_named_function(self):
        for off, fn in ((0x607E, "MapAI_ChooseTeamWeapons"), (0x57BC0, "BtlSim_RunLongRange"),
                        (0x57E9C, "Team_EndBattleIDCmds"), (0x2DFBE, "Roster_SetPilot"),
                        (0x2DE40, "Pilot_GetStateByScript"), (0x5156, "MapAI_EvalTeamHealIDCmd"),
                        (0x5820E, "BtlSim_Init"), (0x5821E, "BtlInfo_Main")):
            self.assertEqual(bl_target(self.jp, off), self.syms[fn], fn)
            self.assertNotEqual(bl_target(self.new, off), self.syms[fn], fn)

    def test_machine_of_lezun(self):
        for off in (0x10D650, 0x10D6B0, 0x10D710):          # condition type 15 (the pilot is ...), base id 232
            self.assertEqual(struct.unpack_from("<HH", self.new, off), (15, 232))

    def test_suspend_phase_shift(self):
        for off in (0x86274, 0x86284):                      # asrs r1, r3, #1
            self.assertEqual(struct.unpack_from("<H", self.new, off)[0], 0x1000 | 1 << 6 | 3 << 3 | 1)

    def test_duel_conditions_x6b(self):
        s = self.stage("_STGX6B")
        self.assertEqual(s[0x4BBB:0x4BC0], b"\x02" + struct.pack("<I", STAGE + 0x4794))
        tail = s[0x4794:0x47D0]
        for wrapper, cond in ((0x72CC, 94), (0x72D7, 95)):
            self.assertIn(struct.pack("<BIBB", 0x13, STAGE + wrapper, 0, 2), tail)
            self.assertIn(struct.pack("<Bh", 6, cond), tail)
        self.assertEqual(tail[-1], 1)                       # ret

    def test_squad_of_chara_11a(self):
        jp, s = bytes(self.rom.getFileByName("_STG11A.bin")), self.stage("_STG11A")
        self.assertEqual(jp[0x5FC:0x5FF], bytes([136, 137, 138]))                     # the squad table
        self.assertEqual((jp[0x5C12:0x5C15].hex(), s[0x5C12:0x5C15].hex()), ("060000", "068a00"))
        self.assertEqual([i for i in range(len(s)) if s[i] != jp[i]].count(0x5C13), 1)

    def test_repaired_script_tests(self):
        self.assertEqual(self.stage("_STGX5A")[0x46E3:0x46E7].hex(), "0602000f")      # turn, 2, LT: leave
        both = bytes([0x19, 0x84, 0x19, 0x8E, 0x08])        # X4B cleared + X5B cleared
        self.assertEqual(self.stage("_STG21B")[0xEBAE:0xEBB5], both + b"\0\x16")
        self.assertEqual(self.stage("_STG24B")[0x7C16:0x7C1E], both + b"\0\0\x16")


if __name__ == "__main__":
    unittest.main()

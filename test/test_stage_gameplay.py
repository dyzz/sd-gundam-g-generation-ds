#!/usr/bin/env python3
"""The gameplay repairs of the stage files (data/zh/stages, kind "gameplay") on the original files.

    python test/test_stage_gameplay.py            # needs the Japanese ROM (utils.rom default); skips without it

(1) each states what and why, keeps the length and changes something; (2) after them no stage result table puts two
pilots of the player on one place of one ship (06SP had two such pairs), apart from the pairs of the original that never
meet; (3) no pilot whom the tables before and after keep in the team is dropped by one stage (Dee, 13A; Leila); (4) every
table tests Zero's persuasion (flag 0x2D) before the fast clear of 07B (flag 0x2C), as the first row that holds wins (11B); (5) stage 05: without the cheat's flag 0x06 the conditions of Amuro's
two last scenes are the original's, with it the third route's scene plays and the duel with Char does not."""
from __future__ import annotations

import json
import struct
import sys
import unittest
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import stage_text  # noqa: E402

BASE, PILOTS, VARIANTS, ROW = 0x0232C800, 101, 3, 12


def results(raw: bytes) -> dict:
    """(pilot, variant) -> (character, state, member, ship) of the result table (header +0x14)"""
    at = struct.unpack_from("<I", raw, 0x14)[0] - BASE
    out = {}
    for p in range(PILOTS):
        for v in range(VARIANTS):
            r = raw[at + (p * VARIANTS + v) * ROW:][:ROW]
            out[p, v] = (struct.unpack_from("<H", r)[0], r[2], r[10], r[11])
    return out


def run(raw: bytes, at: int, stop: set, flags: set) -> int:
    """the few script operations the conditions of stage 05 use; the address in ``stop`` reached, or a function's value"""
    st = []
    while at not in stop:
        op = raw[at]
        if op == 0x01:                                                    # return the top value
            return st[-1]
        if op == 0x04:
            at += 2
        elif op == 0x06:
            st.append(struct.unpack_from("<H", raw, at + 1)[0])
            at += 3
        elif op == 0x19:                                                  # story flag
            st.append(int(raw[at + 1] in flags))
            at += 2
        elif op in (0x11, 0x12):
            b, a = st.pop(), st.pop()
            st.append(int((a == b) == (op == 0x11)))
            at += 1
        elif op == 0x13:
            st.append(run(raw, struct.unpack_from("<I", raw, at + 1)[0] - BASE, set(), flags))
            at += 7
        elif op == 0x02 or op == 0x16 and st.pop():
            at = struct.unpack_from("<I", raw, at + 1)[0] - BASE
        elif op == 0x16:
            at += 5
        else:
            raise AssertionError(f"operation {op:#x} at {at:#x}")
    return at


class StageGameplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rom = next((p for p in (REPO / "rom.nds", Path.home() / "sdgundam/rom.nds") if p.exists()), None)
        if rom is None:
            raise unittest.SkipTest("no Japanese ROM")
        from ndspy.rom import NintendoDSRom
        r = NintendoDSRom.fromFile(rom)
        cls.jp, cls.new, cls.spec, cls.same = {}, {}, {}, {}
        for p in sorted((REPO / "data/zh/stages").glob("_STG*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            edits = [e for e in d.get("edits", []) if e.get("kind") == "gameplay"]
            if not edits:
                cls.same[p.stem] = bytes(r.getFileByName(p.stem + ".bin"))
            else:
                cls.spec[p.stem] = edits
                cls.jp[p.stem] = bytes(r.getFileByName(p.stem + ".bin"))
                cls.new[p.stem] = stage_text.apply_gameplay(cls.jp[p.stem], d)

    def test_each_edit_is_documented_and_changes_something(self):
        for name, edits in self.spec.items():
            for e in edits:
                at, new = int(e["jp_offset"], 16), bytes.fromhex(e["zh_hex"])
                self.assertTrue(e.get("what") and e.get("why"), (name, e["jp_offset"]))
                self.assertEqual(len(new), e["jp_len"])
                self.assertNotEqual(self.jp[name][at:at + len(new)], new, (name, e["jp_offset"]))
        self.assertGreater(len(self.spec), 20)

    def test_edited_result_tables_share_no_place(self):
        name, seen = "_STG06SP", defaultdict(list)
        for (p, v), (_c, state, member, ship) in results(self.new[name]).items():
            if v == 0 and state == 1 and ship:
                seen[ship, member].append(p)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})

    def test_dee_and_leila_stay(self):
        r = results(self.new["_STG13A"])
        self.assertEqual((r[96, 0][1], r[97, 0][1]), (1, 5))
        for name in ("_STG21A", "_STG22A", "_STG24A", "_STGXXA"):
            self.assertEqual(results(self.new[name])[82, 2][1], 1, name)

    def test_persuaded_zero_comes_first(self):
        n = 0
        for name, data in {**self.same, **self.new}.items():
            rows = {}
            for (p, v), (chara, *_rest) in results(data).items():
                if p == 40 and v:
                    rows[chara] = v
            if 127 in rows and 128 in rows:
                n += 1
                self.assertLess(rows[127], rows[128], name)
        self.assertGreater(n, 20)

    def test_third_route_switch(self):
        jp, new = self.jp["_STG05"], self.new["_STG05"]
        play, skip = 0xA10C, 0xA201
        for bits in range(16):
            flags = {f for i, f in enumerate((0x06, 0x14, 0x15, 0x16)) if bits >> i & 1}
            scene = run(new, 0xA0B8, {play, skip}, flags)
            before = run(jp, 0xA0B8, {play, skip}, flags)
            self.assertEqual(before == play, {0x14, 0x15, 0x16} <= flags)
            self.assertEqual(scene, play if 0x06 in flags else before, flags)
            self.assertEqual(bool(run(new, 0x8C57, set(), flags)), 0x06 not in flags)     # the duel with Char


if __name__ == "__main__":
    unittest.main()

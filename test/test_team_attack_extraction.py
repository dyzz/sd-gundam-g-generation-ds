#!/usr/bin/env python3
"""Focused structural/completeness checks for native special TEAM dialogue.

Run against the original source ROM, not a translated candidate:
    python test/test_team_attack_extraction.py --jp path/to/JP.nds
"""
from __future__ import annotations

import argparse
import copy
import struct
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build"))
from reconcile_extraction import (  # noqa: E402  (``build`` alone can resolve to build/build.py)
    _independent_special_team_universe, special_team_reconciliation_rows,
)
from utils.extract import layout as L  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402
from utils.extract.team import (  # noqa: E402
    read_record_from_arm9, special_team_attacks, special_team_attacks_from_arm9,
)


def require_error(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("malformed TEAM input was accepted")


def complete(rows):
    return all(total == matched for _, total, matched, _ in rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jp", default=str(REPO / "0098 - SD Gundam G Generation DS (Japan).nds"))
    args = parser.parse_args()
    rom = GameROM(args.jp)
    assert not rom.is_zh, "test requires original JP ROM"
    extracted = special_team_attacks(rom)
    records = extracted["records"]
    assert len(extracted["combinations"]) == 15
    assert len(records) == 49
    assert Counter(r["ellipsis_only"] for r in records) == Counter({False: 43, True: 6})
    assert Counter(r["terminator_hex"] for r in records) == Counter({"00030002": 34, "00030001": 15})
    assert Counter(len(r["text_segments"]) for r in records) == Counter({2: 32, 1: 17})
    assert len({r["text"] for r in records if not r["ellipsis_only"]}) == 34
    for combination in extracted["combinations"]:
        chain = [next(r for r in records if r["offset"] == off) for off in combination["record_offsets"]]
        assert all(r["continuation"] for r in chain[:-1])
        assert not chain[-1]["continuation"]
        assert all(int(a["next_offset"], 16) == int(b["offset"], 16) for a, b in zip(chain, chain[1:]))
    independent = _independent_special_team_universe(rom.arm9)
    assert independent == {int(r["offset"], 16): len(r["text_segments"]) for r in records}

    # Token low bytes 00/03 must remain glyph data, while native page and
    # continuation commands keep their exact semantics.
    synthetic = bytes.fromhex("00 05 01 00 00 06 01 00 e0 00 00 03 e0 03 00 03 00 02")
    bark = read_record_from_arm9(synthetic, 0)
    assert [s["raw_hex"] for s in bark["text_segments"]] == ["e000", "e003"]
    assert bark["continuation"] and len(bark["page_controls"]) == 1
    require_error(lambda: read_record_from_arm9(synthetic, 0, limit=len(synthetic) - 1))
    require_error(lambda: read_record_from_arm9(b"\x01" + synthetic[1:], 0))
    mutated = bytearray(rom.arm9)
    struct.pack_into("<I", mutated, L.SPECIAL_TEAM_TABLE + L.SPECIAL_TEAM_COUNT * L.SPECIAL_TEAM_TABLE_STRIDE, 1)
    require_error(lambda: special_team_attacks_from_arm9(bytes(mutated)))

    # A single missing body, a duplicate, a nonexistent address, incorrect
    # page count, or a content passthrough must fail reconciliation.
    mapping = {"entries": [
        {"offset": r["offset"], **({"passthrough": True} if r["ellipsis_only"] else
                                   {"lines": ["译文"] * len(r["text_segments"])})}
        for r in records
    ]}
    assert complete(special_team_reconciliation_rows(rom, mapping))
    variants = []
    d = copy.deepcopy(mapping); d["entries"].pop(0); variants.append(d)
    d = copy.deepcopy(mapping); d["entries"].append(copy.deepcopy(d["entries"][0])); variants.append(d)
    d = copy.deepcopy(mapping); d["entries"][0]["offset"] = "0x16A6B8"; variants.append(d)
    d = copy.deepcopy(mapping); d["entries"][0]["lines"].pop(); variants.append(d)
    d = copy.deepcopy(mapping); d["entries"][0] = {"offset": records[0]["offset"], "passthrough": True}; variants.append(d)
    d = copy.deepcopy(mapping); d["entries"][0]["lines"][0] = "キラ"; variants.append(d)
    assert all(not complete(special_team_reconciliation_rows(rom, d)) for d in variants)
    print("special TEAM source: 15 combinations, 49 reachable records, 43 content, 6 ellipsis; framing and reconciliation negative checks PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

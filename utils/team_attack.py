"""Compile translated special TEAM chains into the retired in-image atlas.

Source topology comes solely from utils.extract.team.  The native header,
page controls, speaker order and continuation markers are preserved; only
displayed segments and the fifteen table roots change.
"""
from __future__ import annotations

import re

from . import text_codec as tc
from .extract.team import special_team_attacks_from_arm9

TEAM_BANK_RAM = 0x0211C600
TEAM_FIRST_CHAIN = 0x30


def _i(value):
    return value if isinstance(value, int) else int(value, 16)


def build_team_bank(jp_arm9: bytes, mapping: dict, ev_extra: dict,
                    charmap: tc.Charmap | None = None) -> dict:
    source = special_team_attacks_from_arm9(jp_arm9)
    records = {_i(r["offset"]): r for r in source["records"]}
    translations = {}
    for entry in mapping["entries"]:
        key = _i(entry["offset"])
        if key in translations:
            raise ValueError(f"duplicate special TEAM mapping {key:#x}")
        translations[key] = entry
    if set(translations) != set(records):
        raise ValueError("special TEAM mapping must cover exactly the reachable source records")
    cm = charmap or tc.load_charmap()
    compiled = {}
    for off, record in records.items():
        entry = translations[off]
        if entry.get("passthrough") is True:
            if not record["ellipsis_only"] or "lines" in entry:
                raise ValueError(f"special TEAM {off:#x}: only pure ellipsis may pass through")
            compiled[off] = jp_arm9[off:_i(record["next_offset"])]
            continue
        lines = entry.get("lines")
        segments = record["text_segments"]
        if not isinstance(lines, list) or len(lines) != len(segments):
            raise ValueError(f"special TEAM {off:#x}: source page count differs")
        output = bytearray(bytes.fromhex(record["header_hex"]))
        cursor = _i(record["body_offset"])
        for line, segment in zip(lines, segments):
            if (not isinstance(line, str) or not line.strip()
                    or any(c in line for c in "\n\r\x00")
                    or "{" in line.replace("{01}", "")
                    or re.search(r"[\u3040-\u30ff\uff65-\uff9f]", line)):
                raise ValueError(f"special TEAM {off:#x}: invalid translated segment")
            raw = tc.encode(line, cm, surface="stage")
            if tc.rendered_width(raw, 12) > 240 or b"\x00" in raw:
                raise ValueError(f"special TEAM {off:#x}: unsafe/overwide translated segment")
            start = _i(segment["offset"])
            output += jp_arm9[cursor:start]
            output += raw
            cursor = start + segment["length"]
        output += jp_arm9[cursor:_i(record["next_offset"])]
        compiled[off] = bytes(output)

    if _i(ev_extra["ram_base"]) != TEAM_BANK_RAM:
        raise ValueError("EV fragment RAM base differs from special TEAM bank")
    bank = bytearray(TEAM_FIRST_CHAIN)
    occupied = set()
    placements = []
    for entry in ev_extra["entries"]:
        off = _i(entry["offset"])
        raw = bytes.fromhex(entry["payload_hex"])
        if raw != tc.encode(entry["text"], cm, surface="stage") + b"\0":
            raise ValueError("EV fragment text/encoded bytes differ")
        if not 0 < off < off + len(raw) <= TEAM_FIRST_CHAIN:
            raise ValueError("EV fragment outside its reserved bank prefix")
        span = set(range(off, off + len(raw)))
        if occupied & span:
            raise ValueError("EV fragments overlap")
        occupied |= span
        bank[off:off + len(raw)] = raw
        placements.append({"kind": "ev", "offset": off, "size": len(raw)})

    edits, chains = [], {}
    for combo in source["combinations"]:
        offsets = [_i(o) for o in combo["record_offsets"]]
        chain = b"".join(compiled[o] for o in offsets)
        if chain not in chains:
            bank += b"\0" * (-len(bank) % 4)
            chains[chain] = len(bank)
            placements.append({"kind": "team", "offset": len(bank), "size": len(chain),
                               "source_offsets": offsets, "combination": combo["index"]})
            bank += chain
        edits.append({"site": _i(combo["table_offset"]),
                      "old": _i(combo["text_pointer"]),
                      "new": TEAM_BANK_RAM + chains[chain]})
    bank += b"\0" * (-len(bank) % 4)
    if TEAM_BANK_RAM + len(bank) > 0x0212D770:
        raise ValueError("special TEAM bank leaves the retired atlas donor")
    return {"ram": TEAM_BANK_RAM, "bytes": bytes(bank), "edits": edits,
            "placements": placements, "records": len(records), "chains": len(chains)}

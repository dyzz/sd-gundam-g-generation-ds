#!/usr/bin/env python3
"""Re-encode the renderB name payloads (names, ID summaries, skill names) and
the description banks' ``zh_hex`` (the renderB encoding of their ``zh``).

utils/renderb_names.py lists the placement entries; each payload becomes
prefix + the renderB encoding of the name (data/font/idname_glyphs.json,
regenerate it first with build/generate_idname_glyphs.py) + NUL padding to
the old length, and the entry's ``text`` becomes the name.  Idempotent; run
build/refresh_manifest.py afterwards.

    python build/encode_renderb_names.py --jp <JP ROM> [--check]

The effect-bank records that outgrow their file are packed into the ledger's
``effect_bank_overflow`` block of pool A (utils/renderb_names.bank_overflow_layout);
that step reads the JP banks and tables from ``--jp``.  Last, the ledger takes
the lengths of the two compiled banks (ID-command names, system text).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import renderb_names as RN  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="report stale entries, write nothing")
    ap.add_argument("--jp", required=True, type=Path, help="JP ROM (effect-bank records)")
    args = ap.parse_args()
    data = REPO / "data"
    by_pool: dict[str, list[dict]] = {}
    for t in RN.targets(data):
        by_pool.setdefault(t["pool"], []).append(t)
    stale = 0
    for pool, recs in sorted(by_pool.items()):
        path = data / f"zh/placements/{pool}.json"
        doc = json.loads(path.read_text())
        changed = 0
        for r in recs:
            e = doc["entries"][r["index"]]
            new = RN.payload(e["payload_hex"], r, data)
            if new != e["payload_hex"] or e["text"] != r["text"]:
                changed += 1
                e["payload_hex"] = new
                e["text"] = r["text"]
        stale += changed
        print(f"{pool}: {len(recs)} renderB names, {changed} re-encoded")
        if changed and not args.check:
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    # hangar captions: packed into the ledger's pool A block (the build re-aims
    # the caption table at them)
    path = data / f"zh/placements/{RN.CAPTION_POOL}.json"
    doc = json.loads(path.read_text())
    want = RN.caption_layout(data)
    have = [e for e in doc["entries"] if str(e.get("source", "")).startswith(RN.CAPTION_SOURCE + "#")]
    lo, reserved = RN.caption_block(data)
    size = max(int(doc["size"], 16), (lo + reserved + 3) & ~3)
    changed = have != want or int(doc["size"], 16) != size
    print(f"{RN.CAPTION_POOL}: {len(want)} hangar captions, "
          f"{sum(len(e['payload_hex']) // 2 for e in want)} B of {reserved}"
          + (", re-packed" if changed else ""))
    if changed:
        stale += 1
        if not args.check:
            keep = [e for e in doc["entries"] if e not in have]
            doc["entries"] = sorted(keep + want, key=lambda e: int(e["offset"], 16))
            doc["size"] = "0x%X" % size
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    # description banks: zh_hex is the renderB encoding of zh
    for name, stem in sorted(RN.BANK_FILES.items()):
        path = data / f"zh/files/battle/{stem}.json"
        raw = path.read_text()
        doc = json.loads(raw)
        changed = 0
        for rec in doc["edits"]:
            if "zh_hex" not in rec:
                continue
            # a record may outgrow its JP run: the build repacks the bank
            # (utils/data_files.bank_layout) and fails if the file overflows
            new = RN.encode_bank(rec["zh"], data)
            if new.hex() != rec["zh_hex"]:
                changed += 1
                rec["zh_hex"] = new.hex()
        stale += changed
        print(f"{name}: {len(doc['edits'])} description records, {changed} re-encoded")
        if changed and not args.check:
            indent = 1 if raw.startswith('{\n "') else 2
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + "\n")
    # effect-bank overflow: records that outgrow their file go to pool A (the
    # build aims both arm9 table copies at them); needs the zh_hex above
    from utils.extract.gamerom import GameROM
    jp_rom = GameROM(args.jp)
    path = data / f"zh/placements/{RN.CAPTION_POOL}.json"
    doc = json.loads(path.read_text())
    want = RN.bank_overflow_layout(jp_rom.file, jp_rom.arm9, data)
    have = [e for _n, e in RN.bank_overflow_entries(data)]
    lo, reserved = RN.bank_overflow_block(data)
    used = max([int(e["offset"], 16) + len(e["payload_hex"]) // 2 for e in want], default=lo)
    size = max(int(doc["size"], 16), ((used + 3) & ~3) + 4)     # + the zero end word
    changed = have != want or int(doc["size"], 16) != size
    print(f"{RN.CAPTION_POOL}: {len(want)} effect-bank overflow records, {used - lo} B of {reserved}"
          + (", re-packed" if changed else ""))
    if changed:
        stale += 1
        if not args.check:
            keep = [e for e in doc["entries"] if e not in have]
            doc["entries"] = sorted(keep + want, key=lambda e: int(e["offset"], 16))
            doc["size"] = "0x%X" % size
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    # hangar part names: all 40 in the ledger's pool A block (the build aims
    # table 0x16B474 at them; the spares carry their JP bytes)
    doc = json.loads(path.read_text())
    want = RN.name_layout(jp_rom.file("b6e.bin"), data)
    have = [e for _n, e in RN.name_entries(data)]
    lo, reserved = RN.name_block(data)
    size = max(int(doc["size"], 16), (lo + reserved + 3) & ~3)
    changed = have != want or int(doc["size"], 16) != size
    print(f"{RN.CAPTION_POOL}: {len(want)} hangar part names, "
          f"{sum(len(e['payload_hex']) // 2 for e in want)} B of {reserved}"
          + (", re-packed" if changed else ""))
    if changed:
        stale += 1
        if not args.check:
            keep = [e for e in doc["entries"] if e not in have]
            doc["entries"] = sorted(keep + want, key=lambda e: int(e["offset"], 16))
            doc["size"] = "0x%X" % size
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    # the compiled banks in the retired atlas: the ledger records their length
    from utils import idcmd_names, system_text, text_codec
    path = data / "zh/placements/relocation_ledger.json"
    doc = json.loads(path.read_text())
    arm9 = bytes(jp_rom.arm9)
    for pool, bank in (
            (idcmd_names.BANK_POOL, idcmd_names.build_bank(arm9, json.loads((data / "zh/characters.json").read_text()), data)),
            (system_text.BANK_POOL, system_text.build_bank(arm9, json.loads((data / "zh/system_text.json").read_text()),
                                                           text_codec.Charmap(data / "charmap.json")))):
        row = next(a for a in doc["allocations"] if a.get("pool") == pool)
        size = len(bank["bytes"])
        print(f"{pool}: {size} B" + (f", the ledger had {row['bytes']}" if row["bytes"] != size else ""))
        if row["bytes"] != size:
            stale += 1
            row["bytes"] = row["reserved"] = size
    if stale and not args.check:
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    return 1 if (args.check and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())

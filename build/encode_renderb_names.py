#!/usr/bin/env python3
"""Re-encode the renderB name payloads (names, ID summaries, skill names) and
the description banks' ``zh_hex`` (the renderB encoding of their ``zh``).

utils/renderb_names.py lists the placement entries; each payload becomes
prefix + the renderB encoding of the name (data/font/idname_glyphs.json,
regenerate it first with build/generate_idname_glyphs.py) + NUL padding to
the old length, and the entry's ``text`` becomes the name.  Idempotent; run
build/refresh_manifest.py afterwards.

    python build/encode_renderb_names.py [--check]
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
    return 1 if (args.check and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())

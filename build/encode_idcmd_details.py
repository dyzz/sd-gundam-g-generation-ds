#!/usr/bin/env python3
"""Pack the ID-command effect details from their text source.

Reads ``data/zh/idcmd_details.json`` (utils/idcmd_details.py), encodes every
record on the stage surface and writes the packed bytes into the placements
``idcmd_detail_pool`` (original pool) and ``idcmd_detail_overflow`` (hole A of
the retired JP atlas), and the per-didx offsets into ``characters.json``
``detail_offsets``.  Idempotent; run build/refresh_manifest.py afterwards.

    python build/encode_idcmd_details.py [--check]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import idcmd_details as D  # noqa: E402

OVERFLOW_ABOUT = (
    "ID-command effect-detail overflow pool: records that no longer fit the original "
    "pool (idcmd_detail_pool.json), packed by build/encode_idcmd_details.py from "
    "data/zh/idcmd_details.json and reached through the detail offset table "
    "(characters.json detail_offsets). Hole A of the retired original 12x12 atlas "
    "(file 0x11B0A0..0x11C1FC, after the renderB extension tier), ledger pool "
    "retired_atlas_idcmd_details. Surface: stage (mode1 detail panel).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="report drift, write nothing")
    args = ap.parse_args()
    data = REPO / "data"
    packed = D.pack(data)
    docs = {}

    prim = json.loads((data / D.PRIMARY_REL).read_text())
    base = int(prim["file_offset"], 16)
    prim["entries"] = [{
        "offset": hex(D.PRIMARY[0] - base).upper().replace("X", "x"),
        "text": "(packed detail records, 00 00-terminated; source data/zh/idcmd_details.json, "
                "per-record map = data/zh/characters.json detail_offsets)",
        "payload_hex": packed["primary"].hex()}]
    docs[D.PRIMARY_REL] = prim

    over = {"_about": OVERFLOW_ABOUT, "file_offset": hex(D.OVERFLOW[0]).upper().replace("X", "x"),
            "end": hex(D.OVERFLOW[1]).upper().replace("X", "x"), "entries": []}
    if packed["overflow"]:
        over["entries"].append({
            "offset": "0x0",
            "text": "(packed overflow detail records; source data/zh/idcmd_details.json)",
            "payload_hex": packed["overflow"].hex()})
    docs[D.OVERFLOW_REL] = over

    chars = json.loads((data / "zh/characters.json").read_text())
    chars["detail_offsets"] = [{"didx": k, "offset": hex(v).upper().replace("X", "x")}
                               for k, v in sorted(packed["offsets"].items())]
    docs["zh/characters.json"] = chars

    stale = []
    for rel, doc in docs.items():
        path = data / rel
        text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
        if not path.exists() or path.read_text() != text:
            stale.append(rel)
            if not args.check:
                path.write_text(text)
    print(f"{len(packed['offsets'])} details: primary {len(packed['primary'])} B "
          f"(of {D.PRIMARY[1] - D.PRIMARY[0]}), overflow {len(packed['overflow'])} B "
          f"(of {D.OVERFLOW[1] - D.OVERFLOW[0]}); "
          + ("stale: " + ", ".join(stale) if stale else "up to date"))
    return 1 if (args.check and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())

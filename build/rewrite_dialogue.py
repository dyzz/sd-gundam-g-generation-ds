#!/usr/bin/env python3
"""Rewrite Simplified stage dialogue lines without the old byte budget.

    python build/rewrite_dialogue.py check "提坦斯的覆灭虽在意料之外、{00}但这样一来门就要开了……"
    python build/rewrite_dialogue.py apply rewrites.json --jp JP.nds [--dry-run]

``rewrites.json`` is a list of ``{"stage": "_STG21A", "offset": "0x3daf", "text": …}``:
``text`` is the new text of the record's last dialogue block (after its last ぁ), with
``{00}`` row breaks.  A block is one box: at most two rows of 18 codes (an entry may set
``"rows"`` for a staff-credit card, whose name sits under a blank row: three).

``apply`` encodes each line the way the Traditional builder does
(``build/zh_hant/build_rom.reencode_dialogue``): unchanged characters keep their tokens,
the changed runs take their 2-byte cells.  A record that no longer fits grows (the stage
builder relocates every pointer after it, docs/STAGE_FORMAT.md §4): by the bytes it needs,
or by whole words in front of a 4-byte-aligned header table.  The file's ``built_size``
takes the growth, up to the 0x13400 cap.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "zh_hant"))

from utils import text_codec as T  # noqa: E402

STAGES = REPO / "data" / "zh" / "stages"
ROW_CODES = 18
ROWS = 2


def charmap():
    return T.Charmap(REPO / "data" / "charmap.json")


def problems(text: str, cm, rows_max: int = ROWS) -> list[str]:
    """What keeps ``text`` from being one dialogue box: a character without a cell, an
    escape other than {00}/{01}, more than two rows, a row over 18 codes."""
    from build_rom import encode_hanzi_two_byte, pieces_of
    out = []
    pieces = pieces_of(text)
    for p in pieces:
        if p.startswith("{") and p not in ("{00}", "{01}"):
            out.append(f"escape {p}")
        elif not p.startswith("{") and encode_hanzi_two_byte(p, cm) is None:
            out.append(f"no glyph: {p}")
    rows = "".join(pieces).split("{00}")
    if len(rows) > rows_max:
        out.append(f"{len(rows)} rows (a box holds {rows_max})")
    for k, r in enumerate(rows):
        n = len(pieces_of(r))
        if n > ROW_CODES:
            out.append(f"row {k + 1}: {n} codes (> {ROW_CODES})")
    if text.endswith("{00}") or text.startswith("{00}"):
        out.append("leading/trailing {00}")
    return out


def cmd_check(args) -> int:
    cm = charmap()
    bad = 0
    for text in args.text:
        p = problems(text, cm)
        print(("OK  " if not p else "BAD ") + text + ("" if not p else "  <- " + "; ".join(p)))
        bad += bool(p)
    return 1 if bad else 0


def cmd_apply(args) -> int:
    from build_rom import STG_CAP, reencode_dialogue, stage_tables
    tables = stage_tables(args.jp)
    cm = charmap()
    todo = json.loads(Path(args.file).read_text(encoding="utf-8"))
    by_stage: dict[str, list[dict]] = {}
    for r in todo:
        by_stage.setdefault(r["stage"].lstrip("_"), []).append(r)
    failed, done, grown_all = [], 0, 0
    for stage, rows in sorted(by_stage.items()):
        path = STAGES / f"_{stage}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        edits = {int(e["jp_offset"], 16): e for e in doc["edits"]}
        room = [STG_CAP - doc["built_size"], 0, 4]
        for r in rows:
            e = edits.get(int(r["offset"], 16))
            where = f"_{stage}@{r['offset']}"
            if e is None or e.get("kind") != "dialogue":
                failed.append(f"{where}: no dialogue edit")
                continue
            p = problems(r["text"], cm, r.get("rows", ROWS))
            if p:
                failed.append(f"{where}: " + "; ".join(p))
                continue
            room[2] = 4 if int(r["offset"], 16) < tables.get(path.stem, 1 << 30) else 1
            old = e["zh_text"]
            lead = old.rsplit("ぁ", 1)[0] + "ぁ" if "ぁ" in old else ""
            got = reencode_dialogue(bytes.fromhex(e["zh_hex"]), old, lead + r["text"], cm, cm,
                                    rewrap=False, room=room)
            if got is None:
                failed.append(f"{where}: could not encode (room {room[0]} B)")
                continue
            new, text = got
            e["zh_text"] = text
            e["zh_hex"] = new.hex().upper() if any(c in "ABCDEF" for c in e["zh_hex"]) else new.hex()
            done += 1
        if room[1]:
            doc["built_size"] += room[1]
            grown_all += room[1]
        if not args.dry_run:
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{done} lines rewritten, stage files grew {grown_all} B"
          + (" (dry run)" if args.dry_run else ""))
    for f in failed:
        print("  FAIL", f)
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("text", nargs="+")
    c.set_defaults(func=cmd_check)
    a = sub.add_parser("apply")
    a.add_argument("file")
    a.add_argument("--jp", required=True, help="the Japanese ROM (stage header tables)")
    a.add_argument("--dry-run", action="store_true")
    a.set_defaults(func=cmd_apply)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

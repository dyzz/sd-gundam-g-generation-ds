#!/usr/bin/env python3
"""Rewrite battle barks and cut-in quotes without the old byte budget.

    python build/rewrite_lines.py check "看我的吧！{00}。这一击就决定胜负！" ...
    python build/rewrite_lines.py apply rewrites.json [--dry-run]

Both banks are built from their zh text and may grow: a bark edit longer than its JP
``size`` grows its record (``utils/data_files.bark_layout`` moves the records after it
and rewrites the offset table), and the cut-in bank is rebuilt whole with its offset
table (``_build_cutin_groups``).

Line grammar (docs/TEXT_SYSTEM.md §5): ``{00}。`` (00 03) breaks a row, ``{00}{02}``
starts the next page, and a page holds at most two rows of 18 codes.  Any other escape
of the old text (a bark's weapon-name insert ``{00}{04}``, a ``{01}`` blank) must stay.

``rewrites.json`` is a list of entries, each one of:
    {"kind": "bark",  "file": "0", "offsets": ["0x114", ...], "text": ...}
    {"kind": "cutin", "groups": [12, 57], "text": ...}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import text_codec as T  # noqa: E402

BARKS = REPO / "data/zh/files/barks"
CUTINS = REPO / "data/zh/files/battle/cutin_quotes.json"
ROW_CODES = 18
ESC = re.compile(r"\{[^}]*\}")


def pages(text: str) -> list[list[str]]:
    return [p.split("{00}。") for p in text.split("{00}{02}")]


def escapes(text: str) -> Counter:
    t = text.replace("{00}{02}", "").replace("{00}。", "")
    return Counter(ESC.findall(t))


def problems(text: str, old: str | None = None) -> list[str]:
    out = []
    try:
        T.encode(text, allow_low15=True, surface="stage")
    except (ValueError, KeyError) as e:
        bad = []
        for ch in set(ESC.sub("", text)):
            try:
                T.encode(ch, allow_low15=True, surface="stage")
            except (ValueError, KeyError):
                bad.append(ch)
        out.append("no glyph: " + "".join(sorted(bad)) if bad else f"encode: {e}")
    for k, rows in enumerate(pages(text)):
        if len(rows) > 2:
            out.append(f"page {k + 1}: {len(rows)} rows (a page holds 2)")
        for j, r in enumerate(rows):
            try:
                n = len(list(T.iter_tokens(T.encode(r, allow_low15=True, surface="stage"))))
            except (ValueError, KeyError):
                continue
            if n > ROW_CODES:
                out.append(f"page {k + 1} row {j + 1}: {n} codes (> {ROW_CODES})")
    if old is not None and escapes(text) != escapes(old):
        out.append(f"escapes changed: {dict(escapes(old))} -> {dict(escapes(text))}")
    return out


def cmd_check(args) -> int:
    bad = 0
    for text in args.text:
        p = problems(text)
        print(("OK  " if not p else "BAD ") + text + ("" if not p else "  <- " + "; ".join(p)))
        bad += bool(p)
    return 1 if bad else 0


def cmd_apply(args) -> int:
    todo = json.loads(Path(args.file).read_text(encoding="utf-8"))
    failed, done = [], Counter()
    barks: dict[str, dict] = {}
    cut = json.loads(CUTINS.read_text(encoding="utf-8"))
    groups = {g["group"]: g for g in cut["groups"]}
    for r in todo:
        if r["kind"] == "bark":
            doc = barks.setdefault(r["file"], json.loads((BARKS / f"{r['file']}.json").read_text(encoding="utf-8")))
            edits = {int(e["offset"], 16): e for e in doc["edits"]}
            for o in r["offsets"]:
                e = edits.get(int(o, 16))
                where = f"bark {r['file']}@{o}"
                if e is None:
                    failed.append(f"{where}: no edit")
                    continue
                p = problems(r["text"], e["zh"])
                if p:
                    failed.append(f"{where}: " + "; ".join(p))
                    continue
                e["zh"] = r["text"]
                done["bark"] += 1
        elif r["kind"] == "cutin":
            for k in r["groups"]:
                g = groups.get(k)
                where = f"cutin #{k}"
                if g is None:
                    failed.append(f"{where}: no group")
                    continue
                p = problems(r["text"], g["zh"])
                if p:
                    failed.append(f"{where}: " + "; ".join(p))
                    continue
                g["zh"] = r["text"]
                g["zh_hex"] = T.encode(r["text"], allow_low15=True, surface="stage").hex()
                done["cutin"] += 1
    if not args.dry_run:
        for name, doc in barks.items():
            (BARKS / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                                                encoding="utf-8")
        CUTINS.write_text(json.dumps(cut, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"rewritten: {dict(done)}" + (" (dry run)" if args.dry_run else ""))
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
    a.add_argument("--dry-run", action="store_true")
    a.set_defaults(func=cmd_apply)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

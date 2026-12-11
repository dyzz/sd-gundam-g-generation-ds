#!/usr/bin/env python3
"""Check that the Taiwan corpus (data/zh-hant/) follows the Simplified text (data/zh/).

Per string (utils/zh_hant.py):
    missing   a Simplified string with no Taiwan entry
    stale     the Simplified string changed since its Taiwan entry was written: follow the
              change by hand, then set the entry's zh_hans_sha256 (an untouched ``draft`` may
              instead be redrafted with build/zh_hant/draft.py)
    orphan    a Taiwan entry or file the Simplified text no longer has
    bad       an entry with no text or an unknown status

    python build/zh_hant/sync.py [--check] [--list]
--check exits 1 when anything is missing, stale, orphaned or bad.  No third-party modules.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true", help="print every finding")
    args = ap.parse_args()
    rep = Z.check()
    status = Counter()
    for rel in Z.sources():
        for e in Z.load_corpus(rel)["entries"]:
            status[e.get("status")] += 1
    print("entries:", dict(status), "| " + ", ".join(f"{k} {len(v)}" for k, v in rep.items()))
    if args.list:
        for k, v in rep.items():
            for x in v:
                print(f"  {k}: {x}")
    return 1 if args.check and any(rep.values()) else 0


if __name__ == "__main__":
    sys.exit(main())

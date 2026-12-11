#!/usr/bin/env python3
"""Read-only review report for the Taiwan corpus (data/zh-hant/).  Writes nothing in data/.

Sections (each lists file:key and the text):
* simplified  — a character s2tw converts that the owner's Taiwan text never uses
                (_tables/traditional_ok.json lists the ones it does: 伙 of 傢伙, 准 of 准將 …);
* structure   — the escapes and line breaks ({00}·, {01}, " / ") differ from the Simplified string;
* names       — a Simplified name of _tables/names.json left as its plain conversion where the
                Japanese has the name;
* review      — every occurrence of a _tables/terms.json ``review`` word, for a hand decision;
* confusions  — known wrong picks (Super Robot Wars Z's audit list and this game's).

    python build/zh_hant/audit.py [--out report.md]      (needs opencc for the first section)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402

BREAK = re.compile(r"\{[^{}]*\}·?| / ")
CONFUSIONS = {"幹涉": "干涉", "乾涉": "干涉", "幹擾": "干擾", "乾擾": "干擾", "乾脆": None,
              "恢複": "恢復", "迫不急待": "迫不及待", "迴來": "回來", "迴歸": "回歸", "髮射": "發射",
              "髮揮": "發揮", "製裁": "制裁", "隻是": "只是", "隻有": "只有", "隻要": "只要"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    try:
        import opencc
        cc = opencc.OpenCC("s2tw")
    except ImportError:
        cc = None
    terms = json.loads((Z.TABLES / "terms.json").read_text(encoding="utf-8"))
    names = json.loads((Z.TABLES / "names.json").read_text(encoding="utf-8"))["rows"]
    ok = set(json.loads((Z.TABLES / "traditional_ok.json").read_text(encoding="utf-8"))["chars"])
    found: dict[str, list[str]] = defaultdict(list)
    for rel in Z.sources():
        simp = dict(Z.walk(json.loads((Z.ZH / rel).read_text(encoding="utf-8"))))
        jp = Z.japanese_index(rel)
        for e in Z.load_corpus(rel)["entries"]:
            s, t = simp.get(e["key"]), e["text"]
            if s is None or Z.KANA.search(s):
                continue
            where = f"{rel}:{e['key']}"
            if cc is not None:
                left = "".join(sorted({ch for ch in t if Z.HAN.match(ch) and ch not in ok
                                       and cc.convert(ch) != ch}))
                if left:
                    found["simplified"].append(f"{where} [{left}] {t}")
            if BREAK.findall(s) != BREAK.findall(t):
                found["structure"].append(f"{where}\n    zh: {s}\n    tw: {t}")
            for w in terms["review"]:
                if w in t:
                    found["review " + w].append(f"{where} {t}")
            for bad, good in CONFUSIONS.items():
                if bad in t and good:
                    found["confusions"].append(f"{where} {bad}→{good}: {t}")
            j = jp.get(e["key"])
            if j:
                plain_t = BREAK.sub("", t)
                for r in names:
                    if r["zh_hant"] in plain_t:
                        continue
                    conv = cc.convert(r["zh_hans"]) if cc else None
                    if conv and conv in plain_t and any(x and x.replace("・", "") in j.replace("・", "")
                                                        for x in r["ja"]):
                        found["names"].append(f"{where} {conv}→{r['zh_hant']}: {t}")
    lines = []
    for k in sorted(found):
        lines.append(f"## {k} ({len(found[k])})\n")
        lines += [f"- {x}" for x in found[k]] + [""]
    report = "\n".join(lines)
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    print({k: len(v) for k, v in sorted(found.items())})
    return 0


if __name__ == "__main__":
    sys.exit(main())

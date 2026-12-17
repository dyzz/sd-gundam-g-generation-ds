#!/usr/bin/env python3
"""Write data/zh-hant-hk/_tables/terms.json: the Hong Kong wording rules for the drafted Hong Kong
text (build/zh_hant/draft.py with ZH_HANT_REGION=hk), from the Taiwan rules
(data/zh-hant/_tables/terms.json) and Super Robot Wars Z's regional vocabulary
(srwz-zh config/zh-hant/regional-terms.json: Simplified, Taiwan and Hong Kong form of each word).

* A Taiwan rule whose new text carries a Taiwan word of Z's table, written where the old text has
  that word's plain Traditional form, takes Z's Hong Kong word instead (開發項目 -> 開發計劃); a
  rule that then changes nothing is dropped (高達 -> 鋼彈, 數據 -> 資料, 激光 -> 雷射 …).  The other
  Taiwan rules (one-to-many fixes, owner rulings, erhua) stay.
* A word of Z's table that the Taiwan text keeps in its plain form but Hong Kong writes otherwise
  (機器人 -> 機械人, 新人類 -> 新類型人) becomes a rule, unless Z bounds it to one sense
  (its note says "only" or "stays"): those are listed under ``review``.

    python build/zh_hant/make_terms_hk.py [--srwz ../Super-Robot-Wars-Z/srwz-zh]
(needs opencc)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402
from hong_kong import OWN  # noqa: E402


def main() -> int:
    import opencc
    cc = opencc.OpenCC("s2tw")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--srwz", type=Path, default=REPO.parent / "Super-Robot-Wars-Z/srwz-zh")
    args = ap.parse_args()
    tw = json.loads((Z.CORPORA["tw"] / "_tables/terms.json").read_text(encoding="utf-8"))
    zt = json.loads((args.srwz / "config/zh-hant/regional-terms.json").read_text(encoding="utf-8"))["rules"]
    for r in zt:
        r["tc"] = cc.convert(r["sc"])     # the plain form here (Z's own "tc" is its bootstrap's)
    corpus = "\n".join(cc.convert(t) for rel in Z.sources()
                       for _, t in Z.walk(json.loads((Z.ZH / rel).read_text(encoding="utf-8"))))

    rules, dropped = [], []
    for r in tw["rules"]:
        new = r["new"]
        for z in zt:
            if z["tw"] != z["hk"] and z["tw"] in new and z["tc"] in r["old"]:
                new = new.replace(z["tw"], z["hk"])
        for a, b in OWN + [("腦波傳導", "精神感應")]:
            new = new.replace(a, b)
        if new == r["old"]:
            dropped.append(r["old"])
            continue
        rules.append({**r, "new": new} if new != r["new"] else r)
    covered = {r["old"] for r in tw["rules"]}
    review = []
    for z in zt:
        if z["hk"] == z["tc"] or z["tc"] in covered or z["tc"] not in corpus:
            continue
        note = z.get("note", "")
        row = {"old": z["tc"], "new": z["hk"], "why": f"Z regional-terms {z['group']} ({z['sc']})"}
        if "only" in note or "stays" in note:
            review.append({**row, "note": note})
        else:
            rules.append(row)
    rules.sort(key=lambda r: -len(r["old"]))
    doc = {"_about": ("Hong Kong wording for the drafted Hong Kong text (build/zh_hant/draft.py, ZH_HANT_REGION=hk), "
                      "applied after OpenCC s2tw to every string except held names, before the Hong Kong "
                      "character forms (hk_characters.json). Written by build/zh_hant/make_terms_hk.py from the "
                      "Taiwan rules and Super Robot Wars Z's regional vocabulary; see that tool."),
           "rules": rules, "dropped_taiwan_rules": dropped,
           "review": tw.get("review", []), "review_senses": review}
    out = Z.CORPORA["hk"] / "_tables/terms.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rules)} rules, {len(dropped)} Taiwan rules dropped: {''.join(d + ' ' for d in dropped)}")
    print("added:", [(r["old"], r["new"]) for r in rules if r.get("why", "").startswith("Z regional")])
    print("review:", [(r["old"], r["new"]) for r in review])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

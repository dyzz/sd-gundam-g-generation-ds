#!/usr/bin/env python3
"""Write <corpus>/_tables/names.json: the Taiwan (data/zh-hant) or, with ZH_HANT_REGION=hk, the
Hong Kong (data/zh-hant-hk) form of every name the patch shares with the owner's other translations.

Hong Kong takes the text master's Taiwan name in its Hong Kong form (build/zh_hant/hong_kong.py,
run it first); a name the master lacks comes from Z's Hong Kong sources (corpus/zh-hant-hk,
glossary-zh-hant-hk, regional-names ``hk.to``).

Taiwan: a name the text master has (sdgundam-recomp content/locales/zh-Hant, docs/TEXT_MASTER.md)
takes its form there. Any other name takes the form of a project whose *Simplified* form is the
patch's own (the 2026-12-11 ruling: names follow Super Robot Wars Z and Marchwind 64, Z first):

1. Z's corpus entry for the same Japanese (corpus/zh and corpus/zh-hant, keyed by the SHA-256 of the
   Japanese), then Z's settled regional name table (config/zh-hant/regional-names.json, ``tw.to``)
   and glossaries;
2. Marchwind 64's term tables (content/locales/terms/zh-Hans.json / zh-Hant.json).

Rows:
* ``name``: a pilot, unit or weapon name of the patch (data/zh characters.json / units.json);
* ``part``: one part of such a full name (卡缪 of 卡缪·维丹), where every full name agrees;
* ``stem``: a reference name inside a longer patch name whose Japanese contains the reference's
  Japanese (卡碧尼 in 量产型卡碧尼: 量産型キュベレイ);
* ``term``: another row of Z's regional name table (an organisation, place, system term …) whose
  Simplified form occurs in the patch's text.
Only rows whose Taiwan form differs from the plain character conversion are written.  Each row
keeps its Japanese, which build/zh_hant/draft.py uses to check a short name or a term against the
line it would replace in.

    python build/zh_hant/make_names.py [--srw64 ../srw64] [--srwz ../Super-Robot-Wars-Z/srwz-zh]
(needs opencc)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import text_master as M, zh_hant as Z  # noqa: E402

TAIWAN = {"高達": "鋼彈"} if Z.REGION == "tw" else {}
SUB = {"tw": "zh-hant", "hk": "zh-hant-hk"}[Z.REGION]          # Z's corpus / glossary suffix
HK_CHARS = (json.loads((Z.CORPORA["hk"] / "_tables/hk_characters.json").read_text(encoding="utf-8"))["map"]
            if Z.REGION == "hk" else {})
# owner 2026-12-11: keep the short forms the Simplified edition uses (its name rows are sized
# for them): PLANT stays PLANT, 机炮 is 機砲, also inside longer names
SHORT = {"P.L.A.N.T.": "PLANT", "機關加農砲": "機砲"}
EXTRA = [("莱因福德", "萊因弗多", ["ラインフォード"], "part of srwz-regional people/guin-sard-lineford")]           # Z config/zh-hant/regional-terms.json, franchise


def nfkc(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"[\s　]", "", s.replace("･", "・").replace("·", "・"))


def s2tw(s: str) -> str:
    import opencc
    global _cc
    try:
        _cc
    except NameError:
        _cc = opencc.OpenCC("s2tw")
    out = _cc.convert(s)
    for a, b in TAIWAN.items():
        out = out.replace(a, b)
    return out.translate(str.maketrans(HK_CHARS)) if HK_CHARS else out


def entries(doc):
    if isinstance(doc, dict):
        if isinstance(doc.get("entries"), list):
            yield from (e for e in doc["entries"] if isinstance(e, dict))
        for k, v in doc.items():
            if k != "entries" and isinstance(v, (dict, list)):
                yield from entries(v)
    elif isinstance(doc, list):
        for v in doc:
            yield from entries(v)


class Refs:
    def __init__(self, srw64: Path, srwz: Path):
        self.master = M.Master("zh-Hant")
        self.from_taiwan = None
        self.words = json.loads((srwz / "config/zh-hant/regional-terms.json").read_text(encoding="utf-8"))["rules"]
        self.hashed = {"zh": {}, "zh-hant": {}}
        for sub, d in (("zh", "zh"), ("zh-hant", SUB)):
            for f in sorted((srwz / "corpus" / d).rglob("*.json")):
                try:
                    doc = json.loads(f.read_text(encoding="utf-8"))
                except ValueError:
                    continue
                for e in entries(doc):
                    if isinstance(e.get("translation"), str) and e.get("source_text_sha256"):
                        self.hashed[sub].setdefault(e["source_text_sha256"], e["translation"])
        self.gloss = {"zh": {}, "zh-hant": {}}
        for sub, d in (("zh", "glossary"), ("zh-hant", f"glossary-{SUB}")):
            for f in sorted((srwz / "corpus" / d).glob("*.json")):
                for t in json.loads(f.read_text(encoding="utf-8")).get("terms", []):
                    for src in t.get("source_terms", []):
                        self.gloss[sub].setdefault((t.get("id"), nfkc(src)), t["translation"])
        self.regional = json.loads((srwz / "config/zh-hant/regional-names.json").read_text(encoding="utf-8"))["names"]
        for r in self.regional:                     # the region's form as "to"
            r["to"] = r[Z.REGION]["to"]
        # Taiwan -> Hong Kong name pairs, for names only Marchwind 64 (Taiwan only) gives
        self.tw_hk = sorted({(r["tw"]["to"], r["hk"]["to"]) for r in self.regional
                             if r["tw"]["to"] != r["hk"]["to"] and len(r["tw"]["to"]) >= 2
                             and "/speaker-" not in r["id"]}, key=lambda p: -len(p[0]))
        self.m64 = {}
        for loc in ("zh-Hans", "zh-Hant"):
            secs = json.loads((srw64 / f"content/locales/terms/{loc}.json").read_text(encoding="utf-8"))["sections"]
            d = self.m64.setdefault(loc, {})
            for sec in ("units", "pilots", "pilot_full_names", "character_list", "weapons", "default_names"):
                for k, v in secs.get(sec, {}).items():
                    if isinstance(v, str):
                        d.setdefault(nfkc(k), v.strip())
        self.by_ja: dict[str, list[tuple[str, str, str]]] = {}     # ja -> [(sc, tw, source)]
        for r in self.regional:
            for ja in r.get("ja", []):
                self.by_ja.setdefault(nfkc(ja), []).append((r["sc"], r["to"], "srwz-regional"))
        for (tid, ja), sc in self.gloss["zh"].items():
            tw = self.gloss["zh-hant"].get((tid, ja))
            if tw:
                self.by_ja.setdefault(ja, []).append((sc, tw, "srwz-glossary"))
        for ja, sc in self.m64["zh-Hans"].items():
            tw = self.m64["zh-Hant"].get(ja)
            if tw:
                self.by_ja.setdefault(ja, []).append(
                    (sc, self.hong_kong(tw), "srw64 (Taiwan form, Hong Kong derived)")
                    if Z.REGION == "hk" else (sc, tw, "srw64"))

    def hong_kong(self, tw: str) -> str:
        """A Taiwan name in Hong Kong form: Z's name pairs (鋼彈 -> 高達, 薩克 -> 渣古 …), then
        Z's Hong Kong character forms."""
        out, held = tw, []
        for a, b in self.tw_hk:
            if a in out:
                held.append(b)
                out = out.replace(a, chr(0xF0000 + len(held) - 1))
        out = out.translate(str.maketrans(HK_CHARS))
        return re.sub("[\U000F0000-\U000FFFFD]", lambda m: held[ord(m.group()) - 0xF0000], out)

    def settled(self, ja: str) -> str | None:
        """the text master's (Taiwan) name for ``ja``"""
        if ja == "欠番":     # a spare record keeps the NDS's own name
            return None
        got = [self.master.get(d, ja) for d in ("pilot", "unit", "weapon", "part", "term")]
        return next((M.to_nds(t).replace(" ", "") for t in got if t), None)

    def corpus_name(self, ja: str, zh: str) -> str | None:
        """the region's form of a string Z's corpus writes ``zh`` in Simplified"""
        for cand in dict.fromkeys((ja, unicodedata.normalize("NFKC", ja), ja.replace("・", "･"))):
            h = hashlib.sha256(cand.encode("utf-8")).hexdigest()
            if self.hashed["zh"].get(h) == zh and self.hashed["zh-hant"].get(h):
                return self.hashed["zh-hant"][h]
        return None

    def taiwan(self, ja: str, zh: str) -> tuple[str, str] | None:
        """(the region's form, source) of the text master, else of a reference that writes ``ja`` as
        ``zh`` in Simplified."""
        if own := self.settled(ja):
            return (own, "text master") if Z.REGION == "tw" else (self.from_taiwan.convert(own, ja), "text master, Hong Kong form")
        if got := self.corpus_name(ja, zh):
            return got, "srwz"
        for sc, tw, src in self.by_ja.get(nfkc(ja), []):
            if sc == zh:
                return tw, src
        return None


def patch_names() -> list[tuple[str, str, str]]:
    """(kind, Japanese, Simplified) of every pilot, unit and weapon name."""
    out = []
    for rel, kind in (("characters.json", "person"), ("units.json", "unit")):
        jp = Z.japanese_index(Path(rel))
        for key, zh in Z.walk(json.loads((Z.ZH / rel).read_text(encoding="utf-8"))):
            if key in jp and not key.endswith("].ids") and ".ids[" not in key:
                out.append(("weapon" if ".weapons[" in key else kind, jp[key], zh))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--srw64", type=Path, default=REPO.parent / "srw64")
    ap.add_argument("--srwz", type=Path, default=REPO.parent / "Super-Robot-Wars-Z/srwz-zh")
    args = ap.parse_args()
    refs = Refs(args.srw64, args.srwz)
    if Z.REGION == "hk":
        from hong_kong import HongKong
        refs.from_taiwan = HongKong()

    rows: dict[str, dict] = {}

    def add(kind, zh, tw, ja, source):
        if tw == s2tw(zh) or zh in rows:
            return
        rows[zh] = {"zh_hans": zh, "zh_hant": tw, "ja": sorted(set(ja)), "kind": kind, "source": source}

    names = sorted(set(patch_names()), key=lambda r: (r[0], r[2]))
    full: dict[str, tuple[str, list[str]]] = {}
    for kind, ja, zh in names:
        hit = refs.taiwan(ja, zh)
        if hit:
            full[zh] = (hit[0], [ja])
            add("name", zh, hit[0], [ja], hit[1])
    # parts of full names, where every full name agrees
    parts: dict[str, set[str]] = {}
    pja: dict[str, set[str]] = {}
    for zh, (tw, jas) in full.items():
        a, b = re.split(r"[·・]", zh), re.split(r"[·・]", tw)
        js = re.split(r"[・·]", nfkc(jas[0]))
        if len(a) == len(b) > 1:
            for i, (x, y) in enumerate(zip(a, b)):
                if len(x) >= 2:
                    parts.setdefault(x, set()).add(y)
                    if len(js) == len(a):
                        pja.setdefault(x, set()).add(js[i])
    for x, ys in sorted(parts.items()):
        if len(ys) == 1 and x not in full:
            add("part", x, next(iter(ys)), sorted(pja.get(x, [])), "parts of srwz/srw64 names")
    # stems: a reference name inside a longer patch name, by its Japanese too
    stems = sorted(((sc, tw, ja) for ja, lst in refs.by_ja.items() for sc, tw, _ in lst
                    if len(sc) >= 2 and tw != s2tw(sc)), key=lambda r: -len(r[0]))
    for kind, ja, zh in names:
        if zh in full:
            continue
        nj, out, hit = nfkc(ja), zh, []
        for sc, tw, rja in stems:
            if sc in out and rja in nj and sc != zh:
                out = out.replace(sc, "\0" * len(sc), 1)
                hit.append((sc, tw, rja))
        if hit:
            res = zh
            for sc, tw, _ in hit:
                res = res.replace(sc, tw, 1)
            add("name", zh, s2tw_keep(res), [ja], "stem: " + ", ".join(f"{sc}→{tw}" for sc, tw, _ in hit))
    # parts Z writes only inside longer names (Z's 葛安·薩多·萊因弗多 for グエン・サード・ラインフォード;
    # this game says グエン・ラインフォード)
    for zh, tw, ja, why in EXTRA:
        add("part", zh, refs.hong_kong(tw) if Z.REGION == "hk" else tw, ja, why)
    # other settled regional rows whose Simplified form the patch writes
    corpus = "\n".join(t for rel in Z.sources()
                       for _, t in Z.walk(json.loads((Z.ZH / rel).read_text(encoding="utf-8"))))
    for r in refs.regional:
        sc, tw = r["sc"], r["to"]
        if "/speaker-" in r["id"] or r["id"].startswith("spirit/"):
            continue                    # Z's own cast (スレイ, メール …): not this game's people
        if len(sc) >= 2 and sc in corpus and sc not in rows:
            own = next(filter(None, map(refs.settled, r.get("ja", []))), None) if Z.REGION == "tw" else None
            if re.fullmatch("[A-Z]+", sc):      # MS, MA: the same letters in every edition
                own = None
            add("term", sc, own or tw, r.get("ja", []), "text master" if own else f"srwz-regional {r['id']}")

    for zh, r in list(rows.items()):
        for long, short in SHORT.items():
            r["zh_hant"] = r["zh_hant"].replace(long, short)
        if r["zh_hant"] == s2tw(zh):
            del rows[zh]
    doc = {"_about": ({"tw": "Taiwan", "hk": "Hong Kong"}[Z.REGION] + " forms of the names the patch shares with Super Robot Wars Z and Marchwind 64 "
                      "(same Simplified form, same Japanese). Written by build/zh_hant/make_names.py; "
                      "build/zh_hant/draft.py applies it when drafting. kind: name (a pilot / unit / weapon "
                      "name), part (a part of a full name), term (Z's regional name table). Rows whose "
                      "Taiwan form is the plain character conversion are not listed."),
           "rows": sorted(rows.values(), key=lambda r: (r["kind"], r["zh_hans"]))}
    Z.TABLES.mkdir(parents=True, exist_ok=True)
    (Z.TABLES / "names.json").write_text(
        '{\n "_about": ' + json.dumps(doc["_about"], ensure_ascii=False) + ',\n "rows": [\n'
        + ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in doc["rows"]) + "\n ]\n}\n",
        encoding="utf-8")
    from collections import Counter
    print(f"{len(rows)} rows:", dict(Counter(r["kind"] for r in rows.values())))
    return 0


def s2tw_keep(s: str) -> str:
    """Convert the Simplified rest of a name whose reference parts are already Taiwan."""
    return s2tw(s)


if __name__ == "__main__":
    sys.exit(main())

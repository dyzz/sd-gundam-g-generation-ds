#!/usr/bin/env python3
"""The Hong Kong text of a Taiwan one: names, wording, then character forms.

The Hong Kong edition has no master of its own: what the text master holds in Taiwan's Chinese is
turned into Hong Kong's by ``HongKong.convert`` (build/zh_hant/import_corpus.py, ZH_HANT_REGION=hk).

``data/zh-hant-hk/_tables/from_taiwan.json``, written by ``python build/zh_hant/hong_kong.py``
from the sources of make_names.py, holds
* ``names``: Taiwan form, Hong Kong form and Japanese of every name that differs: the names of this
  game first (Super Robot Wars Z's Hong Kong text, then Marchwind 64's Hong Kong terms), then the parts
  of its full names and the other rows of both tables;
* ``words``: wording (Z's regional-terms.json ``tw`` -> ``hk``, and OWN below).
``_tables/hk_characters.json`` has the character forms, applied last.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(REPO), str(Path(__file__).parent)) if p not in sys.path]
from utils import text_master as M, zh_hant as Z  # noqa: E402

TABLES = Z.CORPORA["hk"] / "_tables"
HOLD = 0xF0000
KATAKANA = re.compile("[ァ-ヺー]+")
# Taiwan -> Hong Kong where neither table has the word
OWN = [("妳", "你"), ("身分", "身份"), ("智慧槍", "智能槍")]
# words of Z's table that this game's text uses in another sense
NOT_HERE = {"智慧", "訊息"}
# names settled by hand: Japanese -> (Taiwan, Hong Kong) form
HAND = {"インコム": ("有線感應砲", "有線浮游砲"), "ザク・マシンガン改": ("薩克機槍改", "渣古機槍改"),
        "シロー": ("士郎", "斯羅"), "サイコミュ": ("腦波傳導", "精神感應"),
        "アムロ…レイ": ("阿姆羅……雷", "阿寶……尼爾"),
        # Z writes カクリコン・カクーラー: the same man
        "カクリコン・カクーラ": ("卡古里康·卡庫拉", "格靈哥·格古拿"), "キ、ラ……？": ("……煌……？", "……基、拉……？")}
# short names no other word of this game's text holds: taken where the Japanese says something else, too
ALWAYS = {"吉翁", "幽谷", "幻痛", "多門", "希洛", "夏亞", "卡多", "士郎", "亞贊", "諾茵", "瑪琉", "村雨", "火州", "艾娜", "傑特", "普露"}
OTHERS = ("加傑特",)          # names that hold one of them
ORDINARY = {"特務部隊", "天秤座"}
# no pair: the tables' word is a short form, another thing, or an everyday word in this game's text
SKIP = {"マシンキャノン", "モビルスーツ", "モビルアーマー", "フリーダム", "アプサラス", "総統", "サイド3", "魔神", "ガイア"}


def plain(ja: str) -> str:
    """Japanese without escapes and blanks, for finding a name in a line"""
    s = re.sub(r"\{[^{}]*\}|\\[np]", "", unicodedata.normalize("NFKC", ja))
    return re.sub(r"\s", "", s.replace("·", "・"))


def says(line: str, name: str) -> bool:
    """``name`` (both plain) occurs in the Japanese line; a short katakana name only where a word
    starts (レイン is not in トレイン), and ロンド not in ロンド・ベル"""
    if len(name) <= 3 and KATAKANA.fullmatch(name):
        return re.search(f"(?<![ァ-ヺー]){name}(?!・?ベル)", line) is not None
    return name in line


class HongKong:
    def __init__(self, table: dict | None = None):
        table = table or json.loads((TABLES / "from_taiwan.json").read_text(encoding="utf-8"))
        self.names = sorted(((r["tw"], r["hk"], plain(r["ja"])) for r in table["names"] + [{"tw": n, "hk": n, "ja": ""} for n in OTHERS]), key=lambda r: (-len(r[0]), -len(r[2])))
        self.words = sorted(((r["tw"], r["hk"]) for r in table["words"]), key=lambda r: -len(r[0]))
        self.forms = str.maketrans(json.loads((TABLES / "hk_characters.json").read_text(encoding="utf-8"))["map"])

    def convert(self, text: str, ja: str) -> str:
        line, held = plain(ja), []
        for tw, hk, name in self.names:
            # a name of three characters or more is nothing else; any other needs its Japanese in the line
            if tw in text and (tw in ALWAYS or len(tw) > 2 and tw not in ORDINARY or says(line, name)):
                held.append(hk)
                text = text.replace(tw, chr(HOLD + len(held) - 1))
        for tw, hk in self.words:
            text = text.replace(tw, hk)
        text = text.translate(self.forms)
        return re.sub("[\U000F0000-\U000FFFFD]", lambda m: held[ord(m.group()) - HOLD], text)


def build(srw64: Path, srwz: Path) -> dict:
    import make_names as N
    refs = N.Refs(srw64, srwz)
    terms = {loc: json.loads((srw64 / f"content/locales/terms/{loc}.json").read_text(encoding="utf-8"))["sections"]
             for loc in ("zh-Hant", "zh-Hant-HK")}
    by_ja: dict[str, tuple[str, str]] = dict(HAND)      # Japanese -> (Taiwan, Hong Kong), Z first
    for r in refs.regional:
        for ja in r.get("ja", []):
            by_ja.setdefault(ja, (r["tw"]["to"], r["hk"]["to"]))
    for sec in ("units", "pilots", "pilot_full_names", "character_list", "weapons", "default_names"):
        for ja, hk in terms["zh-Hant-HK"].get(sec, {}).items():
            if isinstance(hk, str) and isinstance(terms["zh-Hant"][sec].get(ja), str):
                by_ja.setdefault(ja, (terms["zh-Hant"][sec][ja], hk))
    by_ja = {ja: (tw, hk) for ja, (tw, hk) in by_ja.items() if tw.translate(str.maketrans(N.HK_CHARS)) != hk}    # the regions differ
    known = {plain(ja).replace("・", ""): hk for ja, (_tw, hk) in by_ja.items()}
    forms = str.maketrans(N.HK_CHARS)
    rows: dict[tuple[str, str], dict] = {}

    def fix(s: str) -> str:
        s = s.replace("炮", "砲")
        for a, b in N.SHORT.items():
            s = s.replace(a, b)
        return s.replace(" ", "").translate(forms)

    def add(tw: str, hk: str, ja: str, source: str) -> None:
        tw, hk = M.to_nds(tw).replace(" ", ""), fix(hk)
        if ja in SKIP or len(tw) < 2 and ja not in ("フォウ", "キラ"):     # 雷, 班 … are ordinary words
            return
        if tw.translate(forms) != hk:
            rows.setdefault((tw, plain(ja)), {"tw": tw, "hk": hk, "ja": ja, "source": source})

    names = [(ja, zh, refs.master.get(d, ja)) for d, ja, zh in
             (({"person": "pilot"}.get(k, k), ja, zh) for k, ja, zh in N.patch_names())]
    names = [(ja, zh, tw) for ja, zh, tw in names if tw and ja != "欠番"]
    rest = []
    for ja, zh, tw in names:                         # this game's names
        z = refs.corpus_name(ja, zh)
        if hk := known.get(plain(ja).replace("・", "")):
            add(tw, hk, ja, "hand" if ja in HAND else "srwz-regional / srw64")
        elif z:
            add(tw, z, ja, "srwz")
        else:
            rest.append((ja, tw))
    for r in list(rows.values()):                    # the parts of its full names
        a, b, c = r["tw"].split("·"), r["hk"].split("·"), re.split("[・·]", r["ja"])
        if len(a) == len(b) == len(c) > 1:
            for x, y, ja in zip(a, b, c):
                add(x, y, ja, f"part of {r['ja']}")
    for ja, (tw, hk) in by_ja.items():
        own = refs.settled(ja)
        for form in dict.fromkeys(filter(None, (None if ja in HAND else own, tw))):
            add(form, hk, ja, "srwz-regional / srw64")
    here = re.sub(r"\{[^{}]*\}·?", "", "\n".join(
        e["text"] for p in Z.CORPORA["tw"].rglob("*.json") if not p.relative_to(Z.CORPORA["tw"]).parts[0].startswith(("_tables", "_font", "_drawings"))
        for e in json.loads(p.read_text(encoding="utf-8"))["entries"]))
    japanese = plain("\n".join(p.read_text(encoding="utf-8").replace("{\n", "").replace("}\n", "")
                                for p in (REPO / "data/jp").rglob("*.json")).replace('{"', '"'))
    words = dict(OWN) | {w["tw"]: w["hk"] for w in refs.words if w["tw"] != w["hk"] and w["tw"] not in NOT_HERE}
    return {"_about": "Taiwan -> Hong Kong names and wording of the strings the text master holds; written by build/zh_hant/hong_kong.py",
            "names": [r for r in rows.values() if r["tw"] in here and plain(r["ja"]) in japanese],
            "words": [{"tw": a, "hk": b} for a, b in words.items() if a in here]}


def main() -> int:
    if Z.REGION != "hk":
        os.environ["ZH_HANT_REGION"] = "hk"
        os.execv(sys.executable, [sys.executable, *sys.argv])
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--srw64", type=Path, default=REPO.parent / "srw64")
    ap.add_argument("--srwz", type=Path, default=REPO.parent / "Super-Robot-Wars-Z/srwz-zh")
    args = ap.parse_args()
    doc = build(args.srw64, args.srwz)
    body = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in doc["names"])
    words = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in doc["words"])
    (TABLES / "from_taiwan.json").write_text(
        f'{{\n "_about": {json.dumps(doc["_about"], ensure_ascii=False)},\n "names": [\n{body}\n ],\n "words": [\n{words}\n ]\n}}\n', encoding="utf-8")
    print(len(doc["names"]), "names,", len(doc["words"]), "words")
    return 0


if __name__ == "__main__":
    sys.exit(main())

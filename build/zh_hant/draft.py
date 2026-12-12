#!/usr/bin/env python3
"""Draft the Taiwan corpus (data/zh-hant/) — or, with ZH_HANT_REGION=hk, the Hong Kong corpus
(data/zh-hant-hk/, its own name and wording tables, then Z's Hong Kong character forms) — from the
Simplified text: a one-time bootstrap.

Per string (utils/zh_hant.py):
1. a string with kana in it (Japanese data the patch keeps) is copied as is;
2. the names of data/zh-hant/_tables/names.json are held out, longest first.  A pilot / unit /
   weapon name of 3+ characters is always taken; a shorter name, a part of a full name and a
   term only where the string's Japanese (utils.zh_hant.japanese_index) has that row's Japanese,
   or where the whole string is that name;
3. the rest goes through OpenCC s2tw (characters only; never s2twp, whose computer-term table
   rewrites prose: 無能計程車兵, 命令列動 — Super Robot Wars Z, ZH_HANT_SINGLE_DISC_M3 §1);
4. the Taiwan wording rules of data/zh-hant/_tables/terms.json apply to that rest;
5. the held names come back in their Taiwan form.

Entries are written with status ``draft``.  Only missing entries and drafts are (re)written:
``edited`` and ``reviewed`` entries are never touched, even when stale (sync.py lists those).

    python build/zh_hant/draft.py [--all-drafts] [--prune]      (needs opencc)
--all-drafts redrafts every draft (after a table change); by default only missing entries and
drafts whose Simplified string changed.  --prune drops draft entries the Simplified text no
longer has.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402

HOLD = 0xF0000
BREAK = re.compile(r"\{[^{}]*\}·?| / ")


def nfkc(s: str) -> str:
    s = re.sub(r"\{[^{}]*\}", "", unicodedata.normalize("NFKC", s))
    return re.sub(r"[\s　・·･]", "", s)


class Drafter:
    def __init__(self):
        import opencc
        self.cc = opencc.OpenCC("s2tw")
        names = json.loads((Z.TABLES / "names.json").read_text(encoding="utf-8"))["rows"]
        self.rows = {r["zh_hans"]: r for r in names}
        self.by_first: dict[str, list[str]] = {}
        for name in sorted(self.rows, key=len, reverse=True):
            self.by_first.setdefault(name[0], []).append(name)
        terms = json.loads((Z.TABLES / "terms.json").read_text(encoding="utf-8"))
        self.rules = [(r["old"], r["new"]) for r in terms["rules"]]
        # Hong Kong: Z's Hong Kong character forms, last, on the whole string (names included)
        hk = Z.TABLES / "hk_characters.json"
        self.forms = (str.maketrans(json.loads(hk.read_text(encoding="utf-8"))["map"])
                      if Z.REGION == "hk" else None)
        self.used: Counter = Counter()
        # a string with kana is a stage script block (its bytes decode as kana) or a line
        # the Simplified text keeps in Japanese: each character the Simplified code table
        # draws becomes the form its cell draws in the Traditional font, so the bytes do
        # not change (data/zh-hant/_font, build/zh_hant/make_font.py)
        rep = Z.HANT / "_font/font_report.json"
        rep = json.loads(rep.read_text(encoding="utf-8")) if rep.is_file() else {}
        # what a Simplified-coded byte draws: a handed cell its primary form, a redrawn
        # one-byte cell its new form, every other cell itself
        simp = {v: k for k, v in json.loads((Z.REPO / "data/charmap.json").read_text(
            encoding="utf-8"))["two_byte_zh"].items()}
        alias = {simp[int(x)]: ch for x, ch in rep.get("alias", {}).items() if int(x) in simp}
        self.cell_form = {**rep.get("handed", {}), **alias, **rep.get("one_byte_forms", {})}

    def wording(self, text: str, anchors: list[int] | None = None) -> str:
        """Apply the wording rules; ``anchors`` (positions in ``text``) follow the edits: a
        position inside a replaced word moves to its end."""
        anchors = anchors if anchors is not None else []
        for old, new in self.rules:
            if old not in text:
                continue
            self.used[old] += text.count(old)
            out, last, shift = [], 0, []
            for m in re.finditer(re.escape(old), text):
                out.append(text[last:m.start()] + new)
                shift.append((m.start(), m.end(), len(new) - len(old)))
                last = m.end()
            out.append(text[last:])
            text = "".join(out)
            for i, p in enumerate(anchors):
                d = 0
                for st, en, dl in shift:
                    if p >= en:
                        d += dl
                    elif st < p < en:
                        d += (en - p) + dl
                anchors[i] = p + d
        return text

    def takes(self, row: dict, whole: bool, jp: str | None) -> bool:
        if whole:
            return True
        if row["kind"] == "name" and len(row["zh_hans"]) >= 3:
            return True
        if jp is None:
            return False
        j = nfkc(jp)
        return any(nfkc(x) and nfkc(x) in j for x in row["ja"])

    def draft(self, text: str, jp: str | None) -> str:
        """The Taiwan draft of one string.  Line breaks and escapes ({00}·, {01}, " / ") are
        taken out first, so names and words that a break splits are still found and
        converted as words (戰{00}·鬥, 捲{00}進); they go back at the same place, after the
        whole word when one was replaced."""
        if Z.KANA.search(text):
            return "".join(self.cell_form.get(c, c) for c in text)
        plain, anchors, tokens, last = [], [], [], 0
        for m in BREAK.finditer(text):
            plain.append(text[last:m.start()])
            anchors.append(sum(map(len, plain)))
            tokens.append(m.group())
            last = m.end()
        plain.append(text[last:])
        plain = "".join(plain)

        held: list[str] = []
        out, last, pos = [], 0, []
        spans = []
        i = 0
        while i < len(plain):
            for name in self.by_first.get(plain[i], ()):        # longest first
                if plain.startswith(name, i) and self.takes(self.rows[name], name == plain, jp):
                    spans.append((i, i + len(name), self.rows[name]["zh_hant"]))
                    i += len(name)
                    break
            else:
                i += 1
        for st, en, tw in spans:
            out.append(plain[last:st])
            held.append(tw)
            out.append(chr(HOLD + len(held) - 1))
            last = en
        out.append(plain[last:])
        collapsed = "".join(out)

        def collapse(p: int) -> int:
            d = 0
            for st, en, _ in spans:
                if p >= en:
                    d += (en - st) - 1
                elif st < p < en:
                    d += (p - st) - 1
            return p - d
        anchors = [collapse(p) for p in anchors]
        conv = self.cc.convert(collapsed)
        if len(conv) != len(collapsed):          # s2tw is one character for one; never seen
            raise ValueError(f"s2tw changed the length of {collapsed!r}")
        conv = self.wording(conv, anchors)
        pieces, last = [], 0
        for p, tok in sorted(zip(anchors, tokens), key=lambda x: x[0]):
            pieces.append(conv[last:p] + tok)
            last = p
        pieces.append(conv[last:])
        out = re.sub("[\U000F0000-\U000FFFFD]", lambda m: held[ord(m.group()) - HOLD], "".join(pieces))
        return out.translate(self.forms) if self.forms else out

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--all-drafts", action="store_true")
    ap.add_argument("--prune", action="store_true")
    args = ap.parse_args()
    d = Drafter()
    stats = Counter()
    for rel in Z.sources():
        simp = list(Z.walk(json.loads((Z.ZH / rel).read_text(encoding="utf-8"))))
        jp = Z.japanese_index(rel)
        doc = Z.load_corpus(rel)
        have = {e["key"]: e for e in doc["entries"]}
        out = []
        for key, text in simp:
            e = have.get(key)
            h = Z.sha(text)
            if e is not None and e["status"] != "draft":
                stats["kept " + e["status"]] += 1
            elif e is not None and e["zh_hans_sha256"] == h and not args.all_drafts:
                stats["kept draft"] += 1
            else:
                stats["drafted"] += 1
                e = {"key": key, "zh_hans_sha256": h, "status": "draft", "text": d.draft(text, jp.get(key))}
            out.append(e)
        keys = {k for k, _ in simp}
        for k, e in have.items():
            if k not in keys and not (args.prune and e["status"] == "draft"):
                out.append(e)
                stats["orphan kept"] += 1
        doc["entries"] = out
        Z.save_corpus(rel, doc)
    print(dict(stats))
    print("wording rules applied:", dict(d.used.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())

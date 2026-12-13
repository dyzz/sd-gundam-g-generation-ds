#!/usr/bin/env python3
"""Regenerate the profile-list sort data (utils/profile_index.py):
data/zh/profile_index.json and data/en/profile_index.json.

Chinese: each record's pinyin (toneless, syllables spaced; Latin kept as written), from
macOS's own Mandarin-Latin transform (Foundation, through osascript), keyed by record id
with the name it was made from; PINYIN fixes single readings. English sorts the shown name
at build time, so only its groups are stored.

Both languages get 12 letter groups (the 12 JP kana buttons), shared by the character and
unit lists because both draw the same 43a.bin buttons: contiguous runs of A..Z chosen to
keep the longest tab short (pages of 9), then even; a label names the first and last
letters that occur ("D-F"). Each label is pre-rendered in the English label face
(MuzaiPixel 12px, ink + right/down shadow) as rows of "#" / "+" / ".".

Run again when a profile name changes (test/run_static.py checks the Chinese keys).

    python build/generate_profile_index.py --jp jp.nds --muzai MZPXorig.ttf
"""
from __future__ import annotations

import argparse
import functools
import json
import string
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "en"))

from utils import en_text as T  # noqa: E402
from utils import profile_index as P  # noqa: E402
from utils.rom import load_rom  # noqa: E402

import image_text as IT  # noqa: E402

PINYIN = {"缪": "miu"}          # readings the transform gets wrong in these names
DASH = "-"
TRANSFORM = """ObjC.import("Foundation");
function run(argv) {
  var s = $.NSString.stringWithContentsOfFileEncodingError(argv[0], 4, null);
  s = s.stringByApplyingTransformReverse($.NSStringTransformMandarinToLatin, false);
  return ObjC.unwrap(s.stringByApplyingTransformReverse($.NSStringTransformStripDiacritics, false));
}"""


def pinyin(names: list[str]) -> list[str]:
    fixed = ["".join(f" {PINYIN[c]} " if c in PINYIN else c for c in n) for n in names]
    with tempfile.TemporaryDirectory() as tmp:
        src, js = Path(tmp) / "in.txt", Path(tmp) / "t.js"
        src.write_text("\n".join(fixed), encoding="utf-8")
        js.write_text(TRANSFORM, encoding="utf-8")
        out = subprocess.run(["osascript", "-l", "JavaScript", str(js), str(src)],
                             check=True, capture_output=True, text=True).stdout.rstrip("\n").split("\n")
    if len(out) != len(names):
        raise SystemExit(f"transform returned {len(out)} lines for {len(names)} names")
    return out


def groups(chars: Counter, units: Counter, n: int = 12) -> list[str]:
    L = string.ascii_uppercase
    a = [chars.get(c, 0) for c in L]
    b = [units.get(c, 0) for c in L]
    pages = lambda s: -(-s // 9)  # noqa: E731

    @functools.lru_cache(None)
    def best(i: int, k: int):
        if k == 1:
            s, t = sum(a[i:]), sum(b[i:])
            return None if s + t == 0 else (max(pages(s), pages(t)), s * s + t * t, (26,))
        res = None
        for j in range(i + 1, 26 - k + 2):
            s, t = sum(a[i:j]), sum(b[i:j])
            rest = best(j, k - 1)
            if s + t == 0 or rest is None:
                continue
            cand = (max(rest[0], pages(s), pages(t)), rest[1] + s * s + t * t, (j,) + rest[2])
            if res is None or cand[:2] < res[:2]:
                res = cand
        return res

    out, i = [], 0
    for j in best(0, n)[2]:
        seen = [L[c] for c in range(i, j) if a[c] or b[c]]
        out.append(seen[0] if len(seen) == 1 else seen[0] + DASH + seen[-1])
        i = j
    return out


def tab_rows(face, label: str) -> list[str]:
    rows = IT.label_rows(face, label)
    return ["".join(".#+"[v] for v in r).ljust(len(rows[0]), ".") for r in rows]


def letter_counts(keys: dict[str, list[str]]) -> tuple[Counter, Counter]:
    def first(k):
        return "~" if k.startswith(P.LAST) else k[0].upper()
    return tuple(Counter(first(k) for k in keys[kind]) for kind in ("chars", "units"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--muzai", required=True, type=Path)
    args = ap.parse_args()
    face = T.Face(str(args.muzai))
    rom = load_rom(str(args.jp))
    ids = {kind: [P._field(r, kind)[0] for r in P._records(bytes(rom.getFileByName(f)))[1:]]
           for kind, f in P.FILES.items()}

    J = lambda p: json.loads((REPO / p).read_text(encoding="utf-8"))  # noqa: E731
    zh = {"chars": {c["cid"]: c.get("zh") for c in J("data/zh/characters.json")["characters"]},
          "units": {u["utid"]: u.get("zh") for u in J("data/zh/units.json")["units"]}}
    jp_unit = {u["utid"]: u["name"]["text"] for u in J("data/jp/units.json")["units"]}
    en_c = {int(e["key"].split("=")[1].split("]")[0]): e.get("short") or e["text"]
            for e in J("data/en/characters.json")["entries"]}
    en_u = {e["key"]: e.get("short") or e["text"] for e in J("data/en/names.json")["entries"]}
    en = {"chars": {i: en_c[i] for i in ids["chars"]},
          "units": {i: en_u[f"unit:{jp_unit[i]}"] for i in ids["units"]}}

    zdoc = {"_about": "Profile-list order for the Chinese builds (utils/profile_index.py): "
                      "record id -> the Simplified name and its pinyin sort key; the 12 tab "
                      "labels and their rows. Generated by build/generate_profile_index.py.",
            "chars": {}, "units": {}}
    zkeys = {}
    for kind in ("chars", "units"):
        names = [zh[kind][i] for i in ids[kind]]
        py = pinyin(names)
        zkeys[kind] = []
        for i, name, p in zip(ids[kind], names, py):
            k = P.sort_key(p)
            zdoc[kind][str(i)] = {"name": name, "key": k}
            zkeys[kind].append(k)
    ekeys = {kind: [P.sort_key(en[kind][i]) for i in ids[kind]] for kind in ("chars", "units")}

    for path, doc, keys in ((REPO / "data/zh/profile_index.json", zdoc, zkeys),
                            (REPO / "data/en/profile_index.json",
                             {"_about": "Profile-list tabs for the English build (utils/"
                                        "profile_index.py): the 12 letter groups and their "
                                        "rows; the build sorts the shown names. Generated by "
                                        "build/generate_profile_index.py."}, ekeys)):
        doc["groups"] = groups(*letter_counts(keys))
        doc["tabs"] = {g: tab_rows(face, g) for g in doc["groups"]}
        ordered = {k: doc.pop(k) for k in ("_about", "groups", "tabs") if k in doc}
        ordered.update(doc)
        path.write_text(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {ordered['groups']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

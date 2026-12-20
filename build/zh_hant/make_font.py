#!/usr/bin/env python3
"""The Traditional Chinese (Taiwan) 12x12 font: code table + atlas, in data/zh-hant/_font/.

Same code, Traditional glyph (Super Robot Wars Z's codebook rule, docs/ZH_HANT.md):

1. Every Simplified character of data/charmap.json ``two_byte_zh`` has a *primary*
   Traditional form: the form the Taiwan corpus (data/zh-hant) writes most often in its
   place (strings of the same length, compared character by character, a pair counted
   only when OpenCC t2s maps the Traditional form back).  A character the corpus never
   shows takes its OpenCC s2tw form.
2. A character the Taiwan text also uses keeps its cell.  A Simplified-only character
   (发) hands its cell to its primary form (發), so most text encodes to the same bytes
   in both languages.  When the primary form already has a cell of its own (后 → 後
   does not; 乾 for 干 would), the old cell is an *alias*: it is drawn as that form but
   not registered, so existing bytes still read right.  Text re-encoded from the Taiwan
   corpus never uses an alias.
3. The one-byte cells of 来 体 国 当 draw 來 體 國 當 (the code table names them so).
4. A Traditional character with no cell after that (髮, 裡, 隻 …) takes the lowest free
   ZH-band cell whose token is safe (low byte not 0x00 / 0x15).

Every hanzi cell is drawn from Fusion Pixel 12px zh_hans, exactly as
build/regenerate_gamehanfont_atlas.py draws the Simplified atlas (the tool checks that
its rasterizer reproduces every Simplified cell first; GameHanFont's hanzi are Fusion
Pixel's).  Non-hanzi cells, the one-byte cells and the JP band stay as they are.

    python build/zh_hant/make_font.py --fusion fusion-pixel-12px-proportional-zh_hans.ttf --jp <JP ROM>
Needs opencc, Pillow and fontTools.  Writes charmap.json, atlas12.bin, font_report.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
from utils import zh_hant as Z  # noqa: E402
from utils.font_atlas import ATLAS_SLOTS, CELL_BYTES, sha256  # noqa: E402
from gamehanfont import GameHanFont, is_hanzi  # noqa: E402
from regenerate_gamehanfont_atlas import jp_atlas  # noqa: E402

OUT = Z.HANT / "_font"
L_ZH = 2196


def fusion_font(ttf: Path) -> GameHanFont:
    """GameHanFont's rasterizer with no GameHanFont rows: every hanzi from Fusion Pixel."""
    from PIL import ImageFont
    from fontTools.ttLib import TTFont
    font = GameHanFont.__new__(GameHanFont)
    font.rows = {}
    font._fusion = ImageFont.truetype(str(ttf), 12, layout_engine=ImageFont.Layout.BASIC)
    font._fusion_cmap = set(TTFont(str(ttf)).getBestCmap())
    return font


def token_safe(slot: int) -> bool:
    return ((slot - 224) & 0xFF) not in (0x00, 0x15)


def corpus_pairs():
    for rel in Z.sources():
        if rel.as_posix() == "guide.json":      # guide.bin brings its own glyphs (build/generate_guide_glyphs.py)
            continue
        simp = Z.strings(rel)
        for e in Z.load_corpus(rel)["entries"]:
            yield simp[e["key"]], e["text"]


def primary_forms(chars, t2s, s2tw) -> dict[str, str]:
    seen: dict[str, Counter] = defaultdict(Counter)
    for s, t in corpus_pairs():
        if len(s) != len(t) or Z.KANA.search(s):
            continue
        for a, b in zip(s, t):
            if is_hanzi(a) and (b == a or t2s.convert(b) == a):
                seen[a][b] += 1
    out = {}
    for c in chars:
        if seen[c]:
            top = max(seen[c].values())
            best = sorted(b for b, n in seen[c].items() if n == top)
            conv = s2tw.convert(c)
            out[c] = conv if conv in best else best[0]
        else:
            out[c] = s2tw.convert(c)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fusion", required=True, type=Path,
                    help="fusion-pixel-12px-proportional-zh_hans.ttf")
    ap.add_argument("--jp", required=True, type=Path, help="the JP ROM")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    import opencc
    t2s, s2tw = opencc.OpenCC("t2s"), opencc.OpenCC("s2tw")

    charmap = json.loads((REPO / "data/charmap.json").read_text(encoding="utf-8"))
    table = {c: int(s) for c, s in charmap["two_byte_zh"].items()}
    atlas = bytearray((REPO / "data/font/atlas12.bin").read_bytes())
    font = fusion_font(args.fusion)
    drift = [c for c, s in table.items() if is_hanzi(c)
             and font.cell(c) != bytes(atlas[s * CELL_BYTES:(s + 1) * CELL_BYTES])]
    if drift:
        raise SystemExit(f"Fusion Pixel does not reproduce the Simplified cells of {''.join(drift)}")

    # characters the Taiwan text draws from this table (a kana line keeps its JP kanji,
    # which draw from the JP band)
    hanzi = [c for c in table if is_hanzi(c)]
    primary = primary_forms(hanzi, t2s, s2tw)
    used = Counter(ch for _, t in corpus_pairs() for ch in t if is_hanzi(ch)
                   and (not Z.KANA.search(t) or ch in primary.values() or primary.get(ch, ch) == ch))
    # (a kana string keeps the Simplified bytes: a character there asks for no cell of its
    # own unless it is some character's Traditional form)

    new: dict[str, int] = {c: s for c, s in table.items() if not is_hanzi(c) or c in used
                           or primary[c] == c}
    handed, alias = {}, {}
    for c in sorted(hanzi, key=lambda c: table[c]):
        if c in new:
            continue
        p = primary[c]
        if p not in new and p not in table:
            new[p] = table[c]
            handed[c] = p
        else:
            alias[table[c]] = p
    leftover = sorted(c for c in used if c not in new)
    free = [s for s in range(L_ZH, ATLAS_SLOTS)
            if s not in set(new.values()) and s not in alias and token_safe(s)]
    if len(leftover) > len(free):
        raise SystemExit(f"{len(leftover)} characters need a cell, only {len(free)} free")
    minted = dict(zip(leftover, free))
    new.update(minted)
    stale = sorted(c for c in used if c in table and c not in new)
    if stale:
        raise SystemExit(f"Simplified-only characters left in the Taiwan text: {''.join(stale)}")

    blank = bytes(CELL_BYTES)
    for c, s in new.items():
        if is_hanzi(c) and (c not in table or table[c] != s):
            atlas[s * CELL_BYTES:(s + 1) * CELL_BYTES] = font.cell(c)
    for s, p in alias.items():
        atlas[s * CELL_BYTES:(s + 1) * CELL_BYTES] = font.cell(p)
    owned = set(new.values()) | set(alias)
    jp = jp_atlas(args.jp)
    for c, s in table.items():          # a cell nobody owns any more: blank (ZH band) or
        if s not in owned:              # the JP ROM's own cell (JP band, gate jp_band_cells)
            atlas[s * CELL_BYTES:(s + 1) * CELL_BYTES] = (
                blank if s >= L_ZH else jp[s * CELL_BYTES:(s + 1) * CELL_BYTES])

    # one-byte cells (slots < 224) of the few hanzi whose Taiwan form differs
    # (来 体 国 当): the cell draws the Taiwan form and the code table names it, so
    # text that uses the one-byte code keeps its bytes
    one_byte = dict(charmap["one_byte"])
    one_byte_forms = {}
    for c, code in charmap["one_byte"].items():
        t = s2tw.convert(c)
        if is_hanzi(c) and t != c and t not in one_byte:
            one_byte[t] = one_byte.pop(c)
            atlas[code * CELL_BYTES:(code + 1) * CELL_BYTES] = font.cell(t)
            one_byte_forms[c] = t

    args.out.mkdir(parents=True, exist_ok=True)
    doc = dict(charmap)
    doc["one_byte"] = one_byte
    doc["_about"] = ("Traditional Chinese (Taiwan) code table, made by "
                     "build/zh_hant/make_font.py from data/charmap.json (same layout; "
                     "see docs/ZH_HANT.md): two_byte_zh is the Traditional table.  "
                     "Other keys are copied from data/charmap.json.")
    doc["two_byte_zh"] = dict(sorted(new.items(), key=lambda kv: kv[1]))
    (args.out / "charmap.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")
    (args.out / "atlas12.bin").write_bytes(bytes(atlas))
    report = {
        "_about": ("Made by build/zh_hant/make_font.py.  primary: the Traditional form each "
                   "Simplified character's cell draws (and Simplified-coded bytes read as).  "
                   "handed: Simplified-only characters whose cell went to their primary form.  "
                   "alias: cells drawn as a form that has its own cell (not registered).  "
                   "minted: Traditional characters given a free ZH-band cell."),
        "font": {"name": "Fusion Pixel 12px zh_hans", "file": args.fusion.name,
                 "sha256": sha256(args.fusion.read_bytes()),
                 "license": "SIL OFL 1.1 (data/font/OFL-FusionPixel.txt)"},
        "counts": {"registered": len(new), "hanzi": sum(map(is_hanzi, new)),
                   "kept": sum(1 for c in new if c in table), "handed": len(handed),
                   "alias": len(alias), "minted": len(minted), "free_after": len(free) - len(minted)},
        "atlas_sha256": sha256(bytes(atlas)),
        "primary": {c: p for c, p in sorted(primary.items()) if c != p},
        "handed": handed,
        "alias": {str(s): p for s, p in sorted(alias.items())},
        "minted": "".join(minted),
        "one_byte_forms": one_byte_forms,
    }
    (args.out / "font_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1)
                                               + "\n", encoding="utf-8")
    print(report["counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

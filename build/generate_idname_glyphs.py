#!/usr/bin/env python3
"""Regenerate data/font/idname_glyphs.json (the 8x12 renderB name glyphs).

Inputs: the translated ID-command names in data/zh/characters.json and the
pilot / unit / weapon names of utils/renderb_names.py, the renderB identity
table data/renderb_charset.json, a built ZH ROM (for the live-slot token scan)
and the MuzaiPixel TTF (MZPXorig.ttf, SIL OFL 1.1, github.com/DWNfonts/MuzaiPixel;
the repo does not ship the font, only the derived cells and the license).

For every Chinese character those names use:
  1. a renderB slot whose identity is already that character is reused
     (the cell is redrawn in the same 8x12 face; the character does not change);
  2. the rest are laid out canonically, in code-point order (the fullwidth
     Latin twins last), over the free slots in ascending order (the table
     fills one run from slot 224; the free cells stay one run above it, the
     headroom): renderB slots whose identity is not a
     Latin/digit/punctuation glyph, that no other text draws
     (utils.idcmd_names.live_slots on the given ROM, the JP bytes the mode0
     files keep included), and whose token is safe.  The layout is a function
     of the character set alone; the build re-encodes every renderB string
     from its zh, so a new character only shifts the cells after it.

Cells are drawn the renderB way: the font at 12px, monochrome, ink columns
1..7 of the 8x16 cell with the 11-row MuzaiPixel hanzi on rows 3..13 (the
rows of the renderB digits), then a shadow one row straight below.

Height refit: the JP renderB Latin capitals and the symbols drawn with them
are 12 rows tall (rows 2..13), one row taller than the hanzi and the digits.
Every such native glyph (a non-kana, non-CJK slot whose ink starts on row 2)
is redrawn 11 rows tall: a glyph reaching row 13 loses its most redundant
row (the rows above it move down one), a shorter one moves down one row.
The cells come from the JP ROM (``--jp``) and go to the registry's
``refit`` map; the build writes them over the native slots, so every renderB
Latin letter, the ↑ % ／ （ ） ！ ？ symbols and the hanzi share rows 3..13.

    python build/generate_idname_glyphs.py --font MZPXorig.ttf --rom built.nds --jp jp.nds
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import idcmd_names as IN  # noqa: E402

OUT = REPO / "data" / IN.REGISTRY_REL
FONT_PX = 12
INK_W, INK_H = 7, 12          # face box inside the 8x16 cell
INK_X, INK_Y = 1, 3           # hanzi ink origin: rows 3..13, the renderB digit rows
REFIT_TOP, REFIT_BOTTOM = 2, 13  # native glyphs starting on row 2 are refit to rows 3..13


def glyph_mask(font, ch: str) -> list[list[bool]] | None:
    from PIL import Image, ImageDraw
    im = Image.new("1", (16, 16), 0)
    d = ImageDraw.Draw(im)
    d.fontmode = "1"
    d.text((0, 0), ch, font=font, fill=1)
    px = [[bool(im.getpixel((x, y))) for x in range(16)] for y in range(16)]
    if not any(any(r) for r in px):
        return None
    # a horizontal stroke reaching one column past the box (专's long bar) loses
    # that last pixel; any other ink outside the box is an error
    for y in range(INK_H):
        if px[y][INK_W] and px[y][INK_W - 1] and not any(px[y][INK_W + 1:]):
            px[y][INK_W] = False
    for y in range(16):
        for x in range(16):
            if px[y][x] and (x >= INK_W or y >= INK_H):
                raise ValueError(f"{ch!r}: ink at ({x},{y}) outside the {INK_W}x{INK_H} box")
    return [r[:INK_W] for r in px[:INK_H]]


def _is_kana(ch: str) -> bool:
    return 0x3040 <= ord(ch) <= 0x30FF or ch == "々"


def _cell_px(raw: bytes) -> list[list[int]]:
    return [[(raw[(y * 8 + x) // 4] >> (((y * 8 + x) % 4) * 2)) & 3 for x in range(8)]
            for y in range(16)]


def _px_cell(ink: list[list[int]]) -> bytes:
    """2bpp cell of an ink map (1 = ink), with the renderB shadow (2) one row below."""
    px = [[1 if v == 1 else 0 for v in r] for r in ink]
    for y in range(15, 0, -1):
        for x in range(8):
            if px[y - 1][x] == 1 and px[y][x] == 0:
                px[y][x] = 2
    raw = bytearray(IN.CELL_BYTES)
    for y in range(16):
        for x in range(8):
            b = y * 8 + x
            raw[b // 4] |= px[y][x] << ((b % 4) * 2)
    return bytes(raw)


def refit_cell(raw: bytes) -> bytes | None:
    """The native cell redrawn on rows 3..13, or None when it needs no refit."""
    ink = [[1 if v == 1 else 0 for v in r] for r in _cell_px(raw)]
    rows = [y for y in range(16) if any(ink[y])]
    if not rows or rows[0] != REFIT_TOP:
        return None
    bottom = rows[-1]
    if bottom < REFIT_BOTTOM:                     # shorter: move down one row
        drop = 15
    else:                                         # 12 rows: drop the most redundant row
        drop = min(range(REFIT_TOP + 1, bottom + 1),
                   key=lambda y: (sum(a != b for a, b in zip(ink[y], ink[y - 1])),
                                  abs(y - (REFIT_TOP + bottom) / 2), y))
    out = ink[:drop] + ink[drop + 1:]
    out = [[0] * 8] + out                         # rows above `drop` move down one
    return _px_cell(out)


def renderb_cell(mask: list[list[bool]]) -> bytes:
    px = [[0] * 8 for _ in range(16)]
    for y in range(INK_H):
        for x in range(INK_W):
            if mask[y][x]:
                px[y + INK_Y][x + INK_X] = 1
    for y in range(15, 0, -1):
        for x in range(8):
            if px[y - 1][x] == 1 and px[y][x] == 0:
                px[y][x] = 2
    raw = bytearray(IN.CELL_BYTES)
    for y in range(16):
        for x in range(8):
            b = y * 8 + x
            raw[b // 4] |= px[y][x] << ((b % 4) * 2)
    return bytes(raw)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--font", required=True, type=Path, help="MuzaiPixel MZPXorig.ttf")
    ap.add_argument("--rom", required=True, type=Path, help="a built ZH ROM of the current data")
    ap.add_argument("--jp", required=True, type=Path, help="the JP ROM (native cells to refit)")
    args = ap.parse_args()

    import ndspy.rom
    from PIL import ImageFont

    data = REPO / "data"
    chars = json.loads((data / "zh/characters.json").read_text())
    rc = json.loads((data / "renderb_charset.json").read_text())["slots"]
    cm = json.loads((data / "charmap.json").read_text())

    from utils import gallery_titles as GT
    from utils import renderb_names as RN
    from utils import system_text as ST
    sources = (list(IN.names(chars).values()) + RN.texts(data) + RN.bank_texts(data)
               + [RN.plain(t) for t in GT.renderb_texts()] + ST.renderb_texts(data))
    need = sorted({IN.ALIASES.get(c, c) for t in sources for c in t} | set(IN.VARIANTS))
    native = IN.native_slots(data)
    # a fullwidth Latin letter whose halfwidth form is native gets its own slot
    # with the halfwidth glyph: a twin that draws the same but encodes apart
    # (TP装甲 / ＴP装甲／G装甲 must differ in their first four bytes for the
    # battle scene's special-defence label lookup, BtlScene_SpDefLabelIndex)
    twins = {c: chr(ord(c) - 0xFEE0) for c in need
             if 0xFF21 <= ord(c) <= 0xFF5A and c not in native and chr(ord(c) - 0xFEE0) in native}
    # a non-CJK glyph whose only renderB slot has an unsafe token (Ⅱ: slot 2016 =
    # token E7 00) gets a free slot with a copy of that native cell, like a twin
    unsafe: dict[str, int] = {}
    for s in sorted(rc, key=int):
        ch = rc[s].get("char")
        if ch and len(ch) == 1 and not IN.is_cjk(ch):
            unsafe.setdefault(ch, int(s))
    copies = {c: unsafe[c] for c in need
              if not IN.is_cjk(c) and c not in native and c not in twins and c in unsafe}
    cjk = [c for c in need if IN.is_cjk(c)] + sorted(twins) + sorted(copies)
    missing = [c for c in need if not IN.is_cjk(c) and c not in native and c not in twins
               and c not in copies]
    if missing:
        raise SystemExit(f"non-CJK characters without a renderB glyph: {''.join(missing)}")

    arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(args.rom)).arm9)
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    live = IN.live_slots(arm9, data, jp_file=jrom.getFileByName)

    identity: dict[str, list[int]] = {}
    for s in sorted(rc, key=int):
        ch = rc[s].get("char")
        if ch and IN.token_safe(int(s)):
            identity.setdefault(ch, []).append(int(s))

    def poolable(s: int) -> bool:
        info = rc.get(str(s), {})
        ch = info.get("char")
        if ch and not (IN.is_cjk(ch) or info.get("kind") == "kana"):
            return False            # keep every Latin/digit/punct/symbol glyph
        return 224 <= s < IN.RENDERB_SLOTS and IN.token_safe(s) and s not in live

    slots: dict[int, tuple[str, bool]] = {}
    for c in cjk:                                   # 1. identity reuse
        if c in identity:
            slots[identity[c][0]] = (c, True)
        elif IN.VARIANTS.get(c) in identity:        # the JP-form slot, redrawn
            slots[identity[IN.VARIANTS[c]][0]] = (c, True)
    taken = set(slots)
    # 2. canonical: the rest in code-point order (twins last) over the free
    #    slots in ascending order, so the table fills one run from the bottom
    #    and every free cell is left in one run above it (the headroom)
    pool = sorted(s for s in range(224, IN.RENDERB_SLOTS) if s not in taken and poolable(s))
    todo = [c for c in cjk if c not in identity and IN.VARIANTS.get(c) not in identity]
    if len(todo) > len(pool):
        raise SystemExit(f"{len(todo)} characters need a slot, only {len(pool)} free")
    for c, s in zip(todo, pool):
        slots[s] = (c, False)

    from utils.extract import layout as L
    jp9 = bytes(jrom.arm9)
    refit = {}
    for s in sorted(rc, key=int):
        ch = rc[s].get("char")
        if (not ch or IN.is_cjk(ch) or _is_kana(ch) or rc[s].get("kind") in ("kana", "hanzi")
                or not 0 <= int(s) < IN.RENDERB_NATIVE):
            continue
        off = L.RENDERB_OFF + int(s) * IN.CELL_BYTES
        cell = refit_cell(jp9[off:off + IN.CELL_BYTES])
        if cell is not None:
            refit[s] = {"char": ch, "cell": cell.hex()}
    clash = sorted(set(map(int, refit)) & set(slots))
    if clash:
        raise SystemExit(f"refit slots also allocated to name glyphs: {clash}")

    font = ImageFont.truetype(str(args.font), FONT_PX, layout_engine=ImageFont.Layout.BASIC)
    out = {}
    for s in sorted(slots):
        c, reuse = slots[s]
        if c in twins or c in copies:
            src = str(native[twins[c]] if c in twins else copies[c])
            cell = (refit[src]["cell"] if src in refit else
                    jp9[L.RENDERB_OFF + int(src) * IN.CELL_BYTES:][:IN.CELL_BYTES].hex())
            out[str(s)] = ({"char": c, "reuse": False, "cell": cell, "twin_of": twins[c]} if c in twins
                           else {"char": c, "reuse": False, "cell": cell, "copy_of": int(src)})
            continue
        m = glyph_mask(font, c)
        if m is None:
            raise SystemExit(f"{c!r} is not in {args.font.name}")
        out[str(s)] = {"char": c, "reuse": reuse, "cell": renderb_cell(m).hex()}
        if reuse and rc[str(s)].get("char") != c:
            out[str(s)]["variant_of"] = rc[str(s)]["char"]
    doc = {
        "_about": ("renderB name glyphs for the ID-command names (utils/idcmd_names.py) and "
                   "the renderB names, summaries, labels and description banks "
                   "(utils/renderb_names.py): renderB slot -> "
                   "character + 32-byte 2bpp 8x16 cell written over the renderB UI font "
                   "(arm9 0x133F14 + slot*32). reuse=true: the slot's renderB identity is "
                   "already this character. twin_of / copy_of: a copy of a native cell (a "
                   "fullwidth Latin twin, or a glyph whose own slot has an unsafe token). "
                   "refit: native Latin/symbol cells redrawn 11 rows "
                   "tall to the hanzi rows 3..13. Generated by build/generate_idname_glyphs.py; "
                   "do not hand-edit."),
        "font": {"name": "MuzaiPixel", "file": args.font.name,
                 "sha256": hashlib.sha256(args.font.read_bytes()).hexdigest(),
                 "px": FONT_PX, "license": "SIL OFL 1.1 (data/font/OFL-MuzaiPixel.txt)"},
        "counts": {"chars": len(out), "reuse": sum(v["reuse"] for v in out.values()),
                   "allocated": sum(not v["reuse"] for v in out.values()),
                   "free_after": len(pool) - len(todo), "refit": len(refit)},
        "slots": out,
        "refit": refit,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print(f"{OUT.relative_to(REPO)}: {doc['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

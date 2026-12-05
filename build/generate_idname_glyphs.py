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
  2. otherwise the character keeps the slot it had in the current registry,
     if that slot is still unused by any other text;
  3. otherwise it takes the lowest free slot: renderB slots < 2093 whose
     identity is not a Latin/digit/punctuation glyph, that no other text draws
     (utils.idcmd_names.live_slots on the given ROM), that no dialogue-only
     charmap registration uses, and whose token is safe.

Cells are drawn the renderB way: the font at 12px, monochrome, ink columns
1..7 and rows 2..13 of the 8x16 cell, then a shadow one row straight below.

    python build/generate_idname_glyphs.py --font MZPXorig.ttf --rom built.nds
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
INK_X, INK_Y = 1, 2           # renderB kanji ink origin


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
    args = ap.parse_args()

    import ndspy.rom
    from PIL import ImageFont

    data = REPO / "data"
    chars = json.loads((data / "zh/characters.json").read_text())
    rc = json.loads((data / "renderb_charset.json").read_text())["slots"]
    cm = json.loads((data / "charmap.json").read_text())
    old = json.loads(OUT.read_text())["slots"] if OUT.exists() else {}

    from utils import renderb_names as RN
    sources = list(IN.names(chars).values()) + RN.texts(data)
    need = sorted({IN.ALIASES.get(c, c) for t in sources for c in t})
    native = IN.native_slots(data)
    cjk = [c for c in need if IN.is_cjk(c)]
    missing = [c for c in need if not IN.is_cjk(c) and c not in native]
    if missing:
        raise SystemExit(f"non-CJK characters without a renderB glyph: {''.join(missing)}")

    arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(args.rom)).arm9)
    live = IN.live_slots(arm9, data)
    minted = {int(s) for s in cm["two_byte_zh"].values() if int(s) < 2196}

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
        return (224 <= s < IN.RENDERB_SLOTS and IN.token_safe(s)
                and s not in live and s not in minted)

    slots: dict[int, tuple[str, bool]] = {}
    for c in cjk:                                   # 1. identity reuse
        if c in identity:
            slots[identity[c][0]] = (c, True)
    taken = set(slots)
    rest = [c for c in cjk if c not in identity]
    keep = {e["char"]: int(s) for s, e in old.items() if not e.get("reuse")}
    for c in rest:                                  # 2. keep previous slot
        s = keep.get(c)
        if s is not None and s not in taken and poolable(s):
            slots[s] = (c, False)
            taken.add(s)
    # 3. identified slots first, then never-identified renderB cells
    pool = sorted((s for s in range(224, IN.RENDERB_SLOTS) if s not in taken and poolable(s)),
                  key=lambda s: (str(s) not in rc, s))
    todo = [c for c in rest if c not in {v[0] for v in slots.values()}]
    if len(todo) > len(pool):
        raise SystemExit(f"{len(todo)} characters need a slot, only {len(pool)} free")
    for c, s in zip(todo, pool):
        slots[s] = (c, False)

    font = ImageFont.truetype(str(args.font), FONT_PX)
    out = {}
    for s in sorted(slots):
        c, reuse = slots[s]
        m = glyph_mask(font, c)
        if m is None:
            raise SystemExit(f"{c!r} is not in {args.font.name}")
        out[str(s)] = {"char": c, "reuse": reuse, "cell": renderb_cell(m).hex()}
    doc = {
        "_about": ("renderB name glyphs for the ID-command names (utils/idcmd_names.py) and "
                   "the pilot / unit / weapon names (utils/renderb_names.py): renderB slot -> "
                   "character + 32-byte 2bpp 8x16 cell written over the renderB UI font "
                   "(arm9 0x133F14 + slot*32). reuse=true: the slot's renderB identity is "
                   "already this character. Generated by build/generate_idname_glyphs.py; "
                   "do not hand-edit."),
        "font": {"name": "MuzaiPixel", "file": args.font.name,
                 "sha256": hashlib.sha256(args.font.read_bytes()).hexdigest(),
                 "px": FONT_PX, "license": "SIL OFL 1.1 (data/font/OFL-MuzaiPixel.txt)"},
        "counts": {"chars": len(out), "reuse": sum(v["reuse"] for v in out.values()),
                   "allocated": sum(not v["reuse"] for v in out.values()),
                   "free_after": len(pool) - len(todo)},
        "slots": out,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print(f"{OUT.relative_to(REPO)}: {doc['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

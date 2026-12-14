#!/usr/bin/env python3
"""Preview of the combined weapon-type icons (data/en/icon_glyphs.json "combos") and of the
dual-use 万 (16px) mark drawn beside them.

Each picture is shown in the game's colours (the outline added as the build adds it) at --scale,
with the two 8 x 16 cells marked, then the four in a row at 3x next to a weapon row's ammo digit.
The 万 (16px) pict (14 x 13: its 11-wide JP box widened by pad 1 / 2) is shown the same way, its
outline added around all ink. Rule violations (ink outside x 1-14 / y 1-14, unknown letters, left
cells that differ between 1 and 3, a 万 pict not 13 rows of 14, the two 万 entries differing) stop
it with an error.

    python build/en/combo_preview.py --out combos.png [--scale 12]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "en"))

import json  # noqa: E402

import combo_icons as CI  # noqa: E402
import icon_glyphs as IG  # noqa: E402

COLOURS = {0: (45, 108, 102), 0xA: (115, 57, 0), 0xB: (230, 41, 32), 0xC: (255, 115, 24),
           0xD: (255, 180, 41), 0xE: (255, 255, 139), 0xF: (255, 255, 255)}


def wan() -> list[list[int]]:
    """万 (16px) as the build puts it: the pict in a 1 px ring, outline 0xA around every ink pixel"""
    glyphs = {g["key"]: g for g in json.loads(IG.EN_DOC.read_text(encoding="utf-8"))["glyphs"]}
    a, b = glyphs["万 (16px)"]["pict"], glyphs["万 (16px b)"]["pict"]
    if a != b:
        raise ValueError("万 (16px) and 万 (16px b) must be the same pict")
    if len(a) != 13 or any(len(r) != 14 for r in a):
        raise ValueError("万 (16px): pict must be 13 rows of 14")
    rows = IG._rows("|".join(a))
    out = [[0] * 16 for _ in range(15)]
    for y, r in enumerate(rows):
        out[y + 1][1:15] = r
    ink = {(x, y) for y in range(15) for x in range(16) if out[y][x]}
    for y in range(15):
        for x in range(16):
            if not out[y][x] and any((x + i, y + j) in ink for i in (-1, 0, 1) for j in (-1, 0, 1)):
                out[y][x] = 0xA
    return out
ORDER = [("shoot", 1), ("shoot", 3), ("melee", 1), ("melee", 3)]


def main() -> int:
    from PIL import Image, ImageDraw
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--scale", type=int, default=12)
    args = ap.parse_args()
    s = args.scale
    CI._check_halves()
    pics = [CI.picture(k, n) for k, n in ORDER] + [wan()]
    names = [f"{k} {n}" for k, n in ORDER] + ["万 (16px)"]
    gap = 4 * s
    W = len(pics) * 16 * s + (len(pics) + 1) * gap
    H = 16 * s + 2 * gap + 16 * 3 + gap
    im = Image.new("RGB", (W, H), (20, 20, 20))
    d = ImageDraw.Draw(im)
    for i, (label, p) in enumerate(zip(names, pics)):
        x0, y0 = gap + i * (16 * s + gap), gap
        for y in range(len(p)):
            for x in range(16):
                d.rectangle((x0 + x * s, y0 + y * s, x0 + x * s + s - 1, y0 + y * s + s - 1),
                            fill=COLOURS[p[y][x]])
        if i < len(ORDER):
            d.line((x0 + 8 * s, y0, x0 + 8 * s, y0 + 16 * s - 1), fill=(255, 0, 255))
        d.text((x0, 4), label.replace("万", "wan"), fill=(255, 255, 255))
    # actual-size row (3x): the four pictures side by side on the row's teal
    y0 = 16 * s + 2 * gap
    for i, p in enumerate(pics):
        for y in range(len(p)):
            for x in range(16):
                d.rectangle((gap + (i * 20 + x) * 3, y0 + y * 3, gap + (i * 20 + x) * 3 + 2,
                             y0 + y * 3 + 2), fill=COLOURS[p[y][x]])
    im.save(args.out)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

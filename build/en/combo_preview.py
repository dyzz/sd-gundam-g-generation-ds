#!/usr/bin/env python3
"""Preview of the combined weapon-type icons (data/en/icon_glyphs.json "combos").

Each picture is shown in the game's colours (the outline added as the build adds it) at --scale,
with the two 8 x 16 cells marked, then the four in a row at 3x next to a weapon row's ammo digit.
Rule violations (ink outside x 1-14 / y 1-14, unknown letters, left cells that differ between
1 and 3) stop it with the build's own error.

    python build/en/combo_preview.py --out combos.png [--scale 12]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "en"))

import combo_icons as CI  # noqa: E402

COLOURS = {0: (45, 108, 102), 0xA: (115, 57, 0), 0xC: (255, 115, 24), 0xD: (255, 180, 41),
           0xE: (255, 255, 139)}
ORDER = [("shoot", 1), ("shoot", 3), ("melee", 1), ("melee", 3)]


def main() -> int:
    from PIL import Image, ImageDraw
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--scale", type=int, default=12)
    args = ap.parse_args()
    s = args.scale
    CI._check_halves()
    pics = [CI.picture(k, n) for k, n in ORDER]
    gap = 4 * s
    W = 4 * 16 * s + 5 * gap
    H = 16 * s + 2 * gap + 16 * 3 + gap
    im = Image.new("RGB", (W, H), (20, 20, 20))
    d = ImageDraw.Draw(im)
    for i, ((k, n), p) in enumerate(zip(ORDER, pics)):
        x0, y0 = gap + i * (16 * s + gap), gap
        for y in range(16):
            for x in range(16):
                d.rectangle((x0 + x * s, y0 + y * s, x0 + x * s + s - 1, y0 + y * s + s - 1),
                            fill=COLOURS[p[y][x]])
        d.line((x0 + 8 * s, y0, x0 + 8 * s, y0 + 16 * s - 1), fill=(255, 0, 255))
        d.text((x0, 4), f"{k} {n}", fill=(255, 255, 255))
    # actual-size row (3x): the four pictures side by side on the row's teal
    y0 = 16 * s + 2 * gap
    for i, p in enumerate(pics):
        for y in range(16):
            for x in range(16):
                d.rectangle((gap + (i * 20 + x) * 3, y0 + y * 3, gap + (i * 20 + x) * 3 + 2,
                             y0 + y * 3 + 2), fill=COLOURS[p[y][x]])
    im.save(args.out)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

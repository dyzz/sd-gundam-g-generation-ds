#!/usr/bin/env python3
"""Draw the replaced characters of the phase banners (4a2) in the style of the JP ones.

The JP characters that stay (攻 始 友 第 三, and 撃 開 軍 敵 in Traditional) have soft edges: the
middle of a stroke has the fill index of its row (a ramp from 14 at the top to 8 at the bottom,
every other step a 1-pixel checkerboard of both indices), and an edge pixel lies between the rim (3)
and the fill by how much of it the stroke covers.  A thresholded glyph in flat rows looks heavier
and harder beside them, so this tool samples Noto Sans CJK SC (OFL-1.1) at 16x, emboldened to the
3-pixel strokes of the JP drawing, and writes finished pixels (``"source": "art"``) to
data/zh/obj_labels.json and data/zh-hant/_drawings/image_text.json.  The rim (3) and the drop shadow
(1/2 checkerboard, one pixel lower right) follow the JP drawing too.  Both tables are committed:
a build needs no font.  Run it again only to change a character or this style.

    python build/draw_banner_art.py --noto NotoSansCJKsc-Regular.otf
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parents[1]
SPEC = REPO / "data/zh/obj_labels.json"
HANT = REPO / "data/zh-hant/_drawings/image_text.json"
SS = 16
RIM, SHADE = 3, (1, 2)
# (top row, fill index, second index of the checkerboard), from the JP 攻 / 始 / 軍
RAMP = [(-99, 14, 14), (-4, 14, 13), (-3, 13, 13), (-1, 13, 12), (0, 12, 12), (2, 12, 11), (3, 11, 11),
        (4, 11, 10), (5, 10, 10), (6, 10, 9), (7, 9, 9), (10, 9, 8), (11, 8, 8)]
# ink box in sprite coordinates and extra weight in pixels; the same 军 box at +16 in 敌军 / 第三军
# columns kept from the JP drawing where the new one is empty: the rim of a JP neighbour only
# (軍 beside Traditional 我, 始, 友, 三), never the remains of a character that is replaced too
EDGE = {("开", 0): [0, 1], ("我", 0): [0, 1], ("军", 2): [1, 0], ("军", 3): [1, 0]}
GLYPHS = {
    ("击", 0): ((2, -11, 24, 15), 0.9), ("开", 0): ((26, -10, 49, 15), 0.9),
    ("我", 0): ((-97, -11, -73, 15), 0.7), ("军", 0): ((-71, -10, -45, 16), 0.8),
    ("敌", 1): ((-97, -11, -73, 15), 0.7), ("军", 1): ((-71, -10, -45, 16), 0.8),
    ("军", 2): ((-71, -10, -45, 16), 0.8), ("军", 3): ((-55, -10, -29, 16), 0.8),
}


def coverage(ch: str, w: int, h: int, weight: float, font: Path) -> list[list[float]]:
    """How much of every pixel of a w x h box the glyph covers, contrast raised."""
    big = ImageFont.truetype(str(font), 40 * SS, layout_engine=ImageFont.Layout.BASIC)
    im = Image.new("L", (60 * SS, 60 * SS), 0)
    ImageDraw.Draw(im).text((10 * SS, 0), ch, fill=255, font=big)
    pad = round(weight * SS / 2)
    inner = im.crop(im.getbbox()).resize((w * SS - 2 * pad, h * SS - 2 * pad), Image.LANCZOS)
    full = Image.new("L", (w * SS, h * SS), 0)
    full.paste(inner, (pad, pad))
    if pad:
        full = full.filter(ImageFilter.MaxFilter(2 * pad + 1))
    small = full.point(lambda v: 255 if v > 127 else 0).resize((w, h), Image.BOX)
    px = small.load()
    return [[min(1.0, max(0.0, (px[x, y] / 255 - 0.15) / 0.65)) for x in range(w)] for y in range(h)]


def fill(x: int, y: int) -> int:
    _, a, b = max(r for r in RAMP if r[0] <= y)
    return b if (x + y) % 2 else a


def art(ch: str, box: list[int], ink: tuple, weight: float, font: Path) -> list[str]:
    x0, y0, x1, y1 = ink
    cov = {(x0 + x, y0 + y): v for y, row in enumerate(coverage(ch, x1 - x0, y1 - y0, weight, font))
           for x, v in enumerate(row) if v > 0.08}
    solid = {p for p, v in cov.items() if v >= 0.3}
    rim = {(x + dx, y + dy) for x, y in solid for dx in (-1, 0, 1) for dy in (-1, 0, 1)} | set(cov)
    shade = {(x + 1, y + 1) for x, y in rim} - rim
    out = []
    for y in range(box[1], box[3]):
        row = ""
        for x in range(box[0], box[2]):
            p = (x, y)
            if p in cov:
                row += f"{RIM + round(cov[p] * (fill(x, y) - RIM)):x}"
            else:
                row += str(RIM) if p in rim else str(SHADE[(x + y) % 2]) if p in shade else "."
        out.append(row)
    return out


def dump(doc) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--noto", required=True, type=Path, help="Noto Sans CJK SC Regular")
    args = ap.parse_args()
    text = SPEC.read_text(encoding="utf-8")
    start = text.index('"4a2.bin": {')
    entry, end = json.JSONDecoder().raw_decode(text, text.index("{", start))
    for g in entry["glyphs"]:
        ink, weight = GLYPHS[g["zh"], g["anim"]]
        for k in ("core", "embolden", "threshold", "mask"):
            g.pop(k, None)
        g["keep_edge"] = EDGE.get((g["zh"], g["anim"]), [0, 0])
        g["source"], g["art"] = "art", art(g["zh"], g["box"], ink, weight, args.noto)
    body = json.dumps(entry, ensure_ascii=False, indent=1).replace("\n", "\n  ")
    text = text[:text.index("{", start)] + body + text[end:]
    json.loads(text)
    SPEC.write_text(text, encoding="utf-8")

    hant = json.loads(HANT.read_text(encoding="utf-8"))
    hant["obj_labels"]["4a2.bin"] = [
        {"jp": g["jp"]} if g["zh"] == "我" else {"jp": g["jp"], "keep_jp": True} for g in entry["glyphs"]]
    HANT.write_text(dump(hant), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

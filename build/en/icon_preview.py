#!/usr/bin/env python3
"""Preview sheet of the English icon glyphs (data/en/icon_glyphs.json) in the game's colours.

For every glyph: the JP original and the English drawing as icon_glyphs.py puts it into the
resource (cleared box, ink, the automatic 0xA outline), cut from the glyph's own source sheet and
painted with the icon row of BG palette 0x46B; then the whole status-page icon sheet (496.bin)
before and after. Scale with --scale (default 8).

    python build/en/icon_preview.py --jp jp.nds --muzai MZPX.ttf --out icons.png [--glyphs alt.json]

Errors (a drawing larger than its box, an unknown colour letter) stop it with the glyph's key.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "en"))

import icon_glyphs as IG  # noqa: E402
from utils import static_graphics as SG  # noqa: E402


def palette(rom) -> list[tuple[int, int, int]]:
    raw = bytes(rom.getFileByName("46b.bin"))
    out = [((v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31)
           for v in struct.unpack_from("<16H", raw, 0)]
    out[0] = (45, 108, 102)  # transparent: the status page's teal
    return out


def main() -> int:
    from PIL import Image, ImageDraw
    import ndspy.rom

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--muzai", required=True, help="MuzaiPixel TTF (for 'big' glyphs)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--scale", type=int, default=8)
    ap.add_argument("--glyphs", type=Path, help="an alternative icon_glyphs.json to preview "
                    "(default data/en/icon_glyphs.json)")
    ap.add_argument("--label-font", help="a TTF with CJK for the labels (default: Fusion Pixel 12 px "
                    "beside the repo)")
    args = ap.parse_args()
    if args.glyphs:
        IG.EN_DOC = args.glyphs.resolve()
    rom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    pal, s = palette(rom), args.scale
    doc = json.loads(IG.EN_DOC.read_text(encoding="utf-8"))
    fonts = {"pixel12": args.muzai}
    glyphs = IG._glyphs(rom, doc, fonts)

    def paint(canvas, box):
        x0, y0, x1, y1 = box
        im = Image.new("RGB", ((x1 - x0) * s, (y1 - y0) * s))
        d = ImageDraw.Draw(im)
        for y in range(y0, y1):
            for x in range(x0, x1):
                d.rectangle([(x - x0) * s, (y - y0) * s, (x - x0 + 1) * s - 1, (y - y0 + 1) * s - 1],
                            fill=pal[canvas[y][x]])
        return im

    tiles = []
    for (key, mask, new, (left, right), _), spec in zip(glyphs, doc["glyphs"]):
        name, x, y, w, h = spec["src"]
        jp = SG.decode_index_canvas(bytes(rom.getFileByName(name + ".bin")))[0]
        en = [row[:] for row in jp]
        IG._replace(en, x - left, y, new, key, key in IG.RING)
        box = (max(0, x - left - 2), max(0, y - 2), x + w + right + 2, y + h + 2)
        tiles.append((key, paint(jp, box), paint(en, box)))
    cw = max(t[1].width for t in tiles) * 2 + 3 * s
    ch = max(t[1].height for t in tiles) + 3 * s
    cols = 6
    from PIL import ImageFont
    lf = args.label_font or str(REPO.parent / "sdgundam/assets/fonts/fusion-pixel/"
                                "fusion-pixel-12px-proportional-zh_hans.ttf")
    try:
        font = ImageFont.truetype(lf, 12, layout_engine=ImageFont.Layout.BASIC)
    except OSError:
        font = None
    sheet = Image.new("RGB", (cw * cols, ch * ((len(tiles) + cols - 1) // cols)), (20, 40, 38))
    d = ImageDraw.Draw(sheet)
    for i, (key, a, b) in enumerate(tiles):
        ox, oy = i % cols * cw, i // cols * ch
        sheet.paste(a, (ox + s, oy + 2 * s))
        sheet.paste(b, (ox + 2 * s + a.width, oy + 2 * s))
        d.text((ox + s, oy + 2), key, fill=(230, 240, 236), font=font)
    jp = SG.decode_index_canvas(bytes(rom.getFileByName("496.bin")))[0]
    out, _ = IG.build(rom, fonts, lambda f: bytes(rom.getFileByName(f)))
    en = SG.decode_index_canvas(out["496.bin"])[0]
    half = max(1, s // 2)
    s, s_full = half, s
    a, b = paint(jp, (0, 0, 256, 32)), paint(en, (0, 0, 256, 32))
    full = Image.new("RGB", (max(sheet.width, a.width), sheet.height + a.height * 2 + 6 * half),
                     (20, 40, 38))
    full.paste(sheet, (0, 0))
    full.paste(a, (0, sheet.height + 2 * half))
    full.paste(b, (0, sheet.height + a.height + 4 * half))
    full.save(args.out)
    print(f"{args.out}: {len(tiles)} glyphs, scale {s_full}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

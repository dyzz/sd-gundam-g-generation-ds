#!/usr/bin/env python3
"""Regenerate the OBJ-bank banner/label tables (raw ``graphics`` format).

The battle banners (ターン, 自軍/敵軍/友軍/第三軍 + 攻撃開始, 撃破!!), the
hit/critical pop-ups (ヒット! / クリティカル!!) and the development-tree hint
(R 開発系統図) are OBJ sprites in ``container_0_6`` banks (utils/obj_bank.py)
with raw 4bpp tiles.  ``data/zh/obj_labels.json`` lists, per bank, the JP
characters to redraw: the drawing (anim, cell) that shows them, the box to
clear (sprite coordinates) and the glyph source:

* ``noto``: Noto Sans CJK SC (OFL-1.1, ``--font``, checked against the
  italic-title spec's sha256), oversampled, emboldened and optionally sheared,
  box-filtered to the ``core`` box (default: the JP glyph's ink box less its
  outline) and thresholded;
* ``atlas``: the committed 12x12 runtime atlas cell (stroke pixels only);
* ``mask``: hand-drawn rows (``#``), e.g. Fusion Pixel 8px (OFL-1.1) bitmaps;
* ``art``: the finished pixels of the box, rows of hex palette indices (``.`` is the background):
  426's 击, whose JP style (gradient strokes, dark lower-right shade, rim) the steps below cannot draw.

The glyph is styled from the JP drawing itself: per row, the most common fill
index of the whole drawing (``fill`` indices: everything that is not outline
or shadow) and the most common outline / shadow index of that row; an outline
ring (4- or 8-neighbour) and an offset drop shadow are added.  The painted box
is written back through the tiles that show each pixel (never the cell or
OAM structure): a pixel no tile covers, or two different values for one tile
pixel, is an error.  The byte difference goes to
data/zh/files/graphics/<file>.json.

A Traditional build runs this inside its clone once the atlas is final (build/zh_hant/build_rom.py
pass 2) with --edition zh-hant (utils/edition.py): characters whose JP drawing is already the
Traditional form stay, the others are atlas cells or committed masks, so no font is needed.

    python build/generate_obj_labels.py --jp jp.nds --font NotoSansCJKsc-Regular.otf [--preview sheet.png]
    python build/generate_obj_labels.py --jp jp.nds --edition zh-hant
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as icons  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import font_atlas, static_graphics  # noqa: E402
from utils.edition import EDITIONS, add_strokes, for_edition, same_drawing, strokes  # noqa: E402
from utils.obj_bank import ObjBank, set_pixel  # noqa: E402
from utils.rom import load_rom  # noqa: E402

SPEC = REPO / "data" / "zh" / "obj_labels.json"
ITALIC_SPEC = REPO / "data" / "zh" / "italic_titles.json"
OUT_DIR = REPO / "data" / "zh" / "files" / "graphics"


def noto_mask(ch: str, w: int, h: int, font: Path, g: dict) -> list[list[bool]]:
    from PIL import Image, ImageDraw, ImageFont

    s = int(g.get("oversample", 8))
    size = int(h * s * 1.2)
    canvas = int(size * 2.2)
    image = Image.new("L", (canvas, canvas), 0)
    stroke = max(0, round(float(g.get("embolden", 0.1)) * h * s))
    ImageDraw.Draw(image).text((canvas // 4, canvas // 4), ch,
                               font=ImageFont.truetype(str(font), size, layout_engine=ImageFont.Layout.BASIC),
                               fill=255, stroke_width=stroke, stroke_fill=255)
    shear = float(g.get("shear", 0))
    if shear:
        image = image.transform(image.size, Image.AFFINE, (1, shear, -shear * canvas / 2, 0, 1, 0),
                                resample=Image.BILINEAR)
    image = image.crop(image.getbbox()).resize((w, h), Image.BOX)
    thr = float(g.get("threshold", 0.45)) * 255
    return [[image.getpixel((x, y)) > thr for x in range(w)] for y in range(h)]


def glyph_mask(g: dict, core, font: Path, atlas: bytes, slots: dict[str, int]):
    src = g.get("source", "noto")
    if src == "noto":
        x0, y0, x1, y1 = core
        return noto_mask(g["zh"], x1 - x0, y1 - y0, font, g)
    if src == "atlas":
        cell = static_graphics.atlas_cell(atlas, int(slots[g["zh"]]))
        rows = [[v == 1 for v in row] for row in cell]
    elif src == "mask":
        rows = [[c == "#" for c in row] for row in g["mask"]]
    else:
        raise ValueError(f"{g['jp']}: unknown glyph source {src!r}")
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


def row_modes(image, values: set[int]) -> dict[int, int]:
    modes = {}
    for y, row in enumerate(image):
        seen = Counter(v for v in row if v in values)
        if seen:
            modes[y] = seen.most_common(1)[0][0]
    return modes


def smooth_fills(modes: dict[int, int]) -> dict[int, int]:
    """The fill gradient without single-row dips: a JP row whose most common
    fill is the dark bevel under the horizontal strokes above it (自軍 row 6 ->
    index 8 between rows of 14) is not part of the gradient, and the redrawn
    glyph painted with it showed a dark line across 军.  A row darker than both
    neighbours takes the darker neighbour; a top row darker than the row below
    it (JP outline row, the redrawn glyph reaches it) takes that row's fill."""
    ys = sorted(modes)
    out = dict(modes)
    for a, y, b in zip(ys, ys[1:], ys[2:]):
        if modes[y] < modes[a] and modes[y] < modes[b]:
            out[y] = min(modes[a], modes[b])
    if len(ys) > 1 and modes[ys[0]] < modes[ys[1]]:
        out[ys[0]] = out[ys[1]]
    return out


def nearest(modes: dict[int, int], y: int, default: int) -> int:
    if y in modes:
        return modes[y]
    if not modes:
        return default
    return modes[min(modes, key=lambda k: (abs(k - y), k))]


def paint(bank: ObjBank, tiles: bytearray, entry: dict, g: dict, font: Path,
          atlas: bytes, slots: dict[str, int], written: dict) -> dict:
    cell = bank.anims[g["anim"]][g["cell"]]
    full = bank.cell_box(cell)
    image, owner, _ = bank.compose(cell, full, tiles, skip_tile0=True)
    fx, fy = full[0], full[1]
    style = dict(entry.get("style", {}), **g.get("style", {}))
    outline_set = set(style.get("outline", []))
    shadow_set = set(style.get("shadow", []))
    background = int(style.get("background", 0))
    fill_set = set(range(1, 16)) - outline_set - shadow_set - {background}
    if "fill" in style:  # the fill indices, when a row's commonest other index is decoration
        fill_set = set(style["fill"])
    fills = row_modes(image, fill_set)
    if style.get("smooth_fill"):
        fills = smooth_fills(fills)
    outlines = row_modes(image, outline_set)
    shadows = row_modes(image, shadow_set)

    bx0, by0, bx1, by1 = (v - o for v, o in zip(g["box"], (fx, fy, fx, fy)))
    if "core" in g:
        cx0, cy0, cx1, cy1 = (v - o for v, o in zip(g["core"], (fx, fy, fx, fy)))
    else:
        ink = [(x, y) for y in range(by0, by1) for x in range(bx0, bx1)
               if image[y][x] in fill_set | outline_set]
        if not ink:
            raise ValueError(f"{g['jp']}: no JP ink in box")
        pad = 1 if outline_set else 0
        cx0, cy0 = min(x for x, _ in ink) + pad, min(y for _, y in ink) + pad
        cx1, cy1 = max(x for x, _ in ink) + 1 - pad, max(y for _, y in ink) + 1 - pad
    art = g["art"] if g.get("source") == "art" else None
    mask = [] if art else glyph_mask(g, (cx0, cy0, cx1, cy1), font, atlas, slots)
    if art is None and g.get("source", "noto") != "noto":  # bitmap: centred in the core box
        mw = max((x + 1 for row in mask for x, v in enumerate(row) if v), default=0)
        cx0 += (cx1 - cx0 - mw) // 2 + int(g.get("dx", 0))
        cy0 += int(g.get("dy", 0))

    H, W = by1 - by0, bx1 - bx0
    M = [[False] * W for _ in range(H)]
    for y, row in enumerate(mask):
        for x, v in enumerate(row):
            X, Y = cx0 + x - bx0, cy0 + y - by0
            if v:
                if not (0 <= X < W and 0 <= Y < H):
                    raise ValueError(f"{g['zh']}: glyph leaves the box")
                M[Y][X] = True
    ring = ((1, 0), (-1, 0), (0, 1), (0, -1))
    if style.get("outline_diagonal"):
        ring += ((1, 1), (1, -1), (-1, 1), (-1, -1))
    O = [[not M[y][x] and bool(outline_set) and any(
        0 <= y + dy < H and 0 <= x + dx < W and M[y + dy][x + dx] for dx, dy in ring)
        for x in range(W)] for y in range(H)]
    S = [[False] * W for _ in range(H)]
    if shadow_set and style.get("shadow_offset"):
        sdx, sdy = style["shadow_offset"]
        for y in range(H):
            for x in range(W):
                sy, sx = y - sdy, x - sdx
                if 0 <= sy < H and 0 <= sx < W and (M[sy][sx] or O[sy][sx]) \
                        and not M[y][x] and not O[y][x]:
                    S[y][x] = True

    new = [[background] * W for _ in range(H)]
    for y in range(H):
        Y = by0 + y
        for x in range(W):
            if M[y][x]:
                new[y][x] = nearest(fills, Y, 15)
            elif O[y][x]:
                new[y][x] = nearest(outlines, Y, min(outline_set))
            elif S[y][x]:
                if style.get("shadow_dither"):  # JP 1/2 checkerboard, on sprite coordinates
                    order = list(style["shadow"])
                    new[y][x] = order[(bx0 + x + fx + Y + fy) % len(order)]
                else:
                    new[y][x] = nearest(shadows, Y, min(shadow_set))
    if art:
        if [len(r) for r in art] != [W] * H:
            raise ValueError(f"{g['zh']}: the art does not fill its box")
        new = [[background if c == "." else int(c, 16) for c in r] for r in art]
    keep = g.get("keep_edge", 0)
    left, right = (keep, keep) if isinstance(keep, int) else keep
    for y in range(H):
        for x in list(range(left)) + list(range(W - right, W)):
            if new[y][x] == background:
                new[y][x] = image[by0 + y][bx0 + x]

    writes: dict[tuple[int, int, int], int] = {}
    lost = 0
    for y in range(H):
        for x in range(W):
            o = owner[by0 + y][bx0 + x]
            if o is None:
                lost += bool(new[y][x])
                continue
            if writes.get(o, new[y][x]) != new[y][x]:
                raise ValueError(f"{g['zh']}: tile {o[0]} pixel {o[1:]} needs two values")
            writes[o] = new[y][x]
    for o, v in writes.items():
        if written.get(o, (v, None))[0] != v:
            raise ValueError(f"{g['zh']}: tile {o[0]} pixel {o[1:]} was already written by "
                             f"{written[o][1]} with another value")
    if lost > int(g.get("allow_lost", 0)):
        raise ValueError(f"{g['zh']}: {lost} glyph pixels fall where no tile is shown")
    for (t, yy, xx), v in writes.items():
        set_pixel(tiles, bank.gfx_off, t, yy, xx, v)
        written[(t, yy, xx)] = (v, g["zh"])
    return {"tiles": sorted({t for t, _, _ in writes}), "lost": lost,
            "core": [cx0 + fx, cy0 + fy, cx1 + fx, cy1 + fy]}


def paint_canvas(canvas: list[list[int]], entry: dict, label: dict) -> None:
    """BG status-marker labels (``kind: bgres``): stroke/shadow pixels in the
    box go back to their row's background (most common other index of that
    box row), then the mask is drawn centred in the box with the atlas drop
    shadow (right, below, below-right)."""
    stroke, shadow = int(entry["style"]["stroke"]), int(entry["style"]["shadow"])
    x0, y0, x1, y1 = label["box"]
    for y in range(y0, y1):
        seen = Counter(v for v in canvas[y][x0:x1] if v not in (stroke, shadow))
        if not seen:
            raise ValueError(f"{label['zh']}: box row {y} has no background")
        back = seen.most_common(1)[0][0]
        for x in range(x0, x1):
            if canvas[y][x] in (stroke, shadow):
                canvas[y][x] = back
    rows = label["mask"]
    width = max(len(r) for r in rows)
    left = x0 + (x1 - x0 - width) // 2 + int(label.get("dx", 0))
    top = int(label["y"])
    ink = {(left + x, top + y) for y, r in enumerate(rows) for x, c in enumerate(r) if c == "#"}
    for x, y in ink:
        if not (x0 <= x < x1 - 1 and y0 <= y < y1 - 1):
            raise ValueError(f"{label['zh']}: mask leaves the box")
        canvas[y][x] = stroke
    for x, y in ink:
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            if (x + dx, y + dy) not in ink:
                canvas[y + dy][x + dx] = shadow


def clear_strays(bank: ObjBank, tiles: bytearray, entry: dict, written: dict) -> int:
    """Blank the JP outline/shadow pixels a redraw leaves behind: the JP glyph's
    outline reaches a pixel or two past the box (撃's left edge beside 攻, 敵's
    right shadow), and keep_edge keeps the box's edge columns.  With the JP
    stroke gone they stand alone and read as burrs.  A pixel within 3 px of a
    glyph box goes to 0 when it is outline or shadow with no fill (outline: no
    fill or outline for shadow) within 2 px, repeated until nothing changes.  A
    tile pixel is left alone if blanking it would touch fill in any drawing that
    shows the tile.  Returns the number of tile pixels blanked."""
    style = entry.get("style", {})
    outline_set, shadow_set = set(style.get("outline", [])), set(style.get("shadow", []))
    background = int(style.get("background", 0))
    fill_set = set(range(1, 16)) - outline_set - shadow_set - {background}
    by_cell: dict = {}
    for g in entry["glyphs"]:
        by_cell.setdefault((g["anim"], g["cell"]), []).append(g["box"])
    keep: set = set()
    blanked: set = set()
    while True:
        todo = {}
        for (ai, ci), boxes in by_cell.items():
            cell = bank.anims[ai][ci]
            full = bank.cell_box(cell)
            image, owner, _ = bank.compose(cell, full, tiles, skip_tile0=True)
            H, W = len(image), len(image[0])

            def near(x, y, values):
                return any(image[yy][xx] in values
                           for yy in range(max(0, y - 2), min(H, y + 3))
                           for xx in range(max(0, x - 2), min(W, x + 3)))
            for x0, y0, x1, y1 in boxes:
                for y in range(max(0, y0 - full[1] - 3), min(H, y1 - full[1] + 3)):
                    for x in range(max(0, x0 - full[0] - 3), min(W, x1 - full[0] + 3)):
                        v, o = image[y][x], owner[y][x]
                        if o is None or o in keep:
                            continue
                        if (v in outline_set and not near(x, y, fill_set)) or \
                                (v in shadow_set and not near(x, y, fill_set | outline_set)):
                            todo[o] = v
        if not todo:
            return len(blanked)
        before = bytes(tiles)
        for t, yy, xx in todo:
            set_pixel(tiles, bank.gfx_off, t, yy, xx, background)
        for ai, ci, box, a, b, banks in changed_drawings(bank, before, bytes(tiles)):
            _, owner, _ = bank.compose(bank.anims[ai][ci], box, before, skip_tile0=True)
            for y, row in enumerate(b):
                for x, v in enumerate(row):
                    if v == a[y][x]:
                        continue
                    touch = any(a[yy][xx] in fill_set
                                for yy in range(max(0, y - 1), min(len(a), y + 2))
                                for xx in range(max(0, x - 1), min(len(row), x + 2)))
                    if touch:
                        keep.add(owner[y][x])
        for o in todo:
            if o in keep:
                set_pixel(tiles, bank.gfx_off, *o, todo[o])
            else:
                blanked.add(o)


def changed_drawings(bank: ObjBank, before: bytes, after: bytes):
    out = []
    for ai, cells in enumerate(bank.anims):
        seen = set()
        for ci, cell in enumerate(cells):
            if not cell.oams:
                continue
            key = tuple((o.x, o.y, o.w, o.h, o.bank, tuple(cell.slots[o.slot:o.slot + o.w * o.h // 64]))
                        for o in cell.oams)
            if key in seen:
                continue
            seen.add(key)
            box = bank.cell_box(cell)
            a, _, banks = bank.compose(cell, box, before, skip_tile0=True)
            b, _, _ = bank.compose(cell, box, after, skip_tile0=True)
            if a != b:
                out.append((ai, ci, box, a, b, banks))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--font", type=Path, help="NotoSansCJKsc-Regular.otf")
    ap.add_argument("--preview", type=Path, help="write a JP/ZH sheet of every changed drawing here")
    ap.add_argument("--edition", choices=EDITIONS, default="zh")
    ap.add_argument("--only", nargs="+", metavar="FILE", help="write these tables only (no font "
                    "needed when none of their glyphs is sampled from it)")
    args = ap.parse_args()
    want = json.loads(ITALIC_SPEC.read_text(encoding="utf-8"))["font"]["sha256"]
    if args.font is None:
        if args.edition == "zh" and not args.only:
            ap.error("--font is required for the Simplified drawings")
    elif hashlib.sha256(args.font.read_bytes()).hexdigest() != want:
        raise SystemExit(f"{args.font}: not the Noto Sans CJK SC build the specs pin")
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    rom = load_rom(str(args.jp))
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    slots = PL.char_slots()
    sheets = []
    for name, entry in spec["files"].items():
        if same_drawing(name, args.edition) or args.only and name not in args.only:
            continue
        jp = bytes(rom.files[rom.filenames.idOf(name)])
        if entry.get("kind") == "bgres":
            canvas, mapping = static_graphics.decode_index_canvas(jp)
            for label in for_edition("obj_labels", name, entry["labels"], args.edition):
                paint_canvas(canvas, entry, label)
                print(f"  {name} {label['jp']} → {label['zh']}")
            add_strokes(canvas, strokes(name, args.edition) or [], entry["style"]["stroke"],
                        entry["style"]["shadow"])
            zh = static_graphics.repack_canvas(jp, canvas, mapping, where=name)
            table = {
                "file": name,
                "what": entry["what"] + " Generated by build/generate_obj_labels.py.",
                "format": "graphics",
                "regions": icons._regions(jp, zh),
            }
            path = OUT_DIR / (name.removesuffix(".bin") + ".json")
            path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"{path.relative_to(REPO)}: {len(table['regions'])} region(s), "
                  f"{sum(r['size'] for r in table['regions'])} bytes")
            continue
        entry = dict(entry, glyphs=for_edition("obj_labels", name, entry["glyphs"], args.edition))
        bank = ObjBank(jp)
        tiles = bytearray(jp)
        written: dict = {}
        for g in entry["glyphs"]:
            info = paint(bank, tiles, entry, g, args.font, atlas, slots, written)
            print(f"  {name} {g['jp']} → {g['zh']} (anim {g['anim']}): core {info['core']}, "
                  f"tiles {info['tiles']}")
        if entry.get("style", {}).get("clear_strays"):
            print(f"  {name}: {clear_strays(bank, tiles, entry, written)} stray JP pixel(s) blanked")
        zh = bytes(tiles)
        for ai, ci, box, a, b, banks in changed_drawings(bank, jp, zh):
            sheets.append((name, ai, ci, bank, a, b, banks))
        table = {
            "file": name,
            "what": entry["what"] + " Generated by build/generate_obj_labels.py.",
            "format": "graphics",
            "regions": icons._regions(jp, zh),
        }
        path = OUT_DIR / (name.removesuffix(".bin") + ".json")
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {len(table['regions'])} region(s), "
              f"{sum(r['size'] for r in table['regions'])} bytes; "
              f"{sum(1 for s in sheets if s[0] == name)} drawing(s) change")
    if args.preview:
        from PIL import Image, ImageDraw
        scale, pad = 2, 4
        width = max(len(a[0]) for *_, a, _, _ in sheets) * 2 + 3 * pad + 90
        height = sum(len(a) + pad for *_, a, _, _ in sheets) + pad
        sheet = Image.new("RGB", (width, height), (48, 0, 48))
        pen = ImageDraw.Draw(sheet)
        y = pad
        for name, ai, ci, bank, a, b, banks in sheets:
            pen.text((2, y), f"{name} {ai}/{ci}", fill="white")
            for k, img in enumerate((a, b)):
                ox = 90 + k * (len(a[0]) + pad)
                for yy, row in enumerate(img):
                    for xx, v in enumerate(row):
                        if v:
                            sheet.putpixel((ox + xx, y + yy), bank.color(banks[yy][xx], v))
            y += len(a) + pad
        sheet.resize((width * scale, height * scale), Image.NEAREST).save(args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

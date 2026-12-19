#!/usr/bin/env python3
"""Regenerate the bold italic BG title tables (raw ``graphics`` format).

The extras pages (BGMモード, SEモード, イベント鑑賞, キャラクタープロフィール,
ユニットプロフィール), the session-clear screen and the level-up banner carry
their titles as anti-aliased bold italic art with a per-row vertical gradient,
baked into fixed-budget BG tile resources.  ``data/zh/italic_titles.json``
lists, per resource, each title's clear box, background index, the JP Latin
pieces to keep (``keep``: the connected ink components left or right of
``split``) and the Chinese text to render.

The Chinese text is drawn in Noto Sans CJK SC (OFL-1.1; ``--font``, checked
against the spec's sha256) at ``oversample`` times the title's ink height,
emboldened by ``embolden`` oversampled pixels, sheared by ``shear`` and box
filtered down to a coverage map exactly as tall as the JP title.  Coverage maps
onto the row's own gradient index (the most common bright index of that JP
row), interpolated toward the background for partial pixels.  The kept pieces
and the rendered text are kerned on their slanted ink (one empty pixel in every
row both occupy) and centred on the JP title's centre, the canvas is repacked inside the resource's own tile budget
(utils/static_graphics.repack_canvas; for an LZSS pack, ``pack``, the part is
written back into its own tiles and the chars recompressed) and the byte difference is written to
data/zh/files/graphics/<file>.json.

    python build/generate_italic_titles.py --jp jp.nds --font NotoSansCJKsc-Regular.otf
    python build/generate_italic_titles.py ... --preview sheet.png

A Traditional build runs this inside its clone with --edition zh-hant: the titles then come from
the committed coverage maps (``coverage`` in data/zh-hant/_drawings/image_text.json: one hexadecimal
digit a pixel, written by build/zh_hant/draw_image_masks.py), so no font is needed.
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
from utils import map_command_menu as M  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils.edition import EDITIONS, for_edition, same_drawing  # noqa: E402
from utils.rom import load_rom  # noqa: E402

SPEC = REPO / "data" / "zh" / "italic_titles.json"
OUT_DIR = REPO / "data" / "zh" / "files" / "graphics"
STRONG = 6  # ink at or above this index anchors a component


def coverage(text: str, height: int, font_path: Path, cfg: dict) -> list[list[float]]:
    """Sheared, emboldened coverage of ``text`` whose ink is ``height`` rows tall."""
    from PIL import Image, ImageDraw, ImageFont

    s, emb, shear = int(cfg["oversample"]), int(cfg["embolden"]), float(cfg["shear"])

    def draw(size: int):
        font = ImageFont.truetype(str(font_path), size, layout_engine=ImageFont.Layout.BASIC)
        image = Image.new("L", (int(size * len(text) * 1.3) + 4 * size, size * 2), 0)
        pen = ImageDraw.Draw(image)
        x = size
        for ch in text:
            pen.text((x, size // 2), ch, font=font, fill=255, stroke_width=emb, stroke_fill=255)
            x += font.getlength(ch)
        return image

    target = height * s
    box = draw(target).getbbox()
    image = draw(round(target * target / (box[3] - box[1])))
    box = image.getbbox()
    image = image.crop((0, box[1], image.width, box[1] + target))
    w, h = image.size
    sheared = Image.new("L", (w + int(shear * h) + s, h), 0)
    sheared.paste(image, (0, 0))
    sheared = sheared.transform(sheared.size, Image.AFFINE, (1, shear, -shear * h, 0, 1, 0),
                                resample=Image.BILINEAR)
    box = sheared.getbbox()
    x0, x1 = box[0] // s * s, -(-box[2] // s) * s
    small = sheared.crop((x0, 0, x1, h)).resize(((x1 - x0) // s, height), Image.BOX)
    grid = [[small.getpixel((x, y)) / 255 for x in range(small.width)] for y in range(height)]
    floor = float(cfg["min_coverage"])
    live = [x for x in range(small.width) if any(row[x] >= floor for row in grid)]
    return [row[live[0]:live[-1] + 1] for row in grid]


def components(canvas, box, bg):
    """Ink pixels of ``box`` grouped by their nearest strong 8-connected component."""
    x0, y0, x1, y1 = box
    ink = {(x, y): canvas[y][x] for y in range(y0, y1) for x in range(x0, x1)
           if canvas[y][x] != bg}
    label: dict[tuple[int, int], int] = {}
    count = 0
    for start in sorted(p for p, v in ink.items() if v >= STRONG):
        if start in label:
            continue
        stack = [start]
        label[start] = count
        while stack:
            x, y = stack.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q not in label and ink.get(q, 0) >= STRONG:
                        label[q] = count
                        stack.append(q)
        count += 1
    strong = list(label)
    for p in ink:
        if p not in label:
            near = min(strong, key=lambda q: (max(abs(q[0] - p[0]), abs(q[1] - p[1])), q))
            label[p] = label[near]
    groups: list[dict[tuple[int, int], int]] = [{} for _ in range(count)]
    for p, v in ink.items():
        groups[label[p]][p] = v
    return groups


def ramp(canvas, box, bg, rows):
    """Per-row gradient index: the most common bright index of the JP title row."""
    x0, _, x1, _ = box
    out, last = [], None
    for y in rows:
        bright = Counter(v for v in canvas[y][x0:x1] if v != bg and v >= 5)
        value = bright.most_common(1)[0][0] if bright else last
        out.append(value)
        last = value
    first = next(v for v in out if v is not None)
    out = [first if v is None else v for v in out]
    # A row darker than both neighbours is a sampling artefact, not part of the
    # gradient: the JP row held mostly the anti-aliased lower edges of the
    # horizontal strokes above it (SEモード row 4 -> index 5), and the Chinese
    # strokes painted with it showed a dark line across the title.
    for i in range(1, len(out) - 1):
        if out[i] < out[i - 1] and out[i] < out[i + 1]:
            out[i] = min(out[i - 1], out[i + 1])
    return out


def paint_title(canvas, title: dict, font_path: Path | None, cfg: dict) -> dict:
    x0, y0, x1, y1 = title["box"]
    bg = int(title["bg"])
    aa_min = int(title.get("aa_min", bg + 1))
    groups = components(canvas, title["box"], bg)
    if not groups:
        raise ValueError(f"{title['jp']}: no ink in box")
    every = [p for g in groups for p in g]
    rows = range(min(y for _, y in every), max(y for _, y in every) + 1)
    if min(x for x, _ in every) == x0 or max(x for x, _ in every) == x1 - 1:
        raise ValueError(f"{title['jp']}: ink touches the box edge")
    centre = (min(x for x, _ in every) + max(x for x, _ in every) + 1) / 2
    shades = ramp(canvas, title["box"], bg, rows)

    kept: dict[tuple[int, int], int] = {}
    keep = title.get("keep")
    if keep:
        split = int(keep["split"])
        source = groups
        if "box" in keep:  # the same Latin art, cleanly separable in another title
            source = components(canvas, keep["box"], bg)
            top = min(y for g in source for _, y in g)
            source = [{(x, y - top + rows[0]): v for (x, y), v in g.items()} for g in source]
        for g in source:
            left = min(x for x, _ in g if g[(x, _)] >= STRONG) if any(v >= STRONG for v in g.values()) \
                else min(x for x, _ in g)
            if (left < split) == (keep["side"] == "prefix"):
                kept.update(g)
        if not kept:
            raise ValueError(f"{title['jp']}: keep selects nothing")

    if "coverage" in title:
        cov = [[int(c, 16) / 15 for c in row] for row in title["coverage"]]
        if len(cov) != len(rows):
            raise ValueError(f"{title['zh']}: coverage has {len(cov)} rows, the JP title {len(rows)}")
    else:
        cov = coverage(title["render"], len(rows), font_path, dict(cfg, **title.get("font", {})))
    floor = float(cfg["min_coverage"])
    text: dict[tuple[int, int], int] = {}
    for r, y in enumerate(rows):
        for c, a in enumerate(cov[r]):
            v = max(aa_min, round(bg + a * (shades[r] - bg))) if a >= floor else bg
            if v > bg:
                text[(c, y)] = v
    pieces = [text]
    if kept:
        kx0 = min(x for x, _ in kept)
        kept = {(x - kx0, y): v for (x, y), v in kept.items()}
        pieces = [kept, text] if keep["side"] == "prefix" else [text, kept]

    # Kern on the slanted ink: each piece sits as close as its rows allow, one
    # empty pixel from the previous piece in every row both of them occupy.
    placed: dict[tuple[int, int], int] = {}
    for piece in pieces:
        shift = 0
        if placed:
            right = {}
            for (x, y) in placed:
                right[y] = max(right.get(y, x), x)
            shift = max(right[y] + 2 + int(title.get("gap", 0)) - x for (x, y) in piece if y in right)
        for (x, y), v in piece.items():
            placed[(x + shift, y)] = v
    lo, hi = min(x for x, _ in placed), max(x for x, _ in placed)
    dx = round(centre - (lo + hi + 1) / 2) + int(title.get("dx", 0))
    placed = {(x + dx, y): v for (x, y), v in placed.items()}

    for y in range(y0, y1):
        for xx in range(x0, x1):
            canvas[y][xx] = bg
    for (px, py), v in placed.items():
        if not (x0 <= px < x1 and y0 <= py < y1):
            raise ValueError(f"{title['zh']}: pixel {px},{py} leaves the box")
        canvas[py][px] = v
    return {"jp": title["jp"], "zh": title["zh"], "rows": [rows[0], rows[-1]],
            "ramp": shades, "x": [min(p[0] for p in placed), max(p[0] for p in placed)]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--font", type=Path, help="NotoSansCJKsc-Regular.otf")
    ap.add_argument("--preview", type=Path, help="write a JP/ZH grayscale sheet here")
    ap.add_argument("--edition", choices=EDITIONS, default="zh")
    args = ap.parse_args()
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    cfg = spec["font"]
    if args.font is None:
        if args.edition == "zh":
            ap.error("--font is required for the Simplified titles")
    elif (digest := hashlib.sha256(args.font.read_bytes()).hexdigest()) != cfg["sha256"]:
        raise SystemExit(f"{args.font}: sha256 {digest} != spec {cfg['sha256']}")
    rom = load_rom(str(args.jp))
    sheets = []
    for name, entry in spec["files"].items():
        if same_drawing(name, args.edition):
            continue
        jp = bytes(rom.files[rom.filenames.idOf(name)])
        pack = entry.get("pack")
        if pack:  # LZSS pack (u32 table: chars, palette, BG map parts)
            src = PL.source_contract(jp, pack["first_part"], pack["last_part"])
            chr_data, parts, stock = M.load(jp, src)
            canvas = [row[:] for row in stock[pack["part"]]]
        else:
            canvas, mapping = SG.decode_index_canvas(jp)
        before = [row[:] for row in canvas]
        for title in for_edition("italic_titles", name, entry["titles"], args.edition):
            info = paint_title(canvas, title, args.font, cfg)
            print(f"  {name} {info['jp']} → {info['zh']}: rows {info['rows']} x {info['x']}")
        if pack:
            new_chr = M.write_back(chr_data, parts, stock, [(name, pack["part"], canvas, None)])
            zh = PL.store_chars(name, jp, src, new_chr, append=bool(pack.get("append_chars")))
        else:
            zh = SG.repack_canvas(jp, canvas, mapping, where=name)
        table = {
            "file": name,
            "what": entry["what"] + " Generated by build/generate_italic_titles.py.",
            "format": "graphics",
            "regions": icons._regions(jp, zh[:len(jp)]),
        }
        if len(zh) > len(jp):
            table["append_hex"] = zh[len(jp):].hex()
        path = OUT_DIR / (name.removesuffix(".bin") + ".json")
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {len(table['regions'])} region(s), "
              f"{sum(r['size'] for r in table['regions'])} bytes")
        sheets.append((name, before, canvas))
    if args.preview:
        from PIL import Image
        rows = [(n, c) for n, b, a in sheets for c in (b, a)]
        height = sum(min(len(c), 176) for _, c in rows)
        sheet = Image.new("L", (256, height))
        y = 0
        for _, c in rows:
            for yy, row in enumerate(c[:176]):
                for x, v in enumerate(row[:256]):
                    sheet.putpixel((x, y + yy), v * 17)
            y += min(len(c), 176)
        sheet.resize((512, height * 2), Image.NEAREST).save(args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

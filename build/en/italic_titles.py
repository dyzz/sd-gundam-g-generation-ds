"""English for the bold italic BG titles (data/zh/italic_titles.json, build/generate_italic_titles.py):
the extras page titles, the session-clear result captions, the level-up banner and the
objective-screen titles.

Each title is the Simplified one (clear box, background, gradient, kept Latin pieces) with
``data/en/italic_titles.json``'s English ``render`` (and ``keep`` / ``box`` where the English keeps
other pieces or needs more room), drawn by the generator's own ``paint_title`` in Chakra Petch
Bold (OFL) sheared like the Simplified text.
"""
from __future__ import annotations

import copy
from collections import Counter
import dataclasses
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_italic_titles as GI  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import map_command_menu as M  # noqa: E402
from utils import static_graphics as SG  # noqa: E402

EN_DOC = REPO / "data" / "en" / "italic_titles.json"
_coverage = GI.coverage


def _squeezed(text, height, font_path, cfg):
    """Sheared coverage of ``text`` at the size where capitals-to-descenders ("Hgjpqy") fill
    ``height`` rows, so every title of one height gets one letter size (the generator scales each
    string's own ink), scaled across to at most ``maxw`` columns."""
    from PIL import Image, ImageDraw, ImageFont
    s, emb, shear = int(cfg["oversample"]), int(cfg["embolden"]), float(cfg["shear"])

    def draw(t: str, size: int):
        font = ImageFont.truetype(str(font_path), size)
        image = Image.new("L", (int(size * len(t) * 1.3) + 4 * size, size * 2), 0)
        ImageDraw.Draw(image).text((size, size // 2), t, font=font, fill=255,
                                   stroke_width=emb, stroke_fill=255)
        return image

    target = height * s
    ref = draw("Hgjpqy", target).getbbox()
    size = round(target * target / (ref[3] - ref[1]))
    ref = draw("Hgjpqy", size).getbbox()
    image = draw(text, size)
    image = image.crop((0, ref[1], image.width, ref[1] + target))
    w, h = image.size
    sheared = Image.new("L", (w + int(shear * h) + s, h), 0)
    sheared.paste(image, (0, 0))
    sheared = sheared.transform(sheared.size, Image.AFFINE, (1, shear, -shear * h, 0, 1, 0),
                                resample=Image.BILINEAR)
    box = sheared.getbbox()
    x0, x1 = box[0] // s * s, -(-box[2] // s) * s
    cols = (x1 - x0) // s
    maxw = cfg.get("maxw")
    if maxw and cols > maxw:
        cols = int(maxw)
    small = sheared.crop((x0, 0, x1, h)).resize((cols, height), Image.BOX)
    grid = [[small.getpixel((x, y)) / 255 for x in range(cols)] for y in range(height)]
    floor = float(cfg["min_coverage"])
    live = [x for x in range(cols) if any(row[x] >= floor for row in grid)]
    grid = [row[live[0]:live[-1] + 1] for row in grid]
    sharpen = cfg.get("sharpen")
    if sharpen:
        # the JP titles are hard-edged, one gradient colour a row: coverage below lo is
        # background, above hi full ink, only the edge between keeps a step toward the
        # background (the palette runs yellow -> red by index, so that step is the red rim)
        lo, hi = map(float, sharpen)
        grid = [[0 if v < lo else 1 if v >= hi else (v - lo) / (hi - lo) for v in row] for row in grid]
    return grid


GI.coverage = _squeezed


def _ramp(canvas, box, bg, rows):
    """Per-row gradient index for the English: the brightest index the JP row shows at least
    twice (the most common one, GI.ramp, picked the red anti-aliased edges of the JP's top
    rows, index 6, so the English cap tops came out red), and every row above the brightest one
    takes it (the gradient starts at its top colour)."""
    x0, _, x1, _ = box
    out = []
    for y in rows:
        seen = Counter(v for v in canvas[y][x0:x1] if v != bg and v >= 5)
        twice = [v for v, n in seen.items() if n >= 2] or list(seen)
        out.append(max(twice) if twice else None)
    for i in range(1, len(out)):
        out[i] = out[i - 1] if out[i] is None else out[i]
    for i in range(len(out) - 2, -1, -1):
        out[i] = out[i + 1] if out[i] is None else out[i]
    top = out.index(max(out))
    return [out[top]] * top + out[top:]


GI.ramp = _ramp


def _ink_cells(canvas, title):
    """the screen cells holding the title's ink (index above its background) inside its box"""
    x0, y0, x1, y1 = title["box"]
    bg = int(title["bg"])
    return {(x // 8, y // 8) for y in range(y0, y1) for x in range(x0, x1) if canvas[y][x] > bg}


def _ink_palettes(canvas, title, mapping) -> int | None:
    """the BG palette of the cells the JP / Simplified title is drawn in (one per title)"""
    pals = {mapping.entries[ty * mapping.width_tiles + tx] >> 12 for tx, ty in _ink_cells(canvas, title)}
    if len(pals) != 1:
        raise ValueError(f"{title['jp']}: ink in palettes {sorted(pals)}")
    return pals.pop()


def _repaint_palettes(canvas, title, mapping, entries, pal) -> list[list[int]]:
    """The English can reach cells the JP left blank in another palette (the session-clear
    captions' first columns are the frame's blue): give every cell with English ink the
    title's palette. Only blank-in-JP cells move: a cell with other art in it is an error."""
    moved = []
    for tx, ty in sorted(_ink_cells(canvas, title)):
        i = ty * mapping.width_tiles + tx
        if entries[i] >> 12 != pal:
            x0, y0, x1, y1 = title["box"]
            if not (x0 <= tx * 8 and tx * 8 + 8 <= x1 and y0 <= ty * 8 and ty * 8 + 8 <= y1):
                raise ValueError(f"{title['render']}: cell {tx},{ty} in palette {entries[i] >> 12} "
                                 f"straddles the box edge")
            entries[i] = (entries[i] & 0x0FFF) | pal << 12
            moved.append([tx, ty])
    return moved


def build(jrom, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    zh = json.loads((REPO / "data" / "zh" / "italic_titles.json").read_text(encoding="utf-8"))
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    cfg = dict(zh["font"], **doc["font"])
    font = Path(fonts["banner"])
    out, report = {}, {}
    for name, en in doc["files"].items():
        entry = zh["files"][name]
        jp = bytes(jrom.getFileByName(name))
        pack = entry.get("pack")
        if pack:
            src = PL.source_contract(jp, pack["first_part"], pack["last_part"])
            chr_data, parts, stock = M.load(jp, src)
            canvas = [row[:] for row in stock[pack["part"]]]
        else:
            canvas, mapping = SG.decode_index_canvas(jp)
        done = []
        entries = None if pack else list(mapping.entries)
        for spec in en["titles"]:
            title = copy.deepcopy(entry["titles"][spec["from"]]) if "from" in spec else {}
            title.update({k: v for k, v in spec.items() if k != "from"})
            if "keep" in spec and spec["keep"] is None:
                title.pop("keep", None)
            before = None if pack else _ink_palettes(canvas, title, mapping)
            info = GI.paint_title(canvas, title, font, cfg)
            done.append([title["render"], info["rows"], info["x"]])
            if before:
                moved = _repaint_palettes(canvas, title, mapping, entries, before)
                if moved:
                    done[-1].append({"palette": moved})
        if entries is not None:
            mapping = dataclasses.replace(mapping, entries=tuple(entries))
        if pack:
            new_chr = M.write_back(chr_data, parts, stock, [(name, pack["part"], canvas, None)])
            try:
                data = PL.store_chars(name, jp, src, new_chr, append=False)
            except ValueError:
                data = PL.store_chars(name, jp, src, new_chr, append=True)
        else:
            data = SG.repack_canvas(jp, canvas, mapping, where=name)
        out[name] = data
        report[name] = done
    return out, report

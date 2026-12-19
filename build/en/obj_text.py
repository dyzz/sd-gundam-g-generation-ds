"""English lettering for OBJ-bank banners and pop-ups (docs/EN.md, "Image text: OBJ banks").

The Simplified tables (data/zh/obj_labels.json, build/generate_obj_labels.py) redraw only the
characters that differ from Japanese. English replaces whole words, so data/en/obj_labels.json
gives, per bank, words with a box (sprite coordinates of one drawing) that is cleared and
relettered through build/generate_obj_labels.paint: the JP drawing's own per-row fill,
outline and shadow indices, written back through the tiles that show each pixel.

* Glyphs: a word is rendered in an OFL face (Chakra Petch Bold for banners, MuzaiPixel or
  Fusion Pixel for small pop-ups), scaled to a cap height and squeezed to the box width when
  wider, then thresholded to a mask.
* Shared tiles: a box can cover slots whose tile another drawing (another animation, or another
  slot) also shows. ``unshare`` gives each such slot a tile of its own (a copy appended after
  the palettes, as build/generate_sprite_labels.py does for 489 / 4d5) and rewrites every cell's
  slot list of that animation as bare tokens appended after the tiles.
"""
from __future__ import annotations

import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "build"))

import generate_obj_labels as G  # noqa: E402
from utils.obj_bank import ObjBank  # noqa: E402

EN_DOC = REPO / "data/en/obj_labels.json"


def word_mask(text: str, font: str, cap: int, maxw: int, *, threshold: float = 0.45,
              embolden: float = 0.0, pixel: bool = False, bold: bool = False,
              space: int | None = None) -> list[str]:
    """'#' rows of ``text``: cap height ``cap`` px, at most ``maxw`` wide (squeezed)"""
    if pixel:                                   # a bitmap face at its own size: no scaling
        f = ImageFont.truetype(font, cap, layout_engine=ImageFont.Layout.BASIC)
        im = Image.new("1", (f.getbbox(text)[2] + 8, cap * 2), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        pen = 2
        for i, part in enumerate(text.split(" ")):  # a space is ``space`` px (default: the face's)
            if i:
                pen += f.getlength(" ") if space is None else space
            d.text((pen, 0), part, font=f, fill=1)
            pen += f.getlength(part)
        bb = im.getbbox()
        im = im.crop((bb[0], 0, bb[2], bb[3]))
        rows = [[bool(im.getpixel((x, y))) for x in range(im.width)] for y in range(im.height)]
        while rows and not any(rows[0]):
            rows.pop(0)
        if bold:                                # the JP pop-ups' 2 px strokes
            rows = [[v or (x > 0 and r[x - 1]) for x, v in enumerate(r + [False])] for r in rows]
        if len(rows[0]) > maxw:
            raise ValueError(f"{text!r}: {len(rows[0])} px, room {maxw}")
        return ["".join("#" if v else "." for v in r) for r in rows]
    size = 400
    f = ImageFont.truetype(font, size, layout_engine=ImageFont.Layout.BASIC)
    hb = f.getbbox("H")
    capp = hb[3] - hb[1]
    im = Image.new("L", (f.getbbox(text)[2] + 80, int(capp * 2.4)), 0)
    ImageDraw.Draw(im).text((20, capp // 2 - hb[1]), text, font=f, fill=255,
                            stroke_width=round(embolden * capp), stroke_fill=255)
    top = capp // 2 - round(embolden * capp)
    bb = im.getbbox()
    im = im.crop((bb[0], top, bb[2], bb[3]))
    scale = cap / (capp + 2 * round(embolden * capp))
    w, h = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = im.resize((min(w, maxw), h), Image.BOX)
    rows = ["".join("#" if im.getpixel((x, y)) > threshold * 255 else "." for x in range(im.width))
            for y in range(im.height)]
    while rows and "#" not in rows[-1]:
        rows.pop()
    return rows


def _cell_offset(data: bytes, ai: int, ci: int) -> int:
    a = 0x14 + 4 * ai + struct.unpack_from("<I", data, 0x14 + 4 * ai)[0]
    tab = a + 0x18
    return tab + 4 * ci + struct.unpack_from("<I", data, tab + 4 * ci)[0]


def _keys(cell, box):
    """(slot index, key) of every OAM tile slot of ``cell`` meeting ``box``; key = (w, h, j, tile)"""
    x0, y0, x1, y1 = box
    for o in cell.oams:
        tw = o.w // 8
        for j in range(tw * (o.h // 8)):
            px, py = (j % tw) * 8, (j // tw) * 8
            if o.hflip:
                px = o.w - 8 - px
            if o.vflip:
                py = o.h - 8 - py
            x, y = o.x + px, o.y + py
            if x < x1 and x + 8 > x0 and y < y1 and y + 8 > y0:
                yield o.slot + j, (o.w, o.h, j, cell.slots[o.slot + j])


def _blank_runs(data: bytes, co: int, need: int) -> list[tuple[int, int, int]]:
    """(first slot, count, token) of every blank run (token 0x4000 | x, then a count) in the slot
    list of the cell at ``co``. The game does not copy tile 0 there: 42d's tile 0 is not blank
    (it holds the strip under PRESS START), so a rewritten list keeps these runs verbatim"""
    off = struct.unpack_from("<H", data, co + 10)[0]
    p, n, out = co + off, 0, []
    while n < need and p + 2 <= len(data):
        t = struct.unpack_from("<H", data, p)[0]
        p += 2
        if t & 0x8000:
            n += struct.unpack_from("<H", data, p)[0]
            p += 2
        elif t & 0x4000:
            c = struct.unpack_from("<H", data, p)[0]
            p += 2
            out.append((n, c, t))
            n += c
        else:
            n += 1
    return out


def _encode(slots: list[int], blanks: list[tuple[int, int, int]]) -> bytes:
    """a slot list as single-tile tokens, with each blank run that is still all 0 kept as a run"""
    keep = {a: (c, t) for a, c, t in blanks if not any(slots[a:a + c])}
    out, i = bytearray(), 0
    while i < len(slots):
        if i in keep:
            c, t = keep[i]
            out += struct.pack("<2H", t, c)
            i += c
        else:
            out += struct.pack("<H", slots[i])
            i += 1
    return bytes(out)


def unshare(tiles: bytearray, boxes: dict[int, list[tuple[int, tuple, int, tuple]]]) -> int:
    """``boxes``: anim -> [(cell, box, word, ink box)]. A tile whose users would get different pixels (slots
    in different words, at different places in a word, or outside every box) gives each painted
    group but one a copy of its own; returns the number of tiles appended."""
    bank = ObjBank(bytes(tiles))
    sig = {}                                         # (anim, key) -> (box, tile x, tile y)
    for ai, wants in boxes.items():
        for ci, box, wid, ink in wants:
            cell = bank.anims[ai][ci]
            for o in cell.oams:
                tw = o.w // 8
                for j in range(tw * (o.h // 8)):
                    x, y = o.x + (j % tw) * 8, o.y + (j // tw) * 8
                    t = cell.slots[o.slot + j]
                    b = ink if t == 0 else box          # a blank tile 0 matters only under ink
                    if x < b[2] and x + 8 > b[0] and y < b[3] and y + 8 > b[1]:
                        sig[(ai, (o.w, o.h, j, t))] = (wid, x - box[0], y - box[1])
    groups = defaultdict(lambda: defaultdict(set))   # tile -> signature -> {(anim, key)}
    data0 = bytes(tiles)
    for ai, cells in enumerate(bank.anims):
        for ci, c in enumerate(cells):
            for o in c.oams:
                for j in range((o.w // 8) * (o.h // 8)):
                    t = c.slots[o.slot + j]
                    k = (ai, (o.w, o.h, j, t))
                    groups[t][sig.get(k, ("out",))].add(k)
            # a run token 0x4000 | x, n shows tile x n times (ObjBank reads it as tile 0): x is
            # used there unpainted, so a word drawn into x gets a copy (4a2: the phase banners'
            # gap between the two words is 0x4002 runs; PLAYER drew into tile 2, the gap showed it)
            for a, n, tok in _blank_runs(data0, _cell_offset(data0, ai, ci), len(c.slots)):
                if tok & 0x3FFF:
                    groups[tok & 0x3FFF][("out",)].add((ai, ("run", ci, a)))
    pick: dict[tuple[int, tuple], int] = {}
    for t, by in groups.items():
        if t == 0:                                   # never drawn by paint (skip_tile0): always a copy
            for s_, ks in by.items():
                if s_ != ("out",):
                    for k in ks:
                        pick[k] = (t, s_)
            continue
        if len(by) < 2:
            continue
        painted = sorted((s for s in by if s != ("out",)), key=str)
        keep = None if ("out",) in by else painted[0]
        for s in painted:
            if s != keep:
                for k in by[s]:
                    pick[k] = (t, s)
    if not pick:
        return 0
    # The copies go at the end of the tile block, before the palettes, and pal_off moves: banks
    # in mode 3 (4a1, 4a2, 31f, 426) load the block pal_off - gfx_off into VRAM once, so a tile
    # appended after the palettes would show whatever lies past the bank in VRAM.
    if max(_cell_offset(bytes(tiles), ai, ci) for ai in range(len(bank.anims))
           for ci in range(len(bank.anims[ai]))) >= bank.gfx_off:
        raise ValueError("a cell lies inside the tile block")
    nxt = bank.tile_count
    extra = bytearray()
    new, made = {}, {}
    for k, (t, s_) in sorted(pick.items(), key=str):
        if (t, s_) not in made:                     # one copy per tile and drawn place
            made[(t, s_)] = nxt
            extra += tiles[bank.gfx_off + 32 * t:][:32]
            nxt += 1
        new[k] = made[(t, s_)]
    if nxt >= 0x4000:
        raise ValueError("tile number too large")
    tiles[bank.pal_off:bank.pal_off] = extra
    struct.pack_into("<I", tiles, 0x0C, bank.pal_off + len(extra))
    lists: dict[tuple, int] = {}
    data = bytes(tiles)
    for ai in boxes:
        for ci, c in enumerate(bank.anims[ai]):
            slots = list(c.slots)
            for o in c.oams:
                for j in range((o.w // 8) * (o.h // 8)):
                    k = (ai, (o.w, o.h, j, c.slots[o.slot + j]))
                    if k in new:
                        slots[o.slot + j] = new[k]
            if slots == list(c.slots):
                continue
            co = _cell_offset(data, ai, ci)
            key = _encode(slots, _blank_runs(data, co, len(slots)))
            if key not in lists:
                lists[key] = len(tiles)
                tiles += key
            if not 0 < lists[key] - co < 0x10000:
                raise ValueError(f"slot list out of reach of anim {ai}/{ci}")
            struct.pack_into("<H", tiles, co + 10, lists[key] - co)
    tiles += bytes(-len(tiles) % 4)
    return len(made)


def _bgres(jp: bytes, entry: dict, fonts: dict, name: str):
    """a BG status-marker block (build/generate_obj_labels.paint_canvas): each label's box goes
    back to its rows' background and the word is drawn centred with the atlas drop shadow"""
    from utils import static_graphics
    canvas, mapping = static_graphics.decode_index_canvas(jp)
    drawn = []
    for lab in entry["labels"]:
        x0, y0, x1, y1 = lab["box"]
        mask = None
        for en in ([lab["en"]] if isinstance(lab["en"], str) else lab["en"]):
            try:
                mask = word_mask(en, fonts[lab.get("font", "pixel8")], int(lab.get("cap", 8)),
                                 x1 - x0 - 2, pixel=True)
                break
            except ValueError:
                continue
        if mask is None:
            raise ValueError(f"{name}: none of {lab['en']} fits {x1 - x0 - 2} px")
        lab = dict(lab, en=en)
        G.paint_canvas(canvas, entry, {"zh": lab["en"], "box": lab["box"], "y": lab["y"], "mask": mask,
                                       "dx": lab.get("dx", 0)})
        drawn.append([lab["en"], lab["box"], max(len(r) for r in mask)])
    return static_graphics.repack_canvas(jp, canvas, mapping, where=name), {"labels": drawn}


_Bank = ObjBank


def _layout(w: dict, fonts: dict, name: str):
    """(English, mask, left, top) of one word in its box"""
    font = fonts[w.get("font", "banner")]
    x0, y0, x1, y1 = w["box"]
    pad = int(w.get("pad", 1))
    for en in ([w["en"]] if isinstance(w["en"], str) else w["en"]):
        try:
            mask = word_mask(en, font, int(w["cap"]), x1 - x0 - 2 * pad,
                             threshold=float(w.get("threshold", 0.45)),
                             embolden=float(w.get("embolden", 0.0)),
                             pixel=w.get("font") in ("pixel12", "pixel8"), bold=w.get("bold", False),
                             space=w.get("space"))
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"{name}: none of {w['en']} fits {x1 - x0} px")
    mw = max(len(r) for r in mask)
    top = y0 + (y1 - y0 - len(mask)) // 2 + int(w.get("dy", 0))
    left = x0 + pad
    if w.get("align", "center") == "center":
        left = x0 + (x1 - x0 - mw) // 2
    elif w.get("align") == "right":
        left = x1 - pad - mw
    return en, mask, left, top


def build(jrom, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    out, report = {}, {}
    for name, entry in doc["files"].items():
        jp = bytes(jrom.getFileByName(name))
        if entry.get("kind") == "bgres":
            out[name], report[name] = _bgres(jp, entry, fonts, name)
            continue
        tiles = bytearray(jp)
        lay = [_layout(w, fonts, name) for w in entry["words"]]
        boxes = defaultdict(list)
        for wid, (w, (_en, mask, left, top)) in enumerate(zip(entry["words"], lay)):
            bx = w["box"]
            ink = (max(bx[0], left - 2), max(bx[1], top - 2),
                   min(bx[2], left + max(len(r) for r in mask) + 2), min(bx[3], top + len(mask) + 2))
            for ai in w["anims"]:
                boxes[ai].append((w["cell"], tuple(w["box"]), wid, ink))
        added = unshare(tiles, boxes) if entry.get("unshare", True) else 0
        written: dict = {}
        drawn = []
        for w, (en, mask, left, top) in zip(entry["words"], lay):
            mw = max(len(r) for r in mask)
            for ai in w["anims"]:
                bank = _Bank(bytes(tiles))
                g = {"jp": w.get("jp", ""), "zh": en, "anim": ai, "cell": w["cell"],
                     "box": list(w["box"]), "core": [left, top, left + mw, top + len(mask)],
                     "source": "mask", "mask": mask, "allow_lost": w.get("allow_lost", 0),
                     "keep_edge": w.get("keep_edge", 0)}
                if "art" in w:      # finished pixels (426's DOWN) instead of a lettered word
                    g.update(source="art", art=w["art"])
                style = dict(entry.get("style", {}), **w.get("style", {}))
                G.paint(bank, tiles, {"style": style}, g, None, b"", {}, written)
            drawn.append([en, w["anims"], w["cell"], w["box"], mw, len(mask)])
        out[name] = bytes(tiles)
        report[name] = {"words": drawn, "tiles_added": added, "size": len(tiles)}
    return out, report

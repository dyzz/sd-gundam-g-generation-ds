"""English for the title / bonus menu buttons (42d.bin, OBJ bank; the Simplified build ships a
pixel table, data/zh/files/graphics/42d.json, with no generator).

The 52 button drawings (13 labels x 4 states) sit on one orange gradient that changes along x
with a dither, so the face under the text is rebuilt per pixel as the commonest non-text index of
that pixel over every button (``face``); the press-START bar (anim 44) has its own shape and takes
the commonest non-text index of its column. The word (MuzaiPixel 12 px, ``data/en/title_menu.json``)
is drawn in the JP text colours: fill 15, a 1 px ring of 1. Pixels go through the tiles that show
them; two drawings that ask one tile pixel for two values are an error.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "en"))

import image_text as IT  # noqa: E402
import obj_text as OT  # noqa: E402
from utils.obj_bank import ObjBank, set_pixel  # noqa: E402

EN_DOC = REPO / "data" / "en" / "title_menu.json"
FILL, RING = 15, 1


def build(jrom, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    face = IT.T.Face(fonts["pixel12"])
    return draw(jrom, doc, lambda lab: [[1 if v == 1 else 0 for v in r]
                                        for r in IT.label_rows(face, lab["en"])])


def draw(jrom, doc: dict, word_rows, fill: int = FILL) -> tuple[dict[str, bytes], dict]:
    """``word_rows(label)``: the word's ink as rows of 0 / 1. The Traditional editions draw their
    own words here (build/zh_hant/make_title_menu.py); ``en`` is then just the label's name."""
    name = doc["file"]
    jp = bytes(jrom.getFileByName(name))
    tiles = bytearray(jp)
    boxes = {}
    for wid, lab in enumerate(doc["labels"]):      # tiles two buttons share get copies (obj_text.unshare)
        tb = tuple(lab.get("text_box", doc["text_box"]))
        for ai in lab["anims"]:
            boxes.setdefault(ai, []).append((0, tb, wid, tb))
    added = OT.unshare(tiles, boxes)
    jp = bytes(tiles)
    bank = ObjBank(jp)
    text = {FILL, RING}
    drawn = {}
    for ai in range(len(bank.anims)):
        cell = bank.anims[ai][0]
        box = bank.cell_box(cell)
        drawn[ai] = (box,) + bank.compose(cell, box, jp)[:2]
    std = [ai for ai, (box, _, _) in drawn.items() if box == tuple(doc["button_box"])]
    bx0, by0, bx1, by1 = doc["button_box"]
    face_px = [[Counter(drawn[ai][1][y][x] for ai in std if drawn[ai][1][y][x] not in text)
                .most_common(1) for x in range(bx1 - bx0)] for y in range(by1 - by0)]
    written: dict = {}
    report = []
    for lab in doc["labels"]:
        rows = word_rows(lab)
        while rows and not any(rows[-1]):
            rows.pop()
        while rows and not any(rows[0]):
            rows.pop(0)
        for ai in lab["anims"]:
            box, image, owner = drawn[ai]
            fx, fy = box[0], box[1]
            x0, y0, x1, y1 = lab.get("text_box", doc["text_box"])
            w, h = len(rows[0]), len(rows)
            if w + 2 > x1 - x0 or h + 2 > y1 - y0:
                raise ValueError(f"{lab['en']!r}: {w}x{h} does not fit {x0, y0, x1, y1}")
            tx = x0 + (x1 - x0 - w) // 2 + int(lab.get("dx", 0))
            ty = y0 + (y1 - y0 - h) // 2
            new = {}
            for y in range(y0, y1):
                for x in range(x0, x1):
                    v = image[y - fy][x - fx]
                    if v in text:
                        if ai in std:
                            mode = face_px[y - by0][x - bx0]
                        else:       # the column's commonest face index, else the nearest column's
                            mode = []
                            for d in sorted(range(-(x1 - x0), x1 - x0), key=abs):
                                if x0 <= x + d < x1:
                                    mode = Counter(image[yy - fy][x + d - fx] for yy in range(y0, y1)
                                                   if image[yy - fy][x + d - fx] not in text).most_common(1)
                                    if mode:
                                        break
                        v = mode[0][0] if mode else 0
                    new[(x, y)] = v
            ink = {(tx + x, ty + y) for y, r in enumerate(rows) for x, v in enumerate(r) if v}
            for x, y in ink:
                new[(x, y)] = fill
            for x, y in ink:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                    p = (x + dx, y + dy)
                    if p not in ink and p in new:
                        new[p] = RING
            for (x, y), v in new.items():
                o = owner[y - fy][x - fx]
                if o is None:
                    if v:
                        raise ValueError(f"{lab['en']!r}: pixel {x, y} has no tile")
                    continue
                if written.get(o, (v,))[0] != v:
                    raise ValueError(f"{lab['en']!r} (anim {ai}): tile {o[0]} pixel {o[1:]} was "
                                     f"written by {written[o][1]!r} with another value")
                written[o] = (v, lab["en"])
        report.append([lab["en"], lab["anims"], w])
    for (t, yy, xx), (v, _) in written.items():
        set_pixel(tiles, bank.gfx_off, t, yy, xx, v)
    return {name: bytes(tiles)}, {"labels": report, "tiles_added": added}

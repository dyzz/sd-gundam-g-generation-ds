"""English for the outlined icon glyphs baked into BG tile resources (the Simplified build:
build/generate_icon_glyphs.py, which redraws only 実 / 単 / 間 / 場 and the 艦長 badge).

``data/en/icon_glyphs.json`` lists each JP glyph by a box on one resource canvas (its stroke mask:
every index but 0, the outline 0xA and the inner shade 0xD) and the English that replaces it:

* ``big``: MuzaiPixel 12 px capitals (5 x 9, the B beam mark's size), centred in the box;
* ``stack``: two 3 x 5 letters one above the other (the JP S/P, LG/UL marks' style);
* ``micro``: one row of 3 x 5 letters.

Every target resource is searched for every JP mask (generate_icon_glyphs._find: the mask's
one-pixel ring holds no stroke). The box (widened by ``pad``) is cleared to the background its row
shows around the glyph, the English strokes go in as 0xE and the outline is recomputed as the
8-neighbour ring of every stroke, so a neighbouring glyph keeps its own outline. The canvas is
written into the resource's own tiles (generate_icon_glyphs._write_back: a tile shared with an
unchanged cell is an error).

Also here: the 艦長 badge as CAPT (388 / 380 / 45b, the Simplified boxes), 380's 攻 / 防 / 他
category badges (stroke 0xF on the face 0xA), the 戦闘 / マップ badge block of 380 copied from
the English 38d, the 登場作品 caption of 43c / 443 (drop shadow) and the pack buttons' icons
(215 / 488, through generate_pack_labels' icon pass: ``register``).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import generate_icon_glyphs as G  # noqa: E402
import obj_text as OT  # noqa: E402
import combo_icons as CI  # noqa: E402
from utils import static_graphics as SG  # noqa: E402

EN_DOC = REPO / "data" / "en" / "icon_glyphs.json"
OFF = (0x0, 0xA, 0xD)
STROKE, OUTLINE = 0xE, 0xA

MICRO = {  # 3 x 5 capitals
    "A": ".#.|#.#|###|#.#|#.#", "C": ".##|#..|#..|#..|.##", "D": "##.|#.#|#.#|#.#|##.",
    "E": "###|#..|##.|#..|###", "F": "###|#..|##.|#..|#..", "H": "#.#|#.#|###|#.#|#.#",
    "K": "#.#|#.#|##.|#.#|#.#", "M": "#.#|###|###|#.#|#.#", "O": ".#.|#.#|#.#|#.#|.#.",
    "T": "###|.#.|.#.|.#.|.#.", "S": ".##|#..|.#.|..#|##.", "P": "##.|#.#|##.|#..|#..",
    "W": "#.#|#.#|###|###|#.#", "N": "##.|#.#|#.#|#.#|#.#", "L": "#..|#..|#..|#..|###",
    "R": "##.|#.#|##.|#.#|#.#", "I": "###|.#.|.#.|.#.|###", "G": ".##|#..|#.#|#.#|.##",
}


# pict colours (BG palette 0x46B, the icon rows): '#' 0xE pale yellow (the stroke), '+' 0xD amber,
# '*' 0xC orange (the JP inner shade), 'r' 0xB red, 'w' 0xF white; the outline 0xA is drawn around
INK = {"#": 0xE, "+": 0xD, "*": 0xC, "r": 0xB, "w": 0xF}


def _rows(spec: str) -> list[list[int]]:
    bad = set(spec) - set(INK) - set(".|")
    if bad:
        raise ValueError(f"pict: unknown colour letter(s) {''.join(sorted(bad))!r} (use . # + * r w)")
    return [[INK.get(c, 0) for c in r] for r in spec.split("|")]


def micro(text: str) -> list[list[bool]]:
    rows = [[] for _ in range(5)]
    for i, ch in enumerate(text):
        glyph = _rows(MICRO[ch])
        for r in range(5):
            rows[r] += ([False] if i else []) + glyph[r]
    return rows


def stack(top: str, bottom: str) -> list[list[bool]]:
    a, b = micro(top), micro(bottom)
    w = max(len(a[0]), len(b[0]))
    pad = lambda m: [[False] * ((w - len(r)) // 2) + r + [False] * (w - len(r) - (w - len(r)) // 2)
                     for r in m]
    return pad(a) + [[False] * w] + pad(b)


def big(text: str, font: str) -> list[list[bool]]:
    rows = OT.word_mask(text, font, 12, 999, pixel=True, space=1)
    return [[c == "#" for c in r] for r in rows]


def _fit(mask, w, h, where):
    mh, mw = len(mask), len(mask[0])
    if mw > w or mh > h:
        raise ValueError(f"{where}: English {mw}x{mh} does not fit {w}x{h}")
    ox, oy = (w - mw) // 2, (h - mh + 1) // 2
    out = [[0] * w for _ in range(h)]
    for y, r in enumerate(mask):
        for x, v in enumerate(r):
            out[oy + y][ox + x] = (STROKE if v is True else v) or 0
    return out


def _stroke(v):
    """the glyphs' stroke indices (0xE, and the 0xC shade); a badge face (6 / 7) is not one"""
    return v in (0xC, 0xE)


def _find(canvas, mask):
    """(x, y) of every exact copy of ``mask`` whose one-pixel ring holds no stroke"""
    h, w = len(mask), len(mask[0])
    H, W = len(canvas), len(canvas[0])
    hits = []
    for y in range(H - h + 1):
        for x in range(W - w + 1):
            if all(_stroke(canvas[y + r][x + c]) == mask[r][c] for r in range(h) for c in range(w)) \
                    and not any(0 <= y + r < H and 0 <= x + c < W and _stroke(canvas[y + r][x + c])
                                for r in range(-1, h + 1) for c in range(-1, w + 1)
                                if not (0 <= r < h and 0 <= c < w)):
                hits.append((x, y))
    return hits


def _jp_mask(canvas, x, y, w, h):
    return tuple(tuple(_stroke(canvas[y + r][x + c]) for c in range(w)) for r in range(h))


def _replace(canvas, x, y, new, where, ring=False):
    """clear the box to its background, draw ``new`` (index rows, 0 = none) as ink, redo the outline
    around the ink and every stroke the ring touches. ``ring`` (a glyph's "ring": true, for ink
    that reaches its box's edge): the one-pixel ring outside the box also gets the outline where it
    shows plain background, not only where the JP glyph had its own outline"""
    h, w = len(new), len(new[0])
    H, W = len(canvas), len(canvas[0])
    glyph = {0xA, 0xD} | {v for v in range(16) if _stroke(v)}
    bg = {}
    for yy in range(max(0, y - 1), min(H, y + h + 1)):
        around = Counter(canvas[yy][xx] for xx in range(max(0, x - 4), min(W, x + w + 4))
                         if canvas[yy][xx] not in glyph)
        bg[yy] = around.most_common(1)[0][0] if around else 0
    ink = set()
    for r in range(h):
        for c in range(w):
            canvas[y + r][x + c] = new[r][c] or bg[y + r]
            if new[r][c]:
                ink.add((x + c, y + r))
    inked = lambda xx, yy: (xx, yy) in ink or _stroke(canvas[yy][xx])
    for yy in range(max(0, y - 1), min(H, y + h + 1)):
        for xx in range(max(0, x - 1), min(W, x + w + 1)):
            v = canvas[yy][xx]
            inside = y <= yy < y + h and x <= xx < x + w
            if ring and not inside and v == bg[yy] and not inked(xx, yy) and any(
                    (xx + b, yy + a) in ink for a in (-1, 0, 1) for b in (-1, 0, 1)):
                canvas[yy][xx] = OUTLINE        # ink on the box edge: its ring on plain background
                continue
            if inked(xx, yy) or not (inside or v in (0xA, 0xD)):
                continue
            near = any(0 <= yy + a < H and 0 <= xx + b < W and inked(xx + b, yy + a)
                       for a in (-1, 0, 1) for b in (-1, 0, 1))
            canvas[yy][xx] = OUTLINE if near else bg[yy]


RING: set[str] = set()      # keys with "ring": true (filled by _glyphs)


def _glyphs(jrom, doc, fonts):
    """[(key, JP mask, English bool rows over the JP box widened by pad, pad)]"""
    out = []
    RING.clear()
    RING.update(g["key"] for g in doc["glyphs"] if g.get("ring"))
    for g in doc["glyphs"]:
        name, x, y, w, h = g["src"]
        canvas = SG.decode_index_canvas(bytes(jrom.getFileByName(name + ".bin")))[0]
        jp = _jp_mask(canvas, x, y, w, h)
        left, right = g.get("pad", [0, 0])
        if "pict" in g:
            try:
                m = _rows("|".join(g["pict"]))
            except ValueError as e:
                raise ValueError(f"{g['key']}: {e}") from None
        elif "big" in g:
            m = big(g["big"], fonts["pixel12"])
        elif "stack" in g:
            m = stack(*g["stack"])
        else:
            m = micro(g["micro"])
        out.append((g["key"], jp, _fit(m, w + left + right, h, g["key"]), (left, right),
                    g.get("places", {})))
    return out


class _English(tuple):
    """an English glyph in generate_icon_glyphs.GLYPHS: index rows plus the columns it adds left"""
    left = 0
    ring = False


_zh_replace = G._replace


def _pack_replace(canvas, x, y, mask, style="outline"):
    if isinstance(mask, _English):
        return _replace(canvas, x - mask.left, y, [list(r) for r in mask], "pack icon", mask.ring)
    return _zh_replace(canvas, x, y, mask, style)


def register(jrom, fonts) -> dict[str, str]:
    """English pairs in generate_icon_glyphs.GLYPHS for the pack buttons' icon pass (which then
    draws them through ``_pack_replace``): {Simplified key: English key} for every Simplified glyph
    with an English twin; every English glyph is registered as "EN <key>" for bg_menus pack_icons"""
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    keys = {}
    G._replace = _pack_replace
    for key, jp, new, pad, _ in _glyphs(jrom, doc, fonts):
        en = _English(tuple(r) for r in new)
        en.left = pad[0]
        en.ring = key in RING
        G.GLYPHS["EN " + key] = (jp, en)      # also the glyphs the Simplified kept (pack_icons)
        for zkey, (zjp, _) in list(G.GLYPHS.items()):
            if zjp == jp and not zkey.startswith("EN "):
                keys[zkey] = "EN " + key
    return keys


def build(jrom, fonts: dict[str, str], en_file) -> tuple[dict[str, bytes], dict]:
    """``en_file(name)``: the English build's bytes of a resource built earlier (38d)"""
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    glyphs = _glyphs(jrom, doc, fonts)
    out, report = {}, {}
    for name in doc["targets"]:
        jp = bytes(jrom.getFileByName(name + ".bin"))
        canvas = [row[:] for row in SG.decode_index_canvas(jp)[0]]
        counts = {}
        for key, mask, new, (left, right), places in glyphs:
            spots = _find(canvas, mask)
            for x, y in places.get(name, []):       # a copy whose ring touches a neighbour
                if _jp_mask(canvas, x, y, len(mask[0]), len(mask)) != mask:
                    raise ValueError(f"{name} {key}: not at {x},{y}")
                if (x, y) not in spots:
                    spots.append((x, y))
            for x, y in spots:
                _replace(canvas, x - left, y, new, f"{name} {key}", key in RING)
                counts[key] = counts.get(key, 0) + 1
        if name in G.KANCHO_BOXES:                       # 艦長 -> CAPT
            kx, ky = G.KANCHO_BOXES[name]
            box = [row[kx:kx + 28] for row in canvas[ky:ky + 11]]
            if {v for row in box for v in row} != {G.KANCHO_FACE, G.KANCHO_STROKE}:
                raise ValueError(f"{name}: the captain badge box at {kx},{ky} is not stroke-on-face")
            m = _fit(big(doc["captain"], fonts["pixel12"]), 28, 11, "captain")
            for r in range(11):
                canvas[ky + r][kx:kx + 28] = [G.KANCHO_STROKE if v else G.KANCHO_FACE for v in m[r]]
            counts["captain"] = 1
        for b in doc.get("badges", []):                  # stroke-on-face category badges
            if b["file"] != name:
                continue
            x0, y0, x1, y1 = b["box"]
            if not any(canvas[y][x] == b["stroke"] for y in range(y0, y1) for x in range(x0, x1)):
                raise ValueError(f"{name} {b['en']}: no JP strokes in {b['box']}")
            m = _fit(_rows("|".join(b["pict"])) if "pict" in b else micro(b["en"]),
                     x1 - x0, y1 - y0, b["en"])
            for r in range(y1 - y0):            # the frame's shading stays where no letter is
                for c in range(x1 - x0):
                    v = canvas[y0 + r][x0 + c]
                    canvas[y0 + r][x0 + c] = (b["stroke"] if m[r][c] is True or m[r][c] == STROKE
                                              else m[r][c]) if m[r][c] else (
                        b["face"] if v == b["stroke"] else v)
            counts[b["en"]] = 1
        for target, (bx, by, bw, bh), source in G.BADGES:  # 戦闘 / マップ from the English 38d
            if target != name:
                continue
            src = SG.decode_index_canvas(bytes(jrom.getFileByName(source + ".bin")))[0]
            en = SG.decode_index_canvas(en_file(source + ".bin"))[0]
            block = [row[bx:bx + bw] for row in canvas[by:by + bh]]
            spots = [(x, y) for y in range(len(src) - bh + 1) for x in range(len(src[0]) - bw + 1)
                     if all(src[y + r][x:x + bw] == block[r] for r in range(bh))]
            if len(spots) != 1:
                raise ValueError(f"{name}: badge block {bx},{by} found {len(spots)}x in {source}")
            sx, sy = spots[0]
            for r in range(bh):
                canvas[by + r][bx:bx + bw] = en[sy + r][sx:sx + bw]
            counts["badges " + source] = 1
        for cap in doc.get("captions", []):              # drop-shadow captions
            if name not in cap["files"]:
                continue
            x0, y0, x1, y1 = cap["box"]
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if canvas[y][x] in (cap["stroke"], cap["shadow"]):
                        canvas[y][x] = 0
                    elif canvas[y][x]:
                        raise ValueError(f"{name} {cap['en']}: other art at {x},{y}")
            m = big(cap["en"], fonts["pixel12"])
            tx, ty = cap["at"]
            if tx + len(m[0]) + 1 > x1 or ty + len(m) + 1 > y1:
                raise ValueError(f"{name} {cap['en']}: leaves {cap['box']}")
            for r, row in enumerate(m):
                for c, v in enumerate(row):
                    if v:
                        canvas[ty + r][tx + c] = cap["stroke"]
            for r, row in enumerate(m):
                for c, v in enumerate(row):
                    if v:
                        for dx, dy in ((1, 0), (0, 1), (1, 1)):
                            if canvas[ty + r + dy][tx + c + dx] == 0:
                                canvas[ty + r + dy][tx + c + dx] = cap["shadow"]
            counts[cap["en"]] = 1
        try:
            grown = CI.atlas(name, jp, canvas)     # combined weapon-type icons (combo_icons.py)
            out[name + ".bin"] = grown if grown is not None else G._write_back(jp, canvas)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from None
        report[name] = counts
    return out, report

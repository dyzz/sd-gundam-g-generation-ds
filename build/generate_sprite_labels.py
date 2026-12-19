#!/usr/bin/env python3
"""Regenerate OBJ-bank sprite labels whose JP text is drawn as a whole word
(data/zh/sprite_labels.json): レベルアップ！, 出撃中, タッチ：ゲームスタート,
先制攻撃, ゲームオーバー, セッションクリア, 捕獲/失敗 and the like.

build/generate_obj_labels.py swaps single characters inside the JP glyph's own
box and styles them per row; these labels instead change length (ゲームオーバー
→ 游戏结束) and carry layered strokes (a light core, a coloured rim, a dark
outline, an offset shadow), so each label is redrawn as a whole:

1. ``clear``: the box (sprite coordinates) loses its JP text.  ``mode: "all"``
   blanks it to index 0 (transparent); ``mode: "text"`` replaces only the
   ``text`` indices with the row's background (most common other index of that
   box row, nearest row when a row has none), so a gradient bar survives.
   ``mode: "ramps"`` fills each 8x8 cell with the best-matching of ``ramps``
   (column ramps, top to bottom); ``ramp_at`` {"x,y": index} pins a cell.  ``unshare`` (per file) gives the box's
   shared slots tiles of their own first (see unshare()).
   ``more`` (mode all only) lists further rectangles to blank: 48b's title has
   blank tile-0 cells and a reused tile that no single rectangle avoids.
2. ``glyphs``: one skeleton per character from the committed 12x12 runtime
   atlas (``atlas``; GameHanFont, the game's own text font) scaled ``sx``/``sy``
   and widened ``bold`` pixels to the right, or Noto Sans CJK SC (``noto``,
   OFL-1.1, ``--font``, the build the italic-title spec pins) rendered to
   ``w``x``h`` and thresholded; ``slant`` shifts a row one pixel right every
   ``slant`` rows from the bottom (italics).  Placed at (``x``, ``y``), the
   skeleton's top-left ink pixel.
   A label with ``art`` (x, y, rows of hex palette indices) has the finished pixels instead of
   ``glyphs`` and ``layers``: 44f's slanted 击 / 擊, anti-aliased like the JP characters beside it.
3. ``layers``: ``core`` paints the skeleton; each ``rings`` entry paints the
   ring one pixel outside everything painted so far (``conn`` 4 or 8); each
   ``shadow`` entry paints the skeleton-plus-rings shape shifted (``dx``,
   ``dy``) where nothing else is; ``fill_holes`` on a ring also fills the
   pockets it closes off.  Nothing is painted outside the ``clear`` box.  An index is a number, or ``{"rows": [...]}``
   picked by row from the top of the label (last one repeats), for gradients.

A tile is the label's own when only drawings of the label's animation (and
``anims``, ``drawings``) show it; a pixel that would change a tile other drawings also
show is an error, so a label must stay clear of shared tiles (the decoration
bars of 424 are tile 0); ``keep_tiles`` leaves listed tiles as they are.

Pixels are written through the tiles that show them (never the cell or OAM
structure).  A pixel no tile covers is dropped when it would be transparent and
counted otherwise (``allow_lost``); two values for one tile pixel are an error,
across every label of the bank.  The byte difference goes to
data/zh/files/graphics/<file>.json; ``also`` lists byte-identical banks that
get the same table.  ``tile_copies`` copies tiles that are byte-identical in
JP from another bank's committed table (424's 撃破!! is 426's, already
redrawn by build/generate_obj_labels.py).  ``slot_repoints`` points one slot
of a cell (a bare token in its slot-run list, so the list keeps its length) at
a tile no drawing uses (or ``"append"``: a new tile after the palettes, which
the game's unbounded tile copy reads like any other), after copying the shared
tile there: 42b's bar shows tile 17 at x 0 and x 48, under two different
characters, and every 42b tile is in use.

A Traditional build runs this inside its clone once the atlas is final, after
generate_obj_labels.py, with --edition zh-hant (utils/edition.py); no font is needed.

    python build/generate_sprite_labels.py --jp jp.nds --font NotoSansCJKsc-Regular.otf [--preview sheet.png]
    python build/generate_sprite_labels.py --jp jp.nds --edition zh-hant
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as icons  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import font_atlas, static_graphics  # noqa: E402
from utils.edition import EDITIONS, for_edition  # noqa: E402
from utils.obj_bank import ObjBank, game_slots, set_pixel  # noqa: E402
from utils.rom import load_rom  # noqa: E402

SPEC = REPO / "data" / "zh" / "sprite_labels.json"
ITALIC_SPEC = REPO / "data" / "zh" / "italic_titles.json"
OUT_DIR = REPO / "data" / "zh" / "files" / "graphics"


def trim(rows: list[list[bool]]) -> list[list[bool]]:
    while rows and not any(rows[-1]):
        rows.pop()
    while rows and not any(rows[0]):
        rows.pop(0)
    cols = [x for x in range(len(rows[0])) if any(r[x] for r in rows)]
    return [r[cols[0]:cols[-1] + 1] for r in rows]


def skeleton(g: dict, font: Path, atlas: bytes, slots: dict[str, int]) -> list[list[bool]]:
    src = g.get("source", "atlas")
    if src == "atlas":
        cell = static_graphics.atlas_cell(atlas, int(slots[g["ch"]]))
        rows = [[v == 1 for v in row] for row in cell]
        sx, sy = int(g.get("sx", 1)), int(g.get("sy", 1))
        rows = [[v for v in row for _ in range(sx)] for row in rows for _ in range(sy)]
    elif src == "noto":
        from PIL import Image, ImageDraw, ImageFont
        w, h, s = int(g["w"]), int(g["h"]), 8
        size = int(h * s * 1.2)
        canvas = int(size * 2.2)
        image = Image.new("L", (canvas, canvas), 0)
        stroke = max(0, round(float(g.get("embolden", 0)) * h * s))
        ImageDraw.Draw(image).text((canvas // 4, canvas // 4), g["ch"],
                                   font=ImageFont.truetype(str(font), size, layout_engine=ImageFont.Layout.BASIC),
                                   fill=255, stroke_width=stroke, stroke_fill=255)
        image = image.crop(image.getbbox()).resize((w, h), Image.BOX)
        thr = float(g.get("threshold", 0.5)) * 255
        rows = [[image.getpixel((x, y)) > thr for x in range(w)] for y in range(h)]
    elif src == "mask":
        rows = [[c == "#" for c in row] for row in g["mask"]]
    else:
        raise ValueError(f"{g['ch']}: unknown source {src!r}")
    rows = trim(rows)
    bold = int(g.get("bold", 0))
    if bold:
        W = len(rows[0])
        rows = [[any(0 <= x - d < W and r[x - d] for d in range(bold + 1)) for x in range(W + bold)]
                for r in rows]
    slant = int(g.get("slant", 0))
    if slant:
        H = len(rows)
        extra = (H - 1) // slant
        rows = [[False] * ((H - 1 - y) // slant) + r + [False] * (extra - (H - 1 - y) // slant)
                for y, r in enumerate(rows)]
    return rows


def pick(v, y: int) -> int:
    if isinstance(v, dict):
        rows = v["rows"]
        return int(rows[min(max(y, 0), len(rows) - 1)])
    return int(v)


def art_pixels(art: dict) -> dict[tuple[int, int], int]:
    """``art``: palette indices drawn pixel by pixel (hex digits from x, y; ``.`` is not painted)."""
    return {(int(art["x"]) + i, int(art["y"]) + k): int(c, 16)
            for k, row in enumerate(art["rows"]) for i, c in enumerate(row) if c != "."}


def render(label: dict, font: Path, atlas: bytes, slots) -> dict[tuple[int, int], int]:
    """New pixels in sprite coordinates (only where a layer paints)."""
    if "art" in label:
        return art_pixels(label["art"])
    ink: set[tuple[int, int]] = set()
    for g in label["glyphs"]:
        rows = skeleton(g, font, atlas, slots)
        for y, r in enumerate(rows):
            for x, v in enumerate(r):
                if v:
                    ink.add((int(g["x"]) + x, int(g["y"]) + y))
    top = min(y for _, y in ink) if ink else 0
    top = int(label.get("top", top))
    lay = label["layers"]
    out = {p: pick(lay["core"], p[1] - top) for p in ink}
    shape = set(ink)
    for ring in lay.get("rings", []):
        nb = ((1, 0), (-1, 0), (0, 1), (0, -1))
        if int(ring.get("conn", 8)) == 8:
            nb += ((1, 1), (1, -1), (-1, 1), (-1, -1))
        new = {(x + dx, y + dy) for x, y in shape for dx, dy in nb} - shape
        if ring.get("fill_holes"):  # also every pocket the ring closes off from the outside
            xs, ys = [x for x, _ in shape | new], [y for _, y in shape | new]
            x0, y0, x1, y1 = min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1
            seen, todo = set(), [(x0, y0)]
            while todo:
                x, y = todo.pop()
                if (x, y) in seen or (x, y) in shape or (x, y) in new or not (x0 <= x <= x1 and y0 <= y <= y1):
                    continue
                seen.add((x, y))
                todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
            new |= {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - seen - shape
        for p in new:
            out[p] = pick(ring["idx"], p[1] - top)
        shape |= new
    base = set(shape)
    for sh in lay.get("shadow", []):
        dx, dy = int(sh["dx"]), int(sh["dy"])
        for x, y in base:
            p = (x + dx, y + dy)
            if p not in shape:
                out[p] = pick(sh["idx"], p[1] - top)
                shape.add(p)
    return out


def slot_token_at(bank: ObjBank, ai: int, ci: int, slot: int) -> int:
    """File offset of the bare slot-run token that gives slot ``slot`` of a cell
    (a run token is refused: repointing one slot must not change the run list's length)."""
    d = bank.data
    a = 0x14 + 4 * ai + struct.unpack_from("<I", d, 0x14 + 4 * ai)[0]
    tab = a + 0x18
    c = tab + 4 * ci + struct.unpack_from("<I", d, tab + 4 * ci)[0]
    p = c + struct.unpack_from("<H", d, c + 10)[0]
    k = 0
    while True:
        tok = struct.unpack_from("<H", d, p)[0]
        if tok & 0xC000:
            n = struct.unpack_from("<H", d, p + 2)[0]
            if k <= slot < k + n:
                raise ValueError(f"anim {ai}/{ci} slot {slot} is inside a run")
            k, p = k + n, p + 4
        else:
            if k == slot:
                return p
            k, p = k + 1, p + 2


# first tile number past the JP file being patched (tiles appended after its palettes), set per file
APPENDED_FROM: int | None = None


def cell_offset(bank: ObjBank, ai: int, ci: int) -> int:
    d = bank.data
    a = 0x14 + 4 * ai + struct.unpack_from("<I", d, 0x14 + 4 * ai)[0]
    tab = a + 0x18
    return tab + 4 * ci + struct.unpack_from("<I", d, tab + 4 * ci)[0]


def unshare(name: str, tiles: bytearray, spec: dict) -> None:
    """Give every slot of an animation's drawings that lies in ``box`` and shows a tile the
    slot list also shows elsewhere a tile of its own: copies of the shared tiles go after the
    palettes, a bare-token copy of the slot list after them, and every cell of the animation
    points its slot list there.  489's GAME OVER bands are four ramp tiles repeated across the
    whole drawing, and all 21 cells use one slot list."""
    bank = ObjBank(bytes(tiles))
    ai, ref = spec["anim"], spec["cell"]
    cells = bank.anims[ai]
    if any(list(c.slots) != list(cells[ref].slots) for c in cells):
        raise SystemExit(f"{name}: anim {ai} cells do not share one slot list")
    # as the game reads the list: a run token 0x4000 | x, n shows tile x n times (ObjBank reads
    # tile 0). Counting it as 0 left 489's end ramps out of `used` (the text painted them, the
    # band's ends showed it) and the bare-token copy below turned the runs into tile 0.
    slots = [t for t, _ in game_slots(bytes(tiles), cell_offset(bank, ai, ref), len(cells[ref].slots))]
    x0, y0, x1, y1 = spec["box"]
    used = Counter(slots)
    pick = set()
    for o in cells[ref].oams:
        if o.hflip or o.vflip:
            raise SystemExit(f"{name}: flipped OAM in anim {ai}/{ref}")
        tw = o.w // 8
        for j in range(tw * (o.h // 8)):
            x, y = o.x + (j % tw) * 8, o.y + (j // tw) * 8
            if x < x1 and x + 8 > x0 and y < y1 and y + 8 > y0 and used[slots[o.slot + j]] > 1:
                pick.add(o.slot + j)
    if (len(tiles) - bank.gfx_off) % 32:
        raise SystemExit(f"{name}: file end is not tile-aligned")
    nxt = (len(tiles) - bank.gfx_off) // 32
    for s in sorted(pick):
        src = bank.gfx_off + slots[s] * 32
        tiles += tiles[src:src + 32]
        slots[s], nxt = nxt, nxt + 1
    if max(slots) >= 0x4000:
        raise SystemExit(f"{name}: tile number too large")
    at = len(tiles)
    tiles += struct.pack(f"<{len(slots)}H", *slots)
    for ci in range(len(cells)):
        c = cell_offset(bank, ai, ci)
        if not 0 < at - c < 0x10000:
            raise SystemExit(f"{name}: slot list out of reach of anim {ai}/{ci}")
        struct.pack_into("<H", tiles, c + 10, at - c)
    print(f"  {name}: anim {ai}: {len(pick)} slot(s) given tiles of their own, slot list moved to {hex(at)}")


def tile_usage(bank: ObjBank, data: bytes) -> dict[int, set[tuple[int, int]]]:
    """Tile -> every (anim, cell) drawing that shows it."""
    usage: dict[int, set] = {}
    for ai, cells in enumerate(bank.anims):
        for ci, cell in enumerate(cells):
            if not cell.oams:
                continue
            _, owner, _ = bank.compose(cell, bank.cell_box(cell), data, see_through=True, appended_from=APPENDED_FROM)
            for row in owner:
                for o in row:
                    if o is not None:
                        usage.setdefault(o[0], set()).add((ai, ci))
    return usage


def paint_label(bank: ObjBank, tiles: bytearray, label: dict, font, atlas, slots, written: dict,
                usage: dict) -> dict:
    cell = bank.anims[label["anim"]][label["cell"]]
    full = bank.cell_box(cell)
    fx, fy = full[0], full[1]
    image, owner, _ = bank.compose(cell, full, tiles, see_through=True, appended_from=APPENDED_FROM)
    H, W = len(image), len(image[0])
    mode = label["clear"].get("mode", "all")
    text = set(label["clear"].get("text", []))
    new: dict[tuple[int, int], int] = {}
    boxes = [label["clear"]["box"]] + label["clear"].get("more", [])
    if len(boxes) > 1 and mode != "all":
        raise ValueError(f"{label['zh']}: clear.more needs mode all")
    for x0, y0, x1, y1 in boxes[1:]:  # extra rectangles: cleared, never painted
        for y in range(y0, y1):
            for x in range(x0, x1):
                new[(x, y)] = 0
    x0, y0, x1, y1 = boxes[0]
    if mode == "all":
        for y in range(y0, y1):
            for x in range(x0, x1):
                new[(x, y)] = 0
    elif mode == "ramps":
        # every 8x8 cell (grid from the box corner) becomes the listed column ramp (8 values, top
        # to bottom) its non-text pixels match best: 489's background is ramp tiles
        # a cell row only takes ramps that row shows whole outside the box
        ramps = label["clear"]["ramps"]
        for cy in range(y0 - (y0 - fy) % 8, y1, 8):
            seen = set()
            for cx in range(fx, fx + W, 8):
                if x0 - 8 < cx < x1:
                    continue
                col = [tuple(image[y - fy][x - fx] for y in range(cy, cy + 8)) for x in range(cx, cx + 8)]
                if 0 <= cy - fy and cy + 8 - fy <= H and len(set(col)) == 1 and list(col[0]) in ramps:
                    seen.add(col[0])
            row_ramps = [r for r in ramps if tuple(r) in seen] or ramps
            for cx in range(x0 - (x0 - fx) % 8, x1, 8):
                pts = [(x, y) for y in range(cy, cy + 8) for x in range(cx, cx + 8)
                       if 0 <= y - fy < H and 0 <= x - fx < W]
                best = max(row_ramps, key=lambda r: sum(image[y - fy][x - fx] == r[y - cy] for x, y in pts))
                pin = label["clear"].get("ramp_at", {}).get(f"{cx},{cy}")
                if pin is not None:  # a cell the new text nearly covers: match its neighbour instead
                    best = ramps[pin]
                for x, y in pts:
                    if x0 <= x < x1 and y0 <= y < y1:
                        new[(x, y)] = best[y - cy]
    elif mode == "text":
        backs = {}
        for y in range(y0, y1):
            seen = Counter(image[y - fy][x - fx] for x in range(x0, x1)
                           if 0 <= y - fy < H and 0 <= x - fx < W and image[y - fy][x - fx] not in text)
            if seen:
                backs[y] = seen.most_common(1)[0][0]
        if not backs:
            raise ValueError(f"{label['zh']}: box has no background")
        for y in range(y0, y1):
            b = backs[y] if y in backs else backs[min(backs, key=lambda k: (abs(k - y), k))]
            for x in range(x0, x1):
                if 0 <= y - fy < H and 0 <= x - fx < W and image[y - fy][x - fx] in text:
                    new[(x, y)] = b
    else:
        raise ValueError(f"{label['zh']}: unknown clear mode {mode!r}")
    for p, v in render(label, font, atlas, slots).items():
        if x0 <= p[0] < x1 and y0 <= p[1] < y1:  # a label paints only inside its box
            new[p] = v

    writes: dict[tuple[int, int, int], int] = {}
    lost = 0
    shared = Counter()
    keep, kept = set(label.get("keep_tiles", [])), 0
    mine = {(a, c) for a in [label["anim"]] + label.get("anims", []) for c in range(len(bank.anims[a]))} | \
        {tuple(d) for d in label.get("drawings", [])}
    for (x, y), v in new.items():
        X, Y = x - fx, y - fy
        o = owner[Y][X] if 0 <= X < W and 0 <= Y < H else None
        if o is None:
            lost += bool(v)
            continue
        if o[0] in keep:
            if v != image[Y][X]:
                kept += 1
            continue
        if v != image[Y][X] and usage.get(o[0], set()) - mine:
            shared[o[0]] += 1
            continue
        if writes.get(o, v) != v:
            raise ValueError(f"{label['zh']}: tile {o[0]} pixel {o[1:]} needs two values")
        writes[o] = v
    for o, v in writes.items():
        if written.get(o, (v, None))[0] != v:
            raise ValueError(f"{label['zh']}: tile {o[0]} pixel {o[1:]} was already written by "
                             f"{written[o][1]} with another value")
    if lost > int(label.get("allow_lost", 0)):
        raise ValueError(f"{label['zh']}: {lost} label pixels fall where no tile is shown")
    if shared:
        users = sorted({d for t in shared for d in usage[t]} - mine)
        raise ValueError(f"{label['zh']}: {sum(shared.values())} pixel(s) in tiles {sorted(shared)} that "
                         f"other drawings also show {users[:8]}")
    before = bytes(tiles)
    for (t, yy, xx), v in writes.items():
        set_pixel(tiles, bank.gfx_off, t, yy, xx, v)
        written[(t, yy, xx)] = (v, label["zh"])
    # a tile the drawing shows twice (424 tile 309: inside 级 and under the ！) carries a write to the
    # other place too: every other pixel of the label's drawing must stay, up to ``allow_outside``
    outside = []
    for ai, ci in [(label["anim"], label["cell"])]:
        c = bank.anims[ai][ci]
        box = bank.cell_box(c)
        a, _, _ = bank.compose(c, box, before, see_through=True, appended_from=APPENDED_FROM)
        b, _, _ = bank.compose(c, box, tiles, see_through=True, appended_from=APPENDED_FROM)
        for y, row in enumerate(b):
            for x, v in enumerate(row):
                p = (x + box[0], y + box[1])
                if v != a[y][x] and not ((ai, ci) == (label["anim"], label["cell"]) and p in new):
                    outside.append(((ai, ci), p, a[y][x], v))
    seen = {(p, va, vb) for _, p, va, vb in outside}
    if len(seen) > int(label.get("allow_outside", 0)):
        raise ValueError(f"{label['zh']}: {len(seen)} pixel(s) outside the label change, e.g. {sorted(seen)[:6]}")
    return {"tiles": len({t for t, _, _ in writes}), "lost": lost, "kept": kept, "outside": sorted(seen)}


def changed_drawings(before: bytes, after: bytes):
    old, bank = ObjBank(before), ObjBank(after)
    out, seen = [], set()
    for ai, cells in enumerate(bank.anims):
        for ci, cell in enumerate(cells):
            if not cell.oams:
                continue
            box = bank.cell_box(cell)
            a, _, banks = old.compose(old.anims[ai][ci], box, before, see_through=True, appended_from=APPENDED_FROM)
            b, _, _ = bank.compose(cell, box, after, see_through=True, appended_from=APPENDED_FROM)
            key = (str(a), str(b))
            if a != b and key not in seen:
                seen.add(key)
                out.append((ai, ci, a, b, banks))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--font", type=Path, help="NotoSansCJKsc-Regular.otf")
    ap.add_argument("--preview", type=Path, help="write a JP/ZH sheet of every changed drawing here")
    ap.add_argument("--spec", type=Path, default=SPEC)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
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
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    rom = load_rom(str(args.jp))
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    slots = PL.char_slots()
    sheets = []
    for name, entry in spec["files"].items():
        if args.only and name not in args.only:
            continue
        jp = bytes(rom.files[rom.filenames.idOf(name)])
        bank = ObjBank(jp)
        tiles = bytearray(jp)
        written: dict = {}
        global APPENDED_FROM
        APPENDED_FROM = (len(jp) - bank.gfx_off + 31) // 32
        if entry.get("unshare"):
            if entry.get("slot_repoints"):
                raise SystemExit(f"{name}: unshare and slot_repoints both append")
            unshare(name, tiles, entry["unshare"])
            bank = ObjBank(bytes(tiles))
        for sp in entry.get("slot_repoints", []):
            # a tile the drawing shows twice cannot carry two different label pixels: the second slot gets
            # a tile no drawing uses, holding a copy of the shared one (4d5.bin precedent)
            at = slot_token_at(bank, sp["anim"], sp["cell"], sp["slot"])
            if struct.unpack_from("<H", tiles, at)[0] != sp["from"]:
                raise SystemExit(f"{name}: slot {sp['slot']} is not tile {sp['from']}")
            to = sp["to"]
            if to == "append":  # no tile is free: a new one after the palettes (append_hex)
                if (len(tiles) - bank.gfx_off) % 32:
                    raise SystemExit(f"{name}: file end is not tile-aligned")
                to = (len(tiles) - bank.gfx_off) // 32
                tiles += bytes(32)
            elif to in tile_usage(bank, jp):
                raise SystemExit(f"{name}: tile {to} is in use")
            struct.pack_into("<H", tiles, at, to)
            src, dst = bank.gfx_off + sp["from"] * 32, bank.gfx_off + to * 32
            tiles[dst:dst + 32] = tiles[src:src + 32]
            print(f"  {name}: anim {sp['anim']}/{sp['cell']} slot {sp['slot']} tile {sp['from']} -> {to}")
        if entry.get("slot_repoints"):
            bank = ObjBank(bytes(tiles))
        usage = tile_usage(bank, bytes(tiles))
        for cp in entry.get("tile_copies", []):
            src = bytearray(rom.files[rom.filenames.idOf(cp["from"])])
            sbank = ObjBank(bytes(src))
            n = int(cp["n"])
            if bytes(src[sbank.gfx_off + cp["src"] * 32:][:n * 32]) != \
                    jp[bank.gfx_off + cp["dst"] * 32:][:n * 32]:
                raise SystemExit(f"{name}: JP tiles {cp['dst']}.. differ from {cp['from']} {cp['src']}..")
            table = json.loads((OUT_DIR / cp["table"]).read_text(encoding="utf-8"))
            for r in table["regions"]:
                o = int(r["offset"], 16)
                src[o:o + r["size"]] = bytes.fromhex(r["zh_hex"])
            at = bank.gfx_off + cp["dst"] * 32
            tiles[at:at + n * 32] = src[sbank.gfx_off + cp["src"] * 32:][:n * 32]
            print(f"  {name}: tiles {cp['dst']}..{cp['dst'] + n - 1} copied from {cp['from']} ({cp['table']})")
        for label in for_edition("sprite_labels", name, entry["labels"], args.edition):
            info = paint_label(bank, tiles, label, args.font, atlas, slots, written, usage)
            print(f"  {name} {label['jp']} → {label['zh']} (anim {label['anim']}/{label['cell']}): "
                  f"{info['tiles']} tile(s), {info['lost']} lost, {info['kept']} kept in keep_tiles"
                  + (f", outside changes {info['outside']}" if info['outside'] else ""))
        zh = bytes(tiles)
        for ai, ci, a, b, banks in changed_drawings(jp, zh):
            sheets.append((name, ai, ci, bank, a, b, banks))
        regions = icons._regions(jp, zh[:len(jp)])
        for target in [name] + entry.get("also", []):
            other = bytes(rom.files[rom.filenames.idOf(target)])
            if other != jp:
                raise SystemExit(f"{target}: not byte-identical to {name}")
            table = {
                "file": target,
                "what": entry["what"] + " Generated by build/generate_sprite_labels.py.",
                "format": "graphics",
                "regions": regions,
            }
            if len(zh) > len(jp):
                table["append_hex"] = zh[len(jp):].hex()
            path = args.out / (target.removesuffix(".bin") + ".json")
            path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"{path.name}: {len(regions)} region(s), {sum(r['size'] for r in regions)} bytes")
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

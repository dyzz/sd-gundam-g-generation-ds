"""English for the battle screen's image text (data/en/battle_labels.json), drawn from the JP files:

* 478.bin, the force-HUD faction table (engine-B BG, tile map + raw 4bpp): 戦艦 / 自軍 / 友軍 / 敵軍
  -> Ship / MS / Player / Ally / Foe (the JP ＭＳ art redrawn in the same face). Each cell's face is
  cleared to its face index and the word (MuzaiPixel 12 px) is drawn in the JP colours: fill 15 with
  a 1 px dark 2 shadow right, below and diagonal. The row labels start on the cell's inner edge
  (x 142) so "Player" (26 px) fits the 25 px face; the shadow is clipped at the border. The JP map
  shares tiles between the rows (the blank fourth row, 軍's right half), so the canvas is
  re-encoded into the file's own 55 tiles with flip reuse (``_retile``; 478 fills its cache slot,
  so the file keeps its size).
* 48a.bin, the terrain legend (OBJ cell 0): 回避 / 万 / 汎 / 宇 / 飛 / 地 / 水 -> Eva / All / Gen /
  Spc / Air / Gnd / Wtr, one 16 px sprite each (回避 24 px over two), same colours and shadow,
  right-aligned, 2 px lower than the JP glyphs so the words centre on the marks, the + and the
  digits: each label is a 16 px sprite with its 8 px ◎/○/△/× mark (or 回避's value)
  straight after it and no gap before the next label, so the free columns go to the left and
  the word sits against its own mark. The ◎ / ○ marks (anims 2 / 3) read as @ / o next to Latin
  words, so they are redrawn as ★ / ●; × becomes the label face's x (owner choice 2026-12-13); △ stays.
* 4d5.bin, the event-EXP pop-up: イベント -> EVENT before the JP EXP letters, upright Chakra
  Petch Bold capitals at the EXP letters' height, each squeezed to the room left of EXP
  over five (about the EXP letters' own width) with a fixed gap,, painted per
  row in the EXP letters' own fill and outline colours by build/generate_event_exp_label.py's
  ``paint``.

* 320.bin, the special-defense names over a unit (完全回避, Iフィールド ... チーム防護; the
  Simplified left it JP): ``spdef_labels``, every part redrawn and the tile set rebuilt.

The Simplified build draws its own versions of the first three files (data/zh/files/graphics/); the
English build starts again from the JP bytes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import generate_event_exp_label as EE  # noqa: E402
import generate_icon_glyphs as G  # noqa: E402
import obj_text as OT  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils.obj_bank import ObjBank, set_pixel  # noqa: E402

EN_DOC = REPO / "data" / "en" / "battle_labels.json"


def _word(text: str, font: str, room: int) -> list[list[bool]]:
    rows = OT.word_mask(text, font, 12, room, pixel=True)
    return [[c == "#" for c in r] for r in rows]


def _shadowed(m: list[list[bool]]) -> dict[tuple[int, int], str]:
    """{(x, y): 'f' fill / 's' shadow} of a word with its 1 px shadow right, below, diagonal"""
    out = {}
    for y, r in enumerate(m):
        for x, v in enumerate(r):
            if v:
                out[(x, y)] = "f"
    for (x, y), k in list(out.items()):
        if k == "f":
            for d in ((1, 0), (0, 1), (1, 1)):
                p = (x + d[0], y + d[1])
                if p not in out:
                    out[p] = "s"
    return out


def _placed(text, font, box, top, align="center"):
    x0, _, x1, y1 = box
    m = _word(text, font, x1 - x0 - 1)
    w = len(m[0]) + 1
    left = {"left": x0, "right": x1 - w}.get(align, x0 + (x1 - x0 - w) // 2)
    px = {(left + x, top + y): k for (x, y), k in _shadowed(m).items()}
    if max(y for _, y in px) >= y1:
        raise ValueError(f"{text!r}: rows leave the box {box}")
    return px


def faction_table(jrom, fonts, doc) -> tuple[bytes, dict]:
    name = doc["file"]
    data = bytes(jrom.getFileByName(name))
    canvas = SG.decode_index_canvas(data)[0]
    layout = {}
    for lab in doc["labels"]:
        cx0, cy0, cx1, cy1 = lab["clear"]
        for y in range(cy0, cy1):
            for x in range(cx0, cx1):
                canvas[y][x] = doc["face"]
        clip = lab.get("clip_x", 1 << 30)
        for (x, y), k in _placed(lab["en"], fonts["pixel12"], lab["box"], lab["top"],
                                 lab.get("align", "center")).items():
            if x < clip:
                canvas[y][x] = doc["fill"] if k == "f" else doc["shadow"]
        layout[lab["jp"]] = lab["en"]
    try:
        return _retile(data, canvas), layout
    except ValueError as e:
        raise ValueError(f"{name}: {e}") from None


def _retile(data: bytes, canvas) -> bytes:
    """Re-encode ``canvas`` into the resource's own tile budget: every screen cell gets the first
    tile equal to it under some flip (tile 0's pixels stay tile 0), keeping each entry's palette.
    The file keeps its size (478 fills its sub mode 6 cache slot exactly), so the cells that the
    JP map shares between rows (the blank fourth row, 軍's right half) can differ."""
    _, tm = SG.decode_index_canvas(data)
    W = tm.width_tiles
    count = tm.gfx_len // 32
    tiles: list[tuple] = []
    index: dict[tuple, tuple[int, int]] = {}

    def add(t):
        n = len(tiles)
        tiles.append(t)
        rows = [list(r) for r in t]
        for fl, v in ((0, rows), (0x400, [r[::-1] for r in rows]), (0x800, rows[::-1]),
                      (0xC00, [r[::-1] for r in rows[::-1]])):
            index.setdefault(tuple(map(tuple, v)), (n, fl))
    t0 = data[tm.gfx_offset:tm.gfx_offset + 32]
    add(tuple(tuple((t0[y * 4 + x // 2] >> (4 if x & 1 else 0)) & 0xF for x in range(8)) for y in range(8)))
    entries = []
    for cell, entry in enumerate(tm.entries):
        cx, cy = cell % W, cell // W
        t = tuple(tuple(canvas[cy * 8 + y][cx * 8:cx * 8 + 8]) for y in range(8))
        if t not in index:
            add(t)
        n, fl = index[t]
        entries.append(entry & 0xF000 | fl | n)
    if len(tiles) > count:
        raise ValueError(f"needs {len(tiles)} tiles, the file holds {count}")
    buf = bytearray(data)
    for i, e in enumerate(entries):
        buf[tm.screen_offset + 2 * i:tm.screen_offset + 2 * i + 2] = e.to_bytes(2, "little")
    gfx = bytearray(tm.gfx_len)
    for n, t in enumerate(tiles):
        for y in range(8):
            for x in range(8):
                gfx[n * 32 + y * 4 + x // 2] |= t[y][x] << (4 if x & 1 else 0)
    buf[tm.gfx_offset:tm.gfx_offset + tm.gfx_len] = gfx
    out = bytes(buf)
    if SG.decode_index_canvas(out)[0] != canvas:
        raise AssertionError("re-encoded tiles do not reproduce the canvas")
    return out


def terrain_legend(jrom, fonts, doc) -> tuple[bytes, dict]:
    name = doc["file"]
    tiles = bytearray(jrom.getFileByName(name))
    bank = ObjBank(bytes(tiles))
    cell = bank.anims[doc["cell"][0]][doc["cell"][1]]
    layout = {}
    for lab in doc["labels"]:
        box = tuple(lab["box"])
        _, owner, _ = bank.compose(cell, box, bytes(tiles))
        px = _placed(lab["en"], fonts["pixel12"], box, doc["top"], doc.get("align", "center"))
        for y in range(box[1], box[3]):
            for x in range(box[0], box[2]):
                o = owner[y - box[1]][x - box[0]]
                k = px.get((x, y))
                if o is None:
                    if k:
                        raise ValueError(f"{name} {lab['en']!r}: pixel ({x},{y}) has no tile")
                    continue
                set_pixel(tiles, bank.gfx_off, *o, 0 if k is None else
                          doc["fill"] if k == "f" else doc["shadow"])
        layout[lab["jp"]] = lab["en"]
    for anim, rows in doc.get("marks", {}).items():   # ◎ / ○ redrawn so they do not read as @ / o; × as x
        cell = bank.anims[int(anim)][0]
        box = bank.cell_box(cell)
        _, owner, _ = bank.compose(cell, box, bytes(tiles))
        mask = [[c == "#" for c in r] for r in rows]
        px = {(x, y): "f" for y, r in enumerate(mask) for x, v in enumerate(r) if v}
        for (x, y) in [k for k, v in px.items() if v == "f"]:
            for d in ((1, 0), (0, 1), (1, 1)):
                px.setdefault((x + d[0], y + d[1]), "s")
        for y in range(box[3] - box[1]):
            for x in range(box[2] - box[0]):
                k = px.get((x, y))
                set_pixel(tiles, bank.gfx_off, *owner[y][x], 0 if k is None else
                          doc["fill"] if k == "f" else doc["shadow"])
        layout[doc["mark_names"][anim]] = doc["mark_en"][anim]
    return bytes(tiles), layout


def _own_corner(tiles: bytearray) -> None:
    """The Simplified split points the enlarged drawing's blank top-left slot (cells 16 / 19) at tile
    0, the small drawing's top-left: the Chinese leaves both blank there, the English E does not
    (the small EVENT lost its E corner to the enlarged one). Here that slot gets a blank tile of
    its own, appended before the palettes (pal_off moves, as obj_text.unshare)."""
    import struct
    bank = ObjBank(bytes(tiles))
    new = bank.tile_count
    cells = EE.cell_offsets(bytes(tiles))
    for k, (_old, split) in EE.SLOT_RUNS.items():
        runs = cells[k] + struct.unpack_from("<H", tiles, cells[k] + 10)[0]
        if struct.unpack_from("<H", tiles, runs)[0] != 0 or bytes(tiles[runs:runs + len(bytes.fromhex(split.replace(" ", "")))]) \
                != bytes.fromhex(split.replace(" ", "")):
            raise ValueError(f"4d5 cell {k}: not the split run list")
        struct.pack_into("<H", tiles, runs, new)
    if max(cells) >= bank.gfx_off:
        raise ValueError("4d5: a cell lies inside the tile block")
    tiles[bank.pal_off:bank.pal_off] = bytes(32)
    struct.pack_into("<I", tiles, 0x0C, bank.pal_off + 32)


def event_exp(jrom, fonts, doc) -> tuple[bytes, dict]:
    name = doc["file"]
    tiles = bytearray(jrom.getFileByName(name))
    EE.split_shared_corner(tiles)
    _own_corner(tiles)
    bank = ObjBank(bytes(tiles))
    used = []
    for d in doc["drawings"]:
        cell = bank.anims[0][d["cell"]]
        mine = {t for o in cell.oams for t in cell.slots[o.slot:o.slot + o.w * o.h // 64]} - {0}
        if any(mine & u for u in used):
            raise ValueError(f"{name} cell {d['cell']} shares tiles with another redrawn cell")
        used.append(mine)
        room = d["exp_x"] - 3                   # paint keeps one outline column each side
        n = len(doc["en"])
        each = (room - d["gap"] * (n - 1)) // n  # every letter squeezed to the EXP letters' width
        letters = [[[c == "#" for c in r] for r in OT.word_mask(
            ch, fonts["banner"], d["cap"], each, embolden=d["embolden"])] for ch in doc["en"]]
        EE.paint(bank, tiles, {**d, "rows": tuple(d["rows"]), "sx": 1, "sy": 1}, letters)
    return bytes(tiles), {doc["jp"] + "EXP": doc["en"] + " EXP"}


def spdef_labels(jrom, fonts: dict[str, str], spec: dict) -> tuple[bytes, dict]:
    """320.bin, the special-defense / evasion names shown over a unit in battle (bsc_D
    BtlScene_ShowSpDefLabel): one 13 x 2 cell BG part each, loaded at tile 0x2F2, so the whole
    set has 0x400 - 0x2F2 = 270 tiles. Every part is redrawn: the word (MuzaiPixel 12 px ink)
    in the JP row gradient (index = row + 1, clamped to 4..14) inside a 1 px ring of index 1,
    centred on the fewest whole cells, centred in the part, on one baseline. The tiles are rebuilt from scratch
    (blank tile 0, duplicates shared) and every part block rewritten raw in place."""
    import struct
    import generate_pack_labels as P
    from utils import map_command_menu as M
    sys.path.insert(0, str(REPO / "build" / "en"))
    import image_text as IT
    face = IT.T.Face(fonts["pixel12"])
    jp = bytes(jrom.getFileByName(spec["file"]))
    table = struct.unpack_from("<I", jp, 0)[0]
    last = (len(jp) - table) // 4 - 1
    src = P.source_contract(jp, 2, last)
    _, parts, _ = M.load(jp, src)
    words = {int(k): v for k, v in spec["labels"].items()}
    if sorted(words) != sorted(parts):
        raise SystemExit(f"320: labels {sorted(words)} != parts {sorted(parts)}")
    tiles, index = [bytes(32)], {bytes(32): 0}
    out = bytearray(jp)
    layout = {}
    for i, (w, h, values) in sorted(parts.items()):
        if (w, h) != (13, 2):
            raise SystemExit(f"320 part {i}: {w}x{h}")
        ink = [[v == 1 for v in r] for r in IT.label_rows(face, words[i]["en"])]
        rows = [y for y, r in enumerate(ink) if any(r)]
        width = max(x for r in ink for x, v in enumerate(r) if v) + 1
        cells = (width + 2 + 7) // 8
        if cells > 13:
            raise SystemExit(f"320 part {i}: {words[i]['en']!r} is {width} px")
        x0 = (13 - cells) // 2 * 8 + (cells * 8 - width - 2) // 2 + 1
        ref = [y for y, r in enumerate(IT.label_rows(face, "Ag")) if 1 in r]   # one baseline
        y0 = 8 - (ref[0] + ref[-1] + 1) // 2
        if rows[0] + y0 < 1 or rows[-1] + y0 > 14:
            raise SystemExit(f"320 part {i}: {words[i]['en']!r} leaves rows 1-14")
        px = [[0] * 104 for _ in range(16)]
        for y in rows:
            for x in range(width):
                if ink[y][x]:
                    px[y0 + y][x0 + x] = min(14, max(4, y0 + y + 1))
        for y in range(16):
            for x in range(104):
                if not px[y][x] and any(0 <= y + dy < 16 and 0 <= x + dx < 104 and px[y + dy][x + dx] > 1
                                        for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                    px[y][x] = 1
        new = []
        for c, value in enumerate(values):
            cx, cy = c % 13 * 8, c // 13 * 8
            tile = bytes(px[cy + y][cx + 2 * k] | px[cy + y][cx + 2 * k + 1] << 4
                         for y in range(8) for k in range(4))
            if tile not in index:
                index[tile] = len(tiles)
                tiles.append(tile)
            new.append(value & 0xF000 | index[tile])
        at = struct.unpack_from("<I", jp, table + 4 * i)[0]
        struct.pack_into("<BBH26H", out, at, 13, 2, 0, *new)
        layout[i] = [words[i]["jp"], words[i]["en"], width]
    if len(tiles) > spec["tile_budget"]:
        raise SystemExit(f"320: {len(tiles)} tiles > {spec['tile_budget']}")
    layout["tiles"] = len(tiles)
    return P.store_chars("320.bin", bytes(out), src, b"".join(tiles), append=False), layout


def build(jrom, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    files, layout = {}, {}
    for key, fn in (("faction_table", faction_table), ("terrain_legend", terrain_legend),
                    ("event_exp", event_exp), ("spdef_labels", spdef_labels)):
        data, lay = fn(jrom, fonts, doc[key])
        files[doc[key]["file"]] = data
        layout[doc[key]["file"][:-4]] = lay
    return files, layout


def preview(jrom, fonts, out: Path, scale: int = 4) -> None:
    """JP / English sheet of the three drawings"""
    from PIL import Image
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    files, _ = build(jrom, fonts)
    ims = []
    for data in (bytes(jrom.getFileByName("478.bin")), files["478.bin"]):
        c = SG.decode_index_canvas(data)[0]
        grey = [(0, 0, 0), (60, 60, 60), (30, 30, 40), (112, 116, 136), (60, 200, 90), (90, 230, 110),
                (120, 250, 140), (40, 150, 60)] + [(180, 120, 90)] * 7 + [(250, 250, 250)]
        im = Image.new("RGB", (100, 92))
        for y in range(92):
            for x in range(100):
                im.putpixel((x, y), grey[c[40 + y][136 + x]])
        ims.append(im)
    for name, cells in (("48a.bin", [(0, 0)]), ("4d5.bin", [(0, 0), (0, 16)])):
        for data in (bytes(jrom.getFileByName(name)), files[name]):
            bank = ObjBank(data)
            for a, k in cells:
                cell = bank.anims[a][k]
                box = bank.cell_box(cell)
                img, _, banks = bank.compose(cell, box, data)
                im = Image.new("RGB", (len(img[0]), len(img)), (24, 24, 64))
                for y, row in enumerate(img):
                    for x, v in enumerate(row):
                        if v:
                            im.putpixel((x, y), bank.color(banks[y][x], v))
                ims.append(im)
    w = max(i.width for i in ims)
    sheet = Image.new("RGB", (w, sum(i.height + 4 for i in ims)), "white")
    y = 0
    for im in ims:
        sheet.paste(im, (0, y))
        y += im.height + 4
    sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST).save(out)


if __name__ == "__main__":
    import argparse
    import ndspy.rom
    ap = argparse.ArgumentParser(description="preview the English battle labels")
    ap.add_argument("--jp", required=True)
    ap.add_argument("--muzai", required=True)
    ap.add_argument("--chakra", required=True, type=Path)
    ap.add_argument("--preview", required=True, type=Path)
    a = ap.parse_args()
    preview(ndspy.rom.NintendoDSRom.fromFile(a.jp), {"pixel12": a.muzai, "banner": str(a.chakra / "ChakraPetch-Bold.ttf")}, a.preview)
    print(a.preview)

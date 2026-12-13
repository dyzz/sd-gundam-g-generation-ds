"""English for the battle screen's image text (data/en/battle_labels.json), drawn from the JP files:

* 478.bin, the force-HUD faction table (engine-B BG, tile map + raw 4bpp): 戦艦 / 自軍 / 友軍 / 敵軍
  -> Ship / You / Ally / Foe. Each cell's face is cleared to its face index and the word
  (MuzaiPixel 12 px) is drawn in the JP colours: fill 15 with a 1 px dark 2 shadow right, below
  and diagonal. The row labels have x 144-159: the tile left of it is shared with the blank fourth
  row (the Simplified build's 我 sits there for the same reason) and the tile from x 160 on is
  one tile in all three rows (軍's right half), so it is cleared to the face everywhere. Written in place through the
  screen map (generate_icon_glyphs._write_back: a shared tile that now differs is an error).
* 48a.bin, the terrain legend (OBJ cell 0): 回避 / 万 / 汎 / 宇 / 飛 / 地 / 水 -> Eva / All / Gen /
  Spc / Air / Gnd / Wtr, one 16 px sprite each (回避 24 px over two), same colours and shadow,
  right-aligned: each label is a 16 px sprite with its 8 px ◎/○/△/× mark (or 回避's value)
  straight after it and no gap before the next label, so the free columns go to the left and
  the word sits against its own mark.
* 4d5.bin, the event-EXP pop-up: イベント -> EVENT before the JP EXP letters, upright Chakra
  Petch Bold capitals at the EXP letters' height, each squeezed to the room left of EXP
  over five (about the EXP letters' own width) with a fixed gap,, painted per
  row in the EXP letters' own fill and outline colours by build/generate_event_exp_label.py's
  ``paint``.

The Simplified build draws its own versions of these three files (data/zh/files/graphics/); the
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
        for (x, y), k in _placed(lab["en"], fonts["pixel12"], lab["box"], lab["top"]).items():
            canvas[y][x] = doc["fill"] if k == "f" else doc["shadow"]
        layout[lab["jp"]] = lab["en"]
    try:
        return G._write_back(data, canvas), layout
    except ValueError as e:
        raise ValueError(f"{name}: {e}") from None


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
    return bytes(tiles), layout


def event_exp(jrom, fonts, doc) -> tuple[bytes, dict]:
    name = doc["file"]
    tiles = bytearray(jrom.getFileByName(name))
    EE.split_shared_corner(tiles)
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


def build(jrom, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    files, layout = {}, {}
    for key, fn in (("faction_table", faction_table), ("terrain_legend", terrain_legend),
                    ("event_exp", event_exp)):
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

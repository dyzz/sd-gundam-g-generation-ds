"""English for the BG menu art the Simplified build reletters with its own writers.

* ARM9 ``battle_system_menu`` (the map / in-battle START menu, the turn-end prompt, yes / no):
  the Simplified table with English texts, drawn whole through
  ``static_graphics.TEXT_RENDERER`` (battle_system_graphics._draw_text).
* ARM9 ``map_command_menu`` (unit command buttons) and the packed buttons of
  ``data/zh/pack_menu_labels.json`` (486 / 215 / 216 / 210 / 214 / 488): every label of the
  Simplified table gets one hand-drawn mask (``map_command_menu.paint_labels`` adds the drop
  shadow), centred on the Japanese text's ink, and a clear box that covers both.

Each writer runs on the pristine JP bytes, as in the Simplified build; ``data/en/bg_menus.json``
holds the English. Icons (the 実 / 単 / 間 weapon-type marks) keep their Japanese art.
"""
from __future__ import annotations

import copy
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import generate_pack_labels as P  # noqa: E402
import combo_icons as CI  # noqa: E402
import image_text as IT  # noqa: E402
import obj_text as OT  # noqa: E402
from utils import battle_system_graphics as BSG  # noqa: E402
from utils import map_command_menu as M  # noqa: E402
from utils import static_graphics  # noqa: E402

EN_DOC = REPO / "data" / "en" / "bg_menus.json"
ZH = REPO / "data" / "zh"


def _ink_box(surface, ink: set[int], box=None) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box or (0, 0, len(surface[0]), len(surface))
    pts = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if surface[y][x] in ink]
    return (min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts) + 1, max(y for _, y in pts) + 1)


def _mask(face, fonts, text: str, font: str) -> list[str]:
    """'#' rows of the word's ink, cropped to the face's line (cap top to descender)"""
    if font == "pixel8":
        return OT.word_mask(text, fonts["pixel8"], 8, 999, pixel=True)
    rows = [[1 if v == 1 else 0 for v in r] for r in IT.label_rows(face, text)]
    text = text.rstrip(IT.SQUEEZE)
    top, bottom = LINE[0], LINE[1]
    rows = rows[top:bottom]
    while rows and not any(r[-1] for r in rows):
        rows = [r[:-1] for r in rows]
    return ["".join("#" if v else "." for v in r) for r in rows]


LINE = (0, 12)


def _line(face) -> tuple[int, int]:
    """rows of label_rows that hold ink for capitals, ascenders and descenders"""
    rows = IT.label_rows(face, "AQbdgjpqy|")
    ys = [y for y, r in enumerate(rows) if any(v == 1 for v in r)]
    return min(ys), max(ys) + 1


def _english_labels(table: dict, stock: dict, en: dict, face, fonts, where: str) -> dict:
    """``table`` (map_command_menu-style) with every label's draw / clear made English"""
    out = copy.deepcopy(table)
    out.pop("expected", None)
    ink = {int(table["palette_indices"]["stroke"]), int(table["palette_indices"]["shadow"])}
    keep = []
    for label in out["labels"]:
        spec = en.get(str(label["part"]))
        if spec is None:
            raise ValueError(f"{where}: no English for part {label['part']} {label['jp']}")
        if spec == "keep":
            continue
        surface = stock[label["part"]]
        jx0, jy0, jx1, jy1 = _ink_box(surface, ink, spec.get("area"))
        draws, texts = [], []
        cx0, cy0, cx1, cy1 = jx0, jy0, jx1, jy1
        for word in spec.get("words", [spec]):
            cands = word["en"] if isinstance(word["en"], list) else [word["en"]]
            room = word.get("room", [0, len(surface[0])])
            for text in cands:
                try:
                    mask = _mask(face, fonts, text, spec.get("font", "pixel12"))
                except ValueError:      # no letter gap left to squeeze
                    continue
                w, h = len(mask[0]), len(mask)
                c0, c1 = word.get("centre", [jx0, jx1])
                x = (c0 + c1 - w) // 2 + int(word.get("dx", 0))
                if word.get("align") == "right":
                    x = room[1] - 1 - w
                elif word.get("align") == "left":
                    x = room[0]
                if x >= room[0] and x + w + 1 <= room[1]:
                    break
            else:
                raise ValueError(f"{where}: none of {cands} fits part {label['part']} ({room})")
            y = int(spec.get("y", (jy0 + jy1 - h) // 2))
            draws.append({"x": x, "y": y, "mask": mask})
            texts.append(text.rstrip(IT.SQUEEZE))
            cx0, cy0, cx1, cy1 = min(cx0, x), min(cy0, y), max(cx1, x + w + 1), max(cy1, y + h + 1)
        if label.get("face_rows"):        # flat face colours per row of a Simplified clear box
            donor = max((l for l in table["labels"] if l.get("face_rows")
                         and l["background"] == label["background"]),
                        key=lambda l: l["clear"][3] - l["clear"][1])
            label["face_rows"] = donor["face_rows"]
            cy0, cy1 = donor["clear"][1], donor["clear"][3]
        if "clear" in spec:
            cx0, cy0, cx1, cy1 = spec["clear"]
        label["zh"] = " ".join(texts)
        label["draw"] = draws
        label["clear"] = [cx0, cy0, cx1, cy1]
        if spec.get("face_rows") == "auto":   # per row, the button's own commonest non-ink colour
            from collections import Counter
            label["face_rows"] = [Counter(v for v in surface[y][cx0:cx1] if v not in ink).most_common(1)[0][0]
                                  for y in range(cy0, cy1)]
        if "clear_more" in spec:
            label["clear_more"] = spec["clear_more"]
        label.pop("face_rows", None) if spec.get("no_face_rows") else None
        keep.append(label)
    out["labels"] = keep
    return out


def split_shared(jp: bytes, groups: list[dict]) -> bytes:
    """A pack whose ``groups`` (``parts`` showing ``tiles``) get copies of those tiles of their own,
    so one word can cross columns other buttons share (216: 全機射撃 / 近接 / 回避 share x 16-39);
    "cells" gives single map cells a copy of their own (215 待機 shows tile 94 at x 1 and x 3).
    The copies go after the pack's chars (the chars block is recompressed, in place when it fits,
    else after the end of the file, table[0] re-pointed); each re-mapped part gets a plain block
    (w, h, 0, u16 values) after the end of the file and its table entry is re-pointed."""
    first = min(i for g in groups for i in g["parts"])
    last = max(i for g in groups for i in g["parts"])
    src = P.source_contract(jp, first, last)
    chr_data, parts, _ = M.load(jp, src)
    chars = bytearray(chr_data)
    out = bytearray(jp)
    table = struct.unpack_from("<I", jp, 0)[0]
    blocks = {}
    for g in groups:
        new = {}
        for t in g.get("tiles", []):
            new[t] = len(chars) // M.TILE_BYTES
            chars += chr_data[t * M.TILE_BYTES:(t + 1) * M.TILE_BYTES]
        cell_new = {}   # "cells": [x, y] map cells that get a copy of their own, though the same
        for x, y in g.get("cells", []):     # tile shows elsewhere in the part (215 待機: tile 94 at x 1 and 3)
            t = parts[g["parts"][0]][2][y * parts[g["parts"][0]][0] + x] & 0x3FF
            cell_new[(x, y)] = len(chars) // M.TILE_BYTES
            chars += chr_data[t * M.TILE_BYTES:(t + 1) * M.TILE_BYTES]
        for i in g["parts"]:
            w, h, values = parts[i]
            vals = [v & ~0x3FF | new[v & 0x3FF] if v & 0x3FF in new else v for v in values]
            for (x, y), n in cell_new.items():
                vals[y * w + x] = vals[y * w + x] & ~0x3FF | n
            blocks[i] = struct.pack("<BBH", w, h, 0) + struct.pack(f"<{w * h}H", *vals)
    offset = int(src["graphics_offset"], 0)
    capacity = int(src["graphics_descriptor"], 0) & 0xFFFF
    packed = M.compress_lzss_optimal(bytes(chars))
    if len(packed) <= capacity:
        out[offset:offset + 4 + capacity] = M.compress_into(capacity, bytes(chars))
    else:
        out += bytes(-len(out) % 4)
        struct.pack_into("<I", out, table, len(out))
        out += struct.pack("<I", 0x80000000 | len(packed)) + packed
    for i, b in sorted(blocks.items()):
        out += bytes(-len(out) % 4)
        struct.pack_into("<I", out, table + 4 * i, len(out))
        out += b
    out += bytes(-len(out) % 4)
    return bytes(out)


def build(jrom, zarm9: bytearray, fonts: dict[str, str]) -> tuple[dict[str, bytes], dict]:
    """English pack files and the two ARM9 writers' bytes patched into ``zarm9``"""
    global LINE
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    face = IT.T.Face(fonts["pixel12"])
    LINE = _line(face)
    jarm9 = bytes(jrom.arm9)
    report: dict = {}

    # ---- START menu, prompt, yes / no
    table = copy.deepcopy(json.loads((ZH / "battle_system_menu.json").read_text(encoding="utf-8")))
    table.pop("expected", None)
    bs = doc["battle_system"]
    for lab in table["menu_labels"]:
        lab["text"] = bs["menu"][lab["id"]]
    table["prompt"]["text"] = bs["prompt"]
    table["confirmation"]["yes_text"], table["confirmation"]["no_text"] = bs["yes"], bs["no"]
    c = {k: (int(v, 0) if isinstance(v, str) and v[:2] == "0x" else v) for k, v in table["source"].items()}
    gsz = c["graphics_descriptor"] & 0xFFFF
    spans = [(c["graphics_offset"], c["graphics_offset"] + 4 + gsz),
             (c["layout_start"], c["layout_end"]),
             (c["pointer_table_offset"] + 4 * int(c["first_layout"]),
              c["pointer_table_offset"] + 4 * (int(c["last_layout"]) + 1))]
    for a, b in spans:
        zarm9[a:b] = jarm9[a:b]
    static_graphics.TEXT_RENDERER = lambda text: IT.label_rows(face, text)
    try:
        report["battle_system_menu"] = BSG.patch_arm9(jarm9, zarm9, table, atlas=b"", char_slots={})
    finally:
        static_graphics.TEXT_RENDERER = None

    # ---- unit command buttons (ARM9)
    mc = json.loads((ZH / "map_command_menu.json").read_text(encoding="utf-8"))
    mc["labels"] += doc.get("map_command_extra", [])   # the buttons the Simplified kept (交信, 全体)
    _, _, stock = M.load(jarm9, mc["source"])
    en_mc = _english_labels(mc, stock, doc["map_command_menu"], face, fonts, "map command menu")
    g = int(mc["source"]["graphics_offset"], 0)
    span = slice(g, g + 4 + (int(mc["source"]["graphics_descriptor"], 0) & 0xFFFF))
    zarm9[span] = jarm9[span]
    report["map_command_menu"] = M.patch_arm9(jarm9, zarm9, en_mc, atlas=b"", char_slots={})
    report["map_command_menu"]["labels"] = [[l["part"], l["zh"]] for l in en_mc["labels"]]

    # ---- packed buttons
    spec = json.loads((ZH / "pack_menu_labels.json").read_text(encoding="utf-8"))
    import icon_glyphs as IG                # the weapon icons as pictograms (icon_glyphs.json)
    icon_keys = IG.register(jrom, fonts)
    out = {}
    files = dict(spec["files"], **doc.get("pack_files", {}))   # + packs the Simplified left JP (4d7)
    for name, entry in files.items():
        jp = bytes(jrom.getFileByName(name))
        if name in doc.get("pack_split", {}):
            jp = split_shared(jp, doc["pack_split"][name])
        src = P.source_contract(jp, entry["first_part"], entry["last_part"])
        _, _, stock = M.load(jp, src)
        entry = dict(entry, labels=entry["labels"] + doc.get("pack_extra", {}).get(name, []))
        en = _english_labels(entry, stock, doc["pack"][name], face, fonts, name)
        en["icons"] = {icon_keys[k]: n for k, n in entry.get("icons", {}).items()}
        for k, n in doc.get("pack_icons", {}).get(name, {}).items():   # the icons the Simplified kept
            en["icons"]["EN " + k] = n
        en.pop("append_chars", None)
        try:
            data = P.build(name, en, jp, b"", {})
        except ValueError as e:         # the English chars outgrow their block: a new one after the file
            if "capacity" not in str(e):
                raise
            data = P.build(name, dict(en, append_chars=True), jp, b"", {})
        if name in CI.PACKS:                    # the weapon-type pairs as one picture
            data = CI.pack(name, data, entry["first_part"], entry["last_part"])
        out[name] = data
        report[name] = [[l["part"], l["zh"]] for l in en["labels"]]
    return out, report

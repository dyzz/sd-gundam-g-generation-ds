"""English for the whole-word sprite labels (data/zh/sprite_labels.json, build/generate_sprite_labels.py):
LEVEL UP, the sortie marker, capture OK / FAIL, FIRST STRIKE, the title bar, SESSION CLEAR, GAME OVER.

Every label of ``data/en/sprite_labels.json`` starts from the Simplified label (its layers: core,
rims, shadow, gradient rows), takes its own ``clear`` box when the English needs more room than
the one character the Simplified text changed, and one ``mask`` glyph per word:
Chakra Petch Bold (``banner``, OFL) rendered at the cap height and squeezed to ``maxw``, or a
pixel face (``pixel12`` MuzaiPixel, ``pixel8`` Fusion Pixel 8 px). The file-level steps
(``unshare``, ``slot_repoints``) run as in the Simplified generator; 424's 撃破!! tile copies come
from the English 426.bin (build/en/obj_text.py).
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

import generate_sprite_labels as GS  # noqa: E402
import obj_text as OT  # noqa: E402
from utils.obj_bank import ObjBank  # noqa: E402

EN_DOC = REPO / "data" / "en" / "sprite_labels.json"


def _glyph(word: dict, fonts: dict) -> dict:
    font = word.get("font", "banner")
    pixel = font in ("pixel12", "pixel8")
    mask = OT.word_mask(word["en"], fonts[font], int(word["cap"]), int(word.get("maxw", 999)),
                        threshold=float(word.get("threshold", 0.45)),
                        embolden=float(word.get("embolden", 0.0)), pixel=pixel,
                        bold=word.get("bold", False), space=word.get("space"))
    w, h = max(len(r) for r in mask), len(mask)
    x, y = word.get("x"), word.get("y")
    if "box" in word:       # centred (or aligned) in a box, sprite coordinates
        x0, y0, x1, y1 = word["box"]
        if w > x1 - x0 or h > y1 - y0:
            raise ValueError(f"{word['en']!r}: {w}x{h} does not fit {word['box']}")
        x = {"left": x0, "right": x1 - w}.get(word.get("align"), x0 + (x1 - x0 - w) // 2)
        y = y0 + (y1 - y0 - h) // 2 + int(word.get("dy", 0))
    return {"ch": word["en"], "source": "mask", "mask": mask, "x": int(x), "y": int(y),
            "bold": int(word.get("widen", 0))}


def build(jrom, fonts: dict[str, str], en426: bytes) -> tuple[dict[str, bytes], dict]:
    zh = json.loads((REPO / "data" / "zh" / "sprite_labels.json").read_text(encoding="utf-8"))
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    out, report = {}, {}
    for name, en in doc["files"].items():
        entry = zh["files"][name]
        jp = bytes(jrom.getFileByName(name))
        bank = ObjBank(jp)
        tiles = bytearray(jp)
        GS.APPENDED_FROM = (len(jp) - bank.gfx_off + 31) // 32
        if entry.get("unshare"):
            GS.unshare(name, tiles, en.get("unshare", entry["unshare"]))
            bank = ObjBank(bytes(tiles))
        for sp in entry.get("slot_repoints", []):
            at = GS.slot_token_at(bank, sp["anim"], sp["cell"], sp["slot"])
            if struct.unpack_from("<H", tiles, at)[0] != sp["from"]:
                raise ValueError(f"{name}: slot {sp['slot']} is not tile {sp['from']}")
            to = (len(tiles) - bank.gfx_off) // 32
            tiles += bytes(32)
            struct.pack_into("<H", tiles, at, to)
            src, dst = bank.gfx_off + sp["from"] * 32, bank.gfx_off + to * 32
            tiles[dst:dst + 32] = tiles[src:src + 32]
        if entry.get("slot_repoints"):
            bank = ObjBank(bytes(tiles))
        usage = GS.tile_usage(bank, bytes(tiles))
        for cp in entry.get("tile_copies", []):     # 424's 撃破!! = 426's tiles: the English 426
            if cp["from"] != "426.bin":
                raise ValueError(f"{name}: tile copy from {cp['from']}")
            sbank = ObjBank(en426)
            at = bank.gfx_off + cp["dst"] * 32
            tiles[at:at + cp["n"] * 32] = en426[sbank.gfx_off + cp["src"] * 32:][:cp["n"] * 32]
        written: dict = {}
        drawn = []
        for spec in en["labels"]:
            label = copy.deepcopy(entry["labels"][spec["from"]]) if "from" in spec else {}
            label.update({k: v for k, v in spec.items() if k not in ("from", "words")})
            label.pop("art", None)      # the finished Simplified pixels (44f)
            label["glyphs"] = [_glyph(w, fonts) for w in spec["words"]]
            label["zh"] = " ".join(w["en"] for w in spec["words"])
            info = GS.paint_label(bank, tiles, label, None, b"", {}, written, usage)
            drawn.append([label["zh"], label["anim"], label["cell"], info["lost"]])
        data = bytes(tiles)
        for target in [name] + entry.get("also", []):
            if bytes(jrom.getFileByName(target)) != jp:
                raise ValueError(f"{target}: not byte-identical to {name}")
            out[target] = data
        report[name] = {"labels": drawn, "size": len(data)}
    return out, report

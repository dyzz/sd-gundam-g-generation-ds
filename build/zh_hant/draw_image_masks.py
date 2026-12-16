#!/usr/bin/env python3
"""Write the drawings of data/zh-hant/_drawings/image_text.json that come from fonts.

The Traditional image text (utils/edition.py) is drawn from three sources:

* the clone's final 12x12 atlas, at build time (nothing to prepare);
* Fusion Pixel 8px (OFL-1.1) masks of the small labels: damage pop-up 爆擊!!, the status markers
  B塗層 / 雷爾姆·D / ABC披風 (476 and 488): the Simplified mask with the changed characters replaced;
* Noto Sans CJK SC (OFL-1.1) for the banner glyphs 我 / 擊 and the bold italic titles, with the
  Simplified spec's own parameters (size, weight, slant). The result is committed as masks and
  coverage maps, so a build needs no font file. The committed ones were made with version 1.004
  (the Simplified drawings use 2.004).

Taiwan and Hong Kong use the same words here; a word that differs stops this script.

    python build/zh_hant/draw_image_masks.py --jp jp.nds --noto NotoSansCJKsc-Regular.otf \
        --fusion8 fusion-pixel-8px-proportional-zh_hans.ttf
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_italic_titles as GI  # noqa: E402
import generate_obj_labels as GO  # noqa: E402
import generate_pack_labels as PL  # noqa: E402
from utils import map_command_menu as M  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils import zh_hant as Z  # noqa: E402
from utils.edition import DRAWINGS  # noqa: E402
from utils.rom import load_rom  # noqa: E402

# small labels: JP text -> the (column, character) changes against the Simplified mask
SMALL = {"クリティカル!!": ((0, "爆"), (8, "擊")), "Bコート": ((5, "塗"), (13, "層")),
         "レルム・D": ((8, "爾"),), "ABCマント": ((23, "風"),)}


def fusion8(ch: str, font: Path) -> list[str]:
    """The 7x7 bitmap of a hanzi."""
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("1", (12, 12))
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    draw.text((1, 1), ch, font=ImageFont.truetype(str(font), 8), fill=1)
    x0, y0, x1, y1 = image.getbbox()
    if (x1 - x0, y1 - y0) != (7, 7):
        raise SystemExit(f"{ch}: {x1 - x0}x{y1 - y0}, not 7x7")
    return ["".join("#" if image.getpixel((x, y)) else "." for x in range(x0, x1)) for y in range(y0, y1)]


def small(entry: dict, mask: list[str], font: Path) -> list[str]:
    rows = [list(r) for r in mask]
    for at, ch in SMALL[entry["jp"]]:
        for row, new in zip(rows, fusion8(ch, font)):
            row[at:at + 7] = new
    return ["".join(r) for r in rows]


def title_rows(name: str, entry: dict, title: dict, jp: bytes) -> int:
    """Height of the JP title, as generate_italic_titles.paint_title measures it."""
    pack = entry.get("pack")
    if pack:
        canvas = M.load(jp, PL.source_contract(jp, pack["first_part"], pack["last_part"]))[2][pack["part"]]
    else:
        canvas = SG.decode_index_canvas(jp)[0]
    ys = [y for g in GI.components(canvas, title["box"], int(title["bg"])) for _, y in g]
    return max(ys) - min(ys) + 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--noto", required=True, type=Path, help="NotoSansCJKsc-Regular.otf")
    ap.add_argument("--fusion8", required=True, type=Path, help="fusion-pixel-8px-proportional-zh_hans.ttf")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))

    simp, hant = {}, {}
    for spec in ("obj_labels", "sprite_labels", "italic_titles", "pack_menu_labels"):
        rel = Path(f"{spec}.json")
        simp[spec] = json.loads((REPO / "data/zh" / rel).read_text(encoding="utf-8"))
        hant[spec] = Z.traditional_doc(rel)
        words = [{e["key"]: e["text"] for e in json.loads(
            (REPO / "data" / d / rel).read_text(encoding="utf-8"))["entries"]} for d in ("zh-hant", "zh-hant-hk")]
        if words[0] != words[1]:
            raise SystemExit(f"{rel}: Taiwan and Hong Kong words differ")
    doc = json.loads(DRAWINGS.read_text(encoding="utf-8"))

    for name, own in doc["obj_labels"].items():
        entry = hant["obj_labels"]["files"][name]
        for o, g, s in zip(own, entry.get("glyphs") or entry["labels"],
                           simp["obj_labels"]["files"][name].get("glyphs") or
                           simp["obj_labels"]["files"][name]["labels"]):
            if o.get("keep_jp"):
                continue
            if g["jp"] in SMALL:
                o["mask"] = small(g, s["mask"], args.fusion8)
            elif {**g, **o}.get("source", "noto") != "atlas" and "core" in o:
                x0, y0, x1, y1 = o["core"]
                # 擊 has twice the strokes of 击: drawn without extra weight, or it closes up
                weight = {"embolden": 0.01, "threshold": 0.5} if g["zh"] == "擊" else {}
                rows = GO.noto_mask(g["zh"], x1 - x0, y1 - y0, args.noto, {**g, **weight})
                o.update(source="mask", mask=["".join("#" if v else "." for v in r) for r in rows])
    # 先制攻擊: the doubled atlas cell of 擊 fills its box to the edge; a slanted Noto glyph of the
    # JP glyph's size and weight instead
    rows = GO.noto_mask("擊", 22, 25, args.noto, {"embolden": 0, "threshold": 0.45, "shear": 0.12})
    doc["sprite_labels"]["44f.bin"] = [{"jp": "撃", "glyphs": [{
        "source": "mask", "x": 22, "y": -12, "mask": ["".join("#" if v else "." for v in r) for r in rows]}]}]
    for o, lab in zip(doc["pack_menu_labels"]["488.bin"], simp["pack_menu_labels"]["files"]["488.bin"]["labels"]):
        if lab["jp"] in SMALL:
            o["draw"] = [dict(lab["draw"][0], mask=small(lab, lab["draw"][0]["mask"], args.fusion8))]

    cfg = hant["italic_titles"]["font"]
    # the Simplified edition keeps the 条 of 勝利条件 / 敗北条件; here it becomes 條. The cell on
    # its upper left is a plain tile that other cells show too: ``drop`` leaves the first two pixels
    # of its second row out, which keeps 條 out of it. 勝 and 敗 are already the Traditional forms.
    extra = {"4a5.bin": [{"extra": True, "jp": "条", "zh": "條", "box": [49, y, 70, y + 18], "bg": 1,
                          "render": "條", "font": {"embolden": 4}, "dx": 0, "drop": 2} for y in (29, 109)]}
    doc["italic_titles"] = {}
    for name, entry in hant["italic_titles"]["files"].items():
        if name in doc["same"]:
            continue
        jp = bytes(rom.files[rom.filenames.idOf(name)])
        own = doc["italic_titles"][name] = []
        for title in entry["titles"] + extra.get(name, []):
            if name == "4a5.bin" and "extra" not in title:
                own.append({"jp": title["jp"], "keep_jp": True})
                continue
            rows = title_rows(name, entry, title, jp)
            cov = GI.coverage(title["render"], rows, args.noto, dict(cfg, **title.get("font", {})))
            cov = ["".join(f"{round(v * 15):x}" for v in r) for r in cov]
            if "extra" in title:
                n = title["drop"]
                at = next(x for x, c in enumerate(cov[1]) if int(c, 16) > 2)
                cov[1] = cov[1][:at] + "0" * n + cov[1][at + n:]
            own.append({**(title if "extra" in title else {"jp": title["jp"]}),
                        "coverage": cov})
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    DRAWINGS.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {DRAWINGS.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

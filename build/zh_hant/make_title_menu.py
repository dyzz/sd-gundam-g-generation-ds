#!/usr/bin/env python3
"""Redraw the title / bonus menu buttons (42d.bin) in Traditional.

The Simplified build ships 42d as a pixel table with no generator (data/zh/files/graphics/42d.json).
This script runs inside the Traditional clone once its atlas is final (build_rom.py pass 2). It
starts from the JP art, rebuilds the orange face under the JP words and draws every Chinese word
from the clone's own 12 px atlas, all with build/en/title_menu.draw: the frame stays the JP one
(the Simplified table lost 40 px of the top edge of 开始 / 继续) and the words are centred as the JP
ones are. Colours are the Simplified ones: fill 14, a 1 px ring of 1. EV and START keep the JP
raster, read from the Simplified drawing; BGM and SE are not touched. The tile copies the new words
need make the file longer (``append_hex``). The whole difference replaces the clone's 42d.json.

    python build/zh_hant/make_title_menu.py --jp jp.nds
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))
sys.path.insert(0, str(REPO / "build" / "en"))

import ndspy.rom  # noqa: E402

import generate_icon_glyphs as icons  # noqa: E402
import title_menu as TM  # noqa: E402
from utils import static_graphics as SG  # noqa: E402
from utils import text_codec as T  # noqa: E402
from utils.obj_bank import ObjBank  # noqa: E402

DOC = REPO / "data" / "zh" / "files" / "graphics" / "42d.json"
FILL, TOP, HEIGHT = 14, 4, 11                 # the Simplified fill; the ink rows of EV and START
# first animation of the button (4 states each; 44 is the single press-START bar) -> the word: a
# string is drawn from the atlas, 12 px a character; (x0, x1) are columns of the Simplified
# drawing (EV, START, the narrow !); an integer is a gap
WORDS = {0: ["開始"], 4: ["繼續"], 8: ["附加"], 12: ["普通模式"], 16: ["特殊模式"], 20: ["資料"],
         24: ["聲音"], 28: ["角色"], 32: ["機體"], 45: [(35, 54), "回顧"], 49: ["返回"],
         44: ["按", 2, (71, 112), 1, "鍵", (125, 126)]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    args = ap.parse_args()
    rom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    jp = bytes(rom.getFileByName("42d.bin"))
    table = json.loads(DOC.read_text(encoding="utf-8"))
    simp = bytearray(jp)
    for reg in table["regions"]:
        o = int(reg["offset"], 16)
        simp[o:o + reg["size"]] = bytes.fromhex(reg["zh_hex"])
    bank = ObjBank(bytes(simp))
    atlas = (REPO / "data" / "font" / "atlas12.bin").read_bytes()
    cm = T.Charmap(REPO / "data" / "charmap.json")

    def word_rows(lab: dict) -> list[list[int]]:
        ai = lab["anims"][0]
        cell = bank.anims[ai][0]
        image = bank.compose(cell, bank.cell_box(cell), bytes(simp))[0]
        rows = [[] for _ in range(HEIGHT)]
        for part in WORDS[ai]:
            if isinstance(part, int):
                cols = [[0] * part] * HEIGHT
            elif isinstance(part, tuple):
                cols = [[int(v in (FILL, 15)) for v in image[TOP + y][part[0]:part[1]]]
                        for y in range(HEIGHT)]
            else:
                cells = [SG.atlas_cell(atlas, cm.slot_of(c)) for c in part]
                if any(v == 1 for c in cells for r in c[HEIGHT:] for v in r):
                    raise SystemExit(f"{part}: a glyph is taller than {HEIGHT} px")
                cols = [[int(v == 1) for c in cells for v in c[y]] for y in range(HEIGHT)]
            for r, c in zip(rows, cols):
                r.extend(c)
        while not any(r[-1] for r in rows):
            rows = [r[:-1] for r in rows]
        return rows

    doc = json.loads(TM.EN_DOC.read_text(encoding="utf-8"))
    if {lab["anims"][0] for lab in doc["labels"]} != set(WORDS):
        raise SystemExit("data/en/title_menu.json lists other buttons than WORDS")
    files, report = TM.draw(rom, doc, word_rows, FILL)
    out = files["42d.bin"]
    table["what"] = "Title and bonus menu buttons in Traditional (build/zh_hant/make_title_menu.py)."
    table.pop("_note", None)
    table["regions"] = icons._regions(jp, out[:len(jp)])
    table.pop("append_hex", None)
    if len(out) > len(jp):
        table["append_hex"] = out[len(jp):].hex()
    DOC.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{DOC.relative_to(REPO)}: {len(report['labels'])} words, {report['tiles_added']} tile "
          f"copies, {len(out)} bytes (JP {len(jp)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

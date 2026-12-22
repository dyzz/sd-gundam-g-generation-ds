"""The speaker plate of story dialogue and battle quotes in the 12x12 dialogue font (2026-12-17, quotes 2026-12-22).

Pilot names are one string each in the renderB table (8 px cells, utils/renderb_names.py), read by
every name field of the game.  On that plate they are drawn in the dialogue
font: data/patches/qol/nameplate.c looks every renderB cell of the name up in the table built here
and draws the atlas cell.  The table is ``{u16 renderB cell, u16 atlas cell}`` pairs in ascending
order, closed by a zero pair, at ``L.PLATE_MAP_RAM`` in pool A above the UI string bank.

Every character of a translated pilot name is therefore a renderA character too
(build/relayout_renderA.py counts the names as a mode1 use).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from utils import renderb_names as RN
from utils import text_codec as tc
from utils.extract import layout as L

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PLATE_PX = 14 * 8
MAX_CODES = 10                      # Text_SetString(.., 10)
DOT, DOT_CELL = "·", 0xDB           # narrowed to 8 px in a name of more than 9 characters


def names(data_dir: Path | str = DATA_DIR) -> list[str]:
    """Every distinct translated pilot name."""
    chars = json.loads((Path(data_dir) / "zh/characters.json").read_text(encoding="utf-8"))["characters"]
    return sorted({c["zh"] for c in chars if "ptr" in c and c.get("zh")})


def slots(raw: bytes) -> list[int]:
    """The glyph cells of a name without control codes or macros."""
    out = []
    for _off, tok, n in tc.iter_tokens(raw):
        if n == 2 and tok >= 0xF000:
            raise ValueError(f"pilot name {raw.hex()}: dictionary macro")
        out.append(tok if n == 1 else tok - 0xE000 + 224)
    return out


def width(name: str) -> int:
    """Pixels of the name on the plate (nameplate.c Plate_CommitName)."""
    dot = 8 if len(name) > PLATE_PX // 12 else 12
    return sum(dot if c == DOT else 12 for c in name)


def atlas_cell(ch: str, cm: tc.Charmap) -> int:
    """The cell dialogue prose draws: a hanzi from its registered cell (never the JP one-byte cell of
    the same character), a mark, letter or digit as the stage encoder writes it."""
    if "\u4e00" <= ch <= "\u9fff":
        return cm.stage_zh[ch]
    return slots(tc.encode(ch, cm, surface="stage"))[0]


def table(data_dir: Path | str = DATA_DIR) -> dict[int, int]:
    """{renderB cell: atlas cell} over every translated pilot name."""
    data_dir = Path(data_dir)
    cm = tc.Charmap(data_dir / "charmap.json")
    out: dict[int, int] = {}
    for name in names(data_dir):
        src = slots(RN.encode(name, data_dir))
        dst = [atlas_cell(ch, cm) for ch in name]
        if len(src) != len(name):
            raise ValueError(f"pilot name {name!r}: not one cell per character")
        if len(name) > MAX_CODES or width(name) > PLATE_PX:
            raise ValueError(f"pilot name {name!r}: {width(name)} px, the plate holds {PLATE_PX}")
        if DOT in name and src[name.index(DOT)] != DOT_CELL:
            raise ValueError(f"pilot name {name!r}: the dot is not renderB cell {DOT_CELL:#x} (nameplate.c DOT)")
        for a, b in zip(src, dst):
            if not a or out.setdefault(a, b) != b:
                raise ValueError(f"pilot name {name!r}: renderB cell {a} has two atlas cells")
    return out


def build(data_dir: Path | str = DATA_DIR) -> bytes:
    raw = b"".join(struct.pack("<HH", a, b) for a, b in sorted(table(data_dir).items())) + bytes(4)
    if len(raw) > L.PLATE_MAP_END - L.PLATE_MAP_RAM:
        raise ValueError(f"speaker plate table: {len(raw)} B do not fit")
    return raw

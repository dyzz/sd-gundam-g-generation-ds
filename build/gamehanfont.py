#!/usr/bin/env python3
"""GameHanFont 12px rasters for the 12x12 atlas (renderA).

Source of every Chinese atlas glyph: GameHanFont (kiler398/GameHanFont, OFL-1.1)
``glyphs/12px/fullwidth.txt`` -- blocks ``[U+XXXX c]`` followed by 12 rows of
12 ``.``/``#``.  Its hanzi are Fusion Pixel 12px (OFL-1.1) bitmaps; a hanzi the
GameHanFont set does not carry (traditional / Japanese forms such as 機 議, and
a few rare simplified characters) is rasterized from the Fusion Pixel 12px
zh_hans TTF, which yields the identical bitmap for every character the two
share (verified on all 3,755 GameHanFont hanzi).

GameHanFont hanzi occupy rows 1..11, columns 0..10; the atlas design box is
rows 0..10, columns 0..10 (row/column 11 carry the value-2 L-shadow), so each
glyph is lifted one row.  The shadow grammar is ``font_atlas.shadowed_cell``.
Only CJK ideographs are taken from the font: kana, Latin, digits and
punctuation keep their original-game cells.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils.font_atlas import shadowed_cell  # noqa: E402

GHF_COMMIT = "8704b7ad9319b99cadac2a86b14c972f25154f11"
SOURCE_GHF = "GameHanFont"
SOURCE_FUSION = "Fusion Pixel 12px"
_BLOCK = re.compile(r"\[U\+([0-9A-F]+) (.)\]\n((?:[.#]{12}\n){12})")


def is_hanzi(char: str) -> bool:
    return len(char) == 1 and (0x4E00 <= ord(char) <= 0x9FFF or 0x3400 <= ord(char) <= 0x4DBF)


class GameHanFont:
    def __init__(self, ghf_txt: Path | None, fusion_ttf: Path | None = None):
        """``ghf_txt`` None: every hanzi comes from the Fusion Pixel TTF (the same bitmaps)"""
        self.rows: dict[str, list[str]] = {}
        for m in _BLOCK.finditer(Path(ghf_txt).read_text(encoding="utf-8") if ghf_txt else ""):
            char = m.group(2)
            if int(m.group(1), 16) != ord(char):
                raise ValueError(f"GameHanFont block label mismatch at {m.group(0)[:12]!r}")
            self.rows[char] = m.group(3).split()
        if ghf_txt and sum(is_hanzi(c) for c in self.rows) != 3755:
            raise ValueError("GameHanFont fullwidth.txt is not the 3,755-hanzi GB2312-1 set")
        self._fusion = None
        if fusion_ttf is not None:
            from PIL import ImageFont
            self._fusion = ImageFont.truetype(str(fusion_ttf), 12, layout_engine=ImageFont.Layout.BASIC)
            self._fusion_cmap = None
            try:
                from fontTools.ttLib import TTFont
                self._fusion_cmap = set(TTFont(str(fusion_ttf)).getBestCmap())
            except ImportError:
                pass

    def _fusion_rows(self, char: str, dy: int) -> list[str]:
        from PIL import Image, ImageDraw
        if self._fusion is None:
            raise ValueError(f"{char!r} is not in GameHanFont and no Fusion Pixel TTF was given")
        if self._fusion_cmap is not None and ord(char) not in self._fusion_cmap:
            raise ValueError(f"{char!r} is in neither GameHanFont nor Fusion Pixel 12px")
        image = Image.new("1", (12, 12), 0)
        draw = ImageDraw.Draw(image)
        draw.fontmode = "1"
        draw.text((0, dy), char, font=self._fusion, fill=1)
        return ["".join("#" if image.getpixel((x, y)) else "." for x in range(12))
                for y in range(12)]

    def source(self, char: str) -> str:
        """the set a hanzi belongs to: GameHanFont holds exactly the GB2312 level-1 hanzi"""
        try:
            level1 = 0xB0 <= char.encode("gb2312")[0] <= 0xD7
        except UnicodeEncodeError:
            level1 = False
        return SOURCE_GHF if level1 else SOURCE_FUSION

    def ink(self, char: str) -> list[str]:
        """12 rows of 12 '#'/'.' in the atlas design box (rows/cols 0..10)."""
        if not is_hanzi(char):
            raise ValueError(f"{char!r} is not a CJK ideograph")
        if char in self.rows:
            rows = self.rows[char]
            if "#" in rows[0]:
                raise ValueError(f"GameHanFont {char!r} has ink on row 0")
            rows = rows[1:] + ["." * 12]
        else:
            rows = self._fusion_rows(char, -3)
        if "#" in rows[11] or any(r[11] == "#" for r in rows):
            raise ValueError(f"{char!r} reaches the shadow-reserved row/column 11")
        if not any("#" in r for r in rows):
            raise ValueError(f"{char!r} rasterized blank")
        return rows

    def cell(self, char: str) -> bytes:
        return shadowed_cell(self.ink(char))

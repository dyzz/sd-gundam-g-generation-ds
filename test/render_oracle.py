#!/usr/bin/env python3
"""render_oracle.py — offline pixel oracle for the game's two text pipelines.

Renders any text byte stream EXACTLY as the game draws it, without an
emulator, so every line of translated text can be verified at scale:

  * renderA-direct surfaces ("stage"): every slot from the 12x12 CJK atlas
    (2bpp, value1=stroke, value2=shadow), 12px advance.
  * trampoline surfaces ("bank"): slot >= 2196 from the atlas; slot < 2196
    from the renderB 8x16 UI font inside arm9 (RAM 0x02133F14), 8px advance —
    the dispatch installed by the translation (docs/TEXT_SYSTEM.md §3).
    Atlas advance is slot-conditional (the cave's advance-select routine
    @0x11A362): every ZH-band Latin letter, digit and % + - ( ) draws a
    left-bearing duplicate cell and advances ink width + 2, everything else
    12px (utils/trampoline_latin.py, read by the cave from the ROM table).
  * 0xF0xx dictionary macros expand through the dictionary of the surface's
    font path (docs/TEXT_SYSTEM.md §2): renderA-direct ("stage", mode1) via
    DICT_TEXT 0x12D770, whose entries are renderA-encoded; trampoline ("bank",
    mode0) via DICT_SYS 0x1444B4, whose entries are renderB-encoded.

The oracle is validated against live-emulator captures by glyph-mask IoU
(test/test_render_oracle_parity.py); after that single trust anchor, offline
rendering is authoritative for coverage runs (see docs/TESTING_APPROACH.md).

Also provides the ALGORITHMIC style analysis used by static gates:
`line_style_report()` classifies every token as atlas-CJK / renderB-text /
structure, so mixed-font lines (the NT等级4 sunk-digit and 吉翁海無 garble
classes) are detected from bytes alone — no screenshots, no judgment.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from utils import font_atlas, text_codec as tc, trampoline_latin  # noqa: E402

ATLAS_PATH = REPO / "data" / "font" / "atlas12.bin"
RENDERB_RAM = 0x02133F14
PRIMARY_DICT = 0x1444B4          # DICT_SYS: mode0 / renderB-encoded entries
TEXT_DICT = 0x12D770             # DICT_TEXT: mode1 / renderA-encoded entries
TRAMPOLINE_SPLIT = 2196
# trampoline Latin: slot -> (cell shift, advance) (cave routine @0x11A362)
TRAMPOLINE_LATIN = trampoline_latin.layout()
TRAMPOLINE_SLOT_ADVANCE = {s: adv for s, (_, adv) in TRAMPOLINE_LATIN.items()}

STROKE, SHADOW = 1, 2


def _load_arm9(rom_path: Path) -> bytes:
    rom = Path(rom_path).read_bytes()
    off, _, _ram, size = struct.unpack_from("<IIII", rom, 0x20)
    return rom[off:off + size]


class Oracle:
    def __init__(self, rom_path: Path, atlas_path: Path = ATLAS_PATH):
        atlas_path = Path(atlas_path)
        if atlas_path.resolve() == ATLAS_PATH.resolve():
            self.atlas = font_atlas.load_effective_atlas(REPO / "data")
        else:
            self.atlas = atlas_path.read_bytes()
        self.arm9 = _load_arm9(rom_path)
        arm9_ram = 0x02000000
        self.renderb_off = RENDERB_RAM - arm9_ram
        self.expand_sys = tc.make_macro_expander(self.arm9, PRIMARY_DICT)
        self.expand_text = tc.make_macro_expander(self.arm9, TEXT_DICT)
        self.cm = tc.load_charmap()

    # -- glyph rasters ------------------------------------------------------
    def atlas_glyph(self, slot: int):
        """12x12 2bpp -> list of rows of 0/1/2 (0 empty, 1 stroke, 2 shadow)."""
        b = self.atlas[slot * 36:(slot + 1) * 36]
        rows = []
        for y in range(12):
            row = []
            for x in range(12):
                bit = y * 12 + x
                row.append((b[(bit * 2) // 8] >> ((bit * 2) % 8)) & 3)
            rows.append(row)
        return rows

    def renderb_glyph(self, slot: int):
        """8x16 2bpp (u16-LE rows) -> rows of 0/1/2."""
        off = self.renderb_off + slot * 32
        b = self.arm9[off:off + 32]
        rows = []
        for y in range(16):
            v = b[y * 2] | (b[y * 2 + 1] << 8)
            rows.append([(v >> (x * 2)) & 3 for x in range(8)])
        return rows

    def expand_for(self, surface: str):
        """Macro expander of the surface's font path: the trampoline (mode0)
        reads DICT_SYS, renderA-direct text (mode1) reads DICT_TEXT."""
        return self.expand_sys if surface == "bank" else self.expand_text

    # -- token walk (macro-expanding) ----------------------------------------
    def glyph_stream(self, data: bytes, surface: str, _depth: int = 0):
        """Yield (slot, font) per drawn glyph; font in {'A','B'}.  Controls and
        separators are skipped.  Macros recurse (depth-capped)."""
        i = 0
        while i < len(data):
            b = data[i]
            if b >= 0xF0 and i + 1 < len(data):
                idx = ((b << 8) | data[i + 1]) - 0xF000
                ent = self.expand_for(surface)(idx)
                if ent and _depth < 6:
                    yield from self.glyph_stream(ent, surface, _depth + 1)
                i += 2
                continue
            if b >= 0xE0 and i + 1 < len(data):
                slot = ((b << 8) | data[i + 1]) - 0xE000 + 224
                i += 2
            else:
                slot = b
                i += 1
                if slot < 0x02:          # 00 terminator/separator, 01 filler
                    continue
            if surface == "bank" and slot < TRAMPOLINE_SPLIT:
                yield slot, "B"
            else:
                yield slot, "A"

    # -- advance model (must mirror the 0x11A2A0 cave + its 0x11A362 ext) ------
    @staticmethod
    def glyph_advance(slot: int, font: str, surface: str) -> int:
        """Pen advance for one glyph.  renderB = 8; atlas = 12 except the
        slot-conditional narrow cells on trampoline ('bank') surfaces."""
        if font != "A":
            return 8
        if surface == "bank":
            return TRAMPOLINE_SLOT_ADVANCE.get(slot, 12)
        return 12

    # -- rasterize a line -----------------------------------------------------
    def render_line(self, data: bytes, surface: str, scale: int = 1):
        """Render to a PIL image (white stroke / dark shadow on green)."""
        from PIL import Image
        glyphs = list(self.glyph_stream(data, surface))
        H = 16
        W = max(1, sum(self.glyph_advance(s, f, surface) for s, f in glyphs))
        img = Image.new("RGB", (W, H), (0, 90, 0))
        px = img.load()
        x0 = 0
        for slot, font in glyphs:
            if font == "A":
                # advance is slot-conditional on trampoline surfaces; the cell
                # blit stays 12px wide (ink sits left of the advance by design),
                # so overlapping cell boxes composite ink-only.
                rows, w = self.atlas_glyph(slot), self.glyph_advance(slot, font, surface)
                if surface == "bank" and slot in TRAMPOLINE_LATIN:
                    rows = trampoline_latin.shift_rows(rows, TRAMPOLINE_LATIN[slot][0])
                # trampoline surfaces: the 0x11A2A0 cave draws atlas glyphs at
                # penY+3 so 12x12 ink (rows 0..11) bottom-aligns with renderB
                # ink (rows 2..14); stage keeps the plain anchor.
                yoff = 3 if surface == "bank" else 1
            else:
                rows, w = self.renderb_glyph(slot), 8
                yoff = 0                                  # 16px cell
            for y, row in enumerate(rows):
                for x, v in enumerate(row):
                    if x0 + x >= W:
                        continue
                    if v == STROKE:
                        px[x0 + x, yoff + y] = (255, 255, 255)
                    elif v == SHADOW and px[x0 + x, yoff + y] == (0, 90, 0):
                        px[x0 + x, yoff + y] = (24, 24, 24)
            x0 += w
        if scale > 1:
            img = img.resize((W * scale, H * scale), Image.NEAREST)
        return img

    # -- algorithmic style analysis -------------------------------------------
    def line_style_report(self, data: bytes, surface: str) -> dict:
        """Counts per style class for one line.  On bank surfaces a mixed
        line (atlas CJK + renderB TEXT glyph) is the misalignment/garble
        signature; renderB STRUCTURE bytes (JP-proven) do not count."""
        n_atlas = n_renderb_text = 0
        renderb_slots = []
        for slot, font in self.glyph_stream(data, surface):
            if font == "A":
                n_atlas += 1
            else:
                n_renderb_text += 1
                renderb_slots.append(slot)
        return {"atlas": n_atlas, "renderb": n_renderb_text,
                "renderb_slots": renderb_slots,
                "mixed": bool(n_atlas and n_renderb_text)}

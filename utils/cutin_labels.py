"""4af.bin: the effect plates of the ID-command cut-in (威力+20%, ダメージ軽減 ...).

``IDCmdCutin_BuildEffectLine`` (0x020263F4) puts a plate together from raw 4bpp tiles of this
file: the plate start (+0x00), one label by effect kind, then for the 32 px labels a sign, the
digits and a % / blank column, and the plate end (+0x40). A label is a 32x16 block (8 tiles, row
by row) followed by 8x16 columns (top tile, bottom tile):

* 32 px: 回復量 and the like, a number follows (kinds 2-7, 0xC, 0x11);
* 64 px: the whole plate (the rest);
* 72 px: 64 px and the label's own plate end (0x13, 0x1A). The code overwrites the last 8 px of
  0x13 with the common plate end, so no label may draw past x 63.

The words are fill 15 with a 1 px dark 1 outline on a plate that is the same in every label, so
the clean plate is read back from the JP labels themselves: at each pixel the value the labels
agree on where no letter or outline covers it. A new word is drawn on that plate in the same two
indices. Offsets, sizes and every other tile stay as they are.
"""
from __future__ import annotations

from collections import Counter

NAME = "4af.bin"
SIZE = 0x35C0
INK, EDGE = 15, 1
WORD_MAX_X = 63                                 # the first column a word's ink may not touch

# effect kind -> (offset, width); kind 6 also serves 0x21 and kind 2 serves 0x20
LABELS = {
    0x01: (0x0940, 64), 0x02: (0x34C0, 32), 0x03: (0x0B40, 32), 0x04: (0x0C40, 32),
    0x05: (0x0D40, 32), 0x06: (0x0E40, 32), 0x07: (0x0F40, 32), 0x0C: (0x1040, 32),
    0x0D: (0x1140, 64), 0x0E: (0x1340, 64), 0x0F: (0x1540, 64), 0x10: (0x1740, 64),
    0x11: (0x1940, 32), 0x12: (0x1A40, 64), 0x13: (0x3280, 72), 0x14: (0x1C40, 64),
    0x15: (0x1E40, 64), 0x16: (0x2040, 64), 0x17: (0x2240, 64), 0x18: (0x2440, 64),
    0x19: (0x2640, 64), 0x1A: (0x2840, 72), 0x1B: (0x2A80, 64), 0x1C: (0x2C80, 64),
    0x1D: (0x2E80, 64), 0x1F: (0x3080, 64),
}


def _at(offset: int, x: int, y: int) -> int:
    """byte of pixel (x, y) of the label at ``offset``"""
    tile = (y // 8) * 4 + x // 8 if x < 32 else 8 + (x - 32) // 8 * 2 + y // 8
    return offset + tile * 32 + (y % 8) * 4 + (x % 8) // 2


def read_label(data: bytes, kind: int) -> list[list[int]]:
    offset, width = LABELS[kind]
    return [[data[_at(offset, x, y)] >> (4 * (x & 1)) & 15 for x in range(width)] for y in range(16)]


def write_label(data: bytearray, kind: int, rows: list[list[int]]) -> None:
    offset, width = LABELS[kind]
    for y in range(16):
        for x in range(width):
            at, shift = _at(offset, x, y), 4 * (x & 1)
            data[at] = data[at] & ~(15 << shift) | rows[y][x] << shift


def clean_plate(jp: bytes) -> list[list[int]]:
    """The 72 px plate without a word (a 32 / 64 px label uses its left part)"""
    if len(jp) != SIZE or max(o + w * 8 for o, w in LABELS.values()) != SIZE:
        raise ValueError(f"{NAME}: not the JP file")
    labels = [read_label(jp, k) for k in LABELS]
    end = [[jp[0x40 + y * 4 + x // 2] >> (4 * (x & 1)) & 15 for x in range(8)] for y in range(16)]
    plate = []
    for y in range(16):
        row: list[int] = []
        for x in range(64):
            seen = Counter()
            for g in labels:
                if x < len(g[0]) and not any(
                        g[j][i] == INK for j in range(max(0, y - 1), min(16, y + 2))
                        for i in range(max(0, x - 1), min(len(g[0]), x + 2))):
                    seen[g[y][x]] += 1
            row.append(seen.most_common(1)[0][0] if seen else -1)
        for x, v in enumerate(row):             # covered in every label: inside a flat run
            if v < 0:
                row[x] = row[x - 1]
        plate.append(row + end[y])
    return plate


def draw(plate: list[list[int]], kind: int, mask: list[list[bool]], top: int,
         left: int | None = None) -> list[list[int]]:
    """The label of ``kind`` with the word ``mask``: in a 32 px label against the number that
    follows, else centred (``left`` places it by hand)"""
    width = LABELS[kind][1]
    rows = [r[:width] for r in plate]
    w = max(len(r) for r in mask)
    room = min(width, WORD_MAX_X)
    if left is None:
        left = 31 - w if width == 32 else 4 + (60 - w) // 2 if w <= 56 else (63 - w) // 2 + 1
    ink = {(left + x, top + y) for y, r in enumerate(mask) for x, v in enumerate(r) if v}
    if min(x for x, _ in ink) < 1 or max(x for x, _ in ink) >= room or \
            min(y for _, y in ink) < 1 or max(y for _, y in ink) > 14:
        raise ValueError(f"{NAME} kind {kind:#x}: the word ({w} px) leaves the plate")
    for x, y in ink:
        for j in (y - 1, y, y + 1):
            for i in (x - 1, x, x + 1):
                if 0 <= i < width and (i, j) not in ink:
                    rows[j][i] = EDGE
    for x, y in ink:
        rows[y][x] = INK
    return rows


def repaint(jp: bytes, words: dict[int, tuple[list[list[bool]], int]]) -> bytes:
    """The JP file with the labels of ``words`` ({kind: (mask, top row)}) redrawn"""
    plate = clean_plate(jp)
    out = bytearray(jp)
    for kind, (mask, top) in words.items():
        write_label(out, kind, draw(plate, kind, mask, top))
    return bytes(out)

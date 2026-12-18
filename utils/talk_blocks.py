"""Talk-block (narration) text: the blocks Talk_DrawBlock draws as one text sprite per row.

When event text flag 2 is on (14:5F), opcode 0x15 does not open the message window:
Talk_Open (0x0202BAxx) hands the block to Talk_DrawBlock (0x0202B66C; the battle copy
BtlTalk_DrawBlock 0x02065488 is the same code). Each row (00-terminated, the block ends 00 00)
is rendered into a 0x6C0-byte stack buffer: 27 tiles x 2 rows of 4bpp, i.e. 18 codes at 12 px.
A row of more codes writes past the buffer into the saved registers and the return address:
the game jumps to garbage (the stage 00 ending in English v2.0; issue #10, the 08A montage, in
the Simplified 1.1-1.5). Alignment mode 3 (14:8B) also copies the row into line[0x20], 32 bytes.

The game's limit is codes (12 px each), not bytes: the original Simplified fix (0a99a29, gate
caption_line_budget) measured 36 bytes = 18 two-byte glyphs. The English ROM sizes rows by
pixels instead (build/en/talk_block.py) and is gated by build/en/check_rom.py (en_talk_blocks).

Rows are placed 16 px apart from an origin the script sets per block for the Japanese row
widths, so a translation keeps the Japanese row count; the Chinese build moves the x of a
block the script centred to centre its own rows (utils/talk_origin.py).

The script calls every such block as a function of its own, `04 00 15 ... 00 00 01`
(reserve 0 locals, the block, return); dialogue is never framed this way. A runtime break on
Talk_DrawBlock over the stage 00 ending hit exactly its `04 00 15` blocks.
"""

from __future__ import annotations

import re

ROW_CODES = 18          # 0x6C0 / (2 rows x 32 B) = 27 tiles = 18 codes x 1.5 tiles
ROW_PX = 216            # 18 x 12 px
ALIGN3_ROW_BYTES = 32   # line[0x20] of the justified mode

_HEAD = re.compile(rb"\x04\x00\x15")


def block_offsets(data: bytes) -> list[int]:
    """offsets of the 0x15 opcode of every talk block in a stage file"""
    return [m.start() + 2 for m in _HEAD.finditer(data)]


def rows(data: bytes, off: int) -> list[bytes]:
    """the raw rows of the block whose 0x15 is at off (token-aware: a 2-byte code may hold 00)"""
    assert data[off] == 0x15
    out, cur, i = [], bytearray(), off + 1
    while i < len(data):
        b = data[i]
        if b == 0x00:
            out.append(bytes(cur))
            cur = bytearray()
            i += 1
            if i < len(data) and data[i] == 0x00:
                break
            continue
        if b >= 0xE0:
            cur += data[i:i + 2]
            i += 2
        else:
            cur.append(b)
            i += 1
    return [r for r in out if r]


def codes(row: bytes, expand, depth: int = 6) -> tuple[int, int]:
    """(codes, bytes) of a row as Text_ParseString sees it: macros (>= 0xF0) expanded"""
    n = nb = 0
    i = 0
    while i < len(row):
        b = row[i]
        if b >= 0xF0 and depth:
            sub = expand(((b & 0x0F) << 8) | row[i + 1]) or b""
            c, cb = codes(sub, expand, depth - 1)
            n, nb = n + c, nb + cb
            i += 2
        elif b >= 0xE0:
            n, nb = n + 1, nb + 2
            i += 2
        else:
            n, nb = n + 1, nb + 1
            i += 1
    return n, nb


def check_file(name: str, jp: bytes, built: bytes, expand) -> list[str]:
    """problems of one built stage file against its JP original"""
    jo, bo = block_offsets(jp), block_offsets(built)
    if len(jo) != len(bo):
        return [f"{name}: {len(bo)} talk blocks, JP has {len(jo)}"]
    bad = []
    for j, b in zip(jo, bo):
        jr, br = rows(jp, j), rows(built, b)
        if len(br) > len(jr):
            bad.append(f"{name} JP 0x{j:X}: {len(br)} rows, JP has {len(jr)}")
        for k, r in enumerate(br):
            n, _nb = codes(r, expand)
            if n > ROW_CODES:
                bad.append(f"{name} JP 0x{j:X} row {k + 1}: {n} codes, the buffer holds {ROW_CODES}")
    return bad


DICT_TEXT = 0x12D770    # the macro table Text_ParseString expands (arm9 offset)


def stage_names(rom) -> list[str]:
    """every stage script file of an ndspy ROM"""
    out = []

    def walk(folder, prefix=""):
        for f in folder.files:
            if f.startswith("_STG") and f.endswith(".bin"):
                out.append(prefix + f)
        for nm, sub in folder.folders:
            walk(sub, prefix + nm + "/")
    walk(rom.filenames)
    return out


def check_rom(jp_rom, rom) -> tuple[int, list[str]]:
    """(blocks checked, problems) of a Japanese-layout ROM (Simplified / Traditional) against JP"""
    from utils.text_codec import make_macro_expander
    expand = make_macro_expander(bytes(rom.arm9), DICT_TEXT)
    n, bad = 0, []
    for name in stage_names(jp_rom):
        jp, built = bytes(jp_rom.getFileByName(name)), rom.getFileByName(name)
        if built is None:
            bad.append(f"{name}: missing")
            continue
        n += len(block_offsets(jp))
        bad += check_file(name, jp, bytes(built), expand)
    return n, bad


if __name__ == "__main__":
    import sys
    from pathlib import Path
    import ndspy.rom
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    jp_rom = ndspy.rom.NintendoDSRom.fromFile(sys.argv[1])
    rc = 0
    for p in sys.argv[2:]:
        n, bad = check_rom(jp_rom, ndspy.rom.NintendoDSRom.fromFile(p))
        print(f"{p}: {n} talk blocks, {len(bad)} problems")
        for b in bad[:20]:
            print("   ", b)
        rc |= bool(bad)
    raise SystemExit(rc)

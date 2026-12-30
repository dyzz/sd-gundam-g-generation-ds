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

The staff credits of the endings (7 files, 32 blocks each) are talk blocks too, framed by a
call of their own opening routine, which turns the flag on and sets alignment 2:

    04 00  06 <y>  06 <n>  13 <open>  00 02  15 ... 00 00  06 <frames>  13 <close>  00 01  01

``open`` starts `04 02 06 22 00 13`; it puts the block at x = 128 - 6n, n = the codes of its
longest row (`credit_width_at`). Only the one 0x15 after the call is closed again: a second one
stays on the screen (English v2.0-v2.2 split the credits into pages, 2026-12-30).
"""

from __future__ import annotations

import re
import struct

STAGE_RAM = 0x0232C800  # where a stage file is loaded
ROW_CODES = 18          # 0x6C0 / (2 rows x 32 B) = 27 tiles = 18 codes x 1.5 tiles
TEXT_CODES = 32         # Text_ParseString: TextWork.codes[0x21], a code each and the end
ROW_PX = 216            # 18 x 12 px
ALIGN3_ROW_BYTES = 32   # line[0x20] of the justified mode

_HEAD = re.compile(rb"\x04\x00\x15")
_CREDIT = re.compile(rb"\x06..\x06..\x13(....)\x00\x02\x15", re.S)
_CREDIT_OPEN = bytes.fromhex("040206220013")


def block_offsets(data: bytes) -> list[int]:
    """offsets of the 0x15 opcode of every talk block in a stage file"""
    return sorted([m.start() + 2 for m in _HEAD.finditer(data)] + credit_offsets(data))


def credit_offsets(data: bytes) -> list[int]:
    """offsets of the 0x15 opcode of every staff credits block in a stage file"""
    out = []
    for m in _CREDIT.finditer(data):
        callee = struct.unpack("<I", m.group(1))[0] - STAGE_RAM
        if 0 <= callee < len(data) and data[callee:callee + len(_CREDIT_OPEN)] == _CREDIT_OPEN:
            out.append(m.end() - 1)
    return out


def credit_width_at(off: int) -> int:
    """where the u16 row width (in 12 px codes) of the credits block at off stands"""
    return off - 9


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
    for j, b in zip(credit_offsets(jp), credit_offsets(built)):
        width = max((codes(r, expand)[0] for r in rows(built, b)), default=0)
        given = struct.unpack_from("<H", built, credit_width_at(b))[0]
        if given != width and rows(built, b) != rows(jp, j):       # most of _STG98's stay Japanese
            bad.append(f"{name} JP 0x{j:X}: credits {width} codes wide, centred as {given}")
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

"""Talk-block (narration) origins: the x a script gives a block for its Japanese row width.

A narration block (utils/talk_blocks.py) is a script function of its own, called right after
the script sets the block's origin:

    06 <y>  06 <x>  13 <set_origin>  00 02   13 <block function>  00 00
    ... 06 <x>      13 <centre>      00 02   13 <block function>  00 00

``set_origin`` is `04 02 05 fe ff 05 ff ff 14 5c 01` (native 14:5C, Face_SetGroupOffset: the
sprite rows start at x); ``centre`` is the wrapper `04 02 06 08 00 05 ff ff 08 ...` that adds 8
to x (and a row offset to y) before it calls set_origin.  Each stage file carries its own copy
of both; the EV replays use the arm9 copies.

The Japanese scripts centre a block by hand: x (+ 8 for the wrapper) = 128 - 6 * codes of the
longest row, at 12 px a code.  A translated row has another length, so the same x leaves the
block off centre (user report 2026-12-18, EV06).  The build moves x by half the width change,
which keeps whatever the Japanese x was centred on, and keeps the block on the screen.  A block
the Japanese script did not centre on the screen (speech beside a face) keeps its x.
"""

from __future__ import annotations

import re
import struct

from . import talk_blocks as TB

SCREEN_PX = 256
CODE_PX = 12
#: a Japanese x counts as centred when it is this close to 128 - 6 * codes (the scripts are
#: hand-written: 一年戦争以来…… sits 6 px left of the exact centre)
CENTRE_SLACK = 8

SET_ORIGIN = bytes.fromhex("040205feff05ffff145c01")
CENTRE_HEAD = bytes.fromhex("0402060800" "05ffff08")
_PUSH, _CALL = 0x06, 0x13


def row_codes(block: bytes, off: int, expand) -> int:
    """codes of the longest row of the block whose 0x15 is at off"""
    return max((TB.codes(row, expand)[0] for row in TB.rows(block, off)), default=0)


def sites(data: bytes, base: int) -> list[tuple[int, int, int, int]]:
    """(operand offset, x, bias, block offset) of every talk block of script image ``data``
    (loaded at ``base``) whose origin the script sets right before it calls the block:
    the operand is the two bytes of `06 <x>`, bias the 8 px the wrapper adds."""
    out = []
    for m in re.finditer(rb"\x13(....)\x00\x00", data, re.S):
        block = struct.unpack("<I", m.group(1))[0] - base
        p = m.start()
        if not (0 <= block < len(data) - 3 and data[block:block + 3] == b"\x04\x00\x15"):
            continue
        if not (p >= 10 and data[p - 7] == _CALL and data[p - 2:p] == b"\x00\x02"
                and data[p - 10] == _PUSH):
            continue
        callee = struct.unpack_from("<I", data, p - 6)[0] - base
        if not 0 <= callee < len(data):
            continue
        if data[callee:callee + len(SET_ORIGIN)] == SET_ORIGIN:
            bias = 0
        elif data[callee:callee + len(CENTRE_HEAD)] == CENTRE_HEAD:
            bias = 8
        else:
            continue
        out.append((p - 9, struct.unpack_from("<h", data, p - 9)[0], bias, block + 2))
    return out


def moved_x(x: int, bias: int, jp_codes: int, new_codes: int) -> int:
    """the x of a block whose longest row went from jp_codes to new_codes"""
    if jp_codes == new_codes or not new_codes:
        return x
    if abs(x + bias - (SCREEN_PX // 2 - CODE_PX // 2 * jp_codes)) > CENTRE_SLACK:
        return x
    new = SCREEN_PX // 2 - CODE_PX // 2 * new_codes - bias     # centred, the script's slack dropped
    hi = SCREEN_PX - CODE_PX * new_codes - bias
    return max(-bias, min(new, hi)) if hi >= -bias else -bias

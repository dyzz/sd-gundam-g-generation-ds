"""Where the line sits in a Simplified stage edit that also holds script commands.

A data/zh stage edit is usually one dialogue block (0x15, text, 00 00), but some records are mixed
blocks: live commands first, the line after them. These helpers find the line; the English importer
(build/en/import_recomp.py) and the master report (build/import_master.py) share them.
"""
from __future__ import annotations

STAGE_RAM_BASE, STAGE_SPAN = 0x0232C800, 0x40000


def text_at(raw: bytes, off: int) -> int | None | str:
    """the JP offset of the line in a mixed block, else None. 55 Simplified records start at a
    0x15 that is an operand byte (``06 15 02``): script commands follow, with pointer operands
    ``13 <u32 into the stage buffer> xx``, and the real line is the 0x15 after the last of them,
    running to the block end (the recomp keys it there: all 52 it has agree). "none": the block
    is commands only (STG03_2 0xa6d0), there is no line to translate"""
    ptrs = [i for i in range(1, len(raw) - 5) if raw[i] == 0x13
            and STAGE_RAM_BASE <= int.from_bytes(raw[i + 1:i + 5], "little") < STAGE_RAM_BASE + STAGE_SPAN]
    if not ptrs:
        return None
    k = ptrs[-1] + 6
    while k < len(raw) and raw[k] != 0x15:
        k += 1
    return off + k if k < len(raw) else "none"


def script_line(jp: bytes, off: int, e: dict) -> int | None:
    """the JP offset of the line in a Simplified "script" edit that carries Simplified text, else
    None. 520 such edits are mixed blocks too: pointer commands ``13 <u32> xx yy`` (the first
    opcode may sit up to four bytes before the edit, its first bytes a separate 1-byte edit), then the line
    from the 0x15 after the last of them to the block end. Only an edit whose bytes before that
    0x15 are the JP bytes counts (the Simplified changed the line only)."""
    zh = bytes.fromhex(e["zh_hex"])
    if not any(b >= 0xE0 for b in zh) or e["jp_len"] < 6:
        return None
    n = e["jp_len"]
    ptrs = [i for i in range(-4, n - 5) if jp[off + i] == 0x13
            and STAGE_RAM_BASE <= int.from_bytes(jp[off + i + 1:off + i + 5], "little") < STAGE_RAM_BASE + STAGE_SPAN]
    if not ptrs:
        return None
    k = ptrs[-1] + 6
    while k < n and jp[off + k] != 0x15:
        k += 1
    if k >= n or zh[:k] != bytes(jp[off:off + k]) or not any(b >= 0xE0 for b in zh[k:]):
        return None
    return off + k


def zh_line(e: dict) -> tuple[int, int] | None:
    """[start, end) of the line in a Simplified "script" edit that rewrote JP commands into a
    line of its own (3 in STG98: subroutine calls became ``00 00 15 <line> 00 00``): the build
    keeps the Simplified bytes around it and replaces the line only"""
    zh = bytes.fromhex(e["zh_hex"])
    for i in range(len(zh) - 3):
        if zh[i] == 0x15 and (i == 0 or zh[i - 2:i] == b"\0\0") and zh[i + 1] >= 0xE0:
            k = i + 1
            while k + 1 < len(zh) and zh[k:k + 2] != b"\0\0":
                k += 2 if zh[k] >= 0xE0 else 1
            return (i, k + 2) if zh[k:k + 2] == b"\0\0" else None
    return None

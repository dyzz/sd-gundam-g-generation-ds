"""English talk blocks: Talk_DrawBlock sized by pixels instead of codes.

Talk_DrawBlock (0x0202B66C) and its battle copy BtlTalk_DrawBlock (0x02065488, the same code
0x39E1C later) draw a narration block one sprite row per text row. The JP sizes everything
from the row's code count n at 12 px a code: the glyph buffer (tw.w = (3n+1)/2 tiles in a
0x6C0-byte stack buffer: 27 tiles, 18 codes), the sprite (n codes wide) and the next row's
tiles. Alignment 1 / 2 pads a row by (max - n) x 12 / 6 px against the longest row in codes.
English cells advance 3..12 px, so a row of 216 px holds up to 32 codes: by codes it would
overrun the buffer (the stage 00 ending crashed) and be padded wrongly.

The patch keeps the JP's buffer, sprite and tile budget (at most 216 px = 18 x 12 px) and
measures in pixels with the advance tables of the English font (build_rom LITS: EN_LO, EN_N,
&tab2, &tab1):
* measure loop (align 1/2): the longest row in pixels, not codes (`row_max`);
* per row: pad = 0 / (max - w) / (max - w) / 2 for align 0 / 1 / 2, then
  n' = ceil((pad + w) / 12) codes sets tw.w, the sprite width and the tile advance; Text_SetString
  still draws all n codes (`row_place`). Align 3 (never set: 14:8B is only called with 0..2)
  keeps the JP code.
The build keeps every row <= 216 px and <= 32 codes (TextWork.codes[0x21]).
"""

from __future__ import annotations

import struct

RAM = 0x02000000
EV_HI = 0x0227D424                  # g_EventData + 0x60 (+0x16 = align)
DELTA = 0x02065488 - 0x0202B66C     # BtlTalk_DrawBlock
ROW_PX = 216

# (address, old bytes) in Talk_DrawBlock; + DELTA for the battle copy (BL operands differ)
MEASURE = 0x0202B6C8                 # ldrh r0,[r6,#0x38]; cmp r0,r7
MEASURE_OLD = "308fb842"
PLACE = 0x0202B71E                   # cmp r0,#0 ... b 0x0202B7F8 (align 0..2 path)
PLACE_END = 0x0202B76C               # the align >= 3 path starts here
SET_STRING = 0x02013C00              # Text_SetString
AFTER = 0x0202B7F8                   # TextWork_CommitMain(&tw) ...


def _b_cond(at: int, target: int, cond: int) -> int:
    off = target - (at + 4)
    assert -256 <= off < 256 and off % 2 == 0, (hex(at), hex(target))
    return 0xD000 | cond << 8 | ((off >> 1) & 0xFF)


def _b(at: int, target: int) -> int:
    off = target - (at + 4)
    assert -2048 <= off < 2048 and off % 2 == 0
    return 0xE000 | ((off >> 1) & 0x7FF)


def bl(at: int, target: int) -> bytes:
    off = target - (at + 4)
    assert -(1 << 22) <= off < (1 << 22) and off % 2 == 0
    return struct.pack("<HH", 0xF000 | ((off >> 12) & 0x7FF), 0xF800 | ((off >> 1) & 0x7FF))


class _Asm:
    """a tiny Thumb assembler for the caves: labels, pc-relative literals"""

    def __init__(self, base: int):
        self.base, self.h, self.fix, self.labels, self.lits = base, [], [], {}, []

    def here(self) -> int:
        return self.base + 2 * len(self.h)

    def label(self, name: str):
        self.labels[name] = self.here()

    def op(self, *hw: int):
        self.h.extend(hw)

    def bl(self, target):
        self.fix.append(("bl", len(self.h), target))
        self.h.extend((0, 0))

    def bc(self, cond: int, name: str):
        self.fix.append(("bc", len(self.h), (cond, name)))
        self.h.append(0)

    def b(self, name: str):
        self.fix.append(("b", len(self.h), name))
        self.h.append(0)

    def ldr(self, rd: int, value: int):
        self.fix.append(("ldr", len(self.h), (rd, value)))
        self.h.append(0)

    def assemble(self) -> bytes:
        if len(self.h) % 2:
            self.h.append(0x46C0)                      # nop: word-align the pool
        pool = self.base + 2 * len(self.h)
        values = []
        for kind, i, arg in self.fix:
            if kind == "ldr" and arg[1] not in values:
                values.append(arg[1])
        for kind, i, arg in self.fix:
            at = self.base + 2 * i
            if kind == "bl":
                t = self.labels[arg] if isinstance(arg, str) else arg
                self.h[i:i + 2] = struct.unpack("<HH", bl(at, t))
            elif kind == "bc":
                self.h[i] = _b_cond(at, self.labels[arg[1]], arg[0])
            elif kind == "b":
                self.h[i] = _b(at, self.labels[arg])
            else:
                rd, v = arg
                lit = pool + 4 * values.index(v)
                p = (at + 4) & ~3
                assert 0 <= lit - p < 1024 and (lit - p) % 4 == 0
                self.h[i] = 0x4800 | rd << 8 | (lit - p) // 4
        return struct.pack(f"<{len(self.h)}H", *self.h) + struct.pack(f"<{len(values)}I", *values)


EQ, NE, HS, LO, GE, LT, GT, LE = 0, 1, 2, 3, 10, 11, 12, 13


def caves(base: int, lits: tuple[int, int, int, int]) -> tuple[bytes, int, int]:
    """-> (code, row_max address, row_place address). lits = EN_LO, EN_N, &tab2, &tab1"""
    en_lo, en_n, tab2, tab1 = lits
    a = _Asm(base)
    # row_px: r0 = tw -> r0 = pen advance of tw->codes[0 .. tw->count); r1-r3 clobbered
    a.label("row_px")
    a.op(0xB570,                 # push {r4,r5,r6,lr}
         0x8B04,                 # ldrh r4,[r0,#0x18]   count
         0x1C05, 0x351A,         # adds r5,r0,#0; adds r5,#0x1a   codes
         0x2000)                 # movs r0,#0
    a.label("px_loop")
    a.op(0x2C00)                 # cmp r4,#0
    a.bc(EQ, "px_done")
    a.op(0x8829, 0x3502, 0x3C01, 0x220C,   # ldrh r1,[r5]; adds r5,#2; subs r4,#1; movs r2,#12
         0x29E0)                            # cmp r1,#0xe0
    a.bc(HS, "px_hi")
    a.ldr(3, tab1)
    a.op(0x5C5A)                 # ldrb r2,[r3,r1]
    a.b("px_add")
    a.label("px_hi")
    a.ldr(3, en_lo)
    a.op(0x1AC9)                 # subs r1,r1,r3
    a.ldr(3, en_n)
    a.op(0x4299)                 # cmp r1,r3
    a.bc(HS, "px_add")
    a.ldr(3, tab2)
    a.op(0x5C5A)                 # ldrb r2,[r3,r1]
    a.label("px_add")
    a.op(0x1880)                 # adds r0,r0,r2
    a.b("px_loop")
    a.label("px_done")
    a.op(0xBD70)                 # pop {r4,r5,r6,pc}

    # row_max (measure loop, replaces ldrh r0,[r6,#0x38]; cmp r0,r7): r6 = sp+0x34, tw = r6+0x20.
    # r0 = the row in pixels (align < 3) or codes (align >= 3); flags = cmp r0,r7
    a.label("row_max")
    a.op(0xB510)                 # push {r4,lr}
    a.ldr(1, EV_HI)
    a.op(0x7D89, 0x2903)         # ldrb r1,[r1,#0x16]; cmp r1,#3
    a.bc(HS, "max_codes")
    a.op(0x1C30, 0x3020)         # adds r0,r6,#0; adds r0,#0x20
    a.bl("row_px")
    a.b("max_cmp")
    a.label("max_codes")
    a.op(0x8F30)                 # ldrh r0,[r6,#0x38]
    a.label("max_cmp")
    a.op(0x42B8,                 # cmp r0,r7
         0xBD10)                 # pop {r4,pc}

    # row_place (align 0..2): in r0 = align, r5 = n, r7 = the longest row (px; align 0: unused).
    # out r1 = pad (px), r5 = n' (12 px units), tw.w = (3n' + 1) / 2. Caller's tw = its sp+0x54.
    a.label("row_place")
    a.op(0xB550,                 # push {r4,r6,lr}       (caller sp = sp + 12)
         0x1C06,                 # adds r6,r0,#0         align
         0xA818)                 # add r0,sp,#0x60       tw
    a.bl("row_px")               # r0 = w
    a.op(0x2100, 0x2E00)         # movs r1,#0; cmp r6,#0
    a.bc(EQ, "pl_clamp")
    a.op(0x1A39, 0x2E01)         # subs r1,r7,r0; cmp r6,#1
    a.bc(EQ, "pl_clamp")
    a.op(0x1049)                 # asrs r1,r1,#1
    a.label("pl_clamp")
    a.op(0x2900)                 # cmp r1,#0
    a.bc(GE, "pl_total")
    a.op(0x2100)                 # movs r1,#0
    a.label("pl_total")
    a.op(0x1842, 0x2AD8)         # adds r2,r0,r1; cmp r2,#216
    a.bc(LE, "pl_codes")
    a.op(0x22D8, 0x1A11, 0x2900)   # movs r2,#216; subs r1,r2,r0; cmp r1,#0
    a.bc(GE, "pl_codes")
    a.op(0x2100)                 # movs r1,#0
    a.label("pl_codes")
    a.op(0x320B)                 # adds r2,#11
    a.ldr(3, 5462)               # ceil(x / 12) = (x + 11) * 5462 >> 16 for x < 240
    a.op(0x435A, 0x0C12, 0x2A00)   # muls r2,r3; lsrs r2,r2,#16; cmp r2,#0
    a.bc(NE, "pl_max")
    a.op(0x2201)                 # movs r2,#1
    a.label("pl_max")
    a.op(0x2A12)                 # cmp r2,#18
    a.bc(LE, "pl_set")
    a.op(0x2212)                 # movs r2,#18
    a.label("pl_set")
    a.op(0x1C15,                 # adds r5,r2,#0
         0x2303, 0x435A, 0x3201, 0x0852,   # movs r3,#3; muls r2,r3; adds r2,#1; lsrs r2,r2,#1
         0xAB1A, 0x801A,         # add r3,sp,#0x68; strh r2,[r3]      tw.w (caller sp+0x5c)
         0xBD50)                 # pop {r4,r6,pc}
    code = a.assemble()
    return code, a.labels["row_max"], a.labels["row_place"]


def call_sites(row_max: int, row_place: int, delta: int = 0) -> list[tuple[int, int, bytes]]:
    """(address, old length, new bytes) for Talk_DrawBlock (delta 0) or its battle copy"""
    place = bytearray()
    at = PLACE + delta
    place += struct.pack("<H", 0x9500)                        # str r5,[sp]      count = n
    place += bl(at + 2, row_place)
    place += struct.pack("<3H", 0xA815, 0x2202, 0x1C23)      # add r0,sp,#0x54; movs r2,#2; adds r3,r4,#0
    place += bl(at + 12, SET_STRING)
    place += struct.pack("<H", _b(at + 16, AFTER + delta))
    while len(place) < PLACE_END - PLACE:
        place += b"\xc0\x46"
    return [(MEASURE + delta, 4, bl(MEASURE + delta, row_max)),
            (PLACE + delta, PLACE_END - PLACE, bytes(place))]


def ceil12(x: int) -> int:
    return (x + 11) * 5462 >> 16


assert all(ceil12(x) == -(-x // 12) for x in range(0, 229))

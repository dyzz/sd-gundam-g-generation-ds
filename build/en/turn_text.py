"""English turn counter: "Turn 5" in one string, with the label's own digits.

The JP draws the turn as two texts, the number and then ターン after it (5ターン): the sub screen's
stage overview (SubMode6, 0x0203A8C4 every frame and 0x0203AFCE in its init) copies 8x16 digits of
the number table beside it, the operation info page (OpInfo_DrawText, 0x020397D8) prints "D2".
With the label in English that read "5Turn": wrong order, no gap, and digits taller than the word.

The cave `turn_text` writes "Turn " + g_Turn (1 or 2 digits, g_Turn stops at 99) as two-byte
cells into its own buffer; both screens draw that string from a fixed left edge, so the word
does not move when the turn reaches 10.

The save list (SaveMenu_DrawCards 0x02085018) has ターン in the card frame's picture (c34.bin) and
prints "D2" left of it. image_text.json moves the English label left (`SAVE_BOX`), and the cave
`save_turn` draws the same digits after it; an empty slot's "--" moves along.
"""

from __future__ import annotations

import struct

from talk_block import _Asm, bl

G_TURN = 0x0227CC40
SET_STRING = 0x02013C00              # Text_SetString(tw, x, y, s, n)
DRAW_STRING = 0x02012EFC             # Text_DrawString(tw, x, y, s, n): 256x16 box, sub screen
SUB_DRAW_TURN = 0x0203A8C4           # SubMode6_DrawTurn
SUB_X, SUB_Y = 0xC8, 8               # the header's right end; JP: number 0xC8, label 0xD8
OP_X = 0xC0                          # OpInfo, box px 16..232; titles (<= 104 px from 0x58) end here
SUB_RIGHT, OP_RIGHT = 0x100, 0xE8    # right edges of the two boxes
SUB_TILES = (0x1F5, 0x209)           # the counter's tiles, up to the force table's
PREFIX = "Turn "

SAVE_BOX = (104, 48)                 # x, width of the "Turn" label's boxes in c34 (JP: 120, 32)
DRAW_BUFFERED = 0x020136A8           # Text_DrawStringBuffered(tw, x, y, s, n): main screen map

NOP = 0x46C0
# (address, end, the JP bytes they replace)
DRAW_AT, DRAW_END = 0x0203A8E8, 0x0203A90E
DRAW_OLD = "0223009300200190" "0a48c8210822daf7b9f9002c07d000200090201c02211a220123fff7c1fb"
INIT_AT, INIT_END = 0x0203AFD6, 0x0203AFFE
INIT_OLD = ("344906a84185032000900ba8d8210822314bd7f788ff002000902c48007802211a220123fff749f8")
OP_AT, OP_END = 0x020397D8, 0x020397FA
OP_OLD = "4c480078009001a8c02100224a4bdaf7fbf90320009001a8d0210022474bdaf703fa"

SAVE_AT, SAVE_END = 0x020852DC, 0x020852EE       # r1 = the card, r4 = its y, tw at sp + 0x44
SAVE_OLD = "887a009011a868212204120c4a4b8ef7abf9"
DASH_AT, DASH_OLD = 0x020850C6, "6821"           # the empty slot's "--": movs r1, #0x68


def cave(base: int, prefix: bytes, digits: list[bytes], save_x: int) -> tuple[bytes, int, int]:
    """-> (cave bytes, turn_text address, save_turn address). Layout: 10 two-byte digits, the string buffer, code.
    The buffer starts as the prefix, so only the digits are written."""
    assert len(digits) == 10 and all(len(d) == 2 for d in digits) and base % 4 == 0
    buf = base + 20
    data = b"".join(digits) + prefix + bytes(5)      # digits table, then "Turn " d d 0
    data += bytes(-len(data) % 4)
    a = _Asm(base + len(data))
    # turn_text: -> r0 = the string; r1-r3 clobbered
    a.op(0xB500)                                     # push {lr}
    a.ldr(3, G_TURN)
    a.op(0x781B)                                     # ldrb r3,[r3]
    a.bl("format")
    a.op(0xBD00)                                     # pop {pc}: Thumb callers only
    # save_turn: r0 = tw, r3 = the card's turn, r4 = y -> the digits alone at save_x
    a.label("save_turn")
    a.op(0xB501)                                     # push {r0,lr}
    a.bl("format")
    a.op(0x1C03, 0x3300 | len(prefix),               # adds r3,r0,#0; adds r3,#len(prefix)
         0x9800, 0x2100, 0x9100,                     # ldr r0,[sp]; n = 0 (whole string) at [sp]
         0x2100 | save_x, 0x0422, 0x0C12)            # movs r1,#x; r2 = (u16)r4
    a.bl(DRAW_BUFFERED)
    a.op(0xBD08)                                     # pop {r3,pc}
    # format: r3 = turn -> r0 = the string
    a.label("format")
    a.op(0xB500, 0x2200)                             # push {lr}; movs r2,#0 (tens)
    a.label("div")
    a.op(0x2B0A)                                     # cmp r3,#10
    a.bc(3, "split")                                 # blo
    a.op(0x3B0A, 0x3201)                             # subs r3,#10; adds r2,#1
    a.b("div")
    a.label("split")
    a.ldr(0, buf + len(prefix))
    a.op(0x2A00)                                     # cmp r2,#0
    a.bc(0, "ones")                                  # beq
    a.bl("digit")
    a.label("ones")
    a.op(0x1C1A)                                     # adds r2,r3,#0
    a.bl("digit")
    a.op(0x2100, 0x7001)                             # movs r1,#0; strb r1,[r0]
    a.ldr(0, buf)
    a.op(0xBD00)                                     # pop {pc}
    a.label("digit")                                 # r2 = digit, r0 = out, advanced by 2
    a.ldr(1, base)
    a.op(0x0052, 0x1889,                             # lsls r2,r2,#1; adds r1,r1,r2
         0x780A, 0x7002, 0x784A, 0x7042,             # ldrb/strb r2 twice
         0x3002, 0x4770)                             # adds r0,#2; bx lr
    code = a.assemble()
    return data + code, base + len(data), a.labels["save_turn"]


def _fill(at: int, end: int, ops: list) -> bytes:
    out = b""
    for o in ops:
        out += bl(at + len(out), o[1]) if isinstance(o, tuple) else struct.pack("<H", o)
    assert at + len(out) <= end
    return out + struct.pack("<H", NOP) * ((end - at - len(out)) // 2)


def sites(turn_text: int, save_turn: int, save_x: int) -> list[tuple[int, str, bytes]]:
    """-> (file offset, JP hex, new bytes)"""
    draw = _fill(DRAW_AT, DRAW_END, [
        0x2C00, 0xD000 | ((DRAW_END - (DRAW_AT + 2) - 4) // 2),   # cmp r4,#0; beq the epilogue
        ("bl", turn_text), 0x1C03, 0x2000, 0x9000, 0xA802,        # r3 = s; n = 0: the whole string; tw
        0x2100 | SUB_X, 0x2200 | SUB_Y, ("bl", DRAW_STRING)])
    init = _fill(INIT_AT, INIT_END, [("bl", SUB_DRAW_TURN)])
    op = _fill(OP_AT, OP_END, [
        ("bl", turn_text), 0x1C03, 0x2000, 0x9000, 0xA801,
        0x2100 | OP_X, 0x2200, ("bl", SET_STRING)])
    save = _fill(SAVE_AT, SAVE_END, [0x7A8B, 0xA811, ("bl", save_turn)])   # ldrb r3,[r1,#0xa]; r0 = tw
    dash = struct.pack("<H", 0x2100 | save_x)
    return [(at - 0x02000000, old, new) for at, old, new in
            ((DRAW_AT, DRAW_OLD, draw), (INIT_AT, INIT_OLD, init), (OP_AT, OP_OLD, op),
             (SAVE_AT, SAVE_OLD, save), (DASH_AT, DASH_OLD, dash))]


def save_x(prefix_px: int) -> int:
    """the pen after "Turn " when the picture's label starts at its box"""
    return SAVE_BOX[0] + prefix_px


def strings_fit(width: int, codes: int) -> list[str]:
    """px and code count of the widest counter (two digits) -> what does not fit"""
    cols = max((width + 7) // 8, codes)              # cave_commit: never fewer columns than codes
    bad = []
    if SUB_X + 8 * cols > SUB_RIGHT or SUB_TILES[0] + 2 * cols > SUB_TILES[1]:
        bad.append(f"stage overview: {cols} columns")
    if OP_X + width > OP_RIGHT:
        bad.append(f"operation info: {width} px")
    if sum(SAVE_BOX) < SAVE_BOX[0] + width:
        bad.append(f"save list: {width} px")
    return bad

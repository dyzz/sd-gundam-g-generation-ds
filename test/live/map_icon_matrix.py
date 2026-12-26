"""Optional, destructive-in-RAM renderer tests for a disposable melonDS session.

Run via test_map_icons.py --matrix. After the ordinary controller test, call
the actual linked Thumb functions with synthetic unit records. Nothing may
resume the game or save the cartridge from this point on. The independent
decoder below works in whole pixel arrays, without the Thumb tile shuffles.
"""

from __future__ import annotations

import struct
from collections import Counter

import numpy as np

from utils.extract import layout as L

FIELD = 0x06010000
OBJ = 0x06400000
BG_PAL = 0x05000000
OBJ_PAL = 0x05000200
UNIT = 0x0228F490
UNIT_BYTES = 94
UID = 2
LEADER = UNIT + UID * UNIT_BYTES
SIZE = 24 * 24


def thumb_target(arm9, offset):
    """Resolve a Thumb BL so that a stale host symbol map cannot pass the test."""
    first, second = struct.unpack_from("<HH", arm9, offset)
    assert first >> 11 == 30 and second >> 11 == 31
    disp = (first & 2047) << 12 | (second & 2047) << 1
    if disp & (1 << 22):
        disp -= 1 << 23
    addr = 0x02000000 + offset + 4 + disp
    assert 0x020509C8 <= addr < 0x02051318, hex(addr)
    return addr | 1


def pixels(raw, tiles, bpp=4):
    a = np.frombuffer(raw, "u1")
    if bpp == 4:
        a = np.column_stack((a & 15, a >> 4))
    return a.reshape(tiles, tiles, 8, 8).transpose(0, 2, 1, 3).reshape(8 * tiles, 8 * tiles)


def expect(arm9, bank, rid, army, acted, count=1):
    slot = bank[L.MAP_ICON_RIDS + rid]
    right = bool(army % 2)
    if right and slot == L.MAP_ICON_X3:
        slot, right = L.MAP_ICON_ART_COUNT + 1, False
    off = L.MAP_ICON_ART + (slot - 1) * L.MAP_ICON_RECORD
    inks = np.frombuffer(bank, "u1", 16, off + 16 * acted)
    pix = pixels(bank[off + 32 : off + L.MAP_ICON_RECORD], 3)
    if right:
        pix = pix[:, ::-1]
    if count > 1:
        address = L.MAP_ICON_MARKS + (count - 2) * 32
        mark = pixels(arm9[address : address + 32], 1)
        pix[:8, :8] = np.where(mark, np.where(mark == 5, 1, 2), pix[:8, :8])
    return pix, inks


def common_palette(palette):
    """Recompute the distance rule behind the fourth and subsequent actors."""
    common = np.array([0, 1, 16, 18, 21, 24, 15, 28, 31, 36, 41, 45, 49, 55, 59, 62])
    rgb = palette[:, None].astype(int) >> [0, 5, 10] & 31
    delta = rgb[:, None, :] - rgb[None, common, :]
    penalty = (delta**2) @ [3, 4, 2] + (np.diff(delta, axis=2) ** 2).sum(axis=2)
    penalty[:, 0] = 10**6
    penalty[0, 0] = 0
    return common, penalty.argmin(axis=1)


def verify(emu, arm9, bank):
    field = thumb_target(arm9, 0x29346)
    obj = thumb_target(arm9, 0x178A4)
    actor = thumb_target(arm9, 0x2D1C4)
    assert field == thumb_target(arm9, 0x10C38)
    assert obj == thumb_target(arm9, 0x1C5C8) == thumb_target(arm9, 0x1C71A)
    palette = np.frombuffer(bank, "<u2", 64, 4)
    common, nearest = common_palette(palette)
    counts = Counter()

    def read(address, size):
        return bytes.fromhex(emu.call("read_mem", addr=address, len=size)["hex"])

    def call(func, args, regions, unit=None):
        result = emu.call(
            "call",
            func=func,
            args=args,
            writes=[] if unit is None else [dict(addr=LEADER, hex=unit.hex())],
            reads=[dict(addr=addr, len=n) for addr, n in regions],
            max_frames=3,
            restore=False,
        )
        assert result["returned"] and result["sp_balanced"], result
        return int(result["r0"], 16), [bytes.fromhex(v["hex"]) for v in result["reads"]]

    # Both teams are still on the map after the leader moved two squares down.
    pos = {n: read(UNIT + uid * UNIT_BYTES + 11, 2) for n, uid in ((2, 5), (3, UID))}
    assert pos[2] == bytes([3, 6]) and pos[3] == bytes([4, 8]), pos

    def mock(rid, army, spent, slot=1, count=1):
        return struct.pack("<4H3B", 1 | 2 * spent, rid, 0, slot, 1, army, 0) + pos.get(count, pos[3])

    def check_field(rid, army, spent, slot, count=1):
        addr = FIELD + slot * 64
        _, (raw,) = call(
            field,
            [UID, 0x02390100, 2 if count > 1 else 6],
            [(addr, SIZE)],
            mock(rid, army, spent, slot, count),
        )
        pix, inks = expect(arm9, bank, rid, army, spent, count)
        np.testing.assert_array_equal(
            pixels(raw, 3, 8), inks[pix], err_msg=f"field {rid=} {army=} {spent=} {slot=}"
        )
        counts["field"] += 1
        return raw

    def check_obj(rid, army, spent, slot, flags, count=1):
        # Sliding and scatter sprites, or one of the three target popup sprites.
        dst = OBJ + ((0x131 + slot * 0x4C) * 32 if flags == 9 else 0x2000 + slot * 512)
        ret, (raw, pal) = call(
            obj,
            [UID, dst, flags],
            [(dst, 512), (OBJ_PAL + 32 * slot, 32)],
            mock(rid, army, spent, count=count),
        )
        assert ret == slot, (rid, ret, slot, flags)
        pix, inks = expect(arm9, bank, rid, army, spent, count)
        np.testing.assert_array_equal(
            pixels(raw, 4), np.pad(pix, ((0, 8), (0, 8))), err_msg=f"OBJ {rid=} {flags=}"
        )
        np.testing.assert_array_equal(np.frombuffer(pal, "<u2")[1:], palette[inks[1:]])
        counts["obj"] += 1

    def check_actor(rid, army, index):
        dst = OBJ + index * 512
        slot = min(index, 3)
        ret, (raw, pal) = call(actor, [rid, army, dst], [(dst, 512), (OBJ_PAL + 32 * slot, 32)])
        assert ret == slot, (rid, ret, slot)
        pix, inks = expect(arm9, bank, rid, army, 0)
        if slot == 3:
            pix, inks = nearest[inks[pix]], common
        np.testing.assert_array_equal(pixels(raw, 4), np.pad(pix, 4), err_msg=f"actor {rid=} {index=}")
        np.testing.assert_array_equal(np.frombuffer(pal, "<u2")[1:], palette[inks[1:]])
        counts["actor"] += 1

    assert read(L.MAP_ICON_RAM, len(bank)) == bank
    assert read(0x020509C8, 0x950) == arm9[0x509C8:0x51318]
    # Fill all eighty slots with interleaved teams and action states. Re-read
    # every byte after filling the last slot, including its two neighbours.
    above = read(FIELD + 64 + 80 * SIZE, 64)
    below = read(FIELD, 64)
    screen = b"".join(check_field(217 if i < 40 else 335, i % 4, (i // 4) % 2, 1 + 9 * i) for i in range(80))
    assert read(FIELD, 64 + 80 * SIZE + 64) == below + screen + above
    for rid, slot in ((0, 1), (610, 1), (676, 1), (335, 0), (335, 713)):
        call(field, [UID, 0x02390100, 6], [], mock(rid, 0, 0, slot))
    assert read(FIELD, 64 + 80 * SIZE + 64) == below + screen + above
    for count in (2, 3):
        for side in (0, 1):
            for acted in (0, 1):
                check_field(217, side, acted, 1, count)
                check_obj(217, side, acted, 0, 11, count)
    used = set()
    for rid in range(1, L.MAP_UNIT_COUNT):
        n = bank[L.MAP_ICON_RIDS + rid]
        if not n:
            continue
        for army in range(4):
            for spent in (0, 1):
                check_field(rid, army, spent, 1 + 9 * ((rid + army * 20 + spent * 10) % 80))
        if n in used:
            continue
        used.add(n)
        for side in (0, 1):
            check_actor(rid, side, n % 3)
            check_actor(rid, side, 3 + n % 13)
            for spent in (0, 1):
                check_obj(rid, side, spent, n % 3, 9)
                check_obj(rid, side, spent, n % 3, 7)
        if len(used) % 40 == 0:
            print(f"{len(used)} drawings tested", dict(counts), flush=True)
    assert read(BG_PAL, 128) == bank[4:132]
    assert len(used) == 216 and counts == {"field": 5320, "obj": 1736, "actor": 864}, counts
    return dict(counts)

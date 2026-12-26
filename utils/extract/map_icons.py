"""Original map icons and the optional field renderer's on-cartridge format."""

import struct

from . import layout as L
from .gamerom import u16


def icon_for(arm9: bytes, rid: int) -> int:
    if not 1 <= rid < L.MAP_UNIT_COUNT:
        raise ValueError(f"invalid map unit {rid}")
    return u16(arm9, L.MASTER_TABLE + rid * L.MASTER_STRIDE + L.MAP_ICON_FIELD)


def tiles(arm9: bytes, icon: int) -> bytes:
    if not 1 <= icon <= L.MAP_ICON_COUNT:
        raise ValueError(f"invalid icon {icon}")
    off = L.MAP_ICON_BASE + (icon - 1) * L.MAP_ICON_STRIDE
    data = arm9[off : off + L.MAP_ICON_STRIDE]
    if len(data) != L.MAP_ICON_STRIDE:
        raise ValueError(f"truncated map icon {icon}")
    return data


def slot_table(arm9: bytes) -> bytes:
    """Derive the expected slot for each JP record independently of the artwork.

    Eleven pairs of original IDs share a drawing. Three SEED phase-shift
    variants have muted artwork. Only the silver units of JP icon 179 use
    drawing 181, retaining the original for RIDs 586..591. The pack
    assigns contiguous, one-based slots in ascending drawing-key order.
    """
    shared = {
        31: 30,
        47: 46,
        65: 63,
        66: 64,
        68: 67,
        98: 97,
        119: 118,
        151: 150,
        213: 212,
        218: 217,
        228: 227,
    }
    variants = {82: (28, 282), 100: (33, 333), 544: (169, 369), 595: (179, 181)}
    keys = [0]
    for rid in range(1, L.MAP_UNIT_COUNT):
        original = icon_for(arm9, rid)
        if original > L.MAP_ICON_COUNT or (original == 0) != (610 <= rid <= 630):
            raise ValueError(f"unexpected JP map icon {original} at RID {rid}")
        keys.append(shared.get(original, original))
    for rid, (original, key) in variants.items():
        if keys[rid : rid + 3] != [original] * 3:
            raise ValueError(f"unexpected map colour variant at RID {rid}")
        keys[rid : rid + 3] = [key] * 3
    slots = {key: i for i, key in enumerate(sorted(set(keys)))}
    if len(slots) != L.MAP_ICON_ART_COUNT + 1 or slots.get(69) != L.MAP_ICON_X3:
        raise ValueError("unexpected map icon roster or X3 index")
    return bytes(slots[key] for key in keys)


def from_guide(blob: bytes) -> bytes:
    """Locate the bank independently of the variable-sized guide and effect code."""
    if len(blob) < L.GUIDE_HEAD or blob[:4] != b"GDE2":
        raise ValueError("missing guide header")
    start, size = struct.unpack_from("<II", blob, L.MAP_ICON_HEAD_WORD * 4)
    scene, scene_size = struct.unpack_from("<II", blob, L.NUKE_HEAD_WORD * 4)
    fixed = struct.unpack_from("<I", blob, 4)[0]
    if (
        not L.GUIDE_HEAD <= fixed <= start
        or start % 4
        or size != L.MAP_ICON_SIZE
        or start + size != scene
        or not scene_size
        or scene + scene_size != len(blob)
    ):
        raise ValueError("map icon bounds or effect offset")
    return blob[start : start + size]


def validate(bank: bytes, arm9: bytes) -> None:
    """Validate the complete field ABI, including the reserved records and both ink lookups."""
    validate_art(bank)
    ids = bank[L.MAP_ICON_RIDS : L.MAP_ICON_ART]
    for rid, (slot, expected) in enumerate(zip(ids, slot_table(arm9), strict=True)):
        if slot != expected:
            raise ValueError(f"invalid icon mapping at RID {rid}")


def validate_art(bank: bytes) -> None:
    """Check the artwork independently of the JP master table."""
    if len(bank) != L.MAP_ICON_SIZE or bank[:4] != b"MI23" or L.MAP_ICON_RAM + len(bank) > L.MAP_ICON_END:
        raise ValueError("map icon header, length or RAM budget")
    rgb = struct.unpack_from("<64H", bank, 4)
    if rgb[0] or rgb[1] or rgb[15] != 0x7FFF or max(rgb) > 0x7FFF:
        raise ValueError("map palette transparency or badge inks")
    ramp = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 19]
    if list(rgb[1:12]) != [v * 0x421 for v in ramp]:
        raise ValueError("map icon grey ramp")
    for slot in range(1, L.MAP_ICON_ART_COUNT + 2):
        off = L.MAP_ICON_ART + (slot - 1) * L.MAP_ICON_RECORD
        normal, spent = bank[off : off + 16], bank[off + 16 : off + 32]
        if normal[:3] != bytes((0, 1, 15)) or spent[0] or max(normal) > 63 or max(spent) > 11:
            raise ValueError(f"invalid ink lookup for slot {slot}")
        raw = bank[off + 32 : off + L.MAP_ICON_RECORD]
        used = {v & 15 for v in raw} | {v >> 4 for v in raw}
        if len(used) < 2 or 0 not in used or any(not normal[v] for v in used - {0}):
            raise ValueError(f"invalid transparency in slot {slot}")
        # Even an unused local ink can be read when uploading the OBJ palette.
        # Inks 1 and 2 are also used for the team count after compositing.
        for v in range(1, 16):
            col = rgb[normal[v]]
            y = 6 * (299 * (col & 31) + 587 * (col >> 5 & 31) + 114 * (col >> 10))
            expected = min(range(len(ramp)), key=lambda x: abs(y - ramp[x] * 10000)) + 1
            if spent[v] != expected:
                raise ValueError(f"acted ink mismatch in slot {slot} at ink {v}")

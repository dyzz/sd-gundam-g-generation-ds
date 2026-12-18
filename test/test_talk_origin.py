"""Narration origins follow the translated row width (utils/talk_origin.py)."""
from __future__ import annotations

import struct
import unittest

from utils import talk_origin as TO

BASE = 0x02000000


def script(x: int, wrapper: bool, block: bytes) -> tuple[bytes, int, int]:
    """a set-origin function, optionally the +8 wrapper, one call site and its block"""
    out = bytearray(b"\x01" * 8)
    setter = len(out)
    out += TO.SET_ORIGIN
    callee = setter
    if wrapper:
        callee = len(out)
        out += TO.CENTRE_HEAD + b"\x06\xff\xff\x07\x05\xfe\xff\x05\xff\xff\x13" \
            + struct.pack("<I", BASE + setter) + b"\x00\x02\x01"
    call = len(out)
    fn = call + (0 if wrapper else 3) + 3 + 7 + 7 + 1
    if not wrapper:
        out += b"\x06\x48\x00"
    site = len(out) + 1
    out += b"\x06" + struct.pack("<h", x) + b"\x13" + struct.pack("<I", BASE + callee) + b"\x00\x02"
    out += b"\x13" + struct.pack("<I", BASE + fn) + b"\x00\x00\x01"
    assert len(out) == fn
    out += b"\x04\x00" + block + b"\x01"
    return bytes(out), site, fn + 2


class TalkOriginTest(unittest.TestCase):
    def test_sites(self):
        block = b"\x15" + b"\x20" * 8 + b"\x00\x00"
        for wrapper, bias in ((True, 8), (False, 0)):
            data, site, off = script(66, wrapper, block)
            self.assertEqual(TO.sites(data, BASE), [(site, 66, bias, off)])
            self.assertEqual(TO.row_codes(data, off, lambda i: None), 8)

    def test_dialogue_call_is_not_a_site(self):
        data, _site, off = script(66, True, b"\x15" + b"\x20" * 8 + b"\x00\x00")
        broken = bytearray(data)
        broken[off - 2:off] = b"\x04\x01"            # not `04 00 15`: no talk block
        self.assertEqual(TO.sites(bytes(broken), BASE), [])

    def test_centred_block_is_centred_again(self):
        # 17 codes at x 18 (+8) = 128 - 6 * 17; 11 codes -> 128 - 66 - 8
        self.assertEqual(TO.moved_x(18, 8, 17, 11), 54)
        self.assertEqual(TO.moved_x(62, 0, 11, 7), 86)
        # the script's own 6 px of slack goes (一年戦争以来……: 66 for 72)
        self.assertEqual(TO.moved_x(66, 8, 8, 9), 66)

    def test_same_width_and_uncentred_blocks_keep_x(self):
        self.assertEqual(TO.moved_x(12, 8, 18, 18), 12)
        self.assertEqual(TO.moved_x(3, 8, 9, 6), 3)       # 所罗门啊！ beside a face

    def test_block_stays_on_screen(self):
        self.assertEqual(TO.moved_x(12, 8, 18, 21), -6)   # 252 px from x 2
        self.assertEqual(TO.moved_x(12, 8, 18, 22), -8)   # wider than the screen: left edge


if __name__ == "__main__":
    unittest.main()

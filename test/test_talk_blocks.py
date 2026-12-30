"""Staff credits are talk blocks: found, kept in their rows (utils/talk_blocks.py, utils/en_text.py)."""
from __future__ import annotations

import struct
import unittest

from utils import talk_blocks as TB
from utils.en_text import credit_rows
from utils.stage_text import talk_origin_edits
from utils.text_master import credit_columns


class FakeFace:
    """6 px a letter, 3 px a space, a cell per letter"""
    allowed, one_byte, only = None, frozenset(), None

    def __init__(self):
        self.covers = {}

    def width(self, s):
        return sum(3 if c == " " else 6 for c in s)

    def tail(self, _ch):
        return 0

    def fits_cell(self, s):
        return self.width(s) <= 12


def script(callee_head: bytes) -> tuple[bytes, int]:
    head = b"\x01" * 4 + callee_head + b"\x01" * 6
    call = b"\x04\x00\x06\x28\x00\x06\x07\x00\x13" + struct.pack("<I", TB.STAGE_RAM + 4) + b"\x00\x02"
    return head + call + b"\x15\x30\x31\x00\x01\x00\x32\x00\x00\x06\xb4\x00", len(head) + len(call)


class CreditsTest(unittest.TestCase):
    def test_found_by_its_opening_routine(self):
        data, at = script(bytes.fromhex("040206220013"))
        self.assertEqual(TB.credit_offsets(data), [at])
        self.assertEqual(TB.block_offsets(data), [at])
        self.assertEqual(struct.unpack_from("<H", data, TB.credit_width_at(at))[0], 7)
        self.assertEqual(TB.rows(data, at), [b"\x30\x31", b"\x01", b"\x32"])

    def test_a_dialogue_block_after_another_call_is_no_credit(self):
        data, _at = script(bytes.fromhex("040205feff05"))
        self.assertEqual(TB.credit_offsets(data), [])

    def test_rows_are_kept_and_the_column_pads_go(self):
        text = "Sales\\n{01}\\nAb{01}{01}Cd{01}{01}{01}Ef{01}Gh\\nIj{01}Kl{01}{01}{01}{01}"
        self.assertEqual(credit_rows(FakeFace(), text, 4), ["Sales", "", "Ab Cd    Ef Gh", "Ij Kl"])
        self.assertEqual(credit_rows(FakeFace(), "Ab{01}{01}Cd{01}Ef", 1), ["Ab    Cd Ef"])

    def test_a_block_with_another_row_count_stops_the_build(self):
        with self.assertRaises(ValueError):
            credit_rows(FakeFace(), "Sales\\nAb", 3)

    def test_a_translated_block_is_centred_by_its_own_width(self):
        data, at = script(bytes.fromhex("040206220013"))
        none = lambda _i: None      # noqa: E731
        new = b"\x15\x30\x31\x32\x33\x00\x01\x00\x32\x00\x00"
        got = talk_origin_edits(data, [(at, 8, new)], (none, none))
        self.assertEqual(got, [(TB.credit_width_at(at), 2, b"\x04\x00")])
        self.assertEqual(talk_origin_edits(data, [], (none, none)), [])      # not translated: as it was

    def test_columns_stay_in_line(self):
        p = "{01}"
        self.assertEqual(credit_columns(["谢", p, f"广{p}启{p * 3}武士", f"本间{p}Sa{p * 3}丸{p}和", f"西{p}诚{p * 3}"]),
                         ["谢", p, f"广{p}启{p * 5}武士", f"本间{p}Sa{p * 3}丸{p}和", f"西{p}诚{p * 8}"])
        self.assertEqual(credit_columns([f"程序{p}", p, f"关{p * 2}良子"]), [f"程序{p}", p, f"关{p * 2}良子"])


if __name__ == "__main__":
    unittest.main()

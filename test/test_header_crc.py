"""Flashcart header compatibility across layout changes and successive builds."""
import unittest

from ndspy.rom import NintendoDSRom
from ndspy._common import crc16

from utils.rom import serialize_rom


class HeaderCrcTest(unittest.TestCase):
    def test_repack_preserves_identity_and_payload(self):
        game = NintendoDSRom()
        game.idCode = b"ASGJ"
        for size in (512, 4096):
            with self.subTest(size=size):
                game.arm9 = b"A" * size
                plain = game.save()
                image = serialize_rom(game)
                self.assertEqual(image[:0xB0], plain[:0xB0])
                self.assertEqual(image[0xB2:0x15E], plain[0xB2:0x15E])
                self.assertEqual(image[0x160:], plain[0x160:])
                self.assertEqual(image[0x15E:0x160], b"\xdc\x77")
                self.assertEqual(crc16(image[:0x15E]), 0x77DC)
                game = NintendoDSRom(image)
                self.assertEqual(serialize_rom(game), image)

    def test_other_game_rejected(self):
        with self.assertRaisesRegex(ValueError, "ASGJ"):
            serialize_rom(NintendoDSRom())

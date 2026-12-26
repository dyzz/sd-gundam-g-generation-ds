"""The release checks outside the ROM gates: documented hashes, ROM header limits, the merged display walk."""
import contextlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "build"), str(REPO / "test"), str(REPO / "test/live")]

import make_release  # noqa: E402
import run_static  # noqa: E402
import test_dialogue_grind as grind  # noqa: E402
from utils import doc_hashes  # noqa: E402

MANIFEST = {"output_rom": {"sha1": "a" * 40, "size": 1234567}, "output_rom_padded": {"sha1": "b" * 40}}


class DocHashes(unittest.TestCase):
    def test_refresh_makes_every_quote_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for doc in {q[0] for q in doc_hashes.QUOTES}:
                (root / doc).parent.mkdir(exist_ok=True)
                (root / doc).write_text((REPO / doc).read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(len(doc_hashes.stale(MANIFEST, root)), len(doc_hashes.QUOTES))
            doc_hashes.refresh(MANIFEST, root)
            self.assertEqual(doc_hashes.stale(MANIFEST, root), [])
            (root / "README.md").write_text("no hash here", encoding="utf-8")
            self.assertEqual(len(doc_hashes.stale(MANIFEST, root)), 2)


class RomFaults(unittest.TestCase):
    def setUp(self):
        rom = bytearray(0x4000)
        rom[:0x10] = b"SDGUNDAM_G  ASGJ"
        struct.pack_into("<I", rom, 0x80, len(rom))
        struct.pack_into("<H", rom, 0x15E, make_release.crc16(rom[:0x15E]))
        self.rom = bytes(rom)

    def test_sound_rom(self):
        self.assertEqual(make_release.rom_faults(self.rom, self.rom), [])

    def test_faults(self):
        code = self.rom[:0xF] + b"E" + self.rom[0x10:]
        self.assertEqual(len(make_release.rom_faults(code, self.rom)), 2)          # the code and the CRC
        self.assertEqual(len(make_release.rom_faults(self.rom[:0x3000], self.rom)), 1)
        self.assertEqual(len(make_release.rom_faults(self.rom + bytes(32 << 20), self.rom)), 1)


def script(*blocks: bytes, end: bytes = b"\x01") -> bytes:
    """a stage file: the event main function (header word 0x0C), the display blocks, the last op"""
    body = b"".join(b"\x15" + b + b"\x00\x00" for b in blocks) + end
    return struct.pack("<5I", 0, 0, 0, run_static.STG_BASE + 20, 0) + body + bytes(8)


class PagedWalk(unittest.TestCase):
    """a long English block built as several is the same script only with paged=True"""

    def test_split_block(self):
        jp, en = script(b"AB"), script(b"A", b"B")
        self.assertEqual(run_static.cfg_iso_divergences(jp, en)[0], 1)
        self.assertEqual(run_static.cfg_iso_divergences(jp, en, paged=True)[0], 0)

    def test_other_op_after_the_run(self):
        jp, en = script(b"AB"), script(b"A", b"B", end=b"\x07\x01")
        self.assertEqual(run_static.cfg_iso_divergences(jp, en, paged=True)[0], 1)


class StoryFreeze(unittest.TestCase):
    """test_dialogue_grind on made-up pictures: a freeze is reported, thin text fading in is not"""

    def verdict(self, picture) -> int:
        """picture(step) -> the screen after that press of A"""
        with tempfile.TemporaryDirectory() as tmp:
            emu = mock.Mock(workdir=Path(tmp))
            emu.shot.side_effect = lambda path: True
            step = iter(range(1000))
            with mock.patch.multiple(grind.hz, pick_display=lambda: 1, Emulator=lambda d: emu,
                                     boot_to_title=mock.Mock(), preflight_input=lambda *a: True,
                                     answer_join=lambda *a: False, load_gray=lambda p: picture(next(step)),
                                     log=mock.Mock()), \
                    mock.patch.object(sys, "argv", ["grind", str(REPO / "README.md"), "--steps", "40"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                return grind.main()

    @staticmethod
    def screen(lit: int) -> np.ndarray:
        g = np.zeros((403, 256), dtype=np.int16)
        g[300, :200] = 200
        g.reshape(-1)[256 * 320:256 * 320 + lit] = 200
        return g

    def test_frozen(self):
        self.assertEqual(self.verdict(lambda i: self.screen(0)), 1)

    def test_frozen_with_blinking_cursor(self):
        self.assertEqual(self.verdict(lambda i: self.screen(80 * (i % 2))), 1)

    def test_thin_text_fading_in(self):
        self.assertEqual(self.verdict(lambda i: self.screen(60 * i)), 0)


if __name__ == "__main__":
    unittest.main()

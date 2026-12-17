"""Regressions for missed ARM9 EV display records and their translations."""
from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from utils import text_codec
from utils.extract import layout as L, walkers


REPO = Path(__file__).resolve().parent.parent


class EventOperandTest(unittest.TestCase):
    def extract(self, data: bytes):
        rom = SimpleNamespace(arm9=data, expand=lambda _: None)
        with (
            patch.object(L, "EVENT_TEXT_LO", 0x100),
            patch.object(L, "EVENT_TEXT_HI", len(data)),
            patch.object(L, "EVENT_TEXT_VM_OPERAND_AUDIT_LO", 0x100),
            patch.object(L, "STAGE_DESC_N", 0),
            patch.object(walkers, "glyph_stream", return_value=[]),
            patch.object(walkers, "glyph_count", return_value=0),
            patch.object(walkers, "decode_text", side_effect=lambda _, b, *a: b.hex()),
        ):
            return walkers.event_text_blocks(rom)

    def test_call_operand_does_not_swallow_later_display(self):
        # Byte-exact EV17 CALL/VM sequence preceding the actual 0x1AB978 text.
        # Its target's second byte is 0x15; scanning to that false text record's
        # terminator used to skip the real display entirely.
        before = bytes.fromhex(
            "13b4151a02000306970113405e1902000106a50013e85c19020001"
        )
        display = bytes.fromhex("15f1df0909f18f3800c3334d2442f0772d2a371b050000")
        start = 0x100 + len(before)
        data = b"\x01" * 0x100 + before + display + b"\x01"
        records = {int(r["off"], 16): r for r in self.extract(data)}
        self.assertEqual(records[0x102]["reason"], "vm_pointer_operand")
        self.assertFalse(records[0x102]["reachable"])
        self.assertEqual(records[start]["len"], len(display))
        self.assertEqual(records[start]["text"], display.hex())
        self.assertNotIn("reachable", records[start])

    def test_only_valid_event_target_is_an_operand(self):
        # A 0x15 after the same opcode is display text when the surrounding word
        # does not point to event code. Do not suppress it just by byte shape.
        data = b"\x01" * 0x100 + bytes.fromhex("13b415010101090000") + b"\x01"
        records = self.extract(data)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["off"], "0x102")
        self.assertNotIn("reason", records[0])
        self.assertNotIn("reachable", records[0])


class EventTranslationTest(unittest.TestCase):
    def test_previously_missing_blocks_have_complete_display_text(self):
        # Independent regression anchors: all eight unmapped records plus the
        # swallowed EV17 record. Check rendered content through either the
        # inline text or its relocated string, rather than annotations alone.
        expected = {
            0x1A5E49: (7, "……啊……"),
            0x1A5EF7: (8, "……去……"),
            0x1A747A: (7, "……！"),
            0x1A7AB6: (7, "……！"),
            0x1AB978: (23, "真是的……自然人 / 不是敌人吗？"),
            0x1AD0A2: (7, "西格…"),
            0x1AD0B3: (14, "没能…遵守约定…"),
            0x1AD0CB: (7, "抱歉…"),
            0x1AD0F6: (14, "瑟拉啊啊啊啊——！！"),
        }
        doc = json.loads((REPO / "data/zh/event_text.json").read_text())
        records = {int(r["offset"], 16): r for r in doc["entries"]}
        pooled = {}
        for rel in ("ev_extra_text.json", "placements/briefing_blobs.json"):
            bank = json.loads((REPO / "data/zh" / rel).read_text())
            base = int(bank["ram_base"], 16)
            for entry in bank["entries"]:
                pooled[base + int(entry["offset"], 16)] = bytes.fromhex(entry["payload_hex"])
        for off, (length, want) in expected.items():
            with self.subTest(offset=f"0x{off:X}"):
                record = records[off]
                payload = bytes.fromhex(record["payload_hex"])
                self.assertEqual(record["length"], length)
                self.assertEqual(len(payload), length)
                self.assertEqual(payload[0], 0x15)
                drawn = []
                for start, end, pointer in text_codec.iter_event_lines(payload):
                    if pointer is not None:
                        drawn.append(text_codec.decode(pooled[pointer].rstrip(b"\x00")))
                        continue
                    # Padding bytes are layout controls, not visible glyphs.
                    body = payload[start:end]
                    drawn.append(text_codec.decode(b"".join(
                        body[p:p+n] for p, token, n in text_codec.iter_tokens(body)
                        if token != 0x01
                    )))
                self.assertEqual(" / ".join(drawn), want)
                self.assertEqual(record["zh"], want)


class ThumbEntryHarness:
    """Execute the small Thumb-1 instruction subset used by both entry caves.

    This reads the actual committed machine code, including PC-relative
    literals and branches. It does not duplicate the guard's dispatch logic.
    """
    def __init__(self, source, target):
        self.memory = {}
        patches = json.loads((REPO / "data/patches/code_patches.json").read_text())
        for entry in patches["entries"]:
            self.put(0x02000000 + int(entry["file_offset"], 16),
                     bytes.fromhex(entry["new_hex"]))
        self.put(source, struct.pack("<I", target))
        self.put(0x0218F47C, struct.pack("<I", 0xDEADBEEF))
        self.regs = [0] * 16
        self.regs[0:3] = [0x022F1234, source, 17]
        self.regs[14] = 0x0200F001
        self.zero = self.carry = False

    def put(self, address, data):
        for index, byte in enumerate(data):
            self.memory[address + index] = byte

    def read(self, address, size):
        return int.from_bytes(bytes(self.memory[address + i] for i in range(size)), "little")

    def run(self, pc=0x0211CD00):
        for _ in range(160):
            ins = self.read(pc, 2)
            next_pc = pc + 2
            if ins & 0xF800 == 0x4800:             # LDR literal
                self.regs[(ins >> 8) & 7] = self.read(
                    ((pc + 4) & ~3) + (ins & 255) * 4, 4)
            elif ins & 0xFFC0 == 0x4280:           # CMP low registers
                left, right = self.regs[ins & 7], self.regs[(ins >> 3) & 7]
                self.zero, self.carry = left == right, left >= right
            elif ins & 0xF000 == 0xD000:           # conditional branch
                condition = (ins >> 8) & 15
                take = {0: self.zero, 1: not self.zero,
                        2: self.carry, 3: not self.carry}[condition]
                delta = ins & 255
                if delta >= 128:
                    delta -= 256
                if take:
                    next_pc = pc + 4 + 2 * delta
            elif ins & 0xF800 == 0xE000:           # unconditional branch
                delta = ins & 0x7FF
                if delta >= 1024:
                    delta -= 2048
                next_pc = pc + 4 + 2 * delta
            elif ins & 0xF800 == 0x7800:           # LDRB immediate
                self.regs[ins & 7] = self.read(
                    self.regs[(ins >> 3) & 7] + ((ins >> 6) & 31), 1)
            elif ins & 0xF800 == 0:                # LSL immediate
                self.regs[ins & 7] = (
                    self.regs[(ins >> 3) & 7] << ((ins >> 6) & 31)) & 0xFFFFFFFF
            elif ins & 0xFFC0 == 0x4300:           # ORR low registers
                self.regs[ins & 7] |= self.regs[(ins >> 3) & 7]
            elif ins & 0xF800 == 0x6000:           # STR immediate
                address = self.regs[(ins >> 3) & 7] + ((ins >> 6) & 31) * 4
                self.put(address, struct.pack("<I", self.regs[ins & 7]))
            elif ins & 0xF800 == 0x6800:           # LDR immediate
                address = self.regs[(ins >> 3) & 7] + ((ins >> 6) & 31) * 4
                self.regs[ins & 7] = self.read(address, 4)
            elif ins & 0xF800 == 0x2000:           # MOV immediate
                self.regs[(ins >> 8) & 7] = ins & 255
            elif ins & 0xF800 == 0x2800:           # CMP immediate
                left, right = self.regs[(ins >> 8) & 7], ins & 255
                self.zero, self.carry = left == right, left >= right
            elif ins & 0xF800 == 0x3000:           # ADD immediate eight-bit
                self.regs[(ins >> 8) & 7] += ins & 255
            elif ins & 0xFE00 == 0x1C00:           # ADD immediate (MOV #0)
                self.regs[ins & 7] = self.regs[(ins >> 3) & 7] + ((ins >> 6) & 7)
            elif ins & 0xFF00 == 0xBC00:           # POP low registers
                for reg in range(8):
                    if ins & (1 << reg):
                        self.regs[reg] = self.read(self.regs[13], 4)
                        self.regs[13] += 4
            elif ins & 0xFF87 == 0x4700:           # BX, including original tail-call
                next_pc = self.regs[(ins >> 3) & 15] & ~1
                if next_pc == (self.regs[14] & ~1):
                    return
            else:
                raise AssertionError(f"unexpected Thumb instruction {ins:04x} at {pc:08x}")
            pc = next_pc
        raise AssertionError("decoder entry failed to return")


class EventPointerHookTest(unittest.TestCase):
    PAIRS = ((0x021AD0A3, 0x0211C601), (0x021AD0B4, 0x0211C607),
             (0x021AD0CC, 0x0211C616), (0x021AD0F7, 0x0211C61C))

    def test_entry_hook_targets_exact_guard(self):
        doc = json.loads((REPO / "data/patches/code_patches.json").read_text())
        entry = next(e for e in doc["entries"] if e["file_offset"] == "0x132E2")
        first, second = struct.unpack("<HH", bytes.fromhex(entry["new_hex"]))
        self.assertEqual(first & 0xF800, 0xF000)
        self.assertEqual(second & 0xF800, 0xF800)
        delta = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
        if delta & (1 << 22):
            delta -= 1 << 23
        self.assertEqual(0x020132E2 + 4 + delta, 0x0211CD00)

    def assert_contract(self, source, target, resolves):
        cpu = ThumbEntryHarness(source, target)
        cpu.run()
        self.assertEqual(cpu.regs[0], 0x022F1234)
        self.assertEqual(cpu.regs[5], cpu.regs[0])
        self.assertEqual(cpu.regs[4], target if resolves else source)
        self.assertEqual(cpu.regs[1], target if resolves else source)
        self.assertEqual(cpu.regs[2], 0 if resolves else 17)
        self.assertEqual(cpu.read(0x0218F47C, 4), source if resolves else 0)

    def test_four_exact_pairs_resolve_and_keep_original_register_contract(self):
        for source, target in self.PAIRS:
            with self.subTest(source=f"{source:08x}"):
                self.assert_contract(source, target, True)

    def test_neighboring_sources_and_wrong_pair_targets_do_not_resolve(self):
        for index, (source, target) in enumerate(self.PAIRS):
            with self.subTest(source=f"{source:08x}"):
                self.assert_contract(source + 1, target, False)
                self.assert_contract(source, self.PAIRS[(index + 1) % 4][1], False)
        self.assert_contract(0x021AD200, self.PAIRS[0][1], False)

    def test_existing_briefing_pair_still_resolves_through_original_handler(self):
        self.assert_contract(0x021985A4, 0x02121001, True)
        self.assert_contract(0x021985A4, self.PAIRS[0][1], False)

    def test_original_return_hook_restores_ev_record_cursor_and_callee_registers(self):
        events = json.loads((REPO / "data/zh/event_text.json").read_text())["entries"]
        by_offset = {int(e["offset"], 16): e for e in events}
        for source, target in self.PAIRS:
            with self.subTest(source=f"{source:08x}"):
                cpu = ThumbEntryHarness(source, target)
                entry = by_offset[source - 0x02000000 - 1]
                body = bytes.fromhex(entry["payload_hex"])[1:]
                cpu.put(source, body)
                cpu.run()
                cpu.regs[13] = 0x02300000
                cpu.put(cpu.regs[13], struct.pack("<III", 0x44444444, 0x55555555, 0x66666666))
                cpu.run(0x0218F4D8)
                self.assertEqual(cpu.regs[0], source + body.index(0))
                self.assertEqual(cpu.read(0x0218F47C, 4), 0)
                self.assertEqual(cpu.regs[4:7], [0x44444444, 0x55555555, 0x66666666])
                self.assertEqual(cpu.regs[13], 0x0230000C)


if __name__ == "__main__":
    unittest.main()

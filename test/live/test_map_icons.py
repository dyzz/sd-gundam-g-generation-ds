#!/usr/bin/env python3
"""Field icon acceptance on melonDS. Run with a built ROM and --out DIR.

The default test uses the game's menus and cartridge save, with no emulator
states or memory edits. --turn also plays through the first enemy phase.
--matrix appends a separate debugger test in the disposable emulator process.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import harness as hz

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import map_icon_matrix as matrix  # noqa: E402
from utils import rom  # noqa: E402
from utils.extract import layout as L, map_icons  # noqa: E402

STYLE = 0x0227E2D6
TURN = 0x0227CC40


def run(path: Path, out: Path, scratch: Path, turn: bool, verify_matrix: bool) -> None:
    if not __debug__:
        raise RuntimeError("map icon tests require Python assertions")
    out.mkdir(parents=True, exist_ok=True)
    game = rom.load_rom(path)
    bank = map_icons.from_guide(rom.get_file(game, "guide.bin"))
    map_icons.validate(bank, game.arm9)
    last = game.arm9[0x5082E]
    assert last in (8, 9)
    # There's one fewer row before Map Icons in English.
    icon_row = last - 5
    e = hz.MdsEmulator(93, scratch)
    records = []
    report = {"sha1": hashlib.sha1(path.read_bytes()).hexdigest(), "settings": last, "checks": records}
    receipt = out / "map-icons.json"
    receipt.unlink(missing_ok=True)

    def read(addr: int, length: int) -> bytes:
        return bytes.fromhex(e.call("read_mem", addr=addr, len=length)["hex"])

    def shot(name: str, style: int, field: bool = True) -> None:
        e.call("screenshot", path=str(out / (name + ".png")))
        assert read(STYLE, 1)[0] == 1 - style, name  # 1 in the save is the original style
        if field:
            regs = bytes.fromhex(e.call("video_regs")["a"])
            assert all((regs[i] >> 7) == style for i in (10, 12)), (name, regs[10:14])
            if style:
                assert read(L.MAP_ICON_RAM, len(bank)) == bank, name
                assert read(0x05000000, 128) == bank[4:132], name
        records.append(dict(shot=name, frame=e.frame, style=style))
        hz.log(f"{name}  style {style}  frame {e.frame}")

    def setting() -> None:
        e.key("START")
        e.key("DOWN", count=3)
        e.key("A", pause=100 / 60)
        e.key("DOWN", count=icon_row)

    def accept() -> None:
        e.key("DOWN", count=last - icon_row)
        e.key("A", pause=1.9)

    def stock_icons():
        # The original allocator may reassign the 13 live units when returning
        # from a menu. Compare the tiles by unit, independently of slot order.
        records = read(matrix.UNIT, 14 * matrix.UNIT_BYTES)
        tiles = read(matrix.FIELD, 32 + 13 * L.MAP_ICON_STRIDE)
        result = {}
        for uid in range(1, 14):
            _, rid, _, slot = struct.unpack_from("<4H", records, uid * matrix.UNIT_BYTES)
            offset = 32 * slot
            raw = tiles[offset : offset + L.MAP_ICON_STRIDE]
            assert slot and len(raw) == L.MAP_ICON_STRIDE and any(raw), (uid, slot)
            result[uid] = rid, raw
        return result, read(matrix.BG_PAL, 128)

    def leader(acted: bool) -> bytes:
        flags, rid, _, slot = struct.unpack("<4H", read(matrix.LEADER, 8))
        assert rid == 335 and 1 <= slot <= 712 and bool(flags & 2) == acted, (flags, rid, slot)
        raw = read(matrix.FIELD + 64 * slot, matrix.SIZE)
        # Compare every pixel, including the squad size and transparent outline.
        pix, inks = matrix.expect(game.arm9, bank, rid, 0, int(acted), 3)
        assert (matrix.pixels(raw, 3, 8) == inks[pix]).all(), (rid, slot, acted)
        return raw

    try:
        hz.boot_to_title(e, path, sav=ROOT / "test/fixtures/session00.sav")
        hz.start_new_game(e, scratch)
        if not hz.grind_to_deploy(e, scratch):
            raise AssertionError("could not reach the opening map")
        e.key("R", pause=1.2)
        # A new game starts with the new icons.
        shot("01-default", 1)
        before = leader(False)
        setting()
        shot("02-selector", 1, False)
        e.key("RIGHT")
        shot("03-preview", 0, False)
        e.key("B", pause=1.9)
        shot("04-cancelled", 1)
        assert leader(False) == before
        # SELECT temporarily borrows the settings screen for the cheat pages.
        setting()
        e.key("SELECT", pause=1.9)
        e.key("R", pause=0.85)
        e.key("B", pause=1.4)
        shot("05a-settings-back", 1, False)
        e.key("B", pause=1.9)
        shot("05b-menu-back", 1)
        assert leader(False) == before
        # Toggle back to stock. The old 4bpp path must be reinstated immediately.
        setting()
        e.key("RIGHT")
        accept()
        shot("06-disabled", 0)
        stock = stock_icons()
        setting()
        shot("06a-selector", 0, False)
        e.key("LEFT")
        e.key("B", pause=1.9)
        shot("06b-cancelled", 0)
        assert stock_icons() == stock
        setting()
        e.key("LEFT")
        accept()
        shot("07-enabled-again", 1)
        assert leader(False) == before
        # Save the other choice than the default, so the reload proves it was stored.
        setting()
        e.key("RIGHT")
        accept()
        e.key("START")
        e.key("DOWN")
        e.key("A", pause=2.2)
        e.key("A", pause=1.5)
        e.key("UP")
        e.key("A", pause=3.9)
        shot("08-saved", 0, False)
    finally:
        e.kill()
    saved = scratch / "slot1.sav"
    shutil.copyfile(e.workdir / "run.sav", saved)
    assert saved.read_bytes() != (ROOT / "test/fixtures/session00.sav").read_bytes()
    try:
        hz.boot_to_title(e, path, sav=saved)
        assert read(STYLE, 1)[0] == 1
        # With a valid cartridge save the title already highlights Continue.
        e.key("START", pause=2.25, count=3)
        e.key("A", pause=2.5, count=2)
        e.key("UP")
        e.key("A", pause=3.6)
        e.key("A", pause=3.0)
        shot("09-reloaded", 0)
        e.key("R", pause=1.2)
        setting()
        e.key("LEFT")
        accept()
        shot("10-ready", 1)
        assert leader(False) == before
        # The guide and the icon bank are independent payloads of guide.bin.
        e.key("START")
        e.key("UP")
        e.key("A", pause=2.1)
        shot("10a-guide", 1, False)
        e.key("B", pause=2.0)
        shot("10b-back-to-map", 1)
        assert leader(False) == before
        e.key("A", count=3)
        e.key("DOWN", count=2)
        e.key("A", hold_ms=85, pause=0.1)
        shot("11-moving", 1)
        e._frames(90)
        shot("12-before-confirm", 1)
        assert leader(False) == before
        e.key("A", pause=1.5)
        shot("13-acted", 1)
        after = leader(True)
        assert [bool(i) for i in after] == [bool(i) for i in before]
        if turn:
            assert read(TURN, 1) == b"\x01"
            e.key("START")
            e.key("A", pause=70 / 60)
            e.key("UP")
            e.key("A", pause=80 / 60)
            e._frames(1050)
            for _ in range(360):
                e.key("A", hold_ms=85, pause=0.69)
                if read(TURN, 1) == b"\x02" and e.call("video_regs")["a"][20:24] == "915a":
                    break
            else:
                raise AssertionError("could not reach the second player turn")
            e._frames(310)
            e.key("R", pause=100 / 60)
            shot("14-next-turn", 1)
            assert leader(False) == before
        if verify_matrix:
            report["debugger"] = matrix.verify(e, game.arm9, bank)
            print("Debugger checks", report["debugger"])
    finally:
        e.kill()
    receipt.write_text(json.dumps(report, indent=2) + "\n")
    print("PASS", report["sha1"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rom", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--matrix", action="store_true", help="exercise every icon via runner debugger calls")
    ap.add_argument("--turn", action="store_true", help="check action recovery on turn 2")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sdg-map-icons-") as tmp:
        run(args.rom.resolve(), args.out.resolve(), Path(tmp), args.turn, args.matrix)

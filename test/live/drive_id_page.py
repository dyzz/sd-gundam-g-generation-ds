#!/usr/bin/env python3
"""drive_id_page.py — boot to the formation (編成) character list and page
into the ID COMMAND / ID ABILITY panels, screenshotting every step.

    .venv/bin/python test/live/drive_id_page.py <rom.nds> --out DIR \
        [--script "D,A,A,R,..."]

Keys are harness key names: A/B/X/Y/L/R/U/D/LEFT/RIGHT/
START/SELECT. Screenshots land in --out as step_###.png.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as hz

ALIAS = {"U": "UP", "D": "DOWN"}


def press(emu, name, hold=0.15, settle=0.7):
    emu.key(ALIAS.get(name, name), hold_ms=int(hold * 1000), pause=settle)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("--out", required=True)
    ap.add_argument("--script", default="")
    ap.add_argument("--sav", default=None)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    display = hz.pick_display()
    emu = hz.Emulator(display)
    try:
        hz.boot_to_title(emu, Path(args.rom),
                         Path(args.sav) if args.sav else None)
        # advance past the press-START title; don't trust the classifier
        press(emu, "START", settle=1.2)
        press(emu, "START", settle=1.2)
        emu.shot(out / "step_000_menu.png")
        steps = [s.strip().upper() for s in args.script.split(",") if s.strip()]
        for i, s in enumerate(steps, 1):
            if s.startswith("WAIT"):
                emu.wait(float(s[4:] or 2))
            elif s.startswith("TAP:"):          # bottom-screen DS coordinates
                _, x, y = s.split(":")
                emu.tap(int(x), int(y) + 211, hold_ms=150, pause=0.8)
            else:
                press(emu, s)
            emu.shot(out / f"step_{i:03d}_{s.replace(':','_')}.png")
        return 0
    finally:
        emu.kill()


if __name__ == "__main__":
    raise SystemExit(main())

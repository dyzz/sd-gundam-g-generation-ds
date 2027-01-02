#!/usr/bin/env python3
"""test_battle_skip.py — START leaves a battle scene and the map keeps its cursors.

    .venv/bin/python test/live/test_battle_skip.py <rom.nds> [--double]

The map's three marker sprites (the cursor among them) are made once for a stage.  v2.3 deleted them when a
battle was skipped: the game ran on without a cursor, which no freeze test can see.  Plays New Game up to the
first battle (the way of test_combat_cutin.py), holds START in the scene and reads the sprite list on the map.

--double: the game runs at 2x (設定 游戏速度) from the opening story on. Every screen waits for its frames in the one
function Sys_WaitVBlank, so this way through story, map, battle and back covers the speed setting.

Exit 0 = the scene was left and all three are still in the list; 1 = not; 2 = no battle reached.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as hz
from test_combat_cutin import combat_nav

SPRITE_RECS, SPRITE_SIZE, NEXT = 0x021BBBB4, 0x30, 0x13     # g_SpriteS[0]: 128 records, a list of 1-based handles
ACTIVE_HEAD = 0x021BD3B4
GAME_SPEED = 0x0227E2D7                                     # the setting's byte: 1 = double
MARKERS = 0x0227F8BC                                        # g_MapView.marker[3], 8 bytes each, the handle first


def active_sprites(emu, out: Path) -> list[int]:
    recs = emu.ram_dump(SPRITE_RECS, 128 * SPRITE_SIZE, out / "recs.bin")
    h, found = emu.ram_dump(ACTIVE_HEAD, 4, out / "head.bin")[0], []
    while h and h not in found:
        found.append(h)
        h = recs[(h - 1) * SPRITE_SIZE + NEXT]
    return found


def markers(emu, out: Path) -> list[int]:
    return list(emu.ram_dump(MARKERS, 24, out / "markers.bin")[::8])


def main() -> int:
    rom = Path(sys.argv[1]).resolve()
    emu = hz.Emulator(hz.pick_display())
    out = emu.workdir / "battle_skip"
    out.mkdir(parents=True, exist_ok=True)
    try:
        hz.boot_to_title(emu, rom)
        if not hz.preflight_input(emu, out):
            return 3
        emu.key("A", hold_ms=250, pause=2.0)
        emu.wait(hz.INTRO_CRAWL_S)
        if "--double" in sys.argv[2:]:      # not before: the mode menu returns to the title in half the time
            emu.poke([f"{GAME_SPEED:x} 1 1"])
        if hz.grind_to_deploy(emu, out, tag="g") is None:
            print("could not reach the deploy map", file=sys.stderr)
            return 2
        emu.key("R", pause=1.2)
        combat_nav(emu, out)
        before, marks = active_sprites(emu, out), markers(emu, out)
        print(f"in the scene: sprites {before}, markers {marks}")
        if not all(marks) or not set(marks) <= set(before):
            print("no battle over the map: the way there has changed", file=sys.stderr)
            return 2
        emu.shot(out / "scene.png")
        emu.key("START", hold_ms=250, pause=12)
        emu.shot(out / "after.png")
        after = active_sprites(emu, out)
        print(f"after START: sprites {after}, markers {markers(emu, out)}")
        lost = [m for m in marks if m not in after]
    finally:
        emu.kill()
    print(f"VERDICT: {'FAIL, marker sprites lost: ' + str(lost) if lost else 'PASS'}   frames: {out}")
    return 1 if lost else 0


if __name__ == "__main__":
    raise SystemExit(main())

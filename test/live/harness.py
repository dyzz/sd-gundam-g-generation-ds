#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""harness.py — shared melonDS emulator harness for the live test tier.

Two backends behind one interface (`Emulator(display)` picks; override with
SDGLIVE_BACKEND=xvfb|mds):

  * xvfb (`XvfbEmulator`) — melonDS headless under Xvfb + fluxbox, driven with
    synthesized keyboard/mouse input (xte / xdotool) or the instrumented
    build's file hooks, window captures with ImageMagick `import`.  Real time.
  * mds (`MdsEmulator`) — `mds-runner`, a headless melonDS 1.1 with a JSON-RPC
    API (sibling checkout `../sdgundam-melonds-runner`, override with
    MDS_RUNNER_BIN).  Frame-stepped: `emu.wait(s)` runs s*60 frames, so a run
    is deterministic and far faster than real time; no X needed (macOS).
    Frames are padded to the Xvfb window geometry below.

Tests wait with `emu.wait()` / read the clock with `emu.now()` — never
`time.sleep()` — so both backends advance the game the same way.  Every live
test builds on this module.

Environment for the xvfb backend (installed once per machine; see test/README.md):
  * melonDS 1.1 built from source           -> /usr/local/bin/melonDS
    (override with the MELONDS_BIN environment variable)
  * Xvfb, fluxbox, xdotool, xautomation (xte), imagemagick (import)
  * Pillow + numpy in the repo venv (image comparisons)

melonDS configuration
---------------------
melonDS reads ~/.config/melonDS/melonDS.toml.  A hand-written config file
crashes melonDS's serializer, so `ensure_config()` uses generate-then-patch:
if the file is missing it launches melonDS once (headless, no ROM) so melonDS
writes its own defaults, kills it, then patches ONLY the needed keys in place:

    [Emu]                 ExternalBIOSEnable=false, DirectBoot=true
    [JIT]                 Enable=false            (determinism)
    [3D]                  Renderer=0              (software; headless-safe)
    [Instance0.Keyboard]  the 12 DS buttons -> this harness's keysyms
                          (fresh configs default every binding to -1 =
                          UNBOUND, silently dropping all input!)
    [Instance0.Gdb]       Enabled=true + ARM9/ARM7 ports (for the freeze test)

Window geometry: melonDS 1.1 opens a 256x403 window — a ~19px menu bar, then
the two 256x192 DS screens (top: y 19..211, bottom: y 211..403).  All crop
constants below use that geometry.

Savestate warning
-----------------
A melonDS savestate restores the code image (arm9) AND the loaded stage data
into emulated RAM.  Loading a savestate made on a DIFFERENT build silently
replaces the ROM-under-test's code/data with the savestate's — every "fix
verified" against a foreign savestate is testing the WRONG bytes.  Live tests
therefore boot FRESH (DirectBoot) and use cartridge .sav files (test/fixtures/)
for progress; savestates are only ever created and consumed within one run.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

MELONDS_BIN = os.environ.get("MELONDS_BIN", "/usr/local/bin/melonDS")
MELON_CFG = Path(os.environ.get("HOME", "/root")) / ".config/melonDS/melonDS.toml"

TEST_DIR = Path(__file__).resolve().parent.parent
GOLDEN = TEST_DIR / "golden"
FIXTURES = TEST_DIR / "fixtures"

# DS button -> X keysym (must match the [Instance0.Keyboard] map below)
BTN = {"A": "x", "B": "z", "X": "s", "Y": "a", "L": "q", "R": "w",
       "START": "Return", "SELECT": "space",
       "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right"}

# DS button -> bit in the instrumented-build inject mask (active-high).
# The local melonDS build carries a file-based input hook (EmuThread.cpp):
# each frame it reads /tmp/melon_inject ("<pressedmask_hex> <touch01> <dsx> <dsy>")
# and overrides the pad state — the reliable input path under Xvfb, where
# synthesized X keyboard events do not reach the emulated ARM7 pad service.
BTN_BIT = {"A": 0x001, "B": 0x002, "SELECT": 0x004, "START": 0x008,
           "RIGHT": 0x010, "LEFT": 0x020, "UP": 0x040, "DOWN": 0x080,
           "R": 0x100, "L": 0x200, "X": 0x400, "Y": 0x800}
INJECT_PATH = Path("/tmp/melon_inject")
_INJECT_OK: bool | None = None


def inject_available() -> bool:
    """True when the melonDS binary carries the file-input hook."""
    global _INJECT_OK
    if _INJECT_OK is None:
        try:
            _INJECT_OK = b"/tmp/melon_inject" in Path(MELONDS_BIN).read_bytes()
        except Exception:
            _INJECT_OK = False
    return _INJECT_OK


def _inject_write(pressed_mask: int, touch: int = 0, x: int = 0, y: int = 0) -> None:
    tmp = INJECT_PATH.with_suffix(".tmp")
    tmp.write_text(f"{pressed_mask:x} {touch} {x} {y}\n")
    tmp.replace(INJECT_PATH)


def _inject_clear() -> None:
    try:
        INJECT_PATH.unlink()
    except FileNotFoundError:
        pass
# DS button -> Qt key code written into melonDS.toml
MELON_KEYMAP = {"A": 88, "B": 90, "Select": 32, "Start": 16777220,
                "Right": 16777236, "Left": 16777234, "Up": 16777235, "Down": 16777237,
                "R": 87, "L": 81, "X": 83, "Y": 65}

# window crops (left, top, right, bottom) in the 256x403 melonDS window
WHOLE_WINDOW = (0, 0, 256, 403)
SCREENS = (0, 19, 256, 403)             # both DS screens, without the menu bar
TOP_SCREEN = (0, 19, 256, 211)
BOTTOM_SCREEN = (0, 211, 256, 403)
DIALOGUE_TEXT = (0, 348, 256, 396)      # the two rendered ADV dialogue lines
SPEAKER_LINE = (0, 348, 256, 372)       # the upper speaker/nameplate line
INFO_PAGE = (0, 211, 256, 403)          # whole lower screen = unit-info page
NEWGAME_BUTTON = (129, 283)             # the New Game button on the title menu


def log(*a):
    print("[live]", *a, file=sys.stderr, flush=True)


def state_path(display: int) -> Path:
    return Path(f"/tmp/sdglive_{display}_state.json")


# =============================================================================
# melonDS config bootstrap (generate-then-patch)
# =============================================================================
def _patch_toml(path: Path, want: dict) -> bool:
    """Section-aware key patch of a melonDS toml.  `want` maps section name
    ('' = top level) -> {key: value-string}.  Only listed keys are touched;
    missing keys are appended at the section end.  Returns True if changed."""
    lines = path.read_text().splitlines()
    out, changed = [], False
    cur = ""
    pending = dict(want)

    def flush(section):
        nonlocal changed
        for k, v in pending.pop(section, {}).items():
            out.append(f"{k} = {v}")
            changed = True

    seen_in = {s: set() for s in want}
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            if cur in pending:
                miss = {k: v for k, v in want[cur].items() if k not in seen_in.get(cur, set())}
                if miss:
                    pending[cur] = miss
                    flush(cur)
                else:
                    pending.pop(cur, None)
            cur = s[1:-1]
            out.append(ln)
            continue
        m = re.match(r"^(\w+)\s*=", s)
        if m and cur in want and m.group(1) in want[cur]:
            k = m.group(1)
            seen_in.setdefault(cur, set()).add(k)
            new = f"{k} = {want[cur][k]}"
            if s != new:
                out.append(new)
                changed = True
            else:
                out.append(ln)
            continue
        out.append(ln)
    if cur in pending:
        miss = {k: v for k, v in want[cur].items() if k not in seen_in.get(cur, set())}
        if miss:
            pending[cur] = miss
            flush(cur)
        else:
            pending.pop(cur, None)
    for sec, kv in pending.items():
        out.append(f"[{sec}]")
        for k, v in kv.items():
            out.append(f"{k} = {v}")
        changed = True
    if changed:
        path.write_text("\n".join(out) + "\n")
    return changed


def ensure_config(gdb_ports: tuple[int, int] | None = None) -> None:
    """Make sure ~/.config/melonDS/melonDS.toml exists and carries the settings
    the harness depends on.  If absent, let melonDS GENERATE its defaults first
    (a fully hand-written file crashes melonDS's serializer), then patch."""
    if not MELON_CFG.exists():
        log("melonDS config missing — generating defaults (brief headless launch)")
        disp = pick_display()
        xvfb = subprocess.Popen(["Xvfb", f":{disp}", "-screen", "0", "640x480x24", "-nolisten", "tcp"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)
        env = dict(os.environ, DISPLAY=f":{disp}")
        mel = subprocess.Popen([MELONDS_BIN], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # melonDS only writes melonDS.toml on a GRACEFUL quit (closeEvent /
        # end of exec()), which SIGTERM/SIGKILL skip.  It installs a SIGINT
        # handler that runs the clean-shutdown path, so give it a moment to come
        # up, then SIGINT it and wait for the config to land.
        time.sleep(6.0)
        mel.send_signal(signal.SIGINT)
        for _ in range(40):
            if MELON_CFG.exists():
                break
            time.sleep(0.5)
        mel.terminate()
        time.sleep(0.5)
        mel.kill()
        xvfb.terminate()
        if not MELON_CFG.exists():
            raise RuntimeError("melonDS did not generate its config file "
                               f"({MELON_CFG}); is {MELONDS_BIN} runnable?")
    want = {
        "Emu": {"ExternalBIOSEnable": "false", "DirectBoot": "true"},
        "JIT": {"Enable": "false"},
        "3D": {"Renderer": "0"},
        "Instance0.Keyboard": {k: str(v) for k, v in MELON_KEYMAP.items()},
    }
    if gdb_ports:
        want["Instance0.Gdb"] = {"Enabled": "true"}
        want["Instance0.Gdb.ARM9"] = {"Port": str(gdb_ports[0]), "BreakOnStartup": "false"}
        want["Instance0.Gdb.ARM7"] = {"Port": str(gdb_ports[1]), "BreakOnStartup": "false"}
    if _patch_toml(MELON_CFG, want):
        log(f"patched melonDS config ({MELON_CFG})")


# =============================================================================
# display management
# =============================================================================
def pick_display() -> int:
    used = set()
    for p in Path("/tmp/.X11-unix").glob("X*"):
        try:
            used.add(int(p.name[1:]))
        except ValueError:
            pass
    for p in Path("/tmp").glob("sdglive_*_state.json"):
        try:
            used.add(int(p.name.split("_")[1]))
        except (ValueError, IndexError):
            pass
    for n in range(151, 240):
        if n not in used:
            return n
    raise RuntimeError("no free X display number found")


def kill_display(display: int) -> None:
    p = state_path(display)
    if p.exists():
        try:
            s = json.loads(p.read_text())
            for k in ("pid", "fluxbox_pid", "xvfb_pid"):
                if s.get(k):
                    try:
                        os.kill(int(s[k]), 9)
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            p.unlink()
        except Exception:
            pass
    subprocess.run(["pkill", "-9", "-f", f"Xvfb :{display}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for lock in (f"/tmp/.X{display}-lock", f"/tmp/.X11-unix/X{display}"):
        try:
            os.unlink(lock)
        except FileNotFoundError:
            pass


# =============================================================================
# the emulator session
# =============================================================================
class XvfbEmulator:
    """One headless melonDS session on a private X display."""

    def __init__(self, display: int, workdir: Path | None = None):
        self.display = display
        self.env = dict(os.environ, DISPLAY=f":{display}")
        self.workdir = Path(workdir) if workdir else Path(f"/tmp/sdglive_{display}")
        self.state: dict = {}

    # -- lifecycle -------------------------------------------------------------
    def launch(self, rom: Path, sav: Path | None = None, timeout: float = 30.0):
        """Kill anything on this display, start Xvfb + fluxbox + melonDS with a
        private copy of the ROM (so stray .sav/.ml* never leak between runs),
        optionally seeding a cartridge save next to it."""
        ensure_config()
        kill_display(self.display)
        _inject_clear()          # never leak a previous run's pressed state
        self.workdir.mkdir(parents=True, exist_ok=True)
        run_rom = self.workdir / "run.nds"
        shutil.copy(rom, run_rom)
        for ext in (".sav", ".ml1", ".ml2", ".ml3", ".ml8"):
            p = run_rom.with_suffix(ext)
            if p.exists():
                p.unlink()
        if sav:
            shutil.copy(sav, run_rom.with_suffix(".sav"))
        disp = f":{self.display}"
        log(f"launching Xvfb {disp} + fluxbox + melonDS ({Path(rom).name}"
            + (f", save={Path(sav).name}" if sav else "") + ")")
        xvfb = subprocess.Popen(["Xvfb", disp, "-screen", "0", "1024x768x24", "-nolisten", "tcp"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        flux = subprocess.Popen(["fluxbox"], env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        mlog = open(self.workdir / "melonds.log", "wb")
        mel = subprocess.Popen([MELONDS_BIN, str(run_rom)], env=self.env,
                               stdout=mlog, stderr=subprocess.STDOUT)
        wid = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = subprocess.run(["xdotool", "search", "--name", "melonDS"],
                               env=self.env, capture_output=True, text=True)
            for w in [int(x) for x in r.stdout.split() if x.strip()]:
                g = subprocess.run(["xdotool", "getwindowgeometry", str(w)],
                                   env=self.env, capture_output=True, text=True).stdout
                m = re.search(r"Geometry:\s*(\d+)x(\d+)", g)
                if m and int(m.group(1)) >= 200 and int(m.group(2)) >= 300:
                    wid = w
                    break
            if wid:
                break
            time.sleep(0.5)
        if wid is None:
            kill_display(self.display)
            raise RuntimeError("melonDS window did not appear (see melonds.log)")
        time.sleep(2.0)
        self.state = {"display": f":{self.display}", "pid": mel.pid, "wid": wid,
                      "rom": str(run_rom), "xvfb_pid": xvfb.pid, "fluxbox_pid": flux.pid}
        state_path(self.display).write_text(json.dumps(self.state, indent=1))
        self.focus()
        log(f"emulator up: pid={mel.pid} wid={wid}")

    def kill(self):
        kill_display(self.display)
        _inject_clear()

    # -- input -------------------------------------------------------------------
    def focus(self):
        wid = str(self.state["wid"])
        subprocess.run(["xdotool", "windowactivate", wid], env=self.env, capture_output=True)
        subprocess.run(["xdotool", "windowfocus", wid], env=self.env, capture_output=True)
        time.sleep(0.15)

    def key(self, name: str, hold_ms: int = 140, pause: float = 0.5, count: int = 1):
        """Press a DS button.  The key is HELD ~140ms — an instantaneous tap is
        too short for the game loop to sample reliably (dropped inputs).

        Preferred path: the instrumented build's /tmp/melon_inject file hook
        (X-synthesized keys do not reach the emulated pad in this environment).
        Falls back to xte when the binary lacks the hook."""
        bit = BTN_BIT.get(name.upper())
        if inject_available() and bit is not None:
            for _ in range(count):
                _inject_write(bit)
                time.sleep(max(hold_ms, 60) / 1000.0)
                _inject_write(0)
                time.sleep(pause)
            return
        ks = BTN.get(name.upper(), name)
        for _ in range(count):
            self.focus()
            subprocess.run(["xte", f"keydown {ks}", f"usleep {hold_ms * 1000}", f"keyup {ks}"],
                           env=self.env, capture_output=True)
            time.sleep(pause)

    def tap(self, x: int, y: int, hold_ms: int = 250, pause: float = 0.6):
        """Touch a WINDOW-coordinate point (bottom DS screen starts at y=211).

        Preferred path: the /tmp/melon_inject hook (touch coords are native
        bottom-screen coords: dsx = x, dsy = y - 211). Fallback: xdotool+xte."""
        if inject_available() and y >= 211:
            _inject_write(0, 1, max(0, min(255, int(x))), max(0, min(191, int(y) - 211)))
            time.sleep(max(hold_ms, 80) / 1000.0)
            _inject_write(0, 0, 0, 0)
            time.sleep(pause)
            return
        self.focus()
        wid = str(self.state["wid"])
        subprocess.run(["xdotool", "mousemove", "--window", wid, "--sync", str(x), str(y)],
                       env=self.env, capture_output=True)
        time.sleep(0.1)
        subprocess.run(["xte", "mousedown 1", f"usleep {hold_ms * 1000}", "mouseup 1"],
                       env=self.env, capture_output=True)
        time.sleep(pause)

    # -- capture -------------------------------------------------------------------
    def shot(self, path: Path, retries: int = 3) -> bool:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        wid = str(self.state["wid"])
        for _ in range(retries):
            subprocess.run(["import", "-window", wid, str(path)],
                           env=self.env, capture_output=True, timeout=20)
            if path.exists() and path.stat().st_size > 0:
                return True
            time.sleep(0.4)
        return False

    # -- savestates (single-run scratch only; see the module docstring) -------------
    def save_state(self, slot: int = 8):
        self.focus()
        subprocess.run(["xte", "keydown Shift_L", f"keydown F{slot}", "usleep 150000",
                        f"keyup F{slot}", "keyup Shift_L"], env=self.env, capture_output=True)
        time.sleep(0.8)

    def load_state(self, slot: int = 8):
        self.key(f"F{slot}", pause=1.6)

    # -- emulated time + RAM hooks (the interface MdsEmulator shares) -----------------
    def wait(self, seconds: float):
        """Let the game run `seconds` (wall clock: melonDS runs in real time)."""
        time.sleep(seconds)

    def now(self) -> float:
        return time.time()

    def input_hooks_available(self) -> bool:
        return inject_available()

    def ram_hooks_available(self) -> bool:
        try:
            blob = Path(MELONDS_BIN).read_bytes()
            return b"/tmp/melon_poke" in blob and b"/tmp/melon_dump" in blob
        except Exception:
            return False

    def poke(self, lines: list[str]):
        """Force ARM9 RAM every frame: each line is "<hexaddr> <hexval> <size>"."""
        POKE_PATH.write_text("\n".join(lines) + "\n")

    def poke_stop(self):
        try:
            POKE_PATH.unlink()
        except FileNotFoundError:
            pass

    def ram_dump(self, addr: int, length: int, out: Path, tries: int = 140) -> bytes:
        """One-shot ARM9-RAM snapshot via the dump hook; returns the bytes."""
        out = Path(out)
        if out.exists():
            out.unlink()
        DUMP_PATH.write_text(f"{addr:x} {length:x} {out}\n")
        for _ in range(tries):
            time.sleep(0.1)
            if out.exists() and out.stat().st_size >= length:
                return out.read_bytes()
        return out.read_bytes() if out.exists() else b""

    def arm9_pc(self) -> int | None:
        """No direct register access here (test_combat_cutin attaches gdb)."""
        return None

    def speed_fps(self) -> int | None:
        """Emulated fps from the melonDS window title ("[60/60] …")."""
        name = subprocess.run(["xdotool", "getwindowname", str(self.state["wid"])],
                              env=self.env, capture_output=True, text=True).stdout.strip()
        m = re.match(r"\[(\d+)/(\d+)\]", name)
        return int(m.group(1)) if m else 0


# ARM9-RAM cheat hooks of the instrumented Xvfb melonDS build
POKE_PATH = Path("/tmp/melon_poke")
DUMP_PATH = Path("/tmp/melon_dump")


# =============================================================================
# mds-runner backend (macOS / no X): headless melonDS 1.1 with a JSON-RPC API
# =============================================================================
MDS_RUNNER_BIN = os.environ.get(
    "MDS_RUNNER_BIN",
    str(TEST_DIR.parent.parent / "sdgundam-melonds-runner" / "build" / "mds-runner"))
FPS = 60
MENU_BAR_H = 19            # the Xvfb window's menu bar; mds frames are padded to match

# harness DS button names -> runner keys
_MDS_KEY = {"A": "a", "B": "b", "X": "x", "Y": "y", "L": "l", "R": "r",
            "START": "start", "SELECT": "select",
            "UP": "up", "DOWN": "down", "LEFT": "left", "RIGHT": "right"}


def backend() -> str:
    """'xvfb' (the Linux harness) or 'mds' (mds-runner).  SDGLIVE_BACKEND wins;
    otherwise Xvfb + melonDS when installed, else mds-runner when built."""
    b = os.environ.get("SDGLIVE_BACKEND")
    if b:
        return b
    if shutil.which("Xvfb") and Path(MELONDS_BIN).exists():
        return "xvfb"
    return "mds" if Path(MDS_RUNNER_BIN).exists() else "xvfb"


class MdsEmulator:
    """One headless mds-runner session.  Same interface as XvfbEmulator, but the
    emulator only advances when told to: every pause/wait runs that many frames
    (60 per second), so a run is deterministic and much faster than real time.
    Screenshots are padded to the 256x403 Xvfb window geometry (19-row menu bar)
    so every crop constant and golden image in this module applies unchanged."""

    def __init__(self, display: int, workdir: Path | None = None):
        self._lock = None
        if workdir is None:
            display = self._claim(display)
        self.display = display
        self.workdir = Path(workdir) if workdir else Path(f"/tmp/sdglive_{display}")
        self.proc: subprocess.Popen | None = None
        self.sock = None
        self.file = None
        self._id = 0
        self.frame = 0
        self.pokes: list[tuple[int, bytes]] = []

    def _claim(self, start: int) -> int:
        """The first session number from ``start`` that no other live process holds.
        pick_display() only sees Xvfb sockets, so on a machine without X every run got
        the same number and shared /tmp/sdglive_<n>: run.nds, the .sav and the
        savestates of parallel runs overwrote each other (a load_state then restored
        another build's RAM).  The lock is held for the life of this process and the
        OS drops it when the process ends, even after a crash."""
        import fcntl
        for n in range(start, start + 200):
            f = open(f"/tmp/sdglive_{n}.lock", "w")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                f.close()
                continue
            self._lock = f
            if n != start:
                log(f"session {start} is in use by another run: using {n}")
            return n
        raise RuntimeError("no free live-test session number")

    # -- JSON-RPC ------------------------------------------------------------------
    def call(self, method: str, **params):
        self._id += 1
        self.file.write((json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method,
                                     "params": params}) + "\n").encode())
        self.file.flush()
        while True:
            line = self.file.readline()
            if not line:
                raise RuntimeError("mds-runner closed the connection")
            msg = json.loads(line)
            if "id" not in msg:                  # notification (breakpoint stop)
                if msg.get("method") == "stopped":
                    self.call("continue")
                continue
            if msg["id"] != self._id:
                continue
            if "error" in msg:
                raise RuntimeError(f"mds-runner {method}: {msg['error'].get('message')}")
            return msg["result"]

    # -- lifecycle -------------------------------------------------------------------
    def launch(self, rom: Path, sav: Path | None = None, timeout: float = 20.0):
        import socket
        self.kill()
        self.workdir.mkdir(parents=True, exist_ok=True)
        run_rom = self.workdir / "run.nds"
        shutil.copy(rom, run_rom)
        args = [MDS_RUNNER_BIN, "--rom", str(run_rom)]
        run_sav = run_rom.with_suffix(".sav")
        if run_sav.exists():
            run_sav.unlink()
        if sav:                                  # the runner writes the save back: use a copy
            shutil.copy(sav, run_sav)
            args += ["--save", str(run_sav)]
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        args += ["--port", str(port)]
        log(f"launching mds-runner ({Path(rom).name}"
            + (f", save={Path(sav).name}" if sav else "") + f", port {port})")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                     stderr=open(self.workdir / "mds-runner.log", "wb"))
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                if self.proc.poll() is not None or time.time() > deadline:
                    raise RuntimeError("mds-runner did not come up (see mds-runner.log)")
                time.sleep(0.1)
        self.sock.settimeout(600)
        self.file = self.sock.makefile("rwb")
        self.frame = 0
        self.pokes = []

    def kill(self):
        if self.file is not None:
            try:
                self.call("quit")
            except Exception:
                pass
            for h in (self.file, self.sock):
                try:
                    h.close()
                except Exception:
                    pass
            self.file = self.sock = None
        if self.proc is not None:
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None

    # -- time ------------------------------------------------------------------------
    def _frames(self, n: int):
        n = max(0, int(n))
        if self.pokes:                           # re-force the pokes before every frame
            for _ in range(n):
                for addr, data in self.pokes:
                    self.call("write_mem", addr=addr, hex=data.hex())
                self.call("run_frames", n=1)
        elif n:
            self.call("run_frames", n=n)
        self.frame += n

    def wait(self, seconds: float):
        self._frames(round(seconds * FPS))

    def now(self) -> float:
        return self.frame / FPS

    # -- input -----------------------------------------------------------------------
    def key(self, name: str, hold_ms: int = 140, pause: float = 0.5, count: int = 1):
        k = _MDS_KEY.get(name.upper())
        if k is None:
            raise ValueError(f"mds backend: no DS button for key {name!r}")
        for _ in range(count):
            self.call("set_keys", keys=[k])
            self._frames(max(1, round(hold_ms * FPS / 1000)))
            self.call("set_keys", keys=[])
            self._frames(round(pause * FPS))

    def tap(self, x: int, y: int, hold_ms: int = 250, pause: float = 0.6):
        """Touch a WINDOW-coordinate point (bottom DS screen starts at y=211)."""
        self.call("touch", x=max(0, min(255, int(x))), y=max(0, min(191, int(y) - 211)))
        self._frames(max(1, round(hold_ms * FPS / 1000)))
        self.call("release_touch")
        self._frames(round(pause * FPS))

    # -- capture -----------------------------------------------------------------------
    def shot(self, path: Path, retries: int = 1) -> bool:
        from PIL import Image
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = path.with_name(path.stem + ".screens.png")
        self.call("screenshot", path=str(raw.resolve()))
        win = Image.new("RGB", (256, 192 * 2 + MENU_BAR_H))
        win.paste(Image.open(raw).convert("RGB"), (0, MENU_BAR_H))
        win.save(path)
        raw.unlink()
        return True

    # -- savestates ----------------------------------------------------------------------
    def _state_path(self, slot: int) -> Path:
        return (self.workdir / f"state{slot}.mst").resolve()

    def save_state(self, slot: int = 8):
        self.call("save_state", path=str(self._state_path(slot)))

    def load_state(self, slot: int = 8):
        self.call("load_state", path=str(self._state_path(slot)))

    # -- RAM / registers -------------------------------------------------------------------
    def input_hooks_available(self) -> bool:
        return True

    def ram_hooks_available(self) -> bool:
        return True

    def poke(self, lines: list[str]):
        """Force ARM9 RAM before every frame: each line is "<hexaddr> <hexval> <size>"."""
        self.pokes = []
        for ln in lines:
            a, v, n = ln.split()
            self.pokes.append((int(a, 16), int(v, 16).to_bytes(int(n), "little")))

    def poke_stop(self):
        self.pokes = []

    def ram_dump(self, addr: int, length: int, out: Path, tries: int = 0) -> bytes:
        data = bytes.fromhex(self.call("read_mem", addr=addr, len=length)["hex"])
        Path(out).write_bytes(data)
        return data

    def arm9_pc(self) -> int | None:
        return int(self.call("regs", cpu=9)["r15"], 16)

    def speed_fps(self) -> int | None:
        """Not meaningful: the runner is frame-stepped, not real time."""
        return None


def Emulator(display: int, workdir: Path | None = None):
    """The live-test emulator session for this machine (see backend())."""
    if backend() == "mds":
        return MdsEmulator(display, workdir)
    return XvfbEmulator(display, workdir)


# =============================================================================
# image helpers (Pillow + numpy, imported lazily)
# =============================================================================
def _np():
    import numpy as np
    return np


def load_gray(path):
    np = _np()
    from PIL import Image
    return np.asarray(Image.open(path).convert("L"), dtype=np.float32)


def crop(arr, box):
    l, t, r, b = box
    h, w = arr.shape
    return arr[max(0, t):min(h, b), max(0, l):min(w, r)]


def mean_luma(arr, box=None):
    a = crop(arr, box) if box else arr
    return float(_np().mean(a))


def luma_std(arr, box=None):
    a = crop(arr, box) if box else arr
    return float(_np().std(a))


def region_mae(img_a, img_b, box):
    """Mean-abs-error between the same region of two frames at NATIVE resolution
    (preserves per-glyph detail — a coarse downscale averages garble away).
    If shapes differ the second crop is resized to the first's shape."""
    np = _np()
    a, b = crop(img_a, box), crop(img_b, box)
    if a.shape != b.shape:
        from PIL import Image
        b = np.asarray(Image.fromarray(b.astype("uint8")).resize(
            (a.shape[1], a.shape[0]), Image.BILINEAR), dtype=np.float32)
    return float(np.mean(np.abs(a - b)))


def frame_delta(img_a, img_b, box=None, size=64):
    """Coarse whole-frame change measure (64px downscale MAE) — freeze detection."""
    np = _np()
    from PIL import Image

    def small(arr):
        a = crop(arr, box) if box else arr
        im = Image.fromarray(a.astype("uint8")).resize((size, size), Image.BILINEAR)
        return np.asarray(im, dtype=np.float32)
    return float(np.mean(np.abs(small(img_a) - small(img_b))))


def template_mae(frame, template, box):
    """MAE between a window crop and a golden template image (shape-matched)."""
    np = _np()
    a = crop(frame, box)
    b = template
    if a.shape != b.shape:
        from PIL import Image
        b = np.asarray(Image.fromarray(b.astype("uint8")).resize(
            (a.shape[1], a.shape[0]), Image.BILINEAR), dtype=np.float32)
    return float(np.mean(np.abs(a - b)))


# =============================================================================
# shared navigation: fresh boot -> title -> New Game -> first dialogue
# =============================================================================
TITLE_WAIT_S = 13          # boot logos -> title screen
INTRO_CRAWL_S = 34         # New Game -> intro crawl -> first ADV scene


def boot_to_title(emu: Emulator, rom: Path, sav: Path | None = None):
    emu.launch(rom, sav=sav)
    log(f"waiting ~{TITLE_WAIT_S}s for the title screen …")
    emu.wait(TITLE_WAIT_S)


def menu_state(frame) -> str:
    """Classify the bottom screen: 'menu' (title main menu: three button bars),
    'title' (press-START prompt bar), or 'other'.

    Measured signatures (row means over x 40..220, window coords):
      * menu:  button-1 bar y 243..251 bright (~130+), no prompt bar at y 311..319
      * title: prompt bar y 311..319 very bright (~180+), y 243..251 dark (<110)
    """
    np = _np()
    band = frame[:, 40:220]
    b1 = float(np.mean(band[243:251]))
    prompt = float(np.mean(band[311:319]))
    if prompt > 170:
        return "title"
    if b1 > 118:
        return "menu"
    return "other"


def goto_main_menu(emu: Emulator, out: Path, presses: int = 10) -> bool:
    """From the title screen, press START (retrying — the first press after
    boot is often swallowed) until the main menu's button bars appear."""
    out.mkdir(parents=True, exist_ok=True)
    for i in range(presses):
        emu.key("START", hold_ms=250, pause=2.2)
        p = out / f"menu_try{i}.png"
        if not emu.shot(p):
            continue
        st = menu_state(load_gray(p))
        if st == "menu":
            log(f"main menu reached after {i + 1} START press(es)")
            return True
    log("main menu NOT reached (input not being accepted?)")
    return False


class InputEnvironmentError(RuntimeError):
    """The EMULATION ENVIRONMENT is not accepting game input (not a ROM bug)."""


def preflight_input(emu: Emulator, out: Path, presses: int = 6) -> bool:
    """Verify the environment can actually DRIVE the game: from the title
    screen, press START until the bottom screen flips from the title art to the
    main menu.  Returns True when the menu appears.

    WHY THIS EXISTS: every input layer can look healthy (X delivers key events,
    the emulator's key mapping fires, the emulated KEYINPUT register reflects
    the press) and the game can still sit on 'press START' if the emulated
    ARM7-side input service never comes up — an emulator/host-environment
    fault.  When that happens EVERY interactive test would fail identically
    while the ROM is fine, so interactive tests run this preflight and exit
    with code 3 (environment, not a verdict) instead of failing the build.
    The no-input render checks (test_boot_render.py) still gate the ROM."""
    for i in range(presses):
        emu.key("START", hold_ms=250, pause=2.2)
        p = out / f"preflight_{i}.png"
        emu.shot(p)
        if menu_state(load_gray(p)) == "menu":
            log(f"input preflight OK (main menu after {i + 1} press(es))")
            return True
    log("input preflight FAILED — the game never left the title under START presses")
    return False


def start_new_game(emu: Emulator, out: Path | None = None):
    """From the title screen: START (retried) -> main menu -> confirm the
    pre-highlighted はじめから (New Game) with A -> intro crawl."""
    scratch = out or (emu.workdir / "nav")
    if not goto_main_menu(emu, scratch):
        # legacy fallback: blind tap (old environments without the inject hook)
        emu.key("START", pause=2.5)
        emu.tap(*NEWGAME_BUTTON)
    else:
        emu.key("A", hold_ms=250, pause=2.0)
    log(f"New Game confirmed; waiting ~{INTRO_CRAWL_S}s intro crawl …")
    emu.wait(INTRO_CRAWL_S)


# g_EventData, the running event script's state (fixed RAM, the same in every edition)
EV_FLAGS = 0x0227D3C4       # u32; bit 3: a choice is on screen
EV_CHOICE = 0x0227D3CE      # u8: the answer to the last choice, 0 = first option


class JoinError(RuntimeError):
    """The first stage's choice did not take the wanted option (navigation, not a ROM verdict)."""


def answer_join(emu: Emulator, out: Path, tag: str = "grind", second: bool = True) -> bool:
    """If the first stage's one choice (command from the ship / go out in an MS) is on
    screen, take option 2 (Char's own squad, the one the combat tests use) or 1 and
    return True; else return False.  Read from the event state in RAM, not from the
    picture: a golden crop of the box went stale with every wording or plate change."""
    ram = Path(out) / f"{tag}_ram.bin"
    if not int.from_bytes(emu.ram_dump(EV_FLAGS, 4, ram), "little") & 8:
        return False
    emu.wait(3.0)                           # keys are ignored until both options are typed
    if second:
        emu.key("DOWN", pause=0.5)
    emu.shot(Path(out) / f"{tag}_join.png")
    emu.key("A", hold_ms=250, pause=0.6)
    if emu.ram_dump(EV_CHOICE, 1, ram)[0] != int(second):   # written when the choice is confirmed
        raise JoinError(f"JOIN choice: option {1 + second} was not taken")
    return True


def grind_to_deploy(emu: Emulator, out: Path, max_steps: int = 400,
                    join_second_option: bool = True, tag: str = "grind"):
    """Advance the (long, scripted) first-stage intro with A presses until the
    deploy map (bottom-screen luma > 95), answering the choice (answer_join).
    Returns the deploy frame path or None."""
    joined = False
    for i in range(max_steps):
        emu.key("A", pause=0.45)
        p = out / f"{tag}_{i:03d}.png"
        emu.shot(p)
        if not joined and answer_join(emu, out, tag, join_second_option):
            joined = True
            log(f"JOIN choice answered at step {i}")
            continue
        if joined and mean_luma(load_gray(p), BOTTOM_SCREEN) > 95.0:
            log(f"deploy map reached at step {i}")
            return p
    log("deploy map NOT reached within the step budget")
    return None

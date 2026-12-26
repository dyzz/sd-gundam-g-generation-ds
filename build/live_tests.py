#!/usr/bin/env python3
"""Play the built ROMs in the emulator: the live tests of test/live, side by side.

    .venv/bin/python build/live_tests.py zh=zh.nds [tw=…] [hk=…] [en=…] [--results live.json] [--again]

Every edition runs the boot test, opening story, a battle cut-in, map settings and the smoke stages
(TESTS). mds-runner advances frame by frame, so the results do not depend on the load of the machine.
A ROM that passed keeps its result in --results until the ROM, the tests or the emulator change.
Needs mds-runner: MDS_RUNNER_BIN, or ../sdgundam-melonds-runner/build/mds-runner. Exit 1 if a test
fails, 3 if there is no emulator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LIVE = REPO / "test/live"
RUNNER = Path(os.environ.get("MDS_RUNNER_BIN", REPO.parent / "sdgundam-melonds-runner/build/mds-runner"))
STAGE_SHARDS = 4
TESTS = {
    **{f"stages {k}/{STAGE_SHARDS}": ("test_stage_start.py", "--shard", f"{k}/{STAGE_SHARDS}")
       for k in range(1, STAGE_SHARDS + 1)},
    "map icons": ("test_map_icons.py",),
    "story": ("test_dialogue_grind.py",),
    "battle": ("test_combat_cutin.py",),
    "boot": ("test_boot_smoke.py",),
}                                                   # the longest first
TIMEOUT = 600
JOBS = 4                                            # emulators at once: each keeps a core busy


def available() -> bool:
    return RUNNER.exists()


def _sha(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def setup() -> str:
    """what a kept result depends on beside the ROM: tests, their fixtures and goldens, the emulator"""
    h = hashlib.sha1(_sha(RUNNER).encode())
    for p in sorted([*LIVE.glob("*.py"), *(REPO / "test/fixtures").rglob("*"), *(REPO / "test/golden").rglob("*.png")]):
        if p.is_file():
            h.update(f"{p.relative_to(REPO)} {_sha(p)}\n".encode())
    return h.hexdigest()


class Live:
    """the tests of several ROMs over one pool: add() them, then run()"""

    def __init__(self, results: Path, logs: Path, jobs: int | None = None, again: bool = False, say=print):
        self.results, self.logs, self.again, self.say = results, logs, again, say
        self.workers = jobs or JOBS
        self.lock, self.setup, self.todo = threading.Lock(), setup(), []
        logs.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict:
        try:
            kept = json.loads(self.results.read_text())
        except (OSError, ValueError):
            return {}
        return kept["passed"] if kept.get("setup") == self.setup else {}

    def missing(self, rom: Path) -> list[str]:
        """the tests this ROM has not passed yet"""
        done = self._load().get(_sha(rom), {})
        return [t for t in TESTS if self.again or t not in done]

    def add(self, name: str, rom: Path) -> None:
        todo = self.missing(rom)
        if not todo:
            self.say(f"{name}: live tests passed before on this ROM")
        self.todo += [(name, rom, _sha(rom), t) for t in todo]

    def _run(self, name: str, rom: Path, sha: str, test: str) -> str | None:
        log = self.logs / f"live-{name}-{test.replace(' ', '-').replace('/', 'of')}.log"
        script, *more = TESTS[test]
        if script == "test_map_icons.py":
            more.extend(["--out", str(log.with_suffix("").resolve())])
        env = {**os.environ, "SDGLIVE_BACKEND": "mds", "MDS_RUNNER_BIN": str(RUNNER), "PYTHONDONTWRITEBYTECODE": "1"}
        t0 = time.time()
        with log.open("w") as out:
            try:
                rc = subprocess.run([sys.executable, str(LIVE / script), str(rom), *more], cwd=REPO, env=env,
                                    stdout=out, stderr=subprocess.STDOUT, timeout=TIMEOUT).returncode
            except subprocess.TimeoutExpired:
                rc = f"no end in {TIMEOUT} s"
        if rc != 0:
            return f"{name} {test}: {rc}, log {log}"
        with self.lock:
            kept = self._load()
            kept.setdefault(sha, {})[test] = round(time.time() - t0, 1)
            self.results.write_text(json.dumps({"setup": self.setup, "passed": kept}, indent=1) + "\n")
        return None

    def run(self) -> list[str]:
        """play them, the longest tests first -> the failures"""
        todo = sorted(self.todo, key=lambda x: list(TESTS).index(x[3]))
        with ThreadPoolExecutor(self.workers) as pool:
            results = list(pool.map(lambda x: self._run(*x), todo))
        for name in dict.fromkeys(x[0] for x in self.todo):
            mine = [r for x, r in zip(todo, results) if x[0] == name]
            self.say(f"{name}: {mine.count(None)}/{len(mine)} live tests pass")
        return [r for r in results if r]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("roms", nargs="+", help="<edition>=<ROM>")
    ap.add_argument("--results", type=Path, default=REPO / "work/live.json")
    ap.add_argument("--jobs", type=int, default=JOBS, help="emulators at once (default: %(default)s)")
    ap.add_argument("--again", action="store_true", help="run the tests a ROM has passed before, too")
    args = ap.parse_args()
    if not available():
        print(f"no emulator at {RUNNER} (MDS_RUNNER_BIN)", file=sys.stderr)
        return 3
    live = Live(args.results, args.results.parent / "logs", args.jobs, args.again)
    for item in args.roms:
        name, _, path = item.partition("=")
        live.add(name, Path(path).resolve())
    bad = live.run()
    print(*bad, sep="\n")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

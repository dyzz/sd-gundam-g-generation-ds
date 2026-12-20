#!/usr/bin/env python3
"""Build and check all four editions, side by side where they do not depend on each other.

    .venv/bin/python build/build_editions.py --jp JP.nds [--out work/polish] [--editions zh,tw,hk,en]

0. An empty --out first gets a Simplified ROM of the committed data (build/build.py): the
   glyph scan of step 1 starts from it.
1. Simplified: take the text master, redo the glyph tables and the code layout, build, record
   data/manifest.json. One step after another: each needs the one before.
2. The corpora of the other editions take the master (they write to data/zh-hant*, data/en).
3. The other ROMs build on the Simplified one, and every edition's static checks run, all at once.

Each job logs to <out>/logs/. Exit 1 if a step fails or a check fails that is not on the list
of Simplified-only gates (KNOWN_HANT, docs/ZH_HANT.md "ROM"). The emulator test is separate:
test/live/test_boot_smoke.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FONTS = REPO.parent / "fonts"
EDITIONS = ("zh", "tw", "hk", "en")
CLONE = {"tw": "zh-hant", "hk": "zh-hant-hk"}
KNOWN_HANT = {"profile_index", "term_sweeps", "translation_coverage", "bank_onebyte_regression",
              "extraction_fresh", "unit_tests"}
T0 = time.time()


def say(text: str) -> None:
    print(f"[{time.time() - T0:5.1f}s] {text}", flush=True)


class Job:
    """the steps of one job, run in order, all logged to one file"""

    def __init__(self, logs: Path, name: str, region: str | None = None, cwd: Path = REPO):
        self.name, self.cwd, self.log = name, cwd, logs / f"{name}.log"
        self.log.write_text("")
        # no bytecode: a Traditional build copies build/ and utils/ while the others run from them
        self.env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        self.env.pop("ZH_HANT_REGION", None)
        if region == "hk":
            self.env["ZH_HANT_REGION"] = "hk"

    def run(self, *argv, may_fail: bool = False) -> int:
        with self.log.open("a") as out:
            print("+", *argv, file=out, flush=True)
            rc = subprocess.run([sys.executable, *map(str, argv)], cwd=self.cwd, env=self.env,
                                stdout=out, stderr=subprocess.STDOUT).returncode
        if rc and not may_fail:
            tail = "\n".join(self.log.read_text(errors="replace").splitlines()[-15:])
            raise RuntimeError(f"{self.name}: {argv[0]} failed ({rc}), log {self.log}\n{tail}")
        return rc


def side_by_side(tasks: dict) -> list[str]:
    """run every task to its end -> the failures"""
    with ThreadPoolExecutor(max(1, len(tasks))) as pool:
        jobs = {name: pool.submit(f) for name, f in tasks.items()}
        bad = []
        for name, job in jobs.items():
            try:
                job.result()
            except Exception as e:
                bad.append(f"{name}: {e}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="the Japanese source ROM")
    ap.add_argument("--out", type=Path, default=REPO / "work/polish", help="default: work/polish")
    ap.add_argument("--editions", default=",".join(EDITIONS),
                    help="which to build (default: all); the others use the Simplified ROM of --out")
    ap.add_argument("--fusion", type=Path, default=FONTS / "fusion-pixel/fusion-pixel-12px-proportional-zh_hans.ttf")
    ap.add_argument("--fusion8", type=Path, default=FONTS / "fusion-pixel/fusion-pixel-8px-proportional-zh_hans.ttf")
    ap.add_argument("--muzai", type=Path, default=FONTS / "MZPXorig.ttf")
    ap.add_argument("--chakra", type=Path, default=FONTS / "chakra-petch")
    args = ap.parse_args()
    want = args.editions.split(",")
    if bad := set(want) - set(EDITIONS):
        ap.error(f"unknown editions: {sorted(bad)}")
    jp, out, fusion, fusion8, muzai, chakra = (
        p.resolve() for p in (args.jp, args.out, args.fusion, args.fusion8, args.muzai, args.chakra))
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    rom = {e: out / f"{e}.nds" for e in EDITIONS}
    gate_jobs = max(1, (os.cpu_count() or 1) // 4)
    if not rom["zh"].exists():
        # the glyph scan starts from an earlier Simplified ROM: on an empty --out, the committed data's
        if "zh" not in want:
            ap.error(f"{rom['zh']}: the other editions build on a Simplified ROM; build zh first")
        say("zh: no earlier Simplified ROM in --out, building one from the committed data")
        Job(logs, "zh-seed").run("build/build.py", jp, rom["zh"])

    def simplified() -> None:
        job = Job(logs, "zh-build")

        def tables() -> None:
            atlas = ("build/regenerate_gamehanfont_atlas.py", "--fusion", fusion, "--jp", jp)
            job.run("build/generate_idname_glyphs.py", "--font", muzai, "--rom", rom["zh"], "--jp", jp)
            job.run(*atlas)
            job.run("build/generate_latin_glyphs.py", "--jp", jp)
            job.run(*atlas)
            job.run("build/encode_idcmd_details.py")
            job.run("build/encode_renderb_names.py", "--jp", jp)
            job.run("build/generate_guide_glyphs.py", "--fusion", fusion, "--jp", jp)

        job.run("build/import_zh.py", "--jp", jp)
        tables()
        job.run("build/build.py", jp, rom["zh"], "--skip-verify")
        job.run("build/relayout_renderA.py", rom["zh"], "--jp", jp)
        tables()
        job.run("build/import_zh.py", "--jp", jp, "--check")
        job.run("build/refresh_manifest.py", jp)
        job.run("build/build.py", jp, rom["zh"], "--pad32m", out / "zh_pad32m.nds")

    def corpus(e: str) -> None:
        job = Job(logs, f"{e}-corpus", e)
        if e == "en":
            job.run("build/en/import_recomp.py", "--jp", jp)
            job.run("build/en/import_recomp.py", "--jp", jp, "--check")
            return
        job.run("build/zh_hant/draft.py", "--prune")
        job.run("build/zh_hant/import_corpus.py", "--jp", jp)
        job.run("build/zh_hant/sync.py", "--check")
        job.run("build/zh_hant/make_font.py", "--fusion", fusion, "--jp", jp)

    def gates(e: str) -> None:
        job = Job(logs, f"{e}-gates", e, REPO / "work" / CLONE[e] if e in CLONE else REPO)
        result = logs / f"{e}-gates.json"
        result.unlink(missing_ok=True)
        job.run("test/run_static.py", rom[e], "--jp", jp, "--jobs", gate_jobs, "--json", result, may_fail=True)
        if not result.exists():
            raise RuntimeError(f"the gates did not finish, log {job.log}")
        rows = json.loads(result.read_text())
        red = [r["gate"] for r in rows if r["status"] == "FAIL"]
        new = [g for g in red if e not in CLONE or g not in KNOWN_HANT]
        say(f"{e}: {sum(r['status'] == 'PASS' for r in rows)}/{len(rows)} gates pass"
            + (f"; Simplified-only, expected: {', '.join(g for g in red if g not in new)}" if len(red) > len(new) else ""))
        if new:
            raise RuntimeError(f"gates failed: {', '.join(new)}, log {job.log}")

    def coverage() -> None:
        Job(logs, "zh-coverage").run("test/coverage_render.py", rom["zh"], "--out", logs / "coverage")

    def other(e: str) -> None:
        job = Job(logs, f"{e}-build", e)
        if e == "en":
            fonts = ("--jp", jp, "--zh-rom", rom["zh"], "--muzai", muzai, "--chakra", chakra, "--fusion8", fusion8)
            job.run("build/en/build_rom.py", *fonts, "--out", rom["en"])
            say("en: built")
            job.run("build/en/check_rom.py", "--rom", rom["en"], *fonts)
            say("en: check_rom passes")
            return
        job.run("build/zh_hant/build_rom.py", "--jp", jp, "--zh-rom", rom["zh"], "--fusion", fusion,
                "--muzai", muzai, "--out", rom[e])
        say(f"{e}: built")
        gates(e)

    others = [e for e in want if e != "zh"]
    if "zh" in want:
        if bad := side_by_side({"zh": simplified}):
            print("FAILED", *bad, sep="\n")
            return 1
        say("zh: built")
    bad = side_by_side({e: lambda e=e: corpus(e) for e in others})
    if not bad:
        tasks = {e: lambda e=e: other(e) for e in others}
        if "zh" in want:
            tasks |= {"zh gates": lambda: gates("zh"), "zh coverage": coverage}
        bad = side_by_side(tasks)
    for e in want:
        if rom[e].exists():
            print(hashlib.sha1(rom[e].read_bytes()).hexdigest(), rom[e])
    if bad:
        print("FAILED", *bad, sep="\n")
        return 1
    say("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

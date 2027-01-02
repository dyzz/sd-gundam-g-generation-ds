#!/usr/bin/env python3
"""Make the files of a release from the four built ROMs, and stop on anything that is not ready.

    .venv/bin/python build/make_release.py v2.2 --jp JP.nds [--roms work/polish] --out DIR

Writes SDGGDS_<edition>_<version>.xdelta and checksums.txt into DIR, and prints the table of the release
notes. It publishes nothing. Before that it checks that
  - the checkout has no uncommitted change, and the text comes from a committed text master;
  - the Simplified ROM is the one data/manifest.json and the documents name;
  - every ROM keeps the JP game code, fits the 32 MiB cartridge and has a sound header (CRC);
  - every ROM passed all live tests (<roms>/live.json, build/live_tests.py);
and after it, that every patch rebuilds its ROM from the Japanese one. Needs xdelta3.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "build")]

import live_tests  # noqa: E402
from utils import doc_hashes  # noqa: E402

EDITIONS = {"en": ("EN", "English"), "zh": ("ZH-Hans", "简体中文"),
            "tw": ("ZH-Hant-TW", "繁體中文（台灣）"), "hk": ("ZH-Hant-HK", "繁體中文（香港）")}
# readable by every tool in use: no secondary compression, no header with this machine's file names
FLAGS = ["-9", "-S", "none", "-A", "-a", "-G"]
CARTRIDGE = 32 << 20


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    return crc


def rom_faults(rom: bytes, jp: bytes) -> list[str]:
    """what a cartridge (or a flash card's loader) would refuse"""
    bad = []
    if len(rom) > CARTRIDGE:
        bad.append(f"{len(rom)} B, more than the 32 MiB cartridge")
    if rom[:0x12] != jp[:0x12]:
        bad.append("title or game code changed")
    if struct.unpack_from("<H", rom, 0x15E)[0] != crc16(rom[:0x15E]):
        bad.append("header CRC does not match")
    if struct.unpack_from("<I", rom, 0x80)[0] > len(rom):
        bad.append("the used size in the header passes the end of the file")
    return bad


def repo_faults(manifest: dict) -> list[str]:
    bad = []
    if dirty := subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO, check=True,
                               capture_output=True, text=True).stdout.splitlines():
        bad.append(f"{len(dirty)} uncommitted changes: {', '.join(x[3:] for x in dirty[:5])}")
    revision = json.loads((REPO / "data/text_master.json").read_text(encoding="utf-8"))["revision"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        bad.append(f"data/text_master.json: imported from an uncommitted text master ({revision})")
    return bad + doc_hashes.stale(manifest)


def patch(jp: Path, rom: Path, out: Path) -> str | None:
    subprocess.run(["xdelta3", "-e", *FLAGS, "-f", "-s", str(jp), str(rom), str(out)], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        back = Path(tmp) / "rom"
        subprocess.run(["xdelta3", "-d", "-f", "-s", str(jp), str(out), str(back)], check=True)
        return None if back.read_bytes() == rom.read_bytes() else f"{out.name} does not rebuild the ROM"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("version", help="such as v2.2")
    ap.add_argument("--jp", type=Path, required=True)
    ap.add_argument("--roms", type=Path, default=REPO / "work/polish", help="the --out of build_editions.py")
    ap.add_argument("--out", type=Path, required=True, help="a new or empty directory")
    args = ap.parse_args()
    if not re.fullmatch(r"v\d+\.\d+(\.\d+)?", args.version):
        ap.error("the version reads v2.2 or v2.2.1")
    shown = json.loads((REPO / "data/zh/files/graphics/c43.json").read_text(encoding="utf-8"))["version"]
    if args.version != shown:
        ap.error(f"the title screen shows {shown}: change `version` in data/zh/files/graphics/c43.json and rebuild")
    if args.out.exists() and any(args.out.iterdir()):
        ap.error(f"{args.out} is not empty")
    manifest = json.loads((REPO / "data/manifest.json").read_text(encoding="utf-8"))
    jp = args.jp.read_bytes()
    bad = repo_faults(manifest)
    if sha1(jp) != manifest["source_rom"]["sha1"]:
        bad.append(f"{args.jp} is not the Japanese ROM of the manifest")
    roms = {e: args.roms / f"{e}.nds" for e in EDITIONS}
    data = {e: p.read_bytes() for e, p in roms.items() if p.exists()}
    bad += [f"{e}: no ROM at {roms[e]}" for e in EDITIONS if e not in data]
    if "zh" in data and sha1(data["zh"]) != manifest["output_rom"]["sha1"]:
        bad.append("zh: not the ROM of data/manifest.json")
    for e, rom in data.items():
        bad += [f"{e}: {x}" for x in rom_faults(rom, jp)]
    if not live_tests.available():
        bad.append(f"no emulator at {live_tests.RUNNER}: the live tests cannot be confirmed")
    else:
        live = live_tests.Live(args.roms / "live.json", args.roms / "logs")
        bad += [f"{e}: live tests not passed: {', '.join(m)}" for e in data if (m := live.missing(e, roms[e]))]
    if bad:
        print("NOT READY", *bad, sep="\n  ")
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    name = {e: f"SDGGDS_{tag}_{args.version}" for e, (tag, _title) in EDITIONS.items()}
    with ThreadPoolExecutor(len(EDITIONS)) as pool:
        bad = [x for x in pool.map(lambda e: patch(args.jp, roms[e], args.out / f"{name[e]}.xdelta"), EDITIONS) if x]
    if bad:
        print("FAILED", *bad, sep="\n  ")
        return 1
    (args.out / "checksums.txt").write_text(
        "".join(f"{sha1(data[e])}  {name[e]}.nds\n" for e in sorted(EDITIONS, key=name.get)))
    print("| Patch | Edition | Patched ROM SHA-1 | CRC32 |\n| --- | --- | --- | --- |")
    for e, (_tag, title) in EDITIONS.items():
        print(f"| `{name[e]}.xdelta` | {title} | `{sha1(data[e])}` | `{zlib.crc32(data[e]):08X}` |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

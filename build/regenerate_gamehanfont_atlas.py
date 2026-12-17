#!/usr/bin/env python3
"""Compose the 12x12 renderA atlas (``data/font/atlas12.bin``) from the code table.

Inputs (never committed): GameHanFont ``glyphs/12px/fullwidth.txt`` (commit
``gamehanfont.GHF_COMMIT``) and, for the few hanzi outside its GB2312-1 set,
the Fusion Pixel 12px zh_hans TTF.  ``--fusion`` alone is enough: GameHanFont's
hanzi are Fusion Pixel's, bit for bit.  The baseline is the atlas of commit
``BASELINE_COMMIT`` (read with ``git show`` unless ``--base-atlas`` is given);
only its one-byte cells (slots 0..223) survive.

One cell per registered character (data/charmap.json ``two_byte_zh``, laid out
by build/relayout_renderA.py), drawn from the character itself:

* every hanzi: its GameHanFont cell (Fusion Pixel outside GB2312-1);
* every non-hanzi (kana, Latin, digits, punctuation, Greek, symbols): its cell
  from ``data/font/nonhanzi_cells.json``, byte-exact (the Latin layer,
  latin_glyphs.json, redraws Latin letters / digits / % + over it at load);
* every unregistered JP-band cell (224..2195): the JAPANESE ROM's own cell
  (``--jp``), so jp_slot_chars is that slot's identity on both ROMs;
* every unregistered ZH-band cell (>= 2196): blank — free for the next
  registration.

``gamehanfont_cells.json`` records the hashes and the Fusion-fallback
characters; ``--check-atlas`` re-verifies the committed files without the
font sources.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

from utils import font_atlas  # noqa: E402
from gamehanfont import GHF_COMMIT, SOURCE_FUSION, GameHanFont, is_hanzi  # noqa: E402

ATLAS_PATH = REPO / "data/font/atlas12.bin"
CHARMAP_PATH = REPO / "data/charmap.json"
NONHANZI_PATH = REPO / "data/font/nonhanzi_cells.json"
REPORT_PATH = REPO / "data/font/gamehanfont_cells.json"

BASELINE_COMMIT = "63d481a0361c645d75a173233653f3d636204c14"
BASELINE_ATLAS_SHA256 = "bb41342f15ac89da9beabeca4e5358f51bd4195e04000c178cd4407ffa12e501"
L_ZH = 2196                         # first ZH-band slot (utils.extract.layout.TRAMPOLINE_SPLIT)
CELL = font_atlas.CELL_BYTES
sha256 = font_atlas.sha256


def _cell(atlas: bytes | bytearray, slot: int) -> bytes:
    return bytes(atlas[slot * CELL:(slot + 1) * CELL])


def _put(atlas: bytearray, slot: int, payload: bytes) -> None:
    atlas[slot * CELL:(slot + 1) * CELL] = payload


def _dump(document: dict) -> bytes:
    return (json.dumps(document, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def baseline_atlas(path: Path | None) -> bytes:
    if path is not None:
        data = path.read_bytes()
    else:
        data = subprocess.run(
            ["git", "-C", str(REPO), "show", f"{BASELINE_COMMIT}:data/font/atlas12.bin"],
            check=True, capture_output=True).stdout
    if sha256(data) != BASELINE_ATLAS_SHA256:
        raise ValueError(f"baseline atlas is not {BASELINE_COMMIT}: {sha256(data)}")
    return data


def registry() -> dict[str, int]:
    raw = json.loads(CHARMAP_PATH.read_text(encoding="utf-8"))["two_byte_zh"]
    return {char: int(slot) for char, slot in raw.items()}


def jp_atlas(jp_rom: Path) -> bytes:
    """The JAPANESE ROM's own 12x12 atlas (JP band 0..2195)."""
    import ndspy.rom
    from utils.extract import layout as L
    arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(jp_rom)).arm9)
    return arm9[L.JP_ATLAS_OFF:L.JP_ATLAS_OFF + L.JP_ATLAS_SLOTS * CELL]


def compose(font: GameHanFont, base: bytes, jp: bytes) -> dict[str, bytes]:
    """Return {repo-relative path: new bytes} for every generated artifact."""
    table = registry()
    carried = {e["char"]: bytes.fromhex(e["cell_hex"]) for e in
               json.loads(NONHANZI_PATH.read_text(encoding="utf-8"))["cells"]}
    owner: dict[int, str] = {}
    for char, slot in table.items():
        if not 224 <= slot < font_atlas.ATLAS_SLOTS or slot in owner:
            raise ValueError(f"{char!r}: slot {slot} out of range or shared with {owner.get(slot)!r}")
        owner[slot] = char
    stray = sorted(set(carried) - {c for c in table if not is_hanzi(c)})
    missing = sorted(c for c in table if not is_hanzi(c) and c not in carried)
    if stray or missing:
        raise ValueError(f"nonhanzi_cells.json out of step with two_byte_zh: "
                         f"stray {''.join(stray)!r}, missing {''.join(missing)!r}")

    atlas = bytearray(base)
    blank = bytes(CELL)
    for slot in range(224, font_atlas.ATLAS_SLOTS):
        char = owner.get(slot)
        if char is not None:
            payload = font.cell(char) if is_hanzi(char) else carried[char]
        elif slot < len(jp) // CELL:
            payload = _cell(jp, slot)
        else:
            payload = blank
        _put(atlas, slot, payload)
    atlas = bytes(atlas)

    fusion = sorted(c for c in table if is_hanzi(c) and font.source(c) == SOURCE_FUSION)
    report = {
        "_about": ("12x12 atlas hanzi rasters: GameHanFont 12px (kiler398/GameHanFont, "
                   "OFL-1.1; hanzi are Fusion Pixel 12px, OFL-1.1), lifted one row into "
                   "the 11x11 design box, with the native value-2 L-shadow.  Hanzi outside "
                   "GameHanFont's GB2312-1 set are rasterized from Fusion Pixel 12px "
                   "zh_hans.  Generated by build/regenerate_gamehanfont_atlas.py."),
        "gamehanfont_commit": GHF_COMMIT,
        "baseline": {"commit": BASELINE_COMMIT, "atlas_sha256": BASELINE_ATLAS_SHA256},
        "base_atlas_sha256": sha256(atlas),
        "effective_atlas_sha256": _effective_sha(atlas),
        "counts": {"registered": len(table),
                   "hanzi": sum(1 for c in table if is_hanzi(c)),
                   "nonhanzi": len(carried),
                   "renderA_only_jp_band": sum(1 for s in table.values() if s < L_ZH),
                   "fusion_fallback": len(fusion)},
        "fusion_fallback_chars": "".join(fusion),
    }
    return {
        "data/font/atlas12.bin": atlas,
        "data/font/gamehanfont_cells.json": _dump(report),
    }


def _effective_sha(atlas: bytes) -> str | None:
    """Hash with the Latin layer composed; None while latin_glyphs.json still
    describes the previous base (run build/generate_latin_glyphs.py, then this
    tool again)."""
    try:
        return sha256(font_atlas.load_effective_atlas_from(atlas, REPO / "data"))
    except ValueError as err:
        print(f"note: Latin layer is stale ({err}); regenerate it and rerun")
        return None


def check_atlas() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    base = ATLAS_PATH.read_bytes()
    if sha256(base) != report["base_atlas_sha256"]:
        raise ValueError(f"atlas12.bin {sha256(base)} != recorded {report['base_atlas_sha256']}")
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    if sha256(atlas) != report["effective_atlas_sha256"]:
        raise ValueError(f"composed atlas {sha256(atlas)} != recorded "
                         f"{report['effective_atlas_sha256']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ghf", type=Path, help="GameHanFont glyphs/12px/fullwidth.txt")
    ap.add_argument("--fusion", type=Path, help="fusion-pixel-12px-proportional-zh_hans.ttf")
    ap.add_argument("--base-atlas", type=Path, help=f"atlas12.bin of {BASELINE_COMMIT[:7]}")
    ap.add_argument("--jp", type=Path, help="original JP ROM (its atlas restores every "
                    "unregistered JP-band cell)")
    ap.add_argument("--check", action="store_true", help="verify instead of writing")
    ap.add_argument("--check-atlas", action="store_true",
                    help="verify committed hashes without the font sources")
    args = ap.parse_args()
    if args.check_atlas:
        check_atlas()
        print("GameHanFont atlas hashes verified")
        return 0
    if args.fusion is None or args.jp is None:
        ap.error("--fusion and --jp are required unless --check-atlas is used")
    out = compose(GameHanFont(args.ghf, args.fusion), baseline_atlas(args.base_atlas),
                  jp_atlas(args.jp))
    stale = [p for p, b in out.items() if not (REPO / p).is_file() or (REPO / p).read_bytes() != b]
    if args.check:
        for p in stale:
            print(f"stale: {p}")
        return 1 if stale else 0
    for p in stale:
        (REPO / p).write_bytes(out[p])
        print(f"wrote {p}")
    report = json.loads(out["data/font/gamehanfont_cells.json"])
    print(f"{report['counts']}; effective atlas {report['effective_atlas_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

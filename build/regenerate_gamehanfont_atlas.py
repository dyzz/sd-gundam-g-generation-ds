#!/usr/bin/env python3
"""Redraw every Chinese hanzi of the 12x12 atlas from GameHanFont 12px.

Inputs (never committed): GameHanFont ``glyphs/12px/fullwidth.txt`` (commit
``gamehanfont.GHF_COMMIT``) and, for the few hanzi outside its GB2312-1 set,
the Fusion Pixel 12px zh_hans TTF.  The baseline is the atlas of commit
``BASELINE_COMMIT`` (read with ``git show`` unless ``--base-atlas`` is given).

What is redrawn (same character, same slot; kana, Latin, digits, punctuation
and every JP-band cell that Chinese text does not use stay byte-identical):

* the committed base atlas: every ``two_byte_zh`` hanzi slot that no glyph
  layer owns, plus each layer-owned ZH cell's pre-layer occupant (a moved
  character's old cell, a mint's ``old_char``) so the layers' contracts hold;
* the chapter-title layer (``stage_title_glyphs.json``): move, mint and
  same-character reuse payloads.  The three historical "promotions" (copies of
  native JP-band cells) become ordinary mints so titles share the face;
* the bio layer (``bio_glyphs.json``): JP-band mints for encyclopedia-only
  hanzi; their old-cell contracts are the untouched native cells;
* every JP-band cell that no registration and no layer owns: copied from the
  JAPANESE ROM's atlas (``--jp``), so jp_slot_chars is that slot's identity on
  both ROMs;
* the mode1 layer (``mode1_glyphs.json``, build/move_mode1_glyphs.py): JP-band
  mints for hanzi only mode1 text draws.  Each moved character's old ZH cell
  (``from_slot``) keeps its GameHanFont cell in the base atlas.

* the bank table (``two_byte_zh_bank``): the ZH-band cell of each hanzi whose
  renderA slot is a JP-band mint, drawn from the character.

After composition every ``two_byte_zh`` / ``two_byte_zh_bank`` hanzi slot of
the effective atlas holds its GameHanFont cell (asserted).  ``gamehanfont_cells.json`` records the
hashes and the Fusion-fallback characters; ``--check-atlas`` re-verifies the
committed files without the font sources.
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
TITLE_PLAN_PATH = REPO / "data/font/stage_title_glyphs.json"
BIO_PLAN_PATH = REPO / "data/font/bio_glyphs.json"
MODE1_PLAN_PATH = REPO / "data/font/mode1_glyphs.json"
REPORT_PATH = REPO / "data/font/gamehanfont_cells.json"

BASELINE_COMMIT = "63d481a0361c645d75a173233653f3d636204c14"
BASELINE_ATLAS_SHA256 = "bb41342f15ac89da9beabeca4e5358f51bd4195e04000c178cd4407ffa12e501"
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
    return {char: int(slot) for char, slot in raw.items() if is_hanzi(char)}


def bank_registry() -> dict[str, int]:
    """The bank table's own cells (charmap ``two_byte_zh_bank``): the ZH-band
    cell of a hanzi whose renderA slot is a JP-band mint."""
    raw = json.loads(CHARMAP_PATH.read_text(encoding="utf-8")).get("two_byte_zh_bank", {})
    return {char: int(slot) for char, slot in raw.items() if is_hanzi(char)}


def jp_atlas(jp_rom: Path) -> bytes:
    """The JAPANESE ROM's own 12x12 atlas (JP band 0..2195)."""
    import ndspy.rom
    from utils.extract import layout as L
    arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(jp_rom)).arm9)
    return arm9[L.JP_ATLAS_OFF:L.JP_ATLAS_OFF + L.JP_ATLAS_SLOTS * CELL]


def compose(font: GameHanFont, base: bytes, jp: bytes) -> dict[str, bytes]:
    """Return {repo-relative path: new bytes} for every generated artifact."""
    zh = registry()
    bank = bank_registry()
    registered = {int(s) for s in json.loads(
        CHARMAP_PATH.read_text(encoding="utf-8"))["two_byte_zh"].values()} | set(bank.values())
    title = json.loads(TITLE_PLAN_PATH.read_text(encoding="utf-8"))
    bio = (json.loads(BIO_PLAN_PATH.read_text(encoding="utf-8"))
           if BIO_PLAN_PATH.exists() else None)
    mode1 = (json.loads(MODE1_PLAN_PATH.read_text(encoding="utf-8"))
             if MODE1_PLAN_PATH.exists() else None)

    # Historical promotions copied native JP cells; they become GameHanFont mints.
    for promotion in title.pop("promotions", []):
        title["mints"].append({
            "char": promotion["char"], "slot": promotion["slot"],
            "old_char": promotion["old_char"]})
    title["promotions"] = []

    # Pre-layer identity of each base slot that gets redrawn.
    owned = {int(m["to_slot"]) for m in title["moves"] + title["remaps"]}
    owned |= {int(r["slot"]) for r in title["restores"]}
    mint_slots = {int(m["slot"]): m.get("old_char") for m in title["mints"]}
    if bio:
        owned |= {int(m["slot"]) for m in bio["mints"]}
    if mode1:
        owned |= {int(m["slot"]) for m in mode1["mints"]}
    identity: dict[int, str] = {}
    for char, slot in zh.items():
        if slot in owned:
            continue
        if slot in mint_slots:
            old = mint_slots[slot]
            if old and is_hanzi(old):
                identity[slot] = old
            continue
        identity[slot] = char
    for char, slot in bank.items():      # the bank table's ZH cells (a vacated
        if identity.get(slot, char) != char or slot in owned:   # mint cell included)
            raise ValueError(f"bank-table cell {slot} for {char!r} is owned by "
                             f"{identity.get(slot)!r}")
        identity[slot] = char
    if mode1:                            # a moved character's old ZH cell stays its own
        for m in mode1["mints"]:         # until something re-registers it
            identity.setdefault(int(m["from_slot"]), m["char"])
    for move in title["moves"]:          # a moved character's old ZH cell
        if int(move["from_slot"]) not in mint_slots:
            raise ValueError(f"move source {move['char']!r} is not re-minted")

    atlas = bytearray(base)
    for slot, char in identity.items():
        _put(atlas, slot, font.cell(char))
    # Every JP-band cell no registration or glyph layer owns is the JAPANESE
    # ROM's own cell, so a slot has ONE identity (jp_slot_chars) on both ROMs.
    # The baseline carried 95 unrecorded repaints (946: 讐 in JP, 重 here), the
    # source of the label confusion behind the 传拶 / 目光短衍 garbles.
    layer = owned | set(mint_slots)
    restored = [s for s in range(224, len(jp) // CELL)
                if s not in registered and s not in layer and _cell(atlas, s) != _cell(jp, s)]
    for slot in restored:
        _put(atlas, slot, _cell(jp, slot))
    new_base = bytes(atlas)

    for move in title["moves"]:
        payload = font.cell(move["char"])
        if _cell(new_base, int(move["from_slot"])) != payload:
            raise ValueError(f"move source cell for {move['char']!r} is not its GameHanFont cell")
        if sha256(_cell(new_base, int(move["to_slot"]))) != move["target_old_cell_sha256"]:
            raise ValueError(f"move target for {move['char']!r} is not the native cell")
        move["source_cell_sha256"] = sha256(payload)
        move["cell_hex"] = payload.hex()
    for mint in title["mints"]:
        payload = font.cell(mint["char"])
        mint["old_cell_sha256"] = sha256(_cell(new_base, int(mint["slot"])))
        mint["new_cell_sha256"] = sha256(payload)
        mint["cell_hex"] = payload.hex()
    for reuse in title.get("native_reuses", []):
        reuse["cell_sha256"] = sha256(font.cell(reuse["char"]))
    title["source_atlas_sha256"] = sha256(new_base)
    effective = font_atlas.compose_title_glyphs(new_base, {**title, "source_atlas_sha256": ""})
    title["target_atlas_sha256"] = sha256(effective)

    if bio:
        for mint in bio["mints"]:
            payload = font.cell(mint["char"])
            mint["old_cell_sha256"] = sha256(_cell(effective, int(mint["slot"])))
            mint["new_cell_sha256"] = sha256(payload)
            mint["cell_hex"] = payload.hex()
        effective = font_atlas.compose_bio_glyphs(effective, bio)
    if mode1:
        for mint in mode1["mints"]:
            payload = font.cell(mint["char"])
            mint["old_cell_sha256"] = sha256(_cell(effective, int(mint["slot"])))
            mint["new_cell_sha256"] = sha256(payload)
            mint["cell_hex"] = payload.hex()
        effective = font_atlas.compose_mode1_glyphs(effective, mode1)

    bad = [c for c, s in list(zh.items()) + list(bank.items())
           if _cell(effective, s) != font.cell(c)]
    if bad:
        raise ValueError(f"effective atlas hanzi not on GameHanFont: {''.join(bad[:40])}")

    fusion = sorted(c for c in zh if font.source(c) == SOURCE_FUSION)
    report = {
        "_about": ("12x12 atlas hanzi rasters: GameHanFont 12px (kiler398/GameHanFont, "
                   "OFL-1.1; hanzi are Fusion Pixel 12px, OFL-1.1), lifted one row into "
                   "the 11x11 design box, with the native value-2 L-shadow.  Hanzi outside "
                   "GameHanFont's GB2312-1 set are rasterized from Fusion Pixel 12px "
                   "zh_hans.  Generated by build/regenerate_gamehanfont_atlas.py."),
        "gamehanfont_commit": GHF_COMMIT,
        "baseline": {"commit": BASELINE_COMMIT, "atlas_sha256": BASELINE_ATLAS_SHA256},
        "base_atlas_sha256": sha256(new_base),
        "effective_atlas_sha256": sha256(effective),
        "counts": {"registered_hanzi": len(zh), "bank_table_hanzi": len(bank),
                   "fusion_fallback": len(fusion),
                   "base_cells_redrawn": len(identity),
                   "jp_cells_restored": len(restored)},
        "fusion_fallback_chars": "".join(fusion),
    }
    out = {
        "data/font/atlas12.bin": new_base,
        "data/font/stage_title_glyphs.json": _dump(title),
        "data/font/gamehanfont_cells.json": _dump(report),
    }
    if bio:
        out["data/font/bio_glyphs.json"] = _dump(bio)
    if mode1:
        out["data/font/mode1_glyphs.json"] = _dump(mode1)
    return out


def check_atlas() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    base = ATLAS_PATH.read_bytes()
    if sha256(base) != report["base_atlas_sha256"]:
        raise ValueError(f"atlas12.bin {sha256(base)} != recorded {report['base_atlas_sha256']}")
    atlas = font_atlas.compose_title_glyphs(
        base, json.loads(TITLE_PLAN_PATH.read_text(encoding="utf-8")))
    if BIO_PLAN_PATH.exists():
        atlas = font_atlas.compose_bio_glyphs(
            atlas, json.loads(BIO_PLAN_PATH.read_text(encoding="utf-8")))
    if MODE1_PLAN_PATH.exists():
        atlas = font_atlas.compose_mode1_glyphs(
            atlas, json.loads(MODE1_PLAN_PATH.read_text(encoding="utf-8")))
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
    if args.ghf is None or args.jp is None:
        ap.error("--ghf and --jp are required unless --check-atlas is used")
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

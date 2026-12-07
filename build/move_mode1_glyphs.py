#!/usr/bin/env python3
"""Move mode1-only hanzi out of the ZH band into free JP-band atlas cells.

The ZH band (atlas slots >= 2196) is the only band a trampoline ("bank")
surface may use, so it is the scarce one.  A hanzi that only renderA-direct
(mode1) text draws does not need it: mode1 reads the 12x12 atlas cell of every
slot, so the same glyph in a JP-band cell (224..2195) whose original identity
no text draws renders identically there.  This tool finds such characters and
moves them, which frees their ZH-band slots for bank-surface text.

A character moves only when
  * every data/zh string that contains it (prose keys excepted) lives in a
    ``utils.capacity.MODE1_ONLY`` source, and that is not a stage ``script`` /
    ``gameplay`` edit (those carry live bytecode the swap must not touch);
  * its ZH slot is not drawn by any mode0 / unproven source or pointer string
    of the built ROM (``capacity.drawn_slots``), nor named by ``{SLOT:n}``;
  * no other glyph layer (chapter titles, bios, Latin) owns it.

A target cell is a ``capacity`` JP-band free cell (no mode1 text, layer,
mint or JP-identity text use; token low byte neither 0x00 nor 0x15) that no
lexical dialogue block of any built stage file and no token of the built
event-text region draws either.

Writes: ``data/charmap.json`` (two_byte_zh), ``data/font/mode1_glyphs.json``
(the composable mint layer, schema of ``bio_glyphs.json`` plus ``from_slot``),
and rewrites every ``zh_hex`` / ``payload_hex`` of the MODE1_ONLY sources
token-aware (2-byte token for 2-byte token, so no length or pointer moves),
asserting that each rewritten field decodes to the same text before and after.
Run ``build/encode_idcmd_details.py`` and ``build/refresh_manifest.py`` after.

  build/move_mode1_glyphs.py BUILT.nds --jp JP.nds [--limit N] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import ndspy.rom  # noqa: E402

from gamehanfont import is_hanzi  # noqa: E402
from utils import capacity as C  # noqa: E402
from utils import font_atlas  # noqa: E402
from utils import stage_text  # noqa: E402
from utils import text_codec as tc  # noqa: E402

DATA = REPO / "data"
CHARMAP = DATA / "charmap.json"
PLAN = DATA / "font/mode1_glyphs.json"
NOTE_KEYS = {"what", "why", "_about", "note", "notes"}
REWRITE_KEYS = {"zh_hex", "payload_hex"}
EVENT_REGION = (0x1985A4, 0x1AD520)          # data/zh/event_text.json region
ZH = C.ZH_BAND
CELL = font_atlas.CELL_BYTES

PLAN_ABOUT = (
    "Mode1 glyph layer (capacity phase 3, M3): GameHanFont cells for hanzi that only "
    "renderA-direct (mode1) sources draw, moved out of the ZH band into JP-band cells "
    "whose original identity no built text draws, so their ZH-band slots are free for "
    "trampoline (bank) text.  from_slot is the ZH slot the character left; "
    "allowed_text_sources confines it to MODE1_ONLY sources (test/test_mode1_glyphs.py).  "
    "Written by build/move_mode1_glyphs.py; payload contracts as bio_glyphs.json.")


def text_hits(char_set: set[str]) -> dict[str, set[str]]:
    """{char: data/zh files whose non-prose strings contain it}."""
    hits: dict[str, set[str]] = {c: set() for c in char_set}
    for path in sorted((DATA / "zh").rglob("*.json")):
        rel = str(path.relative_to(DATA / "zh"))
        found: set[str] = set()

        def walk(v):
            if isinstance(v, dict):
                for k, child in v.items():
                    if k not in NOTE_KEYS:
                        walk(child)
            elif isinstance(v, list):
                for child in v:
                    walk(child)
            elif isinstance(v, str):
                found.update(set(v) & char_set)
        walk(json.loads(path.read_text(encoding="utf-8")))
        for c in found:
            hits[c].add(rel)
    return hits


def stage_bytecode_slots_and_chars() -> tuple[set[int], set[str]]:
    slots: set[int] = set()
    chars: set[str] = set()
    for path in sorted((DATA / "zh/stages").glob("*.json")):
        for e in json.loads(path.read_text(encoding="utf-8")).get("edits", []):
            if e.get("kind") == "dialogue":
                continue
            for k, v in e.items():
                if isinstance(v, str) and k.endswith("hex"):
                    acc: set[int] = set()
                    tc_slots(bytes.fromhex(v), acc)
                    slots |= acc
                elif isinstance(v, str):
                    chars.update(v)
    return slots, chars


def tc_slots(raw: bytes, acc: set[int]) -> None:
    for _off, tok, ln in tc.iter_tokens(raw):
        if ln == 2 and 0xE000 <= tok < 0xF000:
            acc.add(tok - 0xE000 + tc.TWO_BYTE_SLOT_OFFSET)


def built_text_slots(rom: ndspy.rom.NintendoDSRom, arm9: bytes) -> set[int]:
    """JP-band-relevant slots drawn by built stage dialogue blocks (lexical,
    over-inclusive) and by the built event-text region."""
    acc: set[int] = set()
    names = {json.loads(p.read_text(encoding="utf-8"))["file"]
             for p in (DATA / "zh/stages").glob("*.json")}
    for fid, data in enumerate(rom.files):
        name = rom.filenames.filenameOf(fid) or ""
        if name.rsplit("/", 1)[-1] in names:
            for blk in stage_text.parse_blocks(bytes(data)):
                tc_slots(bytes(data[blk.payload_slice]), acc)
    tc_slots(arm9[EVENT_REGION[0]:EVENT_REGION[1]], acc)
    return acc


def layer_chars() -> set[str]:
    out: set[str] = set()
    for rel in ("font/stage_title_glyphs.json", "font/bio_glyphs.json"):
        plan = json.loads((DATA / rel).read_text(encoding="utf-8"))
        for key in ("moves", "mints", "remaps", "promotions", "native_reuses"):
            out |= {e["char"] for e in plan.get(key, [])}
    return out


def plan_moves(built: Path, jp: Path, limit: int | None):
    rom = ndspy.rom.NintendoDSRom.fromFile(str(built))
    arm9 = bytes(rom.arm9)
    jp_arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(jp)).arm9)
    cm = json.loads(CHARMAP.read_text(encoding="utf-8"))
    tz = {c: int(s) for c, s in cm["two_byte_zh"].items()}
    drawn = C.drawn_slots(arm9, DATA)
    rep = C.glyph_report(arm9, jp_arm9, DATA)
    owned = layer_chars()
    named = set()
    for p in (DATA / "zh").rglob("*.json"):
        named |= {int(m) for m in re.findall(r"\{SLOT:(\d+)\}", p.read_text(encoding="utf-8"))}
    bc_slots, bc_chars = stage_bytecode_slots_and_chars()

    zh_chars = {c for c, s in tz.items() if s >= ZH and is_hanzi(c) and c not in owned}
    hits = text_hits(zh_chars)
    movable = []
    for c in sorted(zh_chars, key=lambda ch: tz[ch]):
        z = tz[c]
        if not hits[c]:
            continue                       # unused: already counted free (orphan)
        if not all(C._rel_match(r, C.MODE1_ONLY) for r in hits[c]):
            continue
        if z in drawn["renderb"] or z in named or z in bc_slots or c in bc_chars:
            continue
        movable.append(c)

    targets = sorted(rep["_sets"]["jp_free"] - built_text_slots(rom, arm9) - drawn["atlas"]
                     - set(tz.values()))
    if limit is not None:
        movable = movable[:limit]
    if len(targets) < len(movable):
        movable = movable[:len(targets)]
    return {c: (tz[c], targets[i]) for i, c in enumerate(movable)}, hits, cm


def rewrite_sources(moves: dict[str, tuple[int, int]], old_cm, new_cm, dry: bool) -> int:
    swap = {tc.encode_slot(z): tc.encode_slot(s) for z, s in moves.values()}
    changed = 0
    for path in sorted((DATA / "zh").rglob("*.json")):
        rel = str(path.relative_to(DATA / "zh"))
        if not C._rel_match(rel, C.MODE1_ONLY):
            continue
        text = path.read_text(encoding="utf-8")
        doc = json.loads(text)
        hit = [0]

        def walk(v, stage_kind=None):
            if isinstance(v, dict):
                kind = v.get("kind", stage_kind)
                for k, child in v.items():
                    if (k in REWRITE_KEYS and isinstance(child, str)
                            and not (rel.startswith("stages/") and kind != "dialogue")):
                        raw = bytes.fromhex(child)
                        out = bytearray()
                        if rel == "event_text.json":
                            # pointer lines carry a pool-B address, not tokens:
                            # an address byte >= 0xE0 must never be swapped (the
                            # 3c regression re-aimed 14 briefing lines)
                            out += raw
                            for s, e, ptr in tc.iter_event_lines(raw):
                                if ptr is None:
                                    for off, _tok, ln in tc.iter_tokens(raw[s:e]):
                                        piece = raw[s + off:s + off + ln]
                                        if ln == 2:
                                            out[s + off:s + off + 2] = swap.get(piece, piece)
                        else:
                            for off, _tok, ln in tc.iter_tokens(raw):
                                piece = raw[off:off + ln]
                                out += swap.get(piece, piece) if ln == 2 else piece
                        if bytes(out) != raw:
                            if tc.decode(bytes(out), new_cm) != tc.decode(raw, old_cm):
                                raise AssertionError(f"{rel}: decode drift in {child[:40]}")
                            v[k] = bytes(out).hex()
                            hit[0] += 1
                    else:
                        walk(child, kind)
            elif isinstance(v, list):
                for child in v:
                    walk(child, stage_kind)
        walk(doc)
        if hit[0]:
            changed += hit[0]
            if not dry:
                indent = 1 if text.startswith("{\n \"") else 2
                path.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + "\n",
                                encoding="utf-8")
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rom", type=Path, help="built (current) ROM")
    ap.add_argument("--jp", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    moves, hits, cm = plan_moves(args.rom, args.jp, args.limit)
    print(f"{len(moves)} characters move: "
          + "".join(sorted(moves, key=lambda c: moves[c][0]))[:120])
    if not moves:
        return 0
    atlas = font_atlas.load_effective_atlas(DATA)
    plan = (json.loads(PLAN.read_text(encoding="utf-8")) if PLAN.exists()
            else {"_about": PLAN_ABOUT, "mints": []})
    plan["_about"] = PLAN_ABOUT
    for c, (z, s) in sorted(moves.items(), key=lambda kv: kv[1][1]):
        cell = atlas[z * CELL:(z + 1) * CELL]
        plan["mints"].append({
            "char": c, "slot": s, "from_slot": z,
            "old_identity": cm["jp_slot_chars"].get(str(s)),
            "allowed_text_sources": sorted(f"data/zh/{r}" for r in hits[c]),
            "old_cell_sha256": font_atlas.sha256(atlas[s * CELL:(s + 1) * CELL]),
            "new_cell_sha256": font_atlas.sha256(cell),
            "cell_hex": cell.hex(),
        })
    old_cm = tc.Charmap(CHARMAP)
    for c, (_z, s) in moves.items():
        cm["two_byte_zh"][c] = s
    if not args.dry_run:
        CHARMAP.write_text(json.dumps(cm, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        new_cm = tc.Charmap(CHARMAP)
    else:
        tmp = REPO / ".move_mode1_charmap.tmp.json"
        tmp.write_text(json.dumps(cm, ensure_ascii=False), encoding="utf-8")
        new_cm = tc.Charmap(tmp)
        tmp.unlink()
    n = rewrite_sources(moves, old_cm, new_cm, args.dry_run)
    print(f"{n} payload fields rewritten{' (dry run)' if args.dry_run else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

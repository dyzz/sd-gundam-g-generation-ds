"""Glyph-slot and memory headroom, per draw path.

Two glyph tables share every slot number below 2196 (docs/TEXT_SYSTEM.md):

* mode0 text (the trampoline, ``TextWork_InitMode0*``) draws slot ``s`` from
  the 8x16 renderB font at file 0x133F14, so a renderB cell is taken only when
  some mode0 string encodes ``s``;
* mode1 text (``MsgWin_DrawText`` and the other sentence readers) draws slot
  ``s`` from the 12x12 atlas, so an atlas cell is taken only when some mode1
  string encodes ``s`` (or a layer mints a ZH glyph there);
* slots >= 2196 (the ZH band) are atlas cells for both modes.

The scans below therefore classify every text source by the path that draws
it.  A source is only taken off a path when the repository proves it:

* ``MODE1_ONLY`` — sources every reader of which is a mode1 sentence reader.
  They are also encoded on the ``stage`` surface (one-byte atlas codes, JP-band
  mints), which would draw as other characters on the renderB path.
* ``MODE0_ONLY`` — sources every reader of which draws in mode0 (their
  ``_about`` names the reader and its font mode).  The renderB name targets
  of utils/renderb_names.py are registry text and not scanned at all.
* ``jp_hex`` fields are JP reference bytes, never written to the ROM.
* The JP bytes a MODE0_ONLY file keeps (the records an ``edits`` file leaves
  alone, a ``table`` file's ``jp_off`` entries) are mode0 text too: the
  renderB scan reads them from the JP ROM (``jp_kept``), so a JP-kept
  string never loses its renderB glyph to a name-face allocation.

Every other source (JP strings the built image still aims at, the dictionary
string edits, the other pools) counts on both paths.

``report`` totals the three glyph spaces and the byte headroom of every text
pool; gate ``capacity_headroom`` (test/run_static.py) holds them at or above
``HEADROOM``.  ``python -m utils.capacity BUILT.nds --jp JP.nds`` prints it.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import idcmd_names as IN
from . import text_codec as tc
from .extract import layout as L

DATA_DIR = IN.DATA_DIR
RAM_BASE = 0x02000000
ZH_BAND = L.TRAMPOLINE_SPLIT           # 2196
ATLAS_SLOTS = 4320                     # 0xE000 + 4096 tokens

#: data/zh sources drawn only by mode1 (12x12 atlas) readers
MODE1_ONLY = {
    "stages/": "stage scripts: MsgWin_DrawText dialogue",
    "event_text.json": "EV scene dialogue (MsgWin_DrawText)",
    "ev_extra_text.json": "EV / special TEAM dialogue fragments",
    "placements/briefing_blobs.json": "briefing / help / chapter-card sentences",
    "placements/idcmd_detail_pool.json": "ID-command effect details (mode1 sentence box)",
    "placements/idcmd_detail_overflow.json": "ID-command effect details (overflow pool)",
    "files/battle/cutin_quotes.json": "battle cut-in quote lines (BtlLine)",
    "files/barks/": "battle voice lines (BtlLine_Next -> MsgWin_DrawText)",
    "files/library/character_bios.json": "encyclopedia biographies",
    "files/library/unit_bios.json": "encyclopedia biographies",
    "files/system/44a.json": "FreeBattle_DrawStageNames, font mode 1",
}
#: data/zh sources drawn only by mode0 (renderB) readers
MODE0_ONLY = {
    "files/system/1ea.json": "BgmMode_DrawPage, font mode 0",
    "files/system/b74.json": "SeMode_DrawNamePage, font mode 0",
    "files/system/b40.json": "BstgTree_InitSelectList, font mode 0",
    "files/battle/ability_cards.json": "description bank, mode0 (renderb_names.BANK_FILES)",
    "files/battle/command_effects.json": "description bank, mode0",
    "files/battle/special_abilities.json": "description bank, mode0",
    "files/battle/special_defenses.json": "description bank, mode0",
    "files/hangar/": "parts list / caption box (b6e/b6f), trampoline mode0",
}
REFERENCE_KEYS = frozenset({"jp_hex"})

#: minimum headroom; gate ``capacity_headroom`` fails below it.  Raised as
#: each step of the capacity plan lands (never lowered to fit a change).
HEADROOM = {
    "renderb_free": 200,
    "zh_band_free": 100,
    "jp_band_free": 300,
}
#: text pools whose byte headroom is gated (bytes)
POOL_HEADROOM = {
    "retired_atlas_idcmd_names": 1024,
    "retired_atlas_tail_labels": 1024,
    "retired_atlas_idcmd_details": 1024,
    "pool_a_ui_names_bank": 4096,
}


def _rel_match(rel: str, table: dict) -> bool:
    return any(rel == k or (k.endswith("/") and rel.startswith(k)) for k in table)


def _is_hex(k: str, v) -> bool:
    return (isinstance(v, str) and k.endswith("hex") and k not in REFERENCE_KEYS
            and len(v) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in v))


def _pool_base(doc: dict) -> int:
    from . import renderb_names as RN
    return RN._pool_base(doc)


def sources(data_dir: Path = DATA_DIR):
    """Yield (path, label, payload) for every payload data/zh writes as bytes.
    ``path`` is "0", "1" or "?" (both)."""
    from . import renderb_names as RN
    skip_ent = RN.skip_entries(data_dir)
    for f in sorted((data_dir / "zh").rglob("*.json")):
        rel = str(f.relative_to(data_dir / "zh"))
        doc = json.loads(f.read_text())
        if isinstance(doc, dict) and doc.get("format") == "graphics":
            continue  # raw tile bytes, never drawn as text
        path = "1" if _rel_match(rel, MODE1_ONLY) else "0" if _rel_match(rel, MODE0_ONLY) else "?"
        if f.parent.name == "placements" and f.stem in RN.POOLS:
            for n, e in enumerate(doc["entries"]):
                if "payload_hex" not in e:
                    continue
                if (f.stem, n) in skip_ent:
                    continue          # registry text (utils/renderb_names.py)
                yield path, f"{rel}#{n}", bytes.fromhex(e["payload_hex"])
            doc = {k: v for k, v in doc.items() if k != "entries"}
        found = []

        def fn(o):
            for k, v in o.items():
                if _is_hex(k, v):
                    found.append(bytes.fromhex(v))
        IN._walk(doc, fn)
        for raw in found:
            if rel == "event_text.json":     # pointer lines are pool-B addresses, not tokens
                for s, e, ptr in tc.iter_event_lines(raw):
                    if ptr is None:
                        yield path, rel, raw[s:e] + b"\x00"
                continue
            yield path, rel, raw


def pointer_strings(arm9: bytes, data_dir: Path = DATA_DIR):
    """Yield (label, bytes) of every string a pointer site of the built image
    reaches (data/jp ``ptr_site`` / ``sites``, data/zh ``ptr``), except the
    ID-name sites, the terrain-name sites (every terrain name is renderB
    name-face text, utils/system_text.py) and the renderB name targets
    (registry text)."""
    from . import renderb_names as RN
    skip_ram = RN.skip_ram(data_dir)
    name_sites = {L.IDCMD_TABLE + n * L.IDCMD_STRIDE + L.IDCMD_NAME
                  for n in range(L.IDCMD_COUNT)}
    name_sites |= {RN.TERRAIN_TABLE + k * RN.TERRAIN_STRIDE for k in range(RN.TERRAIN_MAX)}

    def at(ptr: int) -> bytes | None:
        off = ptr - RAM_BASE
        if ptr in skip_ram or not 0 <= off < len(arm9):
            return None
        try:
            return IN._cstr(arm9, off) or None
        except IndexError:
            return None

    out = []
    for f in sorted((data_dir / "zh").rglob("*.json")):
        def zh_ptr(o):
            if isinstance(o.get("ptr"), str):
                out.append(("zh ptr", at(IN._i(o["ptr"]))))
        IN._walk(json.loads(f.read_text()), zh_ptr)
    for f in sorted((data_dir / "jp").rglob("*.json")):
        def sites(o):
            ws = []
            if isinstance(o.get("ptr_site"), str):
                ws.append(IN._i(o["ptr_site"]))
            if isinstance(o.get("sites"), list):
                ws += [IN._i(s) for s in o["sites"] if isinstance(s, str)]
            for w in ws:
                if w not in name_sites and 0 <= w <= len(arm9) - 4:
                    out.append((f"jp site {w:#x}", at(struct.unpack_from("<I", arm9, w)[0])))
        IN._walk(json.loads(f.read_text()), sites)
    for label, raw in out:
        if raw:
            yield label, raw


def _expanders(arm9: bytes):
    return [tc.make_macro_expander(arm9, L.DICT_SYS), tc.make_macro_expander(arm9, L.DICT_TEXT)]


def jp_kept(jp_file, data_dir: Path = DATA_DIR):
    """Yield (label, bytes) of the JP bytes every MODE0_ONLY file keeps:
    an ``edits`` file minus its edited records, a ``table`` file's
    ``jp_off``/``jp_len`` entries.  ``jp_file(name)`` returns a JP ROM file."""
    for f in sorted((data_dir / "zh").rglob("*.json")):
        rel = str(f.relative_to(data_dir / "zh"))
        if not _rel_match(rel, MODE0_ONLY):
            continue
        doc = json.loads(f.read_text())
        if doc.get("format") == "edits":
            jp = bytearray(jp_file(doc["file"]))
            for rec in doc["edits"]:
                off = int(rec["offset"], 16)
                jp[off:off + rec["size"]] = bytes(rec["size"])
            yield f"{rel} (JP-kept)", bytes(jp)
        elif doc.get("format") == "table":
            jp = jp_file(doc["file"])
            for rec in doc["entries"]:
                if "jp_off" in rec:
                    off = int(rec["jp_off"], 16)
                    yield f"{rel}#{rec['index']} (JP-kept)", jp[off:off + rec["jp_len"]] + b"\0"


def drawn_slots(arm9: bytes, data_dir: Path = DATA_DIR, *, jp_file) -> dict[str, set[int]]:
    """Slots drawn per path: {"renderb": mode0 or unknown, "atlas": mode1 or
    unknown}.  Dictionary macros are expanded (depth 6).  ``jp_file(name)``
    reads a JP ROM file (the JP bytes MODE0_ONLY files keep, ``jp_kept``)."""
    ex = _expanders(arm9)
    rb: set[int] = set()
    at: set[int] = set()
    for _label, raw in jp_kept(jp_file, data_dir):
        IN._scan(raw, rb, ex)
    for path, _label, raw in sources(data_dir):
        acc: set[int] = set()
        IN._scan(raw, acc, ex)
        if path != "1":
            rb |= acc
        if path != "0":
            at |= acc
    for _label, raw in pointer_strings(arm9, data_dir):
        IN._scan(raw, rb, ex)
        IN._scan(raw, at, ex)
    return {"renderb": rb, "atlas": at}


def renderb_live(arm9: bytes, data_dir: Path = DATA_DIR, *, jp_file) -> set[int]:
    """Slots whose renderB cell some non-registry mode0 (or unproven) text draws."""
    return drawn_slots(arm9, data_dir, jp_file=jp_file)["renderb"]


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def _safe_two_byte(slot: int, low15: bool = True) -> bool:
    lo = (slot - 224) & 0xFF
    return lo != 0x00 and (low15 or lo != 0x15)


def _zh_text_chars(data_dir: Path) -> set[str]:
    chars: set[str] = set()

    def fn(o):
        for k, v in o.items():
            if isinstance(v, str) and k in ("zh", "text", "zh_text"):
                chars.update(v)
    for f in (data_dir / "zh").rglob("*.json"):
        IN._walk(json.loads(f.read_text()), fn)
    return chars


def glyph_report(arm9: bytes, jp_arm9: bytes, data_dir: Path = DATA_DIR, *, jp_file) -> dict:
    from . import font_atlas
    drawn = drawn_slots(arm9, data_dir, jp_file=jp_file)
    reg = IN.registry_slots(data_dir)
    rc = json.loads((data_dir / "renderb_charset.json").read_text())["slots"]
    cm = json.loads((data_dir / "charmap.json").read_text())
    tz = {ch: int(s) for ch, s in cm["two_byte_zh"].items()}

    # renderB: a slot the generator may hand to a new registry glyph
    reg_slots = set(reg.values())

    def poolable(s):
        info = rc.get(str(s), {})
        ch = info.get("char")
        if ch and not (IN.is_cjk(ch) or info.get("kind") == "kana"):
            return False
        return IN.token_safe(s) and s >= 224
    rb_pool = {s for s in range(224, IN.RENDERB_SLOTS) if poolable(s)}
    rb_free = rb_pool - drawn["renderb"] - reg_slots

    # ZH band: atlas slots >= 2196 no registration and no payload uses
    used_chars = _zh_text_chars(data_dir)
    zh_reg = {s for s in tz.values() if s >= ZH_BAND}
    extra = {int(s) for s in cm.get("slot_chars_extra", {}) if int(s) >= ZH_BAND}
    zh_all = {s for s in range(ZH_BAND, ATLAS_SLOTS) if _safe_two_byte(s)}
    zh_empty = zh_all - zh_reg - extra - drawn["atlas"]
    zh_orphan = {s for ch, s in tz.items() if s >= ZH_BAND and ch not in used_chars
                 and s not in drawn["atlas"]}

    # JP band (atlas 224..2195): cells no mode1 text draws and no layer repaints
    atlas = font_atlas.load_effective_atlas(data_dir)
    cell = L.GLYPH_CELL
    jp_atlas = jp_arm9[L.JP_ATLAS_OFF:L.JP_ATLAS_OFF + L.JP_ATLAS_SLOTS * cell]
    repainted = {s for s in range(224, ZH_BAND)
                 if atlas[s * cell:(s + 1) * cell] != jp_atlas[s * cell:(s + 1) * cell]}
    jp_ident = tc.Charmap(data_dir / "charmap.json").jp_char_to_slot   # the encoder's own fallback
    by_text = {jp_ident[ch] for ch in used_chars
               if ch in jp_ident and ch not in tz and ch not in cm["one_byte"]}
    minted = {s for s in tz.values() if s < ZH_BAND}
    jp_pool = {s for s in range(224, ZH_BAND) if _safe_two_byte(s, low15=False)}
    jp_free = jp_pool - drawn["atlas"] - repainted - by_text - minted

    return {
        "renderb": {"pool": len(rb_pool), "registry": len(reg_slots),
                    "drawn_mode0": len(drawn["renderb"] & rb_pool), "free": len(rb_free)},
        "zh_band": {"slots": len(zh_all), "registered": len(zh_reg),
                    "empty": len(zh_empty), "orphan": len(zh_orphan),
                    "free": len(zh_empty) + len(zh_orphan)},
        "jp_band": {"pool": len(jp_pool), "drawn_mode1": len(drawn["atlas"] & jp_pool),
                    "repainted": len(repainted), "minted": len(minted),
                    "free": len(jp_free)},
        "_sets": {"renderb_free": rb_free, "zh_empty": zh_empty, "zh_orphan": zh_orphan,
                  "jp_free": jp_free},
    }


def _placement_tail(data_dir: Path, stem: str) -> tuple[int, int]:
    doc = json.loads((data_dir / f"zh/placements/{stem}.json").read_text())
    lo = IN._i(doc["file_offset"])
    hi = IN._i(doc["end"])
    used = max((IN._i(e["offset"]) + len(bytes.fromhex(e["payload_hex"]))
                for e in doc["entries"] if "payload_hex" in e), default=0)
    return hi - lo, hi - lo - used


def memory_report(jp_arm9: bytes, data_dir: Path = DATA_DIR) -> dict:
    """{pool: (capacity bytes, free bytes)} for every text pool with a tail."""
    from . import system_text, team_attack
    out = {}
    cm = tc.Charmap(data_dir / "charmap.json")
    load = lambda rel: json.loads((data_dir / rel).read_text())  # noqa: E731
    team = team_attack.build_team_bank(jp_arm9, load("zh/team_attack.json"),
                                       load("zh/ev_extra_text.json"), cm)
    sysb = system_text.build_bank(jp_arm9, load("zh/system_text.json"), cm)
    idb = IN.build_bank(jp_arm9, load("zh/characters.json"), data_dir)
    team_end = 0x0211CD00            # the EV03 decoder cave follows the TEAM bank
    out["retired_atlas_ev_team"] = (team_end - team["ram"],
                                    team_end - team["ram"] - len(team["bytes"]))
    out["retired_atlas_system_text"] = (IN.BANK_RAM - sysb["ram"],
                                        IN.BANK_RAM - sysb["ram"] - len(sysb["bytes"]))
    out["retired_atlas_idcmd_names"] = (IN.BANK_LIMIT - IN.BANK_RAM,
                                        IN.BANK_LIMIT - IN.BANK_RAM - len(idb["bytes"]))
    for stem, pool in (("retired_atlas_labels", "retired_atlas_labels"),
                       ("atlas_tail_labels", "retired_atlas_tail_labels"),
                       ("idcmd_detail_pool", "idcmd_detail_pool"),
                       ("idcmd_detail_overflow", "retired_atlas_idcmd_details"),
                       ("resident_caves", "resident_caves (tail)")):
        out[pool] = _placement_tail(data_dir, stem)
    pool_a = load("zh/placements/ui_names_bank.json")
    cap = IN._i(pool_a["capacity"])
    out["pool_a_ui_names_bank"] = (cap, cap - IN._i(pool_a["size"]))
    brief = load("zh/placements/briefing_blobs.json")
    size = IN._i(brief["size"])
    # the fragments (stage_titles.json) share the bank: their tail is the bank's
    docs = [brief] + [load("zh/" + rel.removeprefix("zh/"))
                      for rel in brief.get("fragments", [])]
    used = max(IN._i(e["offset"]) + len(bytes.fromhex(e["payload_hex"]))
               for d in docs for e in d["entries"] if "payload_hex" in e)
    out["retired_atlas_briefing"] = (size, size - used)
    return out


def report(arm9: bytes, jp_arm9: bytes, data_dir: Path = DATA_DIR, *, jp_file) -> dict:
    g = glyph_report(arm9, jp_arm9, data_dir, jp_file=jp_file)
    return {"glyphs": g, "pools": memory_report(jp_arm9, data_dir)}


def shortfalls(rep: dict) -> list[str]:
    g = rep["glyphs"]
    have = {"renderb_free": g["renderb"]["free"], "zh_band_free": g["zh_band"]["free"],
            "jp_band_free": g["jp_band"]["free"]}
    bad = [f"{k}: {have[k]} < {v}" for k, v in HEADROOM.items() if have[k] < v]
    bad += [f"pool {k}: {rep['pools'][k][1]} B free < {v}"
            for k, v in POOL_HEADROOM.items() if rep["pools"][k][1] < v]
    return bad


def main(argv=None):
    import argparse
    import ndspy.rom
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rom", help="built ROM")
    ap.add_argument("--jp", required=True, help="original JP ROM")
    a = ap.parse_args(argv)
    arm9 = bytes(ndspy.rom.NintendoDSRom.fromFile(a.rom).arm9)
    jrom = ndspy.rom.NintendoDSRom.fromFile(a.jp)
    rep = report(arm9, bytes(jrom.arm9), jp_file=jrom.getFileByName)
    for k, v in rep["glyphs"].items():
        if not k.startswith("_"):
            print(f"{k:8s} " + "  ".join(f"{a}={b}" for a, b in v.items()))
    for k, (cap, free) in rep["pools"].items():
        print(f"pool {k:32s} {cap:6d} B  free {free:6d} B")
    bad = shortfalls(rep)
    print("headroom:", "OK" if not bad else "; ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

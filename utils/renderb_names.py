"""Pilot / unit / weapon names in the 8px renderB face (the JP mode0 rule).

The JP game draws every name with the renderB 8x16 UI font: the roster and
map panels, 配属, the hangar, pre-battle, the battle lower screen, the
encyclopedia lists and the dialogue speaker plate (``MsgWin_DrawText`` inits
the plate's TextWork in mode0; every ``Chara_GetName`` / ``Pilot_GetName`` /
``Mecha_GetName`` / ``Mecha_GetWeaponName`` reader draws through mode0 or a
kind-1 text sprite).  The translation follows the same rule: a name is
encoded with the 8x12 renderB glyphs of ``data/font/idname_glyphs.json``
(the ID-command name face, utils/idcmd_names.py), so its hanzi, Latin
letters, digits and punctuation share one 8px font exactly like the JP
original, and no name needs a pixel-width budget any more: a translated name
fits wherever its code count fits.

Source of truth: the placement payloads (``payload_hex``) remain the bytes
the build writes; this module derives them from the ``zh`` text of
``data/zh/units.json`` / ``characters.json`` and
``build/encode_renderb_names.py`` rewrites them in place (gate
``idcmd_name_glyphs`` checks every one).  A name keeps its placement entry
and pointer; the new encoding is never longer (a ZH-band hanzi and a renderB
hanzi are both two-byte tokens, renderB punctuation and most Latin are one
byte) and the tail is NUL-padded to the old length.

Not migrated: entries some other pointer also reaches (a ui.json ability
label sharing a weapon name's bytes): their other reader has not been proven
mode0.  Untranslated placeholder pilots keep their JP bytes.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import idcmd_names as IN

DATA_DIR = IN.DATA_DIR
RAM_BASE = 0x02000000
POOLS = ("resident_caves", "battle_name_pool", "post_dict_labels",
         "retired_atlas_labels", "ui_names_bank")


def _i(v) -> int:
    return v if isinstance(v, int) else int(v, 16)


def _pool_base(doc: dict) -> int:
    return _i(doc["ram_base"]) if "ram_base" in doc else RAM_BASE + _i(doc["file_offset"])


def _name_refs(data_dir: Path) -> list[tuple[str, object, str, int]]:
    """(family, key, zh, ptr) of every translated name with a placement ptr."""
    out = []
    units = json.loads((data_dir / "zh/units.json").read_text())["units"]
    chars = json.loads((data_dir / "zh/characters.json").read_text())["characters"]
    for c in chars:
        if "ptr" in c and c.get("zh"):
            out.append(("pilot", c["cid"], c["zh"], _i(c["ptr"])))
    for u in units:
        if "ptr" in u and u.get("zh"):
            out.append(("unit", u["utid"], u["zh"], _i(u["ptr"])))
        for w in u.get("weapons", []):
            if "ptr" in w and w.get("zh"):
                out.append(("weapon", (u["utid"], w["slot"]), w["zh"], _i(w["ptr"])))
    return out


def _other_ptrs(data_dir: Path) -> set[int]:
    """Every ``ptr`` in data/zh that is not a pilot/unit/weapon name ptr."""
    acc: set[int] = set()

    def walk(o, skip_top: bool):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "ptr" and isinstance(v, str) and not skip_top:
                    acc.add(_i(v))
                elif isinstance(v, (dict, list)):
                    walk(v, False)
        elif isinstance(o, list):
            for v in o:
                walk(v, False)

    for f in sorted((data_dir / "zh").rglob("*.json")):
        rel = f.relative_to(data_dir / "zh").as_posix()
        doc = json.loads(f.read_text())
        if rel == "units.json":
            continue                      # unit + weapon ptrs are names
        if rel == "characters.json":
            for c in doc["characters"]:   # top-level ptr = pilot name
                for idc in c.get("ids", []):
                    walk(idc, False)
            continue
        walk(doc, False)
    return acc


@lru_cache(maxsize=None)
def targets(data_dir: Path = DATA_DIR) -> tuple[dict, ...]:
    """Name strings to encode in renderB: one record per placement entry.

    Each record: pool, index, ram (string start), prefix (payload bytes
    before the string), text, families."""
    entries = []
    for pool in POOLS:
        doc = json.loads((data_dir / f"zh/placements/{pool}.json").read_text())
        base = _pool_base(doc)
        for n, e in enumerate(doc["entries"]):
            st = base + _i(e["offset"])
            entries.append((st, st + len(bytes.fromhex(e["payload_hex"])), pool, n))
    entries.sort()
    import bisect
    starts = [e[0] for e in entries]

    def find(p):
        k = bisect.bisect_right(starts, p) - 1
        if k >= 0 and entries[k][0] <= p < entries[k][1]:
            return entries[k]
        return None

    others = _other_ptrs(data_dir)
    shared = {e for e in (find(p) for p in others) if e}
    recs: dict[tuple, dict] = {}
    for fam, key, zh, ptr in _name_refs(data_dir):
        e = find(ptr)
        if e is None or e in shared:
            continue
        k = (e[2], e[3])
        r = recs.setdefault(k, {"pool": e[2], "index": e[3], "ram": ptr,
                                "prefix": ptr - e[0], "text": zh, "families": []})
        if r["ram"] != ptr or r["text"] != zh:
            raise ValueError(f"{e[2]}#{e[3]}: names {r['text']!r}@{r['ram']:#x} and "
                             f"{zh!r}@{ptr:#x} share one entry")
        if fam not in r["families"]:
            r["families"].append(fam)
    return tuple(recs[k] for k in sorted(recs))


def texts(data_dir: Path = DATA_DIR) -> list[str]:
    return [t["text"] for t in targets(data_dir)]


def payload(old_hex: str, rec: dict, data_dir: Path = DATA_DIR) -> str:
    """The entry's new payload: prefix + renderB name + NUL padding to the old length."""
    old = bytes.fromhex(old_hex)
    new = old[:rec["prefix"]] + IN.encode(rec["text"], data_dir)
    if len(new) > len(old):
        raise ValueError(f"{rec['pool']}#{rec['index']} {rec['text']!r}: renderB encoding "
                         f"{len(new)} B > entry {len(old)} B")
    return (new + bytes(len(old) - len(new))).hex()


def skip_ram(data_dir: Path = DATA_DIR) -> frozenset[int]:
    """String starts the live-slot scan must not count (they are registry text)."""
    return frozenset(t["ram"] for t in targets(data_dir))


def skip_entries(data_dir: Path = DATA_DIR) -> frozenset[tuple[str, int]]:
    return frozenset((t["pool"], t["index"]) for t in targets(data_dir))

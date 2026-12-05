"""Names, ID summaries and skill names in the 8px renderB face (the JP mode0 rule).

The JP game draws every name with the renderB 8x16 UI font: the roster and
map panels, 配属, the hangar, pre-battle, the battle lower screen, the
encyclopedia lists and the dialogue speaker plate (``MsgWin_DrawText`` inits
the plate's TextWork in mode0; every ``Chara_GetName`` / ``Pilot_GetName`` /
``Mecha_GetName`` / ``Mecha_GetWeaponName`` reader draws through mode0 or a
kind-1 text sprite).  So does every ID-command summary (``Pilot_GetIDCmdText``,
the ID list's right column, 8 codes) and every pilot-skill name
(``Pilot_GetSkillNameIfLearned`` / ``Pilot_GetLearnedSkillName``: the 配属
ID-ability column and the level-up window).  The translation follows the same
rule: a name is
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
label sharing a weapon name's bytes, an MS-ability or label site): their other
reader has not been proven mode0.  Untranslated placeholder pilots keep their
JP bytes.  Sources: ``units.json`` / ``characters.json`` (names, ``ids[].summary``)
and ``ui.json`` abilities whose every site is a skill-table name; an in-place
summary / skill entry no source re-aims (battle_name_pool 暴击, 指挥2..5)
is encoded from its placement ``text``.
"""
from __future__ import annotations

import bisect
import json
import re
from functools import lru_cache
from pathlib import Path

from . import idcmd_names as IN
from .extract import layout as L

DATA_DIR = IN.DATA_DIR
RAM_BASE = 0x02000000
POOLS = ("resident_caves", "battle_name_pool", "post_dict_labels",
         "retired_atlas_labels", "ui_names_bank")


def _i(v) -> int:
    return v if isinstance(v, int) else int(v, 16)


def _pool_base(doc: dict) -> int:
    return _i(doc["ram_base"]) if "ram_base" in doc else RAM_BASE + _i(doc["file_offset"])


SKILL_TABLE = 0xFC648              # pilot skill records, 0x20 apart, name at +0
SKILL_STRIDE = 0x20
SKILL_END = 0x108E48               # the MS ability table follows (not mode0-proven)
SLOT_RE = re.compile(r"\{SLOT:(\d+)\}")
#: families an in-place entry with no zh source may be migrated for: its
#: placement ``text`` is the source (pilot/unit/weapon names without a zh
#: string are untranslated placeholders and keep their JP bytes)
INPLACE_FAMILIES = ("summary", "skill")


def _family(site: int) -> str | None:
    """The mode0 family of the pointer word at arm9 offset ``site``, or None."""
    if L.CHARDB <= site < L.CHARDB + L.CHARDB_COUNT * L.CHARDB_STRIDE:
        return "pilot" if (site - L.CHARDB) % L.CHARDB_STRIDE == L.PILOT_NAME_FIELD else None
    if L.MASTER_TABLE <= site < L.CHARDB:
        r = (site - L.MASTER_TABLE) % L.MASTER_STRIDE
        if r == L.UNIT_NAME_FIELD:
            return "unit"
        w = r - L.WEAPON_BLOCK
        if 0 <= w < L.WEAPONS_PER_UNIT * L.WEAPON_STRIDE and w % L.WEAPON_STRIDE == 0:
            return "weapon"
        return None
    if L.IDCMD_TABLE <= site < L.IDCMD_TABLE + L.IDCMD_COUNT * L.IDCMD_STRIDE:
        r = (site - L.IDCMD_TABLE) % L.IDCMD_STRIDE
        return "summary" if r == L.IDCMD_SUMMARY else None
    if SKILL_TABLE <= site < SKILL_END:
        return "skill" if (site - SKILL_TABLE) % SKILL_STRIDE == 0 else None
    return None


def _sources(data_dir: Path) -> list[tuple[str, str, int, list[int]]]:
    """(family, zh, ptr, sites) of every translated mode0 string data/zh aims."""
    out = []
    units = json.loads((data_dir / "zh/units.json").read_text())["units"]
    chars = json.loads((data_dir / "zh/characters.json").read_text())["characters"]
    for c in chars:
        if "ptr" in c and c.get("zh"):
            out.append(("pilot", c["zh"], _i(c["ptr"]),
                        [L.CHARDB + c["cid"] * L.CHARDB_STRIDE + L.PILOT_NAME_FIELD]))
        for idc in c.get("ids", []):
            s = idc.get("summary") or {}
            if "ptr" in s and s.get("zh"):
                out.append(("summary", s["zh"], _i(s["ptr"]),
                            [L.IDCMD_TABLE + idc["idn"] * L.IDCMD_STRIDE + L.IDCMD_SUMMARY]))
    for u in units:
        rec = L.MASTER_TABLE + u["utid"] * L.MASTER_STRIDE
        if "ptr" in u and u.get("zh"):
            out.append(("unit", u["zh"], _i(u["ptr"]), [rec + L.UNIT_NAME_FIELD]))
        for w in u.get("weapons", []):
            if "ptr" in w and w.get("zh"):
                out.append(("weapon", w["zh"], _i(w["ptr"]),
                            [rec + L.WEAPON_BLOCK + w["slot"] * L.WEAPON_STRIDE]))
    ui = json.loads((data_dir / "zh/ui.json").read_text())
    for e in ui["abilities"]:
        sites = [_i(s) for s in e["sites"]]
        if e.get("zh") and {_family(s) for s in sites} == {"skill"}:
            out.append(("skill", e["zh"], _i(e["ptr"]), sites))
    return out


def _effective_sites(data_dir: Path) -> dict[int, int]:
    """arm9 pointer site -> the string pointer the built image holds there:
    the data/zh re-aim where one exists, else the JP pointer (data/jp/ui.json
    pointer_strings).  Translated ID-name sites are left out (the ID-name
    bank owns them)."""
    eff = {}
    for p in json.loads((data_dir / "jp/ui.json").read_text())["pointer_strings"]:
        for s in p["sites"]:
            eff[_i(s)] = _i(p["ptr"])
    chars = json.loads((data_dir / "zh/characters.json").read_text())["characters"]
    for c in chars:
        for idc in c.get("ids", []):
            if (idc.get("name") or {}).get("zh"):
                eff.pop(L.IDCMD_TABLE + idc["idn"] * L.IDCMD_STRIDE + L.IDCMD_NAME, None)

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("ptr"), str):
                sites = list(o.get("sites") or [])
                if isinstance(o.get("ptr_site"), str):
                    sites.append(o["ptr_site"])
                for s in sites:
                    eff[_i(s)] = _i(o["ptr"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads((data_dir / "zh/ui.json").read_text()))
    walk(json.loads((data_dir / "zh/placements/stage_titles.json").read_text()))
    for _fam, _zh, ptr, sites in _sources(data_dir):
        for s in sites:
            eff[s] = ptr
    return eff


@lru_cache(maxsize=None)
def targets(data_dir: Path = DATA_DIR) -> tuple[dict, ...]:
    """Strings to encode in renderB: one record per placement entry.

    An entry qualifies when EVERY pointer site the built image aims into it
    belongs to a mode0 family (``_family``).  Its text is the zh string of
    the data/zh source aiming there or, for an in-place summary / skill entry
    no source re-aims, the entry's own ``text``.  Each record: pool, index,
    ram (string start), prefix (payload bytes before the string), text,
    families."""
    entries, docs = [], {}
    for pool in POOLS:
        doc = docs[pool] = json.loads((data_dir / f"zh/placements/{pool}.json").read_text())
        base = _pool_base(doc)
        for n, e in enumerate(doc["entries"]):
            st = base + _i(e["offset"])
            entries.append((st, st + len(bytes.fromhex(e["payload_hex"])), pool, n))
    entries.sort()
    starts = [e[0] for e in entries]

    def find(p):
        k = bisect.bisect_right(starts, p) - 1
        if k >= 0 and entries[k][0] <= p < entries[k][1]:
            return entries[k]
        return None

    reach: dict[tuple, list[tuple[int, str | None]]] = {}
    for site, ptr in _effective_sites(data_dir).items():
        e = find(ptr)
        if e:
            reach.setdefault(e, []).append((ptr, _family(site)))
    texts: dict[tuple, str] = {}
    for _fam, zh, ptr, _sites in _sources(data_dir):
        e = find(ptr)
        if e and texts.setdefault(e, zh) != zh:
            raise ValueError(f"{e[2]}#{e[3]}: {texts[e]!r} and {zh!r} share one entry")
    recs = []
    for e, refs in sorted(reach.items()):
        fams = {f for _p, f in refs}
        if None in fams:
            continue                      # another reader draws it too
        ptrs = {p for p, _f in refs}
        if len(ptrs) != 1:
            raise ValueError(f"{e[2]}#{e[3]}: pointers {sorted(map(hex, ptrs))} into one entry")
        ptr = ptrs.pop()
        text = texts.get(e)
        if text is None:
            if not fams <= set(INPLACE_FAMILIES):
                continue                  # untranslated placeholder name
            text = docs[e[2]]["entries"][e[3]]["text"]
        recs.append({"pool": e[2], "index": e[3], "ram": ptr, "prefix": ptr - e[0],
                     "text": text, "families": sorted(fams)})
    return tuple(sorted(recs, key=lambda r: (r["pool"], r["index"])))


def plain(text: str) -> str:
    """``text`` without its ``{SLOT:n}`` native-glyph tokens."""
    return SLOT_RE.sub("", text)


def texts(data_dir: Path = DATA_DIR) -> list[str]:
    return [plain(t["text"]) for t in targets(data_dir)]


def encode(text: str, data_dir: Path = DATA_DIR) -> bytes:
    """renderB bytes of ``text``; ``{SLOT:n}`` is native renderB glyph n (the
    JP-band Latin and the ↑ / % the summaries keep verbatim)."""
    out, pos = bytearray(), 0
    for m in SLOT_RE.finditer(text):
        out += IN.encode(text[pos:m.start()], data_dir)
        n = int(m.group(1))
        if not IN.token_safe(n):
            raise ValueError(f"{text!r}: {{SLOT:{n}}} is not a renderB glyph")
        out += IN.token(n)
        pos = m.end()
    if "{" in text[pos:]:
        raise ValueError(f"{text!r}: unsupported control token")
    return bytes(out + IN.encode(text[pos:], data_dir))


def payload(old_hex: str, rec: dict, data_dir: Path = DATA_DIR) -> str:
    """The entry's new payload: prefix + renderB name + NUL padding to the old length."""
    old = bytes.fromhex(old_hex)
    new = old[:rec["prefix"]] + encode(rec["text"], data_dir)
    if len(new) > len(old):
        raise ValueError(f"{rec['pool']}#{rec['index']} {rec['text']!r}: renderB encoding "
                         f"{len(new)} B > entry {len(old)} B")
    return (new + bytes(len(old) - len(new))).hex()


def skip_ram(data_dir: Path = DATA_DIR) -> frozenset[int]:
    """String starts the live-slot scan must not count (they are registry text)."""
    return frozenset(t["ram"] for t in targets(data_dir))


def skip_entries(data_dir: Path = DATA_DIR) -> frozenset[tuple[str, int]]:
    return frozenset((t["pool"], t["index"]) for t in targets(data_dir))

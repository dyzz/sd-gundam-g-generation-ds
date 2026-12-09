"""Names, summaries, skills, labels and description banks in the 8px renderB face
(the JP mode0 rule).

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

Also mode0 and encoded here: the terrain names (``g_TerrainTable``; the
system-text bank ones go through utils/system_text.py), the save-list /
battle-header stage titles (descriptor +0x0C / +0x10, their own strings in
atlas_tail_labels -- the chapter card keeps the atlas copy), the 金手指 page
labels (``CHEAT_PATCH_KEY``), and the special-defence names (``SpDef_GetName``, table 0xE71B0, and
``g_SpDefNames`` which the battle scene memcmps over 4 bytes), the labels of
``MODE0_LABELS`` and the four description banks (``BANK_FILES``), whose
ZH-band hanzi the build compiles with ``transcode``.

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
from .extract.system_text import TERRAIN_MAX, TERRAIN_STRIDE, TERRAIN_TABLE  # g_TerrainTable, name at +0

DATA_DIR = IN.DATA_DIR
RAM_BASE = 0x02000000
POOLS = ("resident_caves", "battle_name_pool", "post_dict_labels",
         "retired_atlas_labels", "atlas_tail_labels", "ui_names_bank")


def _i(v) -> int:
    return v if isinstance(v, int) else int(v, 16)


def _pool_base(doc: dict) -> int:
    return _i(doc["ram_base"]) if "ram_base" in doc else RAM_BASE + _i(doc["file_offset"])


SKILL_TABLE = 0xFC648              # pilot skill records, 0x20 apart, name at +0
SKILL_STRIDE = 0x20
SKILL_END = 0x108E48               # the MS ability table follows (not mode0-proven)
SPDEF_TABLE = 0xE71B0              # special-defence records by mecha id, name at +0
SPDEF_STRIDE = 0x1C
SPDEF_END = L.IDCMD_TABLE
SPDEF_CMP = 0x1B60DC               # g_SpDefNames[18]: memcmp'd against SpDef_GetName (bsc_D)
SPDEF_CMP_N = 18
#: JP label strings every reader draws in mode0 (decomp: their TextWorks are
#: TextWork_InitMode0*): a pointer site that held one of them is a label site
MODE0_LABELS = {
    0x0214AE2C: "g_StrLearnLevel",     # レベル  で習得 (ID ability page, 配属, level-up)
    0x0214AE36: "g_StrNoIdAbility",    # IDアビリティなし
    0x0214AE40: "g_StrNoIdCommand",    # IDコマンドなし
    0x0214AE47: "g_StrNoSpDef",        # 特殊防御なし (unit info SPECIAL block)
    0x0214AE92: "g_StrTeamAttack",     # チーム攻撃 (battle lower screen)
    0x0214ACAA: "g_StrActEvade",       # 回避 (battle action in a weapon slot)
    0x0214ACAD: "g_StrActStandby",     # 待機
    0x0214AD09: "g_StrEffReact20",     # 反応＋20 (map unit detail effects)
    0x0214AD10: "g_StrEffReact30",     # 反応＋30
    0x0214AD17: "g_StrEffArmor2",      # 装甲＋2
    0x0214AD1D: "g_StrEffIdSeal",      # ID封印
    0x0214AD22: "g_StrEffInitiativeUp", # 先制UP
    0x0214AD2A: "g_StrEffCaptureUp",   # 捕獲UP
    0x0214AD31: "g_StrEffStartupUp",   # 起動UP
    0x0214AD38: "g_StrEffMovePlus1",   # 移動＋1 (also 装備 preview)
    0x0214AD3E: "g_StrEffMoveSeal",    # 移動封印
    0x0214AD4D: "g_StrBtlTarget",      # 対象 (long-range attack prompt)
    0x0214AD9E: "g_StrIdAbility",      # IDアビリティ (level-up)
    0x0214ADF3: "g_MoveTypeNames",     # 万能 (move types, 装備 preview)
    0x0214ADF8: "g_MoveTypeNames",     # 汎用
    0x0214ADFB: "g_MoveTypeNames",     # 宇宙
    0x0214ADFE: "g_MoveTypeNames",     # 飛行
    0x0214AE01: "g_MoveTypeNames",     # 地上
    0x0214AE04: "g_MoveTypeNames",     # 水陸
    0x0214AE4E: "g_StrCannotChangeEquip", # 装備を変更できません
    0x0214AEBF: "g_AffinityCondNames", # 男性／大人 (pilot affinity conditions)
    0x0214AED1: "g_AffinityCondNames", # 女性／大人
    0x0214AEDF: "g_AffinityCondNames", # 男性
    0x0214AEE4: "g_AffinityCondNames", # 女性
    0x0214AEE7: "g_AffinityCondNames", # 大人
    0x0214AEEA: "g_AffinityCondNames", # 子供
    0x0214AEED: "g_StrLearned",        # を覚えた！ (level-up)
    0x0214AEF3: "g_StrEnhanced",       # にパワーアップした！
    0x0214B016: "g_StrFormSpread",     # 散開 (battle setup formation)
    0x0214B019: "g_StrFormKeep",       # 維持
    0x0214B58C: "g_StrNoItems",        # 選択リストなし (empty list page)
    0x0214AEC8: "g_AffinityCondNames", # 男性／子供
    0x0214AED8: "g_AffinityCondNames", # 女性／子供
    # proven 2026-12-07 by the font/dictionary pair the JP bytes read as: each
    # reads as Japanese only through the renderB charset with the system
    # dictionary (mode0), never through the atlas with the text dictionary
    0x0214ACD5: "なし",                # 无 (sites 0x1B4F78, 0x39E38)
    0x0214ACE6: "ノーマル",            # 普通 (coat table 0x1B511C / 0x1B5188)
    0x0214ACEB: "ビームS",             # 光束S
    0x0214ACEF: "ビームC",             # 光束C
    0x0214AF06: "セーブデータがありません",  # 没有存档 (0x853DC)
    # proven 2026-12-09 the same way (JP bytes read ヒット / セッション / ターン
    # only through renderB + the system dictionary)
    0x0214AD50: "ヒット",              # 命中 (battle forecast, site 0x5970C)
    0x0214AE83: "セッション",          # 章节 (battle terrain page, 0x39908 / 0x3B084)
    0x0214AE8A: "ターン",              # 回 (0x39914 / 0x3B0AC)
    0x0214B00B: "フリーバトル",        # 自由战斗: save-list / battle-header fallback title
}
#: the 金手指 page (data/patches/qol/cheat.c) draws its labels with
#: TextWork_InitMode0: its compiled string table (``string_refs`` of the cave
#: entry in data/patches/code_patches.json) is a mode0 label family
CHEAT_PATCH_KEY = "string_refs"
#: description banks drawn line by line in mode0 (SkillDesc_Draw, StatusScr_*,
#: BstgList_DrawIDCmdText, BstgS_UnitInfo_Draw*): their ZH-band hanzi are
#: compiled to the renderB face at build time (``transcode``)
BANK_FILES = {"1da.bin": "ability_cards", "1db.bin": "command_effects",
              "1df.bin": "special_abilities", "1e0.bin": "special_defenses"}
ESC_RE = re.compile(r"\{(?:SLOT:(\d+)|F0:(\d+)|([0-9A-Fa-f]{2}))\}")
SLOT_RE = ESC_RE
#: families an in-place entry with no zh source may be migrated for: its
#: placement ``text`` is the source (pilot/unit/weapon names without a zh
#: string are untranslated placeholders and keep their JP bytes)
INPLACE_FAMILIES = ("summary", "skill", "label", "title")


def _family(site: int, jp_ptr: int | None = None) -> str | None:
    """The mode0 family of the pointer word at arm9 offset ``site`` (``jp_ptr``:
    the string it holds in the JP image), or None."""
    if jp_ptr in MODE0_LABELS:
        return "label"
    if SPDEF_CMP <= site < SPDEF_CMP + 4 * SPDEF_CMP_N:
        return "spdef_cmp" if (site - SPDEF_CMP) % 4 == 0 else None
    if SPDEF_TABLE <= site < SPDEF_END:
        return "spdef" if (site - SPDEF_TABLE) % SPDEF_STRIDE == 0 else None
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
    if L.STAGE_DESC <= site < L.STAGE_DESC + L.STAGE_DESC_N * L.STAGE_DESC_STRIDE:
        # the save-list / battle-header streams (mode0); the chapter-card
        # fields (+0x1C / +0x20) are mode1 and stay atlas text
        r = (site - L.STAGE_DESC) % L.STAGE_DESC_STRIDE
        return "title" if r in (L.STAGE_DESC_LABEL, L.STAGE_DESC_TITLE) else None
    if TERRAIN_TABLE <= site < TERRAIN_TABLE + TERRAIN_MAX * TERRAIN_STRIDE:
        return "terrain" if (site - TERRAIN_TABLE) % TERRAIN_STRIDE == 0 else None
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
    for e in ui["abilities"] + ui["labels"]:
        sites = [_i(s) for s in e["sites"]]
        fams = {_family(s, _i(e["old_ptr"])) for s in sites}
        if e.get("zh") and None not in fams:
            fam = "label" if "label" in fams else min(fams)
            out.append((fam, e["zh"], _i(e["ptr"]), sites))
    return out


def _jp_sites(data_dir: Path) -> dict[int, int]:
    """arm9 pointer site -> the string pointer it holds in the JP image."""
    out = {}
    for p in json.loads((data_dir / "jp/ui.json").read_text())["pointer_strings"]:
        for s in p["sites"]:
            out[_i(s)] = _i(p["ptr"])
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


def _cheat_refs(data_dir: Path) -> list[int]:
    """String addresses the compiled 金手指 page table holds (mode0 labels)."""
    doc = json.loads((data_dir / "patches/code_patches.json").read_text())
    return [_i(v) for e in doc["entries"] for v in (e.get(CHEAT_PATCH_KEY) or {}).values()]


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
    jp = _jp_sites(data_dir)
    for site, ptr in _effective_sites(data_dir).items():
        e = find(ptr)
        if e:
            reach.setdefault(e, []).append((ptr, _family(site, jp.get(site))))
    for ptr in _cheat_refs(data_dir):
        e = find(ptr)
        if e:
            reach.setdefault(e, []).append((ptr, "label"))
    texts: dict[tuple, str] = {}
    for _fam, zh, ptr, _sites in _sources(data_dir):
        e = find(ptr)
        if e and texts.setdefault(e, zh) != zh:
            raise ValueError(f"{e[2]}#{e[3]}: {texts[e]!r} and {zh!r} share one entry")
    recs = []
    for e, refs in sorted(reach.items()):
        fams = {f for _p, f in refs}
        if None in fams or fams <= {"spdef_cmp"}:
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
    """``text`` without its escapes (``{SLOT:n}``, ``{F0:n}``, ``{NN}``)."""
    return ESC_RE.sub("", text)


def texts(data_dir: Path = DATA_DIR) -> list[str]:
    return [plain(t["text"]) for t in targets(data_dir)]


def encode(text: str, data_dir: Path = DATA_DIR) -> bytes:
    """renderB bytes of ``text``.  Escapes: ``{SLOT:n}`` native renderB glyph n
    (the JP-band Latin and the ↑ / % the summaries keep verbatim), ``{F0:n}``
    UI-dictionary macro n, ``{NN}`` raw byte NN (the 0x01 blank cells of
    レベル  で習得)."""
    out, pos = bytearray(), 0
    for m in ESC_RE.finditer(text):
        out += IN.encode(text[pos:m.start()], data_dir)
        slot, mac, raw = m.groups()
        if slot is not None:
            if not IN.token_safe(int(slot)):
                raise ValueError(f"{text!r}: {{SLOT:{slot}}} is not a renderB glyph")
            out += IN.token(int(slot))
        elif mac is not None:
            out += (0xF000 + int(mac)).to_bytes(2, "big")
        else:
            if int(raw, 16) in (0, 0x03) or int(raw, 16) >= 0xE0:
                raise ValueError(f"{text!r}: {{{raw}}} is not a plain byte")
            out.append(int(raw, 16))
        pos = m.end()
    if "{" in text[pos:]:
        raise ValueError(f"{text!r}: unsupported control token")
    return bytes(out + IN.encode(text[pos:], data_dir))


# ---------------------------------------------------------------------------
# description banks (1da / 1db / 1df / 1e0): build-time transcode
# ---------------------------------------------------------------------------

ZH_BAND = 2196                     # atlas slots >= this are the ZH band


@lru_cache(maxsize=None)
def _zh_band(data_dir: Path) -> dict[int, str]:
    cm = json.loads((data_dir / "charmap.json").read_text())
    from . import text_codec as tc
    return {s: ch for ch, s in tc.encode_tables(cm)[1].items()}       # the bank table



def _tokens(raw: bytes):
    i = 0
    while i < len(raw):
        n = 2 if raw[i] >= 0xE0 and i + 1 < len(raw) else 1
        yield raw[i:i + n]
        i += n


def bank_records(data_dir: Path = DATA_DIR):
    """(file, record) of every description-bank record with zh_hex."""
    for name, stem in sorted(BANK_FILES.items()):
        d = json.loads((data_dir / f"zh/files/battle/{stem}.json").read_text())
        for rec in d["edits"] + ([d["append"]] if "append" in d else []):
            if "zh_hex" in rec:
                yield name, rec


#: hangar parts (names / captions): plain zh, mode0, compiled like the banks
HANGAR_FILES = {"b6e.bin": "part_names", "b6f.bin": "part_captions"}


def hangar_payloads(data_dir: Path = DATA_DIR):
    """(file, ZH-band payload) of every translated hangar record."""
    from . import text_codec as tc
    for name, stem in sorted(HANGAR_FILES.items()):
        d = json.loads((data_dir / f"zh/files/hangar/{stem}.json").read_text())
        for rec in d.get("edits", []) + d.get("entries", []):
            if "zh" in rec:
                yield name, tc.encode(rec["zh"], allow_low15=True, surface="bank")


def bank_texts(data_dir: Path = DATA_DIR) -> list[str]:
    """The ZH-band characters of the description banks and the hangar parts,
    one string per record."""
    zb = _zh_band(data_dir)
    out = []
    raws = [bytes.fromhex(rec["zh_hex"]) for _name, rec in bank_records(data_dir)]
    raws += [raw for _name, raw in hangar_payloads(data_dir)]
    for raw in raws:
        chars = []
        for t in _tokens(raw):
            if len(t) == 2 and t[0] < 0xF0:
                slot = int.from_bytes(t, "big") - 0xE000 + 224
                if slot >= ZH_BAND and slot in zb:
                    chars.append(zb[slot])
        out.append("".join(chars))
    return out


def transcode(raw: bytes, data_dir: Path = DATA_DIR) -> bytes:
    """``raw`` with every ZH-band (12x12 atlas) glyph token replaced by the
    renderB token of the same character: a registry hanzi, or the native
    glyph of a Latin letter / digit / sign.  Everything else (renderB
    one-byte glyphs, JP-band tokens, dictionary macros, the 00 03 line
    breaks) is kept.  Same length: a token that shrinks (a one-byte renderB
    glyph) leaves its NUL padding at the end of its line, before the line's
    own 00, so every line break keeps its offset."""
    zb = _zh_band(data_dir)
    reg, nat = IN.registry_slots(data_dir), IN.native_slots(data_dir)
    out, debt = bytearray(), 0
    for t in _tokens(raw):
        if t == b"\0":
            out += bytes(debt)
            debt = 0
        elif len(t) == 2 and t[0] < 0xF0:
            slot = int.from_bytes(t, "big") - 0xE000 + 224
            ch = zb.get(slot) if slot >= ZH_BAND else None
            if ch is not None:
                ch = IN.ALIASES.get(ch, ch)
                new = (IN.token(reg[ch]) if ch in reg else
                       IN.token(nat[ch]) if not IN.is_cjk(ch) and ch in nat else None)
                if new is None:
                    raise ValueError(f"{ch!r} has no renderB glyph "
                                     "(run build/generate_idname_glyphs.py)")
                debt += len(t) - len(new)
                t = new
        out += t
    out += bytes(debt)
    if len(out) != len(raw):
        raise AssertionError("transcode changed the length")
    return bytes(out)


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

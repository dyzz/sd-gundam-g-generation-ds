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
    # 0x0214AD50 ヒット (命中, site 0x5970C) is mode0 too, but it is the fifth
    # label of the long-range result panel (BtlLongRangeResult_DrawPanel):
    # 攻击 / 对象 / 击破 / 战舰 are 12 px there, so it stays 12 px ZH-band text
    # in atlas_tail_labels (user report 2026-12-18: the one small label); its
    # format is "S2", not the JP "S3" (code patch 0x59710)
    0x0214AE83: "セッション",          # 章节 (battle terrain page, 0x39908 / 0x3B084)
    0x0214AE8A: "ターン",              # 回 (0x39914 / 0x3B0AC)
    0x0214B00B: "フリーバトル",        # 自由战斗: save-list / battle-header fallback title
    # proven 2026-12-10 the same way: untranslated JP signs that read as a
    # sign only through renderB (the atlas reads 蚊 / 狗 / 雁 / 侯坑 /
    # ッビ<<配置>)
    0x0214AD85: "：",                  # sites 0x39E1C, 0x853F8
    0x0214AD8E: "×",                   # 0x38B20, 0x3DC98, 0x40780, 0x49114, 0x5676C, 0x5783C
    0x0214AD91: "%",                   # 0x3DC9C, 0x40784, 0x532AC, 0x56768, 0x57838
    0x0214AE8D: "○○",                # 0x37AD0, 0x56774
    0x0214B468: "ビューイベント",      # 0x80AB4 (ビュー + DICT_SYS イベント)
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


def encode(text: str, data_dir: Path = DATA_DIR, *, controls: bool = False) -> bytes:
    """renderB bytes of ``text``.  Escapes: ``{SLOT:n}`` native renderB glyph n
    (the JP-band Latin and the ↑ / % the summaries keep verbatim), ``{F0:n}``
    UI-dictionary macro n, ``{NN}`` raw byte NN (the 0x01 blank cells of
    レベル  で習得).  ``controls``: a record of a description bank / hangar
    list, where ``{00}`` / ``{03}`` (line framing) are written too."""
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
            if (int(raw, 16) in (0, 0x03) and not controls) or int(raw, 16) >= 0xE0:
                raise ValueError(f"{text!r}: {{{raw}}} is not a plain byte")
            out.append(int(raw, 16))
        pos = m.end()
    if "{" in text[pos:]:
        raise ValueError(f"{text!r}: unsupported control token")
    return bytes(out + IN.encode(text[pos:], data_dir))


# ---------------------------------------------------------------------------
# description banks (1da / 1db / 1df / 1e0) and hangar parts (b6e / b6f)
# ---------------------------------------------------------------------------
# Every reader of these files draws in mode0, so their records are renderB
# text like every name: ``zh`` is written in the renderB notation of
# ``encode(controls=True)`` and never passes through the 12x12 atlas table.
# A description-bank record also commits its bytes (``zh_hex``, what the
# build writes; gate ``idcmd_name_glyphs`` holds ``encode_bank(zh) == zh_hex``
# and build/encode_renderb_names.py refreshes it); a hangar record is
# encoded at build time.

ZH_BAND = 2196                     # atlas slots >= this are the ZH band
#: hangar parts (names / captions): plain zh, mode0
HANGAR_FILES = {"b6e.bin": "part_names", "b6f.bin": "part_captions"}


def encode_bank(text: str, data_dir: Path = DATA_DIR) -> bytes:
    """renderB bytes of one bank / hangar record (``{00}`` ``{03}`` allowed)."""
    return encode(text, data_dir, controls=True)


@lru_cache(maxsize=None)
def _decode_tables(data_dir: Path) -> tuple[dict[int, str], dict[int, str]]:
    rc = json.loads((data_dir / "renderb_charset.json").read_text())["slots"]
    one = {int(s): e["char"] for s, e in rc.items()
           if isinstance(e, dict) and e.get("char") and len(e["char"]) == 1}
    reg = {s: ch for ch, s in IN.registry_slots(data_dir).items()}
    return one, reg


def decode_bank(raw: bytes, data_dir: Path = DATA_DIR) -> str:
    """The notation ``encode_bank`` turns back into exactly ``raw``: a
    character where its renderB glyph is the one the encoder picks, an escape
    everywhere else (``{00}`` NUL, ``{03}`` the line-break operand)."""
    native, reg = _decode_tables(data_dir)
    out, prev = [], b"\0"
    for t in _tokens(raw):
        if t == b"\x03" and prev == b"\0":
            # the line break 00 03 (a record can open with the 03 of the 00
            # that closes the slot before it); elsewhere 0x03 is the digit 2
            out.append("{03}")
            prev = t
            continue
        prev = t
        if len(t) == 2 and t[0] >= 0xF0:
            out.append("{F0:%d}" % (int.from_bytes(t, "big") - 0xF000))
            continue
        slot = t[0] if len(t) == 1 else int.from_bytes(t, "big") - 0xE000 + 224
        ch = reg.get(slot) or native.get(slot)
        ok = False
        if ch and ch not in "{}":
            try:
                ok = IN.encode(ch, data_dir) == t
            except ValueError:
                ok = False
        if ok:
            out.append(ch)
        elif len(t) == 1:
            out.append("{%02X}" % slot)
        else:
            out.append("{SLOT:%d}" % slot)
    text = "".join(out)
    if encode_bank(text, data_dir) != raw:
        raise ValueError(f"{raw.hex()}: no renderB notation round-trips")
    return text


def _tokens(raw: bytes):
    i = 0
    while i < len(raw):
        n = 2 if raw[i] >= 0xE0 and i + 1 < len(raw) else 1
        yield raw[i:i + n]
        i += n


def bank_records(data_dir: Path = DATA_DIR):
    """(file, record) of every description-bank record."""
    for name, stem in sorted(BANK_FILES.items()):
        d = json.loads((data_dir / f"zh/files/battle/{stem}.json").read_text())
        for rec in d["edits"]:
            if "zh_hex" in rec:
                yield name, rec


def hangar_records(data_dir: Path = DATA_DIR):
    """(file, record) of every translated hangar record."""
    for name, stem in sorted(HANGAR_FILES.items()):
        d = json.loads((data_dir / f"zh/files/hangar/{stem}.json").read_text())
        for rec in d.get("edits", []) + d.get("entries", []) + d.get("records", []):
            if "zh" in rec:
                yield name, rec


# ---------------------------------------------------------------------------
# hangar captions: packed into the ledger's block of pool A
# ---------------------------------------------------------------------------
CAPTION_POOL = "ui_names_bank"
CAPTION_SOURCE = "hangar/part_captions.json"
CAPTION_FIX = "hangar_captions"


def caption_block(data_dir: Path = DATA_DIR) -> tuple[int, int]:
    """(offset, reserved bytes) of the ledger's caption block in pool A."""
    return _ledger_block(CAPTION_FIX, data_dir)


def caption_layout(data_dir: Path = DATA_DIR) -> list[dict]:
    """The pool A entries of every translated caption, packed in part order
    from the block start: offset, text (the zh), payload_hex, source."""
    lo, reserved = caption_block(data_dir)
    d = json.loads((data_dir / f"zh/files/{CAPTION_SOURCE}").read_text())
    out, off = [], lo
    for rec in sorted(d["records"], key=lambda r: r["index"]):
        raw = encode_bank(rec["zh"], data_dir)
        out.append({"offset": "0x%X" % off, "text": rec["zh"], "payload_hex": raw.hex(),
                    "source": f"{CAPTION_SOURCE}#{rec['index']}"})
        off += len(raw)
    if off > lo + reserved:
        raise ValueError(f"hangar captions need {off - lo} B > the ledger block's {reserved} B")
    return out


NAME_SOURCE = "hangar/part_names.json"
NAME_FIX = "hangar_names"


def name_block(data_dir: Path = DATA_DIR) -> tuple[int, int]:
    """(offset, reserved bytes) of the ledger's part-name block in pool A."""
    return _ledger_block(NAME_FIX, data_dir)


def name_layout(jp_b6e: bytes, data_dir: Path = DATA_DIR) -> list[dict]:
    """The pool A entries of all 40 part names, packed in part order from the
    block start, each ended by its NUL: a translated name is ``encode_bank(zh)``,
    a 予備 spare its JP bytes (``jp_off``/``jp_len`` of b6e).  The build aims
    every word of table 0x16B474 here, so no reader looks inside b6e
    (utils/extract/layout.PART_NAME_RAM)."""
    lo, reserved = name_block(data_dir)
    d = json.loads((data_dir / f"zh/files/{NAME_SOURCE}").read_text())
    out, off = [], lo
    for rec in sorted(d["entries"], key=lambda r: r["index"]):
        if "zh" in rec:
            raw, text = encode_bank(rec["zh"], data_dir), rec["zh"]
        else:
            o = int(rec["jp_off"], 16)
            raw = jp_b6e[o:o + rec["jp_len"]]
            text = f"b6e JP bytes @{rec['jp_off']}"
        if 0 in raw:
            raise ValueError(f"part name #{rec['index']}: a NUL inside the name")
        raw += b"\0"
        out.append({"offset": "0x%X" % off, "text": text, "payload_hex": raw.hex(),
                    "source": f"{NAME_SOURCE}#{rec['index']}"})
        off += len(raw)
    if off > lo + reserved:
        raise ValueError(f"part names need {off - lo} B > the ledger block's {reserved} B")
    return out


def name_entries(data_dir: Path = DATA_DIR) -> list[tuple[int, dict]]:
    """(index, entry) of the committed part-name entries of pool A."""
    d = json.loads((data_dir / f"zh/placements/{CAPTION_POOL}.json").read_text())
    return [(n, e) for n, e in enumerate(d["entries"])
            if str(e.get("source", "")).startswith(NAME_SOURCE + "#")]


def caption_entries(data_dir: Path = DATA_DIR) -> list[tuple[int, dict]]:
    """(index, entry) of the committed caption entries of pool A."""
    d = json.loads((data_dir / f"zh/placements/{CAPTION_POOL}.json").read_text())
    return [(n, e) for n, e in enumerate(d["entries"])
            if str(e.get("source", "")).startswith(CAPTION_SOURCE + "#")]


# ---------------------------------------------------------------------------
# effect-bank overflow: records that do not fit their file, packed into the
# ledger's block of pool A (utils/data_files.bank_split picks them)
# ---------------------------------------------------------------------------
BANK_OVERFLOW_FIX = "effect_bank_overflow"
BANK_SOURCE_DIR = "battle/"


def _ledger_block(fix: str, data_dir: Path) -> tuple[int, int]:
    led = json.loads((data_dir / "zh/placements/relocation_ledger.json").read_text())
    a = [x for x in led["allocations"] if x.get("fix") == fix]
    if len(a) != 1:
        raise ValueError(f"ledger: {len(a)} {fix} allocations (want 1)")
    return _i(a[0]["offset"]), int(a[0]["reserved"])


def bank_overflow_block(data_dir: Path = DATA_DIR) -> tuple[int, int]:
    """(offset, reserved bytes) of the ledger's effect-bank overflow block in pool A."""
    return _ledger_block(BANK_OVERFLOW_FIX, data_dir)


def bank_overflow_layout(jp_file, jp_arm9: bytes, data_dir: Path = DATA_DIR) -> list[dict]:
    """The pool A entries of every effect-bank record that leaves its file,
    packed 4-aligned from the block start, banks in file-name order, records
    in index order: offset, text (an annotation), payload_hex (the record in
    the JP grammar, ``data_files.bank_records``), source ``battle/<stem>.json#k``.
    A zero word follows the last record (inside the pool's ``size``)."""
    from . import data_files as DF

    lo, reserved = bank_overflow_block(data_dir)
    out, off = [], lo
    for name, stem in sorted(BANK_FILES.items()):
        table = json.loads((data_dir / f"zh/files/battle/{stem}.json").read_text())
        jp = jp_file(name)
        recs, tail = DF.bank_records(table, jp, jp_arm9)
        for k in sorted(DF.bank_split(recs, tail, len(jp))):
            out.append({"offset": "0x%X" % off, "text": f"{name} record {k}",
                        "payload_hex": recs[k].hex(),
                        "source": f"{BANK_SOURCE_DIR}{stem}.json#{k}"})
            off += len(recs[k]) + (-len(recs[k]) % 4)
    # + one zero word: the last record's end, for readers of the bytes
    # (walkers.effect_bank_records; the pool's tail past ``size`` is not zero)
    if off + 4 > lo + reserved:
        raise ValueError(f"effect-bank overflow needs {off + 4 - lo} B > the ledger block's {reserved} B")
    return out


def bank_overflow_entries(data_dir: Path = DATA_DIR) -> list[tuple[int, dict]]:
    """(index, entry) of the committed effect-bank overflow entries of pool A."""
    d = json.loads((data_dir / f"zh/placements/{CAPTION_POOL}.json").read_text())
    stems = {f"{BANK_SOURCE_DIR}{stem}.json#" for stem in BANK_FILES.values()}
    return [(n, e) for n, e in enumerate(d["entries"])
            if str(e.get("source", "")).split("#")[0] + "#" in stems]


def bank_overflow_moved(data_dir: Path = DATA_DIR) -> dict[str, dict[int, tuple[int, bytes]]]:
    """file -> {record index: (RAM address, payload)} of the committed overflow entries."""
    pool = json.loads((data_dir / f"zh/placements/{CAPTION_POOL}.json").read_text())
    base = _i(pool["ram_base"])
    by_stem = {stem: name for name, stem in BANK_FILES.items()}
    out: dict[str, dict[int, tuple[int, bytes]]] = {name: {} for name in BANK_FILES}
    for _n, e in bank_overflow_entries(data_dir):
        src, k = e["source"].rsplit("#", 1)
        name = by_stem[src[len(BANK_SOURCE_DIR):-len(".json")]]
        out[name][int(k)] = (base + _i(e["offset"]), bytes.fromhex(e["payload_hex"]))
    return out


def native_bytes(text: str, data_dir: Path = DATA_DIR) -> bytes:
    """The bytes of bank / hangar record ``text`` that are NOT registry
    glyphs: escapes, macros and native renderB characters.  They are what the
    live-slot scan counts (utils.capacity): a registry glyph is laid out by
    build/generate_idname_glyphs.py and must not pin its own cell; so is a
    non-CJK character with no safe native slot (Ⅱ), which the registry copies."""
    reg, nat = IN.registry_slots(data_dir), IN.native_slots(data_dir)

    def native(c: str) -> bool:
        c = IN.ALIASES.get(c, c)
        return c not in reg and not IN.is_cjk(c) and c in nat

    out, pos = [], 0
    for m in ESC_RE.finditer(text):
        out.append("".join(c for c in text[pos:m.start()] if native(c)))
        out.append(m.group(0))
        pos = m.end()
    out.append("".join(c for c in text[pos:] if native(c)))
    return encode_bank("".join(out), data_dir)


def bank_texts(data_dir: Path = DATA_DIR) -> list[str]:
    """The registry characters of the description banks and the hangar parts,
    one string per record (glyph-registry sources)."""
    return [plain(rec["zh"]) for _name, rec in
            list(bank_records(data_dir)) + list(hangar_records(data_dir))]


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
    """Placement entries whose payload is renderB text encoded from a zh
    source: the pointer-reached names, the hangar captions and part names
    and the effect-bank overflow records."""
    return frozenset([(t["pool"], t["index"]) for t in targets(data_dir)]
                     + [(CAPTION_POOL, n) for n, _e in caption_entries(data_dir)]
                     + [(CAPTION_POOL, n) for n, _e in name_entries(data_dir)]
                     + [(CAPTION_POOL, n) for n, _e in bank_overflow_entries(data_dir)])

"""Build translated system-screen text (sources in utils.extract.system_text).

Two owners:

* ARM9 resident bank — win/lose conditions and terrain names are compiled into
  one bank in the retired JP glyph atlas at RAM 0x0211CD80 (file 0x11CD80),
  between the EV/TEAM bank and the briefing bank.  The original atlas has no
  reader after the font literal is retargeted (docs/ROM_STRUCTURE.md §2.1), and
  the relocation ledger owns the span as pool ``retired_atlas_system_text``.
  Table words in g_CondTexts / g_TerrainTable are re-aimed with their JP value
  asserted.
* NitroFS name lists — 1ea/b74 (sound mode) are rebuilt with their in-file
  offset table; 44a/b40 are rebuilt 4-aligned and their ARM9 offset tables
  ([count, offsets..., size]) are rewritten.  Every entry is explicit in
  data/zh/files/system/<file>.json: ``zh`` (encoded here) or ``hex`` (kept
  verbatim; reconciliation proves it equals the JP source bytes).

Surfaces: conditions and free-battle names are font mode 1 (renderA-direct,
``stage``); terrain, dev-tree (b40) and SE (b74) names are font mode 0 and
use the 8px renderB name face (utils/renderb_names.encode), like their JP
originals; BGM titles keep their JP bytes (owner ruling
2026-12-06: song titles are not translated).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import text_codec as tc
from .extract.system_text import (
    COND_COUNT, COND_LINE_CODES, COND_TABLE, NAME_FILES, TERRAIN_CODES,
    TERRAIN_STRIDE, TERRAIN_TABLE, cstr, name_file_offsets,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAM_BASE = 0x02000000
BANK_RAM = 0x0211CD80
BANK_LIMIT = 0x02121000
BANK_POOL = "retired_atlas_system_text"
NAME_FILE_DIR = "zh/files/system"
#: renderB one-byte codes a translated mode-0 name may keep (only if its JP
#: record used them): space and the ideographic comma.
BANK_KEEP_BYTES = frozenset({0x01, 0x7A})
#: name lists drawn, like their JP originals, in the 8px renderB face
#: (utils/renderb_names.encode): the SE column (b74) is 5 codes in 48 px,
#: which 12px atlas hanzi overflow; the dev-tree names (b40) are mode0 too.
RENDERB_FILES = frozenset({"b74.bin", "b40.bin"})


def _i(value) -> int:
    return value if isinstance(value, int) else int(value, 16)


def codes(raw: bytes) -> int:
    """Number of glyph codes (what the game's n-limits count)."""
    n = i = 0
    while i < len(raw):
        i += 2 if raw[i] >= 0xE0 else 1
        n += 1
    return n


def one_byte_codes(raw: bytes) -> frozenset[int]:
    out, i = set(), 0
    while i < len(raw):
        if raw[i] >= 0xE0:
            i += 2
        else:
            out.add(raw[i])
            i += 1
    return frozenset(out)


def encode(text: str, surface: str, jp_raw: bytes, cm: tc.Charmap) -> bytes:
    if surface == "renderb":
        from . import renderb_names
        # the renderB space is the blank byte 0x01, kept only where the JP
        # record used it
        if " " in text and 0x01 not in one_byte_codes(jp_raw):
            raise ValueError(f"{text!r}: no space byte in the JP record")
        raw = renderb_names.encode(text.replace(" ", "{01}"))
    elif surface == "bank":
        allowed = one_byte_codes(jp_raw) & BANK_KEEP_BYTES
        # renderB meanings of the kept one-byte codes (the charmap's own 、 is
        # the renderA comma 0x02, which the trampoline font draws as kana)
        if "、" in text and 0x7A not in allowed:
            raise ValueError(f"{text!r}: no renderB comma in the JP record")
        raw = tc.encode(text.replace(" ", "{01}").replace("、", "{7A}"), cm,
                        surface="bank", allowed_one_bytes=allowed)
        if " " in text and 0x01 not in allowed:
            raise ValueError(f"{text!r}: no space byte in the JP record")
    else:
        if " " in text and 0x01 not in one_byte_codes(jp_raw):
            raise ValueError(f"{text!r}: no space byte in the JP record")
        raw = tc.encode(text.replace(" ", "{01}"), cm, surface="stage")
    if b"\x00" in raw:
        raise ValueError(f"{text!r}: encodes a 0x00 byte (terminator or low byte)")
    return raw


def renderb_texts(data_dir: Path | None = None) -> list[str]:
    """Translated mode0 system names -- the renderB name lists and the terrain
    names (glyph-registry sources)."""
    out = [entry["zh"].replace(" ", "") for name in sorted(RENDERB_FILES)
           for entry in load_name_table(name, data_dir)["entries"] if "zh" in entry]
    mapping = json.loads(((data_dir or DATA_DIR) / "zh/system_text.json").read_text(encoding="utf-8"))
    return out + [entry["zh"] for entry in mapping["terrain"]]


def load_name_table(name: str, data_dir: Path | None = None) -> dict:
    path = (data_dir or DATA_DIR) / NAME_FILE_DIR / f"{name[:-4]}.json"
    table = json.loads(path.read_text(encoding="utf-8"))
    if table.get("file") != name or table.get("format") != "name_list":
        raise ValueError(f"{path}: not the name_list table of {name}")
    return table


# ---------------------------------------------------------------------------
# NitroFS name lists
# ---------------------------------------------------------------------------

def name_entries(table: dict, cm: tc.Charmap | None = None) -> list[bytes]:
    """Encoded payload of every entry, in index order (no terminators)."""
    name = table["file"]
    surface, limit = NAME_FILES[name][3], NAME_FILES[name][4]
    if name in RENDERB_FILES:
        surface = "renderb"
    cm = cm or tc.load_charmap()
    out = []
    for k, entry in enumerate(table["entries"]):
        if entry.get("index") != k:
            raise ValueError(f"{name}: entries must be listed densely by index (at {k})")
        if ("zh" in entry) == ("hex" in entry):
            raise ValueError(f"{name}[{k}]: exactly one of zh / hex")
        if "hex" in entry:
            raw = bytes.fromhex(entry["hex"])
        else:
            raw = encode(entry["zh"], surface, bytes.fromhex(entry["jp_hex"]), cm)
        if b"\x00" in raw or codes(raw) > limit:
            raise ValueError(f"{name}[{k}]: {codes(raw)} codes exceed the {limit}-code field")
        out.append(raw)
    return out


def build_name_file(table: dict, jp: bytes | None = None, jp_arm9: bytes | None = None,
                    cm: tc.Charmap | None = None) -> tuple[bytes, list[int]]:
    """Rebuild one name file -> (file bytes, per-entry string offsets).

    With ``jp``/``jp_arm9`` given, the entry universe and every verbatim/JP
    reference payload are asserted against the source file."""
    name = table["file"]
    layout = NAME_FILES[name][0]
    payloads = name_entries(table, cm)
    if jp is not None and (layout == "file_table" or jp_arm9 is not None):
        src = name_file_offsets(jp_arm9 or b"", name, jp)
        if len(src) != len(payloads):
            raise ValueError(f"{name}: {len(payloads)} entries, source has {len(src)}")
        for k, (off, entry) in enumerate(zip(src, table["entries"])):
            jp_raw = cstr(jp, off)
            want = entry.get("hex", entry.get("jp_hex"))
            if bytes.fromhex(want) != jp_raw:
                raise ValueError(f"{name}[{k}]: recorded JP bytes differ from the source file")
    out = bytearray()
    offsets = []
    if layout == "file_table":
        out += b"\0" * (4 * len(payloads))
        for k, raw in enumerate(payloads):
            offsets.append(len(out))
            out += raw + b"\0"
        struct.pack_into(f"<{len(offsets)}I", out, 0, *offsets)
        out += b"\0" * (-len(out) % 4)
    else:
        for raw in payloads:
            offsets.append(len(out))
            out += raw + b"\0"
            out += b"\0" * (-len(out) % 4)
    return bytes(out), offsets


def name_table_edits(jp_arm9: bytes, data_dir: Path | None = None,
                     cm: tc.Charmap | None = None) -> list[dict]:
    """ARM9 offset-table words of the rebuilt 44a/b40 files."""
    edits = []
    for name, (layout, table_off, words, _surface, _limit) in NAME_FILES.items():
        if layout != "arm9_table":
            continue
        data, offsets = build_name_file(load_name_table(name, data_dir), cm=cm)
        old = struct.unpack_from(f"<{words}I", jp_arm9, table_off)
        new = [words, *offsets, len(data)]
        if len(new) != words or old[0] != words:
            raise ValueError(f"{name}: ARM9 table shape differs")
        for k, (o, n) in enumerate(zip(old, new)):
            if o != n:
                edits.append({"site": table_off + 4 * k, "old": o, "new": n,
                              "what": f"{name} offset table word {k}"})
    return edits


# ---------------------------------------------------------------------------
# ARM9 resident bank (conditions + terrain)
# ---------------------------------------------------------------------------

def build_bank(jp_arm9: bytes, mapping: dict, cm: tc.Charmap | None = None) -> dict:
    cm = cm or tc.load_charmap()
    if _i(mapping["bank"]["ram"]) != BANK_RAM or mapping["bank"]["pool"] != BANK_POOL:
        raise ValueError("system text bank moved without updating utils/system_text.py")
    bank = bytearray()
    placed: dict[bytes, int] = {}
    edits = []

    def place(blob: bytes) -> int:
        if blob not in placed:
            placed[blob] = len(bank)
            bank.extend(blob)
        return BANK_RAM + placed[blob]

    seen = set()
    for entry in mapping["conditions"]:
        k = entry["index"]
        if not 0 < k < COND_COUNT or k in seen:
            raise ValueError(f"condition {k}: bad or duplicate index")
        seen.add(k)
        site = COND_TABLE + 4 * k
        old = struct.unpack_from("<I", jp_arm9, site)[0]
        off = old - RAM_BASE
        jp1 = cstr(jp_arm9, off)
        jp2 = cstr(jp_arm9, off + len(jp1) + 1)
        lines = entry["lines"]
        if len(lines) != 2:
            raise ValueError(f"condition {k}: needs exactly two lines")
        raw = [encode(line, "stage", jp, cm) if line else b""
               for line, jp in zip(lines, (jp1, jp2))]
        if not raw[0] or any(codes(r) > COND_LINE_CODES for r in raw):
            raise ValueError(f"condition {k}: empty first line or a line over {COND_LINE_CODES} codes")
        edits.append({"site": site, "old": old,
                      "new": place(raw[0] + b"\0" + raw[1] + b"\0"),
                      "what": f"g_CondTexts[{k}]"})

    seen = set()
    for entry in mapping["terrain"]:
        k = entry["index"]
        if k in seen:
            raise ValueError(f"terrain {k}: duplicate index")
        seen.add(k)
        site = TERRAIN_TABLE + k * TERRAIN_STRIDE
        old = struct.unpack_from("<I", jp_arm9, site)[0]
        raw = encode(entry["zh"], "renderb", cstr(jp_arm9, old - RAM_BASE), cm)
        if codes(raw) > TERRAIN_CODES:
            raise ValueError(f"terrain {k}: over {TERRAIN_CODES} codes")
        edits.append({"site": site, "old": old, "new": place(raw + b"\0"),
                      "what": f"g_TerrainTable[{k}].name"})

    bank.extend(b"\0" * (-len(bank) % 4))
    if BANK_RAM + len(bank) > BANK_LIMIT:
        raise ValueError(f"system text bank {len(bank)} B overruns {BANK_LIMIT:#x}")
    return {"ram": BANK_RAM, "bytes": bytes(bank), "edits": edits}

"""Code-binary (arm9) assembly: translated tables + patches + relocated banks.

The translated game rebuilds its code binary from the ORIGINAL Japanese image in
two moves:

1. HEAD EDITS  [0x0 .. 0x1B6DA0)
   The original image is kept and selectively overwritten from the translation
   mapping (keys = extractor addresses/ids; table geometry lives in
   utils/extract/layout.py, the single home):
     * unit/char maps   data/zh/units.json        name/weapon pointer words
                        data/zh/characters.json   pilot/ID-command pointer words
                                                  + detail offset-table slots
     * UI map           data/zh/ui.json           label/ability literal sites, the
                                                  text-macro dictionary, resource
                                                  offset words (+ derived cut-in
                                                  quote offsets, parts offsets)
     * placements       data/zh/placements/*.json translated string bytes written
                                                  in place (pools) or into
                                                  verified-free caves
     * event text       data/zh/event_text.json   embedded story/briefing blocks
     * code patches     data/patches/code_patches.json   documented render/decoder
                                             detours, cave bodies, gameplay tweaks
     * raw regions      data/patches/raw_regions.json    annotated residual bytes

2. APPENDED BANKS  [0x1B6DA0 ..)
   The original image ends with a 2-entry boot-time autoload list (ITCM/DTCM).
   The translated image replaces that list with two extra autoload payloads and
   a 4-entry list, so the boot code itself copies our data into RAM:

       [12x12 glyph atlas]   -> RAM 0x023027A0   data/font/atlas12.bin
       [UI/name string bank] -> RAM 0x02328720   data/zh/placements/ui_names_bank.json
       [4-entry autoload list]

   The autoload loader walks the list forward while its SOURCE pointer advances
   continuously, so payload file order must equal list order; the ITCM/DTCM
   payloads stay in the head (at 0x1B6860) and the appended payloads follow at
   0x1B6DA0.  Boot-time facts that pin the RAM addresses:
     * the crt0 BSS clear runs [0x021B6860, 0x023027A0): the atlas sits exactly
       at the byte where clearing STOPS, the byte the original heap began at;
     * the heap floor literal (arena-lo) is pinned at 0x02348A00, above the UI
       bank (the game never allocates from the arena, the value is inert);
     * the briefing/help/title bank occupies the retired resident JP atlas
       at RAM 0x02121000, so it needs no heap change or autoload entry.
       This avoids the nds-bootstrap ROM-in-RAM window 0x023EC000..0x023FC000.
   Module-params words at 0xB0C/0xB10 must point at the relocated list, the
   renderer's atlas base literal at 0x1315C at the relocated atlas, and the
   arena-lo literal at 0xA48F8 at HEAP_FLOOR.

   EV/special TEAM records use the original, retired glyph-atlas tail at
   RAM 0x0211C600. It is inside the resident image, after every rendering cave,
   and needs neither a new autoload entry nor a heap reservation.

The 12-byte "nitrocode" trailer that follows the image inside the ROM is owned
by the container layer (utils/rom.py keeps it verbatim); it is NOT part of the
image built here.

Public entry point:  build_arm9(jp_arm9, data_dir=None) -> bytes
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

from . import (battle_system_graphics, font_atlas, idcmd_details, idcmd_names, map_command_menu,
               speaker_plate, system_text, team_attack, trampoline_latin, text_codec)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

RAM_BASE = 0x02000000
IMAGE_LEN = 0x1B6DB8          # original image (without the nitrocode trailer)
FOOTER_LEN = 0x0C
NITROCODE = b"\x21\x06\xc0\xde"
LIST_OFF = 0x1B6DA0           # original 2-entry autoload list == append point
AUTOLOAD_SRC_OFF = 0x1B6860   # autoload source block (ITCM+DTCM payloads)

# ModuleParams / relocation literals (file offsets; RAM = RAM_BASE + offset)
MP_LIST_START = 0xB0C
MP_LIST_END = 0xB10
MP_AUTOLOAD_SRC = 0xB14
MP_BSS_END = 0xB1C
FONT_PTR_LITERAL = 0x1315C    # glyph renderer's atlas base
ARENA_LO_LITERAL = 0xA48F8    # default heap floor
# The game never allocates from the OS arena (no OS_InitAlloc), so the floor is
# inert; it stays pinned at the value every release shipped with (the end of
# the pre-compaction pool A bank) instead of following the bank's length.
HEAP_FLOOR = 0x02348A00
# Pool A durable span: [0x02328720, 0x0232C800); above it the stage and work
# buffers overwrite whatever the autoload copied.
POOL_A_CAPACITY = 0x40E0

FONT_RAM = 0x023027A0         # == BSS-clear end == original heap floor
ITCM_ENTRY = (0x01FF8000, 0x520, 0)
DTCM_ENTRY = (0x027C0000, 0x020, 0)

# table geometry: single home = utils/extract/layout.py (the canonical
# extraction package); the write side uses the SAME constants the extractor
# reads with, so a location can never be extracted and patched differently.
from .extract import layout as L  # noqa: E402


def _i(v) -> int:
    """Parse an int that may be stored as '0x..' hex string."""
    return v if isinstance(v, int) else int(str(v), 16)


class _Image:
    """Byte patcher over the original image with old-value assertions."""

    def __init__(self, jp: bytes):
        self.jp = jp                      # pristine original (for asserts)
        self.buf = bytearray(jp[:LIST_OFF])

    def put(self, off: int, payload: bytes, what: str = "?"):
        if off < 0 or off + len(payload) > LIST_OFF:
            raise ValueError(f"{what}: write [{off:#x},{off + len(payload):#x}) "
                             f"outside the image head")
        self.buf[off:off + len(payload)] = payload

    def put_u32(self, off: int, value: int, what: str = "?",
                expect_old: int | None = None):
        if expect_old is not None:
            old = struct.unpack_from("<I", self.jp, off)[0]
            if old != expect_old:
                raise ValueError(f"{what}: word at {off:#x} is {old:#010x}, "
                                 f"expected {expect_old:#010x}")
        struct.pack_into("<I", self.buf, off, value)

    def put_u16(self, off: int, value: int, what: str = "?"):
        struct.pack_into("<H", self.buf, off, value)

    def put_hex(self, off: int, new_hex: str, what: str = "?",
                old_hex: str | None = None):
        new = bytes.fromhex(new_hex)
        if old_hex is not None:
            old = bytes.fromhex(old_hex)
            if self.jp[off:off + len(old)] != old:
                raise ValueError(f"{what}: bytes at {off:#x} do not match the "
                                 f"recorded original")
        self.put(off, new, what)


def _load(data_dir: Path, rel: str) -> dict:
    return json.loads((data_dir / rel).read_text())


def _ledger_owns(ledger: dict, pool: str, lo: int, hi: int):
    """Exactly one ledger allocation of ``pool`` must own [lo, hi) and no other
    allocation may intersect it."""
    owned = False
    for allocation in ledger["allocations"]:
        if allocation.get("ram") is None:
            continue
        a_lo = _i(allocation["ram"])
        a_hi = a_lo + _i(allocation.get("reserved", allocation.get("bytes", 0)))
        if max(a_lo, lo) >= min(a_hi, hi):
            continue
        if allocation.get("pool") != pool or owned or (a_lo, a_hi) != (lo, hi):
            raise ValueError(f"{pool} [{lo:#x},{hi:#x}) overlaps another ledger allocation")
        owned = True
    if not owned:
        raise ValueError(f"{pool} [{lo:#x},{hi:#x}) is absent from the relocation ledger")


# ---------------------------------------------------------------------------
# head-edit appliers (one per data file family)
# ---------------------------------------------------------------------------

def _apply_units(img: _Image, data_dir: Path):
    d = _load(data_dir, "zh/units.json")
    for e in d["units"]:
        rec = L.MASTER_TABLE + e["utid"] * L.MASTER_STRIDE
        if "ptr" in e:
            img.put_u32(rec + L.UNIT_NAME_FIELD, _i(e["ptr"]),
                        f"unit name {e['utid']}")
        if "carrier_capacity" in e:
            # warship carrier-capacity stat (u16). Spec/default value: applies to
            # newly acquired units; existing saves bake their own slot allocation.
            img.put_u16(rec + L.UNIT_CARRIER_CAP, int(e["carrier_capacity"]),
                        f"unit {e['utid']} carrier capacity")
        for wpn in e.get("weapons", []):
            if "ptr" in wpn:
                off = rec + L.WEAPON_BLOCK + wpn["slot"] * L.WEAPON_STRIDE
                img.put_u32(off, _i(wpn["ptr"]),
                            f"weapon name {e['utid']}/{wpn['slot']}")


def _apply_characters(img: _Image, data_dir: Path):
    d = _load(data_dir, "zh/characters.json")
    for e in d["characters"]:
        if "ptr" in e:
            img.put_u32(L.CHARDB + e["cid"] * L.CHARDB_STRIDE + L.PILOT_NAME_FIELD,
                        _i(e["ptr"]), f"pilot name {e['cid']}")
        for idc in e.get("ids", []):
            rec = L.IDCMD_TABLE + idc["idn"] * L.IDCMD_STRIDE
            name = idc.get("name") or {}
            summ = idc.get("summary") or {}
            if "ptr" in name:
                img.put_u32(rec + L.IDCMD_NAME, _i(name["ptr"]),
                            f"ID command {idc['idn']} name")
            if "ptr" in summ:
                img.put_u32(rec + L.IDCMD_SUMMARY, _i(summ["ptr"]),
                            f"ID command {idc['idn']} summary")
    for e in d["detail_offsets"]:
        img.put_u32(L.DETAIL_OFFTAB + e["didx"] * 4, _i(e["offset"]),
                    f"ID command detail offset {e['didx']}")


def _apply_sites(img: _Image, entries: list, what: str):
    """Re-aim every literal pointer word in `sites` (asserting the JP word)."""
    for e in entries:
        new, old = _i(e["ptr"]), _i(e["old_ptr"])
        for site in e["sites"]:
            img.put_u32(_i(site), new, f"{what} site {site}", expect_old=old)


def _apply_parts(img: _Image, data_dir: Path):
    # names: all 40 are pool A entries; every reader adds the word to b6e's
    # RAM base (the unit-detail copy is re-pointed there by the code patch at
    # layout.PART_NAME_DETAIL_SITES), wrapping, so the word is the distance
    from . import renderb_names as RN
    pool = _load(data_dir, f"zh/placements/{RN.CAPTION_POOL}.json")
    base = _i(pool["ram_base"])
    names = RN.name_entries(data_dir)
    if sorted(int(e["source"].rsplit("#", 1)[1]) for _n, e in names) != list(range(L.PART_COUNT - 1)):
        raise ValueError("hangar part names: pool A must hold exactly parts 0..39")
    for _n, e in names:
        k = int(e["source"].rsplit("#", 1)[1])
        word = (base + _i(e["offset"]) - L.PART_NAME_RAM) & 0xFFFFFFFF
        site = L.PART_NAME_OFFTAB + k * 4
        img.put_u32(site, word, f"parts name {k}",
                    expect_old=struct.unpack_from("<I", img.jp, site)[0])
    # captions: each translated record is a pool A entry; the getter adds the
    # word to b6f's RAM base (wrapping), so the word is the distance there
    for _n, e in RN.caption_entries(data_dir):
        k = int(e["source"].rsplit("#", 1)[1])
        if not 0 <= k < L.PART_REAL:
            raise ValueError(f"hangar caption #{k}: not a real part")
        word = (base + _i(e["offset"]) - L.PART_CAP_RAM) & 0xFFFFFFFF
        site = L.PART_CAP_OFFTAB + (k + 1) * 4
        img.put_u32(site, word, f"parts caption {k}",
                    expect_old=struct.unpack_from("<I", img.jp, site)[0])


def _apply_cutin_offsets(img: _Image, data_dir: Path):
    """Write the cut-in quote offset table DERIVED from the quote bank.

    The 1dc.bin quote bank is a concatenation of (header + payload +
    terminator + pad4) records; the arm9 table (u32[943] at layout.CUTIN_OFFTAB)
    holds each record's start offset (table[count-1] = total size sentinel)
    plus a separate resource-size word.  Deriving the offsets from
    data/zh/files/battle/cutin_quotes.json at build time makes it IMPOSSIBLE
    for quote edits to desynchronize the table (the 名台词-mispairing
    regression class: the table went stale after quote records changed
    length, so every cut-in showed the wrong character's quote)."""
    from . import data_files, text_codec

    q = json.loads((data_dir / "zh" / "files" / "battle" / "cutin_quotes.json").read_text())
    offs, pos = [], 0
    for g in q["groups"]:
        offs.append(pos)
        payload = (bytes.fromhex(g["zh_hex"]) if g.get("zh_hex")
                   else text_codec.encode(g["zh"], allow_low15=True))
        pos += len(bytes.fromhex(g["header"])) + len(payload)
        pos += len(data_files.CUTIN_TERMINATOR)
        pos += (-pos) % 4
    offs.append(pos)                                   # size sentinel entry
    if len(offs) != L.CUTIN_OFFTAB_N:
        raise ValueError(f"cut-in offsets: derived {len(offs)} entries, "
                         f"table holds {L.CUTIN_OFFTAB_N}")
    for k, off in enumerate(offs):
        img.put_u32(L.CUTIN_OFFTAB + k * 4, off, f"cut-in quote offset {k}")
    img.put_u32(L.CUTIN_RESOURCE_SIZE_WORD, pos, "cut-in resource size")


def _apply_effect_bank_offsets(img: _Image, data_dir: Path, jp_file):
    """Both arm9 offset-table copies of each packed effect bank, derived from
    the same bank_layout the file builder uses (the cut-in lesson: a table is
    never maintained by hand).  A record that does not fit its file is a pool A
    entry (renderb_names.bank_overflow_layout); its word in each copy is the
    distance from that copy's reader base (layout.EFFECT_BANK_BASES)."""
    from . import data_files
    from . import renderb_names as RN

    overflow = RN.bank_overflow_moved(data_dir)
    for name in sorted(data_files.BANK_SURFACE_FILES):
        if jp_file is None:
            raise ValueError("build_arm9: the packed effect banks need the JP data files")
        jp = jp_file(name)
        table = _load(data_dir, "zh/files/" + data_files.DATA_FILE_TABLES[name])
        moved = overflow[name]
        recs, _tail = data_files.bank_records(table, jp, img.jp)
        for k, (_ram, payload) in moved.items():
            if payload != recs[k]:
                raise ValueError(f"{name} record {k}: its pool A entry is stale "
                                 f"(run build/encode_renderb_names.py --jp <JP ROM>)")
        _, offsets = data_files.bank_layout(table, jp, img.jp,
                                            {k: ram for k, (ram, _p) in moved.items()})
        for tab, base in zip(L.EFFECT_BANK_OFFTABS[name], L.EFFECT_BANK_BASES[name]):
            for k, off in enumerate(offsets):
                site = tab + 4 + 4 * k
                # a moved record: the reader adds the word to its base (wrapping)
                word = (off[1] - base) & 0xFFFFFFFF if isinstance(off, tuple) else off
                img.put_u32(site, word, f"{name} record offset {k}",
                            expect_old=struct.unpack_from("<I", img.jp, site)[0])


def _apply_bark_offsets(img: _Image, data_dir: Path, jp_file):
    """Each bark file's arm9 offset table and resource-size word, derived from
    the same bark_layout the file builder uses (unchanged words when no record
    of the file grows)."""
    from . import data_files

    if jp_file is None:
        raise ValueError("build_arm9: the bark layout needs the JP data files")
    for name, (tab, width) in sorted(L.BARK_OFFTABS.items()):
        jp = jp_file(name)
        table = _load(data_dir, "zh/files/" + data_files.DATA_FILE_TABLES[name])
        data, offsets = data_files.bark_layout(table, jp, img.jp)
        fmt = "<I" if width == 4 else "<H"
        for k, off in enumerate(offsets):
            site = tab + width * (1 + k)
            old = struct.unpack_from(fmt, img.jp, site)[0]
            if old != off:
                struct.pack_into(fmt, img.buf, site, off)
        size_word = L.FILE_SIZE_TABLE + 4 * int(name[:-4], 16)
        img.put_u32(size_word, len(data), f"{name} resource size", expect_old=len(jp))
    # 1dd loads whole to one literal (also its records' return base): its own buffer
    img.put_u32(L.BARK_1DD_LOAD_LITERAL, L.BARK_1DD_BUFFER[0], "1dd load buffer",
                expect_old=0x02340000)


def _apply_weapon_list_size(img: _Image, data_dir: Path, jp_file):
    """31e.bin's resource-size word (the bark weapon-insert loader reads the
    file whole by it): the built weapon list's length."""
    from . import data_files

    name = L.WEAPON_LIST_FILE
    jp = jp_file(name)
    table = _load(data_dir, "zh/files/" + data_files.DATA_FILE_TABLES[name])
    data = data_files._build_weapon_list(table, jp)
    img.put_u32(L.FILE_SIZE_TABLE + 4 * int(name[:-4], 16), len(data),
                f"{name} resource size", expect_old=len(jp))


def _apply_bio_offsets(img: _Image, data_dir: Path):
    """Write both encyclopedia bio offset tables DERIVED from the bio banks.

    Mirrors _apply_cutin_offsets: data/zh/files/library/{character,unit}_bios.json
    (format "bio_bank") define every record's emitted length; the arm9 tables
    (u32[N]+sentinel at layout.CHAR_BIO_OFFTAB / UNIT_BIO_OFFTAB) plus each
    bank's resource-size word are recomputed here so record growth can never
    desynchronize table and bank."""
    from . import data_files

    for rel, offtab, count, size_word, what in (
            ("zh/files/library/character_bios.json", L.CHAR_BIO_OFFTAB,
             L.CHAR_BIO_N, L.CHAR_BIO_SIZE_WORD, "char bio"),
            ("zh/files/library/unit_bios.json", L.UNIT_BIO_OFFTAB,
             L.UNIT_BIO_N, L.UNIT_BIO_SIZE_WORD, "unit bio")):
        table = json.loads((data_dir / rel).read_text(encoding="utf-8"))
        if table.get("format") != "bio_bank":
            continue                      # legacy in-place layout: JP table stands
        lens = data_files.bio_record_lengths(table)
        if len(lens) != count:
            raise ValueError(f"{rel}: {len(lens)} records, table holds {count}")
        pos = 0
        for k, n in enumerate(lens):
            img.put_u32(offtab + 4 * k, pos, f"{what} offset {k}")
            pos += n
        img.put_u32(offtab + 4 * count, pos, f"{what} offset sentinel")
        img.put_u32(size_word, pos, f"{what} resource size")


def _apply_ui(img: _Image, data_dir: Path):
    d = _load(data_dir, "zh/ui.json")
    _apply_sites(img, d["labels"], "label")
    _apply_sites(img, d["abilities"], "ability name")
    dic = d["dictionary"]
    for e in dic["offset_entries"]:
        img.put_u16(L.DICT_TEXT + 2 * e["index"], _i(e["offset"]),
                    f"dictionary offset {e['index']}")
    for e in dic["string_edits"]:
        img.put_hex(L.DICT_TEXT + _i(e["offset"]), e["payload_hex"],
                    f"dictionary string @+{e['offset']}")
    for e in d["resource_offsets"]:
        img.put_u32(_i(e["file_offset"]), _i(e["value"]), e["what"],
                    expect_old=_i(e["old_value"]))


_PLACEMENT_FILES = (
    "zh/placements/battle_name_pool.json",
    "zh/placements/idcmd_detail_pool.json",
    "zh/placements/idcmd_detail_overflow.json",
    "zh/placements/post_dict_labels.json",
    "zh/placements/resident_caves.json",
    "zh/placements/retired_atlas_labels.json",
    "zh/placements/atlas_tail_labels.json",
)

# retired-atlas label pool: after the trampoline Latin block, before the briefing bank
RETIRED_LABELS_POOL = "retired_atlas_labels"
RETIRED_LABELS_BAND = (trampoline_latin.RAM + trampoline_latin.SIZE - 0x02000000,
                       L.ZH_BRIEF_RAM - 0x02000000)

# retired-atlas tail label pool: after resident pool B, up to the cheat-page code cave (which ends at the
# dialogue/name macro store)
ATLAS_TAIL_LABELS_POOL = "retired_atlas_tail_labels"
ATLAS_TAIL_LABELS_BAND = (L.ZH_BRIEF_RAM + L.ZH_BRIEF_SIZE - 0x02000000, L.QOL_CAVE[0])

_CANONICAL_PLACEMENT_BANDS = {
    "zh/placements/post_dict_labels.json": L.POST_DICT_LABEL_BAND,
    "zh/placements/retired_atlas_labels.json": RETIRED_LABELS_BAND,
    "zh/placements/atlas_tail_labels.json": ATLAS_TAIL_LABELS_BAND,
    "zh/placements/idcmd_detail_overflow.json": idcmd_details.OVERFLOW,
}


def _apply_placements(img: _Image, data_dir: Path):
    for rel in _PLACEMENT_FILES:
        d = _load(data_dir, rel)
        base = _i(d["file_offset"])
        end = _i(d["end"])
        if not 0 <= base <= end <= LIST_OFF:
            raise ValueError(f"{rel}: invalid arena [{base:#x},{end:#x})")
        expected = _CANONICAL_PLACEMENT_BANDS.get(rel)
        if expected is not None and (base, end) != expected:
            raise ValueError(f"{rel}: arena [{base:#x},{end:#x}) does not match "
                             f"canonical layout [{expected[0]:#x},{expected[1]:#x})")
        for e in d["entries"]:
            payload = bytes.fromhex(e["payload_hex"])
            start = base + _i(e["offset"])
            stop = start + len(payload)
            if start < base or stop > end:
                raise ValueError(f"{rel} @+{e['offset']}: write "
                             f"[{start:#x},{stop:#x}) outside arena "
                             f"[{base:#x},{end:#x})")
            if "old_hex" in e:
                old = bytes.fromhex(e["old_hex"])
                if len(old) != len(payload):
                    raise ValueError(
                        f"{rel} @+{e['offset']}: old/new fixed lengths differ"
                    )
                if img.jp[start:stop] != old:
                    raise ValueError(
                        f"{rel} @+{e['offset']}: original bytes drifted"
                    )
            img.put(start, payload, f"{rel} @+{e['offset']}")


def _apply_event_blocks(img: _Image, data_dir: Path):
    d = _load(data_dir, "zh/event_text.json")
    for e in d["entries"]:
        payload = bytes.fromhex(e["payload_hex"])
        if len(payload) != e["length"]:
            raise ValueError(f"event block {e['offset']}: payload length "
                             f"{len(payload)} != recorded {e['length']}")
        img.put(_i(e["offset"]), payload, f"event block {e['offset']}")


def _talk_rows(jp: bytes, buf: bytes, off: int) -> list[bytes]:
    """the rows of the built narration block at ``off`` as the game draws
    them: a pointer line is the string the briefing hook follows it to.
    The block is length-locked, so its end is the Japanese one (a pointer
    line's address bytes are not tokens)."""
    end = off + 1
    while jp[end:end + 2] != b"\0\0":
        end += 2 if jp[end] >= 0xE0 else 1
    raw, rows = bytes(buf[off:end + 1]), []
    for lo, hi, ptr in text_codec.iter_event_lines(raw):
        if ptr is None:
            rows.append(raw[lo:hi])
            continue
        s = e = ptr - RAM_BASE
        while buf[e]:
            e += 2 if buf[e] >= 0xE0 else 1
        rows.append(bytes(buf[s:e]))
    return rows


def _apply_talk_origins(img: _Image):
    """The `06 <x>` operands that centre the narration blocks of the EV replay
    scripts, moved for the translated row widths (utils/talk_origin.py; the
    stage files: stage_text.talk_origin_edits).  Runs after every text writer:
    it reads the built rows, pointer lines included."""
    from . import talk_blocks as TB
    from . import talk_origin as TO

    jp_expand = text_codec.make_macro_expander(img.jp, L.DICT_TEXT)
    zh_expand = text_codec.make_macro_expander(bytes(img.buf), L.DICT_TEXT)
    for site, x, bias, block in TO.sites(img.jp, RAM_BASE):
        new = max((TB.codes(r, zh_expand)[0] for r in _talk_rows(img.jp, img.buf, block)), default=0)
        moved = TO.moved_x(x, bias, TO.row_codes(img.jp, block, jp_expand), new)
        if moved != x:
            img.put(site, struct.pack("<h", moved), f"narration origin x @{site:#x}")


def _apply_stage_titles(img: _Image, data_dir: Path):
    """Retarget all four title pointers in the 101 stage descriptors."""
    d = _load(data_dir, "zh/placements/stage_titles.json")
    table = d["table"]
    base = _i(table["file_offset"])
    count = int(table["record_count"])
    stride = _i(table["stride"])
    fields = {
        ("save_slot", "stage_title_prefix"):
            _i(table["save_slot_prefix_ptr_offset"]),
        ("save_slot", "stage_title_stream"):
            _i(table["save_slot_title_ptr_offset"]),
        ("chapter_card", "stage_title_prefix"):
            _i(table["chapter_card_prefix_ptr_offset"]),
        ("chapter_card", "stage_title_stream"):
            _i(table["chapter_card_title_ptr_offset"]),
    }
    if count != L.STAGE_DESC_N or stride != L.STAGE_DESC_STRIDE:
        raise ValueError(
            f"stage title table geometry changed: count={count}, "
            f"stride={stride:#x}"
        )
    source = d["source"]
    if hashlib.sha256(img.jp).hexdigest() != source["source_arm9_sha256"]:
        raise ValueError("stage title source ARM9 hash mismatch")
    source_table = img.jp[base:base + count * stride]
    if hashlib.sha256(source_table).hexdigest() != source["source_table_sha256"]:
        raise ValueError("stage title source table hash mismatch")

    bank = d["bank"]
    bank_ram = _i(bank["ram_base"])
    bank_size = _i(bank["required_parent_size"])
    fragment_start = _i(bank["fragment_offset"])
    fragment_end = _i(bank["fragment_end"])
    expected_sites = {
        base + record * stride + field
        for record in range(count)
        for field in fields.values()
    }
    # save-list / battle-header strings (mode0) are renderB name-face entries
    # of the atlas_tail_labels pool (build/encode_renderb_names.py encodes
    # them from their text); the chapter-card stream keeps its atlas payloads
    # in the briefing-bank fragment
    slot_doc = _load(data_dir, "zh/placements/atlas_tail_labels.json")
    slot_base = RAM_BASE + _i(slot_doc["file_offset"])
    slot_strings = {slot_base + _i(e["offset"]): e["text"] for e in slot_doc["entries"]}

    def target_of(entry) -> int:
        target = _i(entry["ptr"])
        if entry["view"] == "save_slot":
            if slot_strings.get(target) != entry["zh"]:
                raise ValueError(
                    f"stage title {entry['id']}: ptr is not the atlas_tail_labels "
                    f"string {entry['zh']!r}")
            return target
        off = _i(entry["offset"])
        payload = bytes.fromhex(entry["payload_hex"])
        if not payload or payload[-1] != 0:
            raise ValueError(
                f"stage title {entry['id']}: payload is not NUL-terminated"
            )
        if (
            target != bank_ram + off
            or off < fragment_start
            or off + len(payload) > fragment_end
            or off + len(payload) > bank_size
        ):
            raise ValueError(
                f"stage title {entry['id']}: target/bank range mismatch"
            )
        unique_payloads.add((off, payload))
        return target

    seen_sites: set[int] = set()
    unique_payloads: set[tuple[int, bytes]] = set()
    slot_targets: set[int] = set()
    for entry in d["entries"]:
        key = (entry["view"], entry["domain"])
        if key not in fields:
            raise ValueError(f"stage title {entry['id']}: unknown field {key!r}")
        expected_surface = (
            "stage" if entry["view"] == "chapter_card" else "renderb"
        )
        if entry["surface"] != expected_surface:
            raise ValueError(
                f"stage title {entry['id']}: surface/view mismatch"
            )
        old = _i(entry["old_ptr"])
        target = target_of(entry)
        if entry["view"] == "save_slot":
            slot_targets.add(target)
        for site_text in entry["sites"]:
            site = _i(site_text)
            if site in seen_sites:
                raise ValueError(f"stage title pointer site repeated: {site:#x}")
            record, within = divmod(site - base, stride)
            if not (0 <= record < count) or within != fields[key]:
                raise ValueError(
                    f"stage title {entry['id']}: site {site:#x} is outside "
                    "its structured field"
                )
            img.put_u32(
                site,
                target,
                f"stage title {entry['id']}",
                expect_old=old,
            )
            seen_sites.add(site)
    if seen_sites != expected_sites:
        raise ValueError(
            f"stage title pointer ownership mismatch: got {len(seen_sites)}, "
            f"expected {len(expected_sites)}"
        )
    extra_sites: set[int] = set()
    for entry in d.get("extra_pointer_entries", []):
        key = (entry["view"], entry["domain"])
        if key != ("save_slot", "stage_title_stream"):
            raise ValueError(
                f"stage title {entry['id']}: unsupported extra field {key!r}"
            )
        if entry["surface"] != "renderb":
            raise ValueError(
                f"stage title {entry['id']}: extra pointer is not renderB text"
            )
        old = _i(entry["old_ptr"])
        target = target_of(entry)
        slot_targets.add(target)
        for site_text in entry["sites"]:
            site = _i(site_text)
            if site in seen_sites or site in extra_sites:
                raise ValueError(
                    f"stage title extra pointer site repeated: {site:#x}"
                )
            img.put_u32(
                site,
                target,
                f"stage title {entry['id']}",
                expect_old=old,
            )
            extra_sites.add(site)
    counts = d["counts"]
    if (
        len(d["entries"]) != counts["entries"]
        or len(unique_payloads) != counts["unique_payloads"]
        or len(slot_targets) != counts["save_slot_strings"]
        or len(seen_sites) != counts["pointer_sites"]
        or len(d.get("extra_pointer_entries", []))
        != counts.get("extra_pointer_entries", 0)
        or len(extra_sites) != counts.get("extra_pointer_sites", 0)
    ):
        raise ValueError("stage title entry/payload/site count mismatch")


def _apply_patches(img: _Image, data_dir: Path, rel: str):
    d = _load(data_dir, rel)
    for e in d["entries"]:
        img.put_hex(_i(e["file_offset"]), e["new_hex"],
                    f"{rel}: {e.get('what', '?')}", old_hex=e.get("old_hex"))


def _apply_battle_system_graphics(img: _Image, data_dir: Path):
    """Rebuild the shared in-battle START-menu graphics and layouts, and
    repaint the map unit command menu labels (both are BG art in ARM9)."""
    table = _load(data_dir, "zh/battle_system_menu.json")
    charmap = _load(data_dir, "charmap.json")
    char_slots = {
        char: int(slot)
        for slot, char in charmap["jp_slot_chars"].items()
    }
    char_slots.update(
        {char: int(slot) for char, slot in charmap["one_byte"].items()}
    )
    char_slots.update(
        {char: int(slot) for char, slot in charmap["two_byte_zh"].items()}
    )
    atlas = font_atlas.load_effective_atlas(data_dir)
    battle_system_graphics.patch_arm9(
        img.jp,
        img.buf,
        table,
        atlas=atlas,
        char_slots=char_slots,
    )
    map_command_menu.patch_arm9(
        img.jp,
        img.buf,
        _load(data_dir, "zh/map_command_menu.json"),
        atlas=atlas,
        char_slots=char_slots,
    )


# ---------------------------------------------------------------------------
# appended autoload banks
# ---------------------------------------------------------------------------

def _bank_bytes(data_dir: Path, rel: str) -> tuple[int, bytes]:
    """Rebuild a string bank and its declared fragments."""
    d = _load(data_dir, rel)
    size = _i(d["size"])
    if "capacity" in d and size > _i(d["capacity"]):
        raise ValueError(f"{rel}: size {size:#x} exceeds capacity {d['capacity']}")
    blob = bytearray(size)
    written = bytearray(size)
    documents = [(rel, d)]
    for fragment_rel in d.get("fragments", []):
        fragment = _load(data_dir, fragment_rel)
        bank = fragment.get("bank") or {}
        if bank.get("parent") != rel:
            raise ValueError(f"{fragment_rel}: parent is not {rel}")
        if _i(bank["ram_base"]) != _i(d["ram_base"]):
            raise ValueError(f"{fragment_rel}: bank RAM base differs from {rel}")
        if _i(bank["required_parent_size"]) != size:
            raise ValueError(
                f"{fragment_rel}: required parent size differs from {rel}"
            )
        documents.append((fragment_rel, fragment))
    for source_rel, source in documents:
        for e in source["entries"]:
            if source_rel != rel and "payload_hex" not in e:
                continue          # a fragment entry whose bytes live elsewhere
            off = _i(e["offset"])
            payload = bytes.fromhex(e["payload_hex"])
            if off + len(payload) > size:
                raise ValueError(
                    f"{source_rel}: entry @+{off:#x} overruns the bank"
                )
            for index, value in enumerate(payload, off):
                if written[index] and blob[index] != value:
                    raise ValueError(
                        f"{source_rel}: conflicting bank overlap @+{index:#x}"
                    )
                blob[index] = value
                written[index] = 1
    return _i(d["ram_base"]), bytes(blob)


def _validate_input(jp: bytes):
    if len(jp) not in (IMAGE_LEN, IMAGE_LEN + FOOTER_LEN):
        raise ValueError(
            f"unexpected code-binary length {len(jp):#x}; expected the original "
            f"image ({IMAGE_LEN:#x}) or image+trailer ({IMAGE_LEN + FOOTER_LEN:#x})")
    checks = (
        (MP_LIST_START, RAM_BASE + LIST_OFF, "autoload list start"),
        (MP_LIST_END, RAM_BASE + IMAGE_LEN, "autoload list end"),
        (MP_AUTOLOAD_SRC, RAM_BASE + AUTOLOAD_SRC_OFF, "autoload source"),
        (MP_BSS_END, FONT_RAM, "static BSS end"),
        (ARENA_LO_LITERAL, FONT_RAM, "heap floor literal"),
    )
    for off, want, what in checks:
        got = struct.unpack_from("<I", jp, off)[0]
        if got != want:
            raise ValueError(f"not the original Japanese code binary: {what} at "
                             f"{off:#x} is {got:#010x}, expected {want:#010x}")
    want_list = struct.pack("<6I", *ITCM_ENTRY, *DTCM_ENTRY)
    if jp[LIST_OFF:LIST_OFF + 0x18] != want_list:
        raise ValueError("original 2-entry autoload list not found at 0x1B6DA0")


def build_arm9(jp_arm9: bytes, data_dir: Path | str | None = None,
               verify: bool = True, jp_file=None) -> bytes:
    """Assemble the translated code binary from the original Japanese one.

    Parameters
    ----------
    jp_arm9:
        The original image as the ROM container exposes it (0x1B6DB8 bytes);
        a copy with the 12-byte nitrocode trailer appended is also accepted.
    data_dir:
        Repository data directory (defaults to <repo>/data).
    verify:
        Check the result against data/manifest.json ("arm9") and raise on
        mismatch.  Leave enabled; disable only for experiments.
    """
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    jp = bytes(jp_arm9)
    if len(jp) == IMAGE_LEN + FOOTER_LEN and jp[IMAGE_LEN:IMAGE_LEN + 4] == NITROCODE:
        jp = jp[:IMAGE_LEN]
    _validate_input(jp)

    img = _Image(jp)

    # 1. translated tables / strings / patches over the head
    _apply_units(img, data_dir)
    _apply_characters(img, data_dir)
    _apply_parts(img, data_dir)
    _apply_cutin_offsets(img, data_dir)
    _apply_bio_offsets(img, data_dir)
    _apply_effect_bank_offsets(img, data_dir, jp_file)
    _apply_bark_offsets(img, data_dir, jp_file)
    _apply_weapon_list_size(img, data_dir, jp_file)
    _apply_ui(img, data_dir)
    _apply_placements(img, data_dir)
    _apply_event_blocks(img, data_dir)
    _apply_stage_titles(img, data_dir)
    _apply_patches(img, data_dir, "patches/code_patches.json")
    _apply_patches(img, data_dir, "patches/raw_regions.json")
    _apply_battle_system_graphics(img, data_dir)

    team = team_attack.build_team_bank(
        jp, _load(data_dir, "zh/team_attack.json"),
        _load(data_dir, "zh/ev_extra_text.json"),
        text_codec.Charmap(data_dir / "charmap.json"))
    for edit in team["edits"]:
        img.put_u32(edit["site"], edit["new"], "special TEAM root",
                    expect_old=edit["old"])
    team_file = team["ram"] - RAM_BASE
    team_end = team_file + len(team["bytes"])
    if img.buf[team_file:team_end] != img.jp[team_file:team_end]:
        raise ValueError("EV/TEAM retired-atlas donor overlaps another head writer")
    img.put(team_file, team["bytes"], "EV/special TEAM retired-atlas bank")

    # system-screen text: win/lose conditions + terrain names in the retired
    # atlas after the TEAM bank; 44a/b40 offset tables for the rebuilt files.
    cm = text_codec.Charmap(data_dir / "charmap.json")
    sysbank = system_text.build_bank(jp, _load(data_dir, "zh/system_text.json"), cm)
    sys_lo, sys_hi = sysbank["ram"], sysbank["ram"] + len(sysbank["bytes"])
    if team["ram"] + len(team["bytes"]) > sys_lo or sys_hi > L.ZH_BRIEF_RAM:
        raise ValueError("system text bank overlaps the TEAM or briefing bank")
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 system_text.BANK_POOL, sys_lo, sys_hi)
    sys_file = sys_lo - RAM_BASE
    if img.buf[sys_file:sys_hi - RAM_BASE] != img.jp[sys_file:sys_hi - RAM_BASE]:
        raise ValueError("system text retired-atlas donor overlaps another head writer")
    img.put(sys_file, sysbank["bytes"], "system text retired-atlas bank")
    for edit in sysbank["edits"] + system_text.name_table_edits(jp, data_dir, cm):
        img.put_u32(edit["site"], edit["new"], edit["what"], expect_old=edit["old"])

    # ID-command names: full lines in the 8x12 renderB name face, compiled into
    # a bank in the retired atlas after the system-text bank (utils/idcmd_names.py)
    idbank = idcmd_names.build_bank(jp, _load(data_dir, "zh/characters.json"), data_dir)
    id_lo, id_hi = idbank["ram"], idbank["ram"] + len(idbank["bytes"])
    if sys_hi > id_lo or id_hi > trampoline_latin.RAM:
        raise ValueError("ID name bank overlaps the system text bank or the trampoline Latin table")
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 idcmd_names.BANK_POOL, id_lo, id_hi)
    id_file = id_lo - RAM_BASE
    if img.buf[id_file:id_hi - RAM_BASE] != img.jp[id_file:id_hi - RAM_BASE]:
        raise ValueError("ID name retired-atlas donor overlaps another head writer")
    img.put(id_file, idbank["bytes"], "ID-command name retired-atlas bank")
    for edit in idbank["edits"]:
        img.put_u32(edit["site"], edit["new"], edit["what"], expect_old=edit["old"])
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 idcmd_names.EXT_POOL, idcmd_names.EXT_ROUTINE_RAM, idcmd_names.EXT_END_RAM)
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 idcmd_details.OVERFLOW_POOL, idcmd_details.OVERFLOW[0] + RAM_BASE,
                 idcmd_details.OVERFLOW[1] + RAM_BASE)
    for off, cell, slot in idbank["cells"]:
        if img.buf[off:off + len(cell)] != img.jp[off:off + len(cell)]:
            raise ValueError(f"renderB cell {slot}: another head writer got there first")
        img.put(off, cell, f"renderB name / refit glyph [{slot}]")

    # trampoline Latin: proportional duplicates of the ZH-band Latin cells and the
    # advance table the 0x11A362 cave routine reads (utils/trampoline_latin.py)
    tl_lo, tl_hi = trampoline_latin.RAM, trampoline_latin.RAM + trampoline_latin.SIZE
    if tl_hi > L.ZH_BRIEF_RAM:
        raise ValueError("trampoline Latin table overlaps the briefing bank")
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 trampoline_latin.POOL, tl_lo, tl_hi)
    tl_file = tl_lo - RAM_BASE
    if img.buf[tl_file:tl_hi - RAM_BASE] != img.jp[tl_file:tl_hi - RAM_BASE]:
        raise ValueError("trampoline Latin retired-atlas donor overlaps another head writer")
    img.put(tl_file, trampoline_latin.build(data_dir), "trampoline Latin table + cells")
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"), RETIRED_LABELS_POOL,
                 RETIRED_LABELS_BAND[0] + RAM_BASE, RETIRED_LABELS_BAND[1] + RAM_BASE)
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"), ATLAS_TAIL_LABELS_POOL,
                 ATLAS_TAIL_LABELS_BAND[0] + RAM_BASE, ATLAS_TAIL_LABELS_BAND[1] + RAM_BASE)

    # 2. resident brief/help/title bank; the original atlas is retired.
    font = font_atlas.load_effective_atlas(data_dir)
    ui_ram, ui_bank = _bank_bytes(data_dir, "zh/placements/ui_names_bank.json")
    # the speaker plate's name table rides in the same autoload block (utils/speaker_plate.py)
    if ui_ram + len(ui_bank) > L.CAPTURE_CODE_RAM:
        raise ValueError("UI bank runs into the capture code")
    # START skip and repairs in the bank's hole, the capture reasons behind it (data/patches/qol/battle.c, capture.c,
    # compiled by build_cave.py)
    battle, capture = (_load(data_dir, f"patches/{n}.json") for n in ("battle", "capture"))
    battle_code, capture_code = bytes.fromhex(battle["hex"]), bytes.fromhex(capture["hex"])
    if (int(battle["ram"], 16) != L.BATTLE_CODE_RAM or L.BATTLE_CODE_RAM + len(battle_code) > L.BATTLE_CODE_END
            or int(capture["ram"], 16) != L.CAPTURE_CODE_RAM or L.CAPTURE_CODE_END > L.SAVE_UI_RAM
            or L.CAPTURE_CODE_RAM + len(capture_code) > L.CAPTURE_CODE_END or len(capture_code) % 4):
        raise ValueError("battle or capture code leaves its pool A block")
    lo, hi = L.BATTLE_CODE_RAM - ui_ram, L.BATTLE_CODE_END - ui_ram
    if len(ui_bank) < hi or any(ui_bank[lo:hi]):
        raise ValueError("the battle code's hole in the UI bank is not empty")
    ui_bank = ui_bank[:lo] + battle_code.ljust(hi - lo, b"\0") + ui_bank[hi:]
    ui_bank = ui_bank.ljust(L.CAPTURE_CODE_RAM - ui_ram, b"\0") + capture_code
    # the nine save slots' card drawing (data/patches/qol/saveslots.c, compiled by build_cave.py)
    save_ui = _load(data_dir, "patches/save_slots.json")
    save_code = bytes.fromhex(save_ui["hex"])
    if (int(save_ui["ram"], 16) != L.SAVE_UI_RAM or L.SAVE_UI_END > L.PLATE_MAP_RAM
            or L.SAVE_UI_RAM + len(save_code) > L.SAVE_UI_END or len(save_code) % 4):
        raise ValueError("save-slot screen code leaves its pool A block")
    ui_bank = ui_bank.ljust(L.SAVE_UI_RAM - ui_ram, b"\0") + save_code
    ui_bank = ui_bank.ljust(L.PLATE_MAP_RAM - ui_ram, b"\0") + speaker_plate.build(data_dir)
    # and the dialogue log's code (data/patches/qol/chatlog.c, compiled by build_cave.py)
    log = _load(data_dir, "patches/chat_log.json")
    log_code = bytes.fromhex(log["hex"])
    if (int(log["ram"], 16) != L.LOG_CODE_RAM or L.PLATE_MAP_END > L.LOG_CODE_RAM
            or L.LOG_CODE_RAM + len(log_code) > L.LOG_CODE_END or len(log_code) % 4):
        raise ValueError("dialogue log code leaves its pool A block")
    ui_bank = ui_bank.ljust(L.LOG_CODE_RAM - ui_ram, b"\0") + log_code
    # more repairs of the original (data/patches/qol/repair.c)
    repair = _load(data_dir, "patches/repair.json")
    repair_code = bytes.fromhex(repair["hex"])
    if (int(repair["ram"], 16) != L.REPAIR_CODE_RAM or L.LOG_CODE_END > L.REPAIR_CODE_RAM
            or L.REPAIR_CODE_RAM + len(repair_code) > L.REPAIR_CODE_END or len(repair_code) % 4):
        raise ValueError("repair code leaves its pool A block")
    ui_bank = ui_bank.ljust(L.REPAIR_CODE_RAM - ui_ram, b"\0") + repair_code
    # and the in-game guide's resident part (data/patches/qol/guide.c); the rest of it is in guide.bin
    guide = _load(data_dir, "patches/guide.json")
    guide_code = bytes.fromhex(guide["hex"])
    if (int(guide["ram"], 16) != L.GUIDE_CODE_RAM or L.REPAIR_CODE_END > L.GUIDE_CODE_RAM
            or L.GUIDE_CODE_RAM + len(guide_code) > L.GUIDE_CODE_END or len(guide_code) % 4):
        raise ValueError("guide code leaves its pool A block")
    ui_bank = ui_bank.ljust(L.GUIDE_CODE_RAM - ui_ram, b"\0") + guide_code
    brief_ram, brief_bank = _bank_bytes(data_dir, "zh/placements/briefing_blobs.json")
    brief_file = brief_ram - RAM_BASE
    brief_end = brief_file + len(brief_bank)
    if (brief_ram != L.ZH_BRIEF_RAM or len(brief_bank) != L.ZH_BRIEF_SIZE
            or not 0x11CD80 <= brief_file < brief_end <= L.JP_ATLAS_OFF + L.JP_ATLAS_SLOTS * L.GLYPH_CELL):
        raise ValueError("briefing bank leaves its retired-atlas allocation")
    _ledger_owns(_load(data_dir, "zh/placements/relocation_ledger.json"),
                 "retired_atlas_briefing", brief_ram, brief_ram + len(brief_bank))
    if img.buf[brief_file:brief_end] != img.jp[brief_file:brief_end]:
        raise ValueError("briefing retired-atlas donor overlaps another head writer")
    img.put(brief_file, brief_bank, "resident briefing/help/title bank")
    _apply_talk_origins(img)

    # 3. appended font/UI autoload banks + relocation plumbing
    for name, blob in (("font", font), ("UI bank", ui_bank),
                       ("briefing bank", brief_bank)):
        if len(blob) % 4:
            raise ValueError(f"{name} length {len(blob):#x} is not word-aligned "
                             f"(the autoload copy loop moves words)")
    if ui_ram != FONT_RAM + len(font):
        raise ValueError("UI bank RAM base must sit flush after the atlas "
                         f"({FONT_RAM + len(font):#010x}), got {ui_ram:#010x}")

    entries = [ITCM_ENTRY, DTCM_ENTRY,
               (FONT_RAM, len(font), 0),
               (ui_ram, len(ui_bank), 0)]
    autoload_list = b"".join(struct.pack("<3I", *e) for e in entries)

    list_start = RAM_BASE + LIST_OFF + len(font) + len(ui_bank)
    if len(ui_bank) > POOL_A_CAPACITY:
        raise ValueError(f"UI bank ({len(ui_bank):#x} B) runs past pool A's durable span "
                         f"({POOL_A_CAPACITY:#x} B, RAM 0x0232C800)")
    heap_floor = HEAP_FLOOR
    img.put_u32(MP_LIST_START, list_start, "autoload list start")
    img.put_u32(MP_LIST_END, list_start + len(autoload_list), "autoload list end")
    img.put_u32(FONT_PTR_LITERAL, FONT_RAM, "renderer atlas base")
    img.put_u32(ARENA_LO_LITERAL, heap_floor, "heap floor")

    out = bytes(img.buf) + font + ui_bank + autoload_list

    # source contiguity invariant: autoload payload bytes must exactly fill
    # [source block .. list), or the boot copy loop would drift.
    payload_total = sum(size for _ram, size, _bss in entries)
    if payload_total != (list_start - RAM_BASE) - AUTOLOAD_SRC_OFF:
        raise AssertionError("autoload source block and list are not adjacent")

    if verify:
        want = json.loads((data_dir / "manifest.json").read_text())
        want_sha = want["components"]["arm9"]
        got_sha = hashlib.sha1(out).hexdigest()
        if got_sha != want_sha:
            raise RuntimeError(
                f"built code binary does not match the manifest: sha1 {got_sha} "
                f"!= {want_sha} (size {len(out)}). The data files and this "
                f"builder disagree - rebuild the data or fix the regression.")
    return out

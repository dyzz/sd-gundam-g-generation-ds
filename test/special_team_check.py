"""Independent candidate-ROM check for resident special TEAM dialogue.

The gate follows the native 15-row source and candidate tables itself.  It
does not call the translation writer, canonical TEAM extractor or encoder.
Original source records remain immutable; candidate roots must live wholly
inside their exact resident pool in the retired original glyph atlas.  The
current renderer must use the relocated atlas and the existing four autoload
entries; a heap-adjacent sixth bank is rejected because fixed battle loads
can overwrite it.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from utils.extract.gamerom import GameROM  # noqa: E402
from utils.extract.identities import decode_text, glyph_count  # noqa: E402

# Independent native-consumer geometry, deliberately not writer constants.
RAM_BASE = 0x02000000
TABLE = 0x16AC64
COUNT, STRIDE = 15, 0x1C
SOURCE_LO, SOURCE_HI = 0x16A5E0, 0x16AC64
BANK_RAM, BANK_SIZE = 0x0211C600, 1688
ATLAS_DONOR_LO, ATLAS_DONOR_HI = 0x11A2A0, 0x12D770
ARENA_LO_WORD = 0xA48F8
PAGE, CONTINUE, FINAL = b"\x00\x03", b"\x00\x03\x00\x02", b"\x00\x03\x00\x01"


def _require(condition: bool, detail: str):
    if not condition:
        raise ValueError(detail)


def _record(data: bytes, off: int, end: int) -> dict:
    _require(0 <= off < off + 8 <= end <= len(data), f"TEAM record bounds at {off:#x}")
    _require(data[off:off + 2] == b"\x00\x05" and data[off + 4:off + 6] == b"\x00\x06",
             f"TEAM record header at {off:#x}")
    body = pos = start = off + 8
    segments = []
    while pos < end:
        if data[pos] >= 0xE0:
            _require(pos + 1 < end, f"TEAM dangling token at {pos:#x}")
            pos += 2
            continue
        control = data[pos:pos + 4]
        if control in (CONTINUE, FINAL):
            _require(pos + 4 <= end, f"TEAM terminator outside bank at {pos:#x}")
            _require(pos > start, f"TEAM empty terminal text segment at {pos:#x}")
            segments.append(data[start:pos])
            return {"offset": off, "header": data[off:body], "body": data[body:pos],
                    "segments": segments, "terminator": control, "end": pos + 4,
                    "continues": control == CONTINUE}
        if data[pos:pos + 2] == PAGE:
            _require(pos > start, f"TEAM empty page segment at {pos:#x}")
            segments.append(data[start:pos])
            pos += 2
            start = pos
            continue
        _require(data[pos] != 0, f"TEAM unknown native body control at {pos:#x}")
        pos += 1
    raise ValueError(f"TEAM record lacks native terminator at {off:#x}")


def _resident_pool(rom: GameROM) -> tuple[int, int, int, int]:
    data = rom.arm9
    file_off = BANK_RAM - RAM_BASE
    _require(ATLAS_DONOR_LO <= file_off < file_off + BANK_SIZE <= ATLAS_DONOR_HI,
             "special TEAM pool leaves the retired original atlas donor")
    _require(file_off + BANK_SIZE <= len(data), "special TEAM resident pool truncated")
    _require(struct.unpack_from("<I", data, 0x1315C)[0] == 0x023027A0,
             "renderer still uses original donor atlas")
    start, end = struct.unpack_from("<II", data, 0xB0C)
    start -= RAM_BASE
    end -= RAM_BASE
    _require(0 < start < end <= len(data) and end - start == 4 * 12,
             "resident TEAM build must retain four bounded autoload entries")
    source = 0x1B6860
    banks = []
    for off in range(start, end, 12):
        ram, size, bss = struct.unpack_from("<III", data, off)
        _require(size % 4 == 0 and source + size <= start, "autoload payload alignment/bounds")
        banks.append((ram, size, bss, source))
        source += size
    _require(source == start, "autoload source cursor does not end at list")
    fonts = [b for b in banks if b[0] == 0x023027A0]
    _require(len(fonts) == 1 and fonts[0][1] >= ATLAS_DONOR_HI - ATLAS_DONOR_LO,
             "relocated atlas does not replace the complete retired JP atlas")
    _require(rom.atlas_slots >= 2196, "relocated atlas glyph bank is incomplete")
    ui = [b for b in banks if b[0] == 0x02328720]
    _require(len(ui) == 1, "existing UI autoload bank missing/duplicated")
    _require(struct.unpack_from("<I", data, ARENA_LO_WORD)[0] == 0x02348A00
             and ui[0][0] + ui[0][1] <= 0x0232C800,
             "resident TEAM pool unexpectedly changes the existing heap floor")
    for other_ram, other_size, other_bss, _ in banks:
        if not 0x02000000 <= other_ram < 0x02400000:
            continue
        _require(BANK_RAM + BANK_SIZE <= other_ram or other_ram + other_size + other_bss <= BANK_RAM,
                 f"special TEAM resident pool overlaps autoload home {other_ram:#x}")
    _require(rom.file_off(BANK_RAM) == file_off
             and rom.file_off(BANK_RAM + BANK_SIZE - 1) == file_off + BANK_SIZE - 1,
             "runtime RAM resolver does not cover exact special TEAM resident pool")
    for rel in ("patches/code_patches.json", "patches/raw_regions.json"):
        declared = json.loads((REPO / "data" / rel).read_text())
        for entry in declared.get("entries", []):
            if "file_offset" not in entry or "new_hex" not in entry:
                continue
            patch = int(entry["file_offset"], 16)
            patch_end = patch + len(bytes.fromhex(entry["new_hex"]))
            _require(patch_end <= file_off or file_off + BANK_SIZE <= patch,
                     f"special TEAM retired-atlas pool overlaps declared patch {patch:#x}")
    return BANK_RAM, BANK_SIZE, file_off, file_off + BANK_SIZE


def check_special_team(jp: GameROM, candidate: GameROM, mapping: dict,
                       ev_fragments: dict | None = None) -> dict:
    """Validate actual candidate bytes and return compact surface counts."""
    aj, az = jp.arm9, candidate.arm9
    bank_ram, bank_size, bank_start, bank_end = _resident_pool(candidate)
    _require(struct.unpack_from("<I", aj, 0x1315C)[0] == 0x0211A2A0,
             "JP original atlas source anchor differs")
    _require(aj[SOURCE_LO:SOURCE_HI] == az[SOURCE_LO:SOURCE_HI],
             "original special TEAM resident records were modified")
    sentinel = TABLE + COUNT * STRIDE
    _require(aj[sentinel:sentinel + 4] == az[sentinel:sentinel + 4] == b"\0" * 4,
             "special TEAM native table sentinel changed")
    by_offset = {}
    for entry in mapping.get("entries", []):
        key = int(entry["offset"], 16)
        _require(key not in by_offset, f"duplicate TEAM translation key {key:#x}")
        by_offset[key] = entry
    protected = []
    if ev_fragments is not None:
        _require(int(ev_fragments["ram_base"], 16) == bank_ram, "EV fragments use a different resident pool")
    for entry in (ev_fragments or {}).get("entries", []):
        off = int(entry["offset"], 16)
        raw = bytes.fromhex(entry["payload_hex"])
        _require(0 <= off < off + len(raw) <= bank_size, "EV fragment outside TEAM shared bank")
        _require(az[bank_start + off:bank_start + off + len(raw)] == raw,
                 f"EV fragment bytes changed at shared bank +{off:#x}")
        protected.append((bank_start + off, bank_start + off + len(raw)))

    source_records = {}
    candidate_ranges = []
    content = ellipsis = segments = 0
    rows = []
    for index in range(COUNT):
        table = TABLE + index * STRIDE
        _require(aj[table + 4:table + STRIDE] == az[table + 4:table + STRIDE],
                 f"special TEAM {index}: native condition predicates changed")
        src = struct.unpack_from("<I", aj, table)[0] - RAM_BASE
        pointer = struct.unpack_from("<I", az, table)[0]
        _require(bank_ram <= pointer < bank_ram + bank_size,
                 f"special TEAM {index}: root {pointer:#x} outside exact resident pool")
        dst = candidate.file_off(pointer)
        _require(dst is not None and bank_start <= dst < bank_end,
                 f"special TEAM {index}: root cannot resolve within bank")
        chain_index = 0
        while True:
            _require(SOURCE_LO <= src < SOURCE_HI, f"TEAM {index}: JP root outside source text owner")
            original = _record(aj, src, SOURCE_HI)
            actual = _record(az, dst, bank_end)
            _require(actual["header"] == original["header"],
                     f"TEAM {index}/{chain_index}: voiceset/CID header changed")
            _require(actual["terminator"] == original["terminator"],
                     f"TEAM {index}/{chain_index}: continuation/final marker changed")
            _require(len(actual["segments"]) == len(original["segments"]),
                     f"TEAM {index}/{chain_index}: page/line count changed")
            entry = by_offset.get(src)
            _require(entry is not None, f"TEAM {src:#x}: translation mapping missing")
            is_ellipsis = all(raw and not raw.replace(b"\x09", b"") for raw in original["segments"])
            if entry.get("passthrough") is True:
                _require(is_ellipsis and "lines" not in entry and actual["body"] == original["body"],
                         f"TEAM {src:#x}: non-ellipsis/changed passthrough")
                ellipsis += 1
            else:
                lines = entry.get("lines")
                _require(isinstance(lines, list) and len(lines) == len(original["segments"]),
                         f"TEAM {src:#x}: translated source page count mismatch")
                for segment, expected in zip(actual["segments"], lines):
                    _require(isinstance(expected, str) and bool(expected.strip())
                             and "\n" not in expected and "\r" not in expected and "\x00" not in expected,
                             f"TEAM {src:#x}: invalid translated segment")
                    actual_text = decode_text(candidate, segment, "stage").replace("{01}", " ")
                    normalized_expected = expected.replace("{01}", " ")
                    _require(actual_text == normalized_expected, f"TEAM {src:#x}: candidate text {actual_text!r} != mapped {normalized_expected!r}")
                    _require(not re.search(r"[\u3040-\u30ff\uff65-\uff9f]", actual_text)
                             and "{" not in actual_text, f"TEAM {src:#x}: Japanese/unregistered glyph remains")
                    _require(glyph_count(candidate, segment, "stage") <= 20,
                             f"TEAM {src:#x}: line exceeds 20 renderA cells")
                content += 1
            source_records[src] = original
            segments += len(actual["segments"])
            span = (dst, actual["end"])
            _require(all(span[1] <= lo or hi <= span[0] for lo, hi in protected),
                     f"TEAM {src:#x}: relocated record overlaps EV fragment")
            candidate_ranges.append(span)
            rows.append({"source_offset": f"0x{src:X}", "candidate_offset": f"0x{dst:X}",
                         "combination": index, "record": chain_index})
            chain_index += 1
            if not original["continues"]:
                break
            src, dst = original["end"], actual["end"]
    _require(set(by_offset) == set(source_records), "TEAM mapping contains missing or non-reachable keys")
    _require(len(source_records) == 49 and content == 43 and ellipsis == 6 and segments == 81,
             f"TEAM coverage changed: records={len(source_records)} content={content} ellipsis={ellipsis} segments={segments}")
    for pos, span in enumerate(candidate_ranges):
        for other in candidate_ranges[:pos]:
            _require(span == other or span[1] <= other[0] or other[1] <= span[0],
                     "TEAM relocated records partially overlap")
    last_record_end = max(hi for _, hi in candidate_ranges)
    _require((last_record_end + 3) & ~3 == bank_end,
             "special TEAM resident pool final footprint differs from exact reservation")
    _require(not any(az[last_record_end:bank_end]), "special TEAM final alignment padding is not zero")
    return {"combinations": COUNT, "records": len(source_records), "content": content,
            "ellipsis": ellipsis, "segments": segments, "bank_ram": f"0x{bank_ram:X}",
            "bank_size": bank_size, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--jp", type=Path, required=True)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    jp, candidate = GameROM(args.jp), GameROM(args.rom)
    mapping = json.loads((REPO / "data/zh/team_attack.json").read_text())
    fragments = json.loads((REPO / "data/zh/ev_extra_text.json").read_text())
    result = check_special_team(jp, candidate, mapping, fragments)
    if args.self_test:
        missing = copy.deepcopy(mapping)
        missing["entries"].pop(0)
        corrupt = copy.copy(candidate)
        changed = bytearray(candidate.arm9)
        first = int(result["rows"][0]["candidate_offset"], 16)
        changed[first + 8] = 0x15  # a direct JP kana glyph in the candidate body
        corrupt.arm9 = bytes(changed)
        pointer = copy.copy(candidate)
        changed = bytearray(candidate.arm9)
        struct.pack_into("<I", changed, TABLE, BANK_RAM + result["bank_size"])
        pointer.arm9 = bytes(changed)
        # Reconstruct the discarded extra-autoload layout: a bank placed at
        # 02348A00 is subsequently overwritten by the fixed c3a.bin battle
        # load to 02340000..02349584.  Its autoload source/list are coherent,
        # so rejection must come from the permanent resident-only contract.
        legacy = copy.copy(candidate)
        data = candidate.arm9
        list_start, list_end = struct.unpack_from("<II", data, 0xB0C)
        list_start -= RAM_BASE
        list_end -= RAM_BASE
        bank_file = BANK_RAM - RAM_BASE
        legacy_payload = data[bank_file:bank_file + BANK_SIZE]
        changed = bytearray(data[:list_start] + legacy_payload + data[list_start:list_end]
                            + struct.pack("<III", 0x02348A00, BANK_SIZE, 0))
        relocated_list = list_start + BANK_SIZE
        struct.pack_into("<II", changed, 0xB0C, RAM_BASE + relocated_list, RAM_BASE + relocated_list + (list_end - list_start) + 12)
        struct.pack_into("<I", changed, ARENA_LO_WORD, (0x02348A00 + BANK_SIZE + 255) & ~255)
        for index in range(COUNT):
            site = TABLE + index * STRIDE
            old_root = struct.unpack_from("<I", changed, site)[0]
            struct.pack_into("<I", changed, site, 0x02348A00 + old_root - BANK_RAM)
        legacy.arm9 = bytes(changed)
        for label, test_rom, test_mapping in (("missing translation", candidate, missing),
                                              ("wrong body byte", corrupt, mapping),
                                              ("root beyond bank", pointer, mapping),
                                              ("discarded battle-load-overwritten extra bank", legacy, mapping)):
            try:
                check_special_team(jp, test_rom, test_mapping, fragments)
            except ValueError:
                print(f"RED {label}: rejected")
            else:
                raise AssertionError(f"negative check accepted: {label}")
    print(f"special TEAM candidate: {result['combinations']} combinations, {result['content']} translated + {result['ellipsis']} ellipsis, {result['segments']} segments; bank {result['bank_ram']} +{result['bank_size']:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Native special TEAM attack quotes, reached through their actual table.

These records use the battle bark parser, not the event VM.  In particular
00 03 is an in-record page/line control, and 00 03 00 02 ends the current
record while continuing the sequence.  Only 00 03 00 01 ends the sequence.
Table conditions preserve the source predicates; profile ids are save-state
identities and must not be presented as immutable character ids.
"""
from __future__ import annotations

import struct

from . import layout as L
from .gamerom import GameROM
from .identities import decode_text


def _hex(value: int) -> str:
    return f"0x{value:X}"


def read_record_from_arm9(data: bytes, offset: int, *, limit: int | None = None) -> dict:
    """Read one framed bark, respecting glyph/macro low bytes and page stops.

    The optional exclusive limit bounds a source-resident chain, preventing a
    missing terminator from consuming the following native combination table.
    No translation-size limit is inferred from the short JP source record.
    """
    limit = min(len(data), len(data) if limit is None else limit)
    body = offset + L.SPECIAL_TEAM_RECORD_HEADER_SIZE
    if not (0 <= offset < body <= limit):
        raise ValueError(f"special TEAM record outside ARM9 at {_hex(offset)}")
    if data[offset:offset + 2] != b"\x00\x05" or data[offset + 4:offset + 6] != b"\x00\x06":
        raise ValueError(f"special TEAM header mismatch at {_hex(offset)}")
    voiceset, cid = struct.unpack_from("<H", data, offset + 2)[0], struct.unpack_from("<H", data, offset + 6)[0]
    if not (0 < voiceset < L.CHARDB_COUNT and 0 < cid < L.CHARDB_COUNT):
        raise ValueError(f"special TEAM voice/cid outside character database at {_hex(offset)}")

    segments: list[dict] = []
    controls: list[dict] = []

    def add_segment(start: int, end: int):
        if end > start:
            raw = data[start:end]
            segments.append({
                "offset": _hex(start), "length": end - start,
                "raw_hex": raw.hex(),
            })

    pos = start = body
    while pos < limit:
        b = data[pos]
        if b >= 0xE0:
            if pos + 1 >= limit:
                raise ValueError(f"special TEAM dangling token at {_hex(pos)}")
            pos += 2
            continue
        stop = data[pos:pos + 4]
        if stop in (L.SPECIAL_TEAM_CONTINUE, L.SPECIAL_TEAM_FINAL):
            if pos + 4 > limit:
                break
            add_segment(start, pos)
            # The JP renderA one-byte ellipsis is slot 09; matching raw bytes
            # keeps structural writers independent of glyph decoder metadata.
            ellipsis_only = bool(segments) and all(
                not bytes.fromhex(s["raw_hex"]).replace(b"\x09", b"") for s in segments)
            return {
                "offset": _hex(offset), "body_offset": _hex(body),
                "end_offset": _hex(pos), "next_offset": _hex(pos + 4),
                "voiceset": voiceset, "cid": cid,
                "header_hex": data[offset:body].hex(),
                "body_hex": data[body:pos].hex(), "terminator_hex": stop.hex(),
                "continuation": stop == L.SPECIAL_TEAM_CONTINUE,
                "text_segments": segments, "page_controls": controls,
                "ellipsis_only": ellipsis_only,
            }
        if data[pos:pos + 2] == L.SPECIAL_TEAM_PAGE_CONTROL:
            add_segment(start, pos)
            controls.append({"offset": _hex(pos), "hex": L.SPECIAL_TEAM_PAGE_CONTROL.hex()})
            pos += 2
            start = pos
            continue
        if b == 0:
            # 00 04 is a dynamic current-weapon command in the native parser;
            # none of the source special sequences uses it.  Do not silently
            # interpret an unknown parser command as a displayed glyph.
            raise ValueError(f"unsupported special TEAM body command at {_hex(pos)}")
        pos += 1
    raise ValueError(f"unterminated special TEAM record at {_hex(offset)}")


def read_record(rom: GameROM, offset: int, *, limit: int | None = None) -> dict:
    """Structural record plus an honest GameROM-specific glyph transcription."""
    record = read_record_from_arm9(rom.arm9, offset, limit=limit)
    for segment in record["text_segments"]:
        segment["text"] = decode_text(rom, bytes.fromhex(segment["raw_hex"]), "stage")
    record["text"] = "\n".join(s["text"].replace("{01}", " ") for s in record["text_segments"])
    return record


def special_team_attacks_from_arm9(data: bytes) -> dict:
    """Extract the exact native table and every record reachable from it."""
    sentinel = L.SPECIAL_TEAM_TABLE + L.SPECIAL_TEAM_COUNT * L.SPECIAL_TEAM_TABLE_STRIDE
    if struct.unpack_from("<I", data, sentinel)[0] != 0:
        raise ValueError("special TEAM table sentinel mismatch")
    combinations = []
    records: dict[int, dict] = {}
    for index in range(L.SPECIAL_TEAM_COUNT):
        site = L.SPECIAL_TEAM_TABLE + index * L.SPECIAL_TEAM_TABLE_STRIDE
        pointer = struct.unpack_from("<I", data, site)[0]
        conditions = []
        for slot in range(L.SPECIAL_TEAM_CONDITION_COUNT):
            off = site + 4 + slot * L.SPECIAL_TEAM_CONDITION_STRIDE
            profile, cid, family, flag, unused = struct.unpack_from("<HHHBB", data, off)
            conditions.append({
                "slot": slot, "offset": _hex(off), "member_profile_id": profile,
                "cid": cid, "unit_family": family, "unit_flag": flag, "unused": unused,
            })
        pos = pointer - L.RAM_BASE
        chain: list[str] = []
        visited = set()
        while True:
            if not (L.SPECIAL_TEAM_TEXT_LO <= pos < L.SPECIAL_TEAM_TEXT_HI):
                raise ValueError(f"special TEAM {index} points outside resident bark band at {_hex(pos)}")
            if pos in visited:
                raise ValueError(f"cyclic special TEAM chain {index} at {_hex(pos)}")
            visited.add(pos)
            record = read_record_from_arm9(data, pos, limit=L.SPECIAL_TEAM_TEXT_HI)
            records[pos] = record
            chain.append(record["offset"])
            if not record["continuation"]:
                break
            pos = int(record["next_offset"], 16)
        combinations.append({
            "index": index, "table_offset": _hex(site), "text_pointer": _hex(pointer),
            "conditions": conditions, "record_offsets": chain,
        })
    return {
        "table": {"offset": _hex(L.SPECIAL_TEAM_TABLE), "stride": L.SPECIAL_TEAM_TABLE_STRIDE,
                  "count": L.SPECIAL_TEAM_COUNT, "sentinel_offset": _hex(sentinel)},
        "condition_semantics": "each predicate matches a battle member; zero is wildcard; first complete table match wins",
        "combinations": combinations,
        "records": [records[off] for off in sorted(records)],
    }


def special_team_attacks(rom: GameROM) -> dict:
    """Canonical source extraction with geometry and readable glyph identities."""
    extracted = special_team_attacks_from_arm9(rom.arm9)
    for record in extracted["records"]:
        for segment in record["text_segments"]:
            segment["text"] = decode_text(rom, bytes.fromhex(segment["raw_hex"]), "stage")
        record["text"] = "\n".join(s["text"].replace("{01}", " ") for s in record["text_segments"])
    return extracted

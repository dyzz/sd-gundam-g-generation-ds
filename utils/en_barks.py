"""English battle barks: 0.bin, 1.bin, 1dd.bin, 1de.bin and c4f.bin, plus the weapon
names their `00 04` insert draws (31e.bin).

A bark record is a BtlLine script (decomp bsc_C.c BtlLine_Next):
* `00 05 lo hi` sets the face and `00 06 lo hi` the name plate;
* `00 03` breaks a row and `00 04` inserts the current weapon's name;
* `00 02` ends a page with more to follow, `00 01` ends the script.
Each page is copied into BtlLine.line[0x80], weapon name included, and drawn by the
message window with 2 rows of `ROW_PX` / `ROW_CODES`.

The translation unit is a *segment*: one face/plate header and its text. Its key is the
Japanese text, rows joined by " / " and pages by " // ", the same key data/en/barks.json
uses.

The English build rewrites each record from its JP structure:
* each segment keeps its header;
* its English is paginated afresh, rows closed by `00 03`;
* `00 02` closes every page except the last, which gets `00 01`;
* the record is padded to 4 bytes.
"""
from __future__ import annotations

import hashlib
import re

from .extract import layout as L
from .extract.identities import decode_text
from .extract.walkers import bark_offsets, weapon_list_index

W = "{W}"
PAGE_BYTES = 0x80          # BtlLine.line
FILES = ("0.bin", "1.bin", "1dd.bin", "1de.bin", "c4f.bin")

# 31e names the JP->EN name table misses (the 31e text uses a plain ヨ for ョ, and a C for ク)
WEAPON_EXTRA = {"吶喊": "Battle Cry", "ビーム·ソード·アッC": "Beam Sword Axe",
                "シヨット·ランサー": "Shot Lancer", "シヨットガン": "Shotgun",
                "ビーム·シヨットライフル": "Beam Shot Rifle", "C": "C", "ミヨルニル": "Mjollnir"}


def name_key(s: str) -> str:
    return re.sub(r"[·・\s]", "", s).replace("−", "ー")


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def parse_record(g, b: bytes, decode=None) -> list[dict]:
    """segments of one JP record: {"face", "speaker", "pages": [[row, ...], ...]} with each row
    decoded (by ``decode``, default the data/charmap.json identities) and W at each weapon insert"""
    decode = decode or (lambda x: decode_text(g, x, "stage", g.expand))
    segs, cur, row, i = [], None, bytearray(), 0

    def flush() -> str:
        nonlocal row
        t = W.join(decode(x) if x else ""
                   for x in bytes(row).split(b"\xff" + W.encode()))
        row = bytearray()
        return t

    while i < len(b):
        c = b[i]
        if cur is None:
            if c == 5 and i + 6 < len(b) and b[i + 3] == 0 and b[i + 4] == 6:
                cur = {"face": b[i + 1] | b[i + 2] << 8, "speaker": b[i + 5] | b[i + 6] << 8,
                       "pages": [[]]}
                segs.append(cur)
                i += 7
            else:
                i += 1
            continue
        if c == 0:
            op = b[i + 1] if i + 1 < len(b) else 1
            if op == 5:
                cur = {"face": b[i + 2] | b[i + 3] << 8, "speaker": None, "pages": [[]]}
                segs.append(cur)
                i += 4
            elif op == 6:
                cur["speaker"] = b[i + 2] | b[i + 3] << 8
                i += 4
            elif op == 3:
                cur["pages"][-1].append(flush())
                i += 2
                if i + 1 < len(b) and b[i] == 0 and b[i + 1] == 1:
                    cur = None
                    i += 2
                    while i < len(b) and b[i] == 0:
                        i += 1
            elif op == 2:
                if row:
                    cur["pages"][-1].append(flush())
                cur["pages"].append([])
                i += 2
            elif op == 4:
                row += b"\xff" + W.encode()
                i += 2
            elif op == 1:
                if row:
                    cur["pages"][-1].append(flush())
                cur = None
                i += 2
            else:
                i += 1
        elif c >= 0xE0:
            row += b[i:i + 2]
            i += 2
        else:
            row.append(c)
            i += 1
    return segs


def seg_key(seg: dict) -> str:
    return " // ".join(" / ".join(p) for p in seg["pages"])


def jp_records(g, jrom) -> dict[str, list[tuple[bytes, list[dict]]]]:
    """file -> [(JP record bytes, its segments)] in table order"""
    arm9 = bytes(jrom.arm9)
    out = {}
    for f in FILES:
        data = bytes(jrom.getFileByName(f))
        offs = bark_offsets(arm9, f, len(data))
        out[f] = [(data[a:b], parse_record(g, data[a:b])) for a, b in zip(offs, offs[1:])]
    return out


def jp_weapon_names(g, data: bytes) -> dict[int, str]:
    """31e: JP name offset -> decoded name"""
    out = {}
    for off in sorted(set(weapon_list_index(data))):
        e = data.index(b"\0", off)
        out[off] = decode_text(g, data[off:e], "stage", g.expand)
    return out


def weapon_list_file(data: bytes, enc_name) -> bytes:
    """31e rebuilt: JP's id -> name mapping, every distinct name 00-terminated"""
    index = weapon_list_index(data)
    head = 2 * len(index)
    names, where = bytearray(), {}
    for off in sorted(set(index)):
        where[off] = head + len(names)
        names += enc_name(off) + b"\0"
    out = bytearray(b"".join(where[o].to_bytes(2, "little") for o in index)) + names
    out += bytes(-len(out) % 4)
    if len(out) > L.WEAPON_LIST_FILE_MAX:
        raise ValueError(f"31e: {len(out)} B over its 0x{L.WEAPON_LIST_FILE_MAX:X}-byte buffer")
    return bytes(out)


def record(segs: list[tuple[int, int, list[list[bytes]]]]) -> bytes:
    """segments (face, speaker, pages of encoded rows; a row's weapon insert already 00 04)
    -> one record"""
    out = bytearray()
    pages = [(k, p) for k, (_f, _s, ps) in enumerate(segs) for p in ps]
    last = len(pages) - 1
    n = 0
    for k, (face, spk, ps) in enumerate(segs):
        out += b"\0\x05" + face.to_bytes(2, "little")
        if spk is not None:
            out += b"\0\x06" + spk.to_bytes(2, "little")
        for p in ps:
            out += b"".join(r + b"\0\x03" for r in p) + (b"\0\x01" if n == last else b"\0\x02")
            n += 1
    out += bytes(-len(out) % 4)
    return bytes(out)


def page_bytes(rows: list[bytes], weapon_max: int) -> int:
    """BtlLine.line use of one page: rows, a 0 per row break, the 00 00 end, each insert at
    the longest weapon name"""
    return sum(len(r) for r in rows) + len(rows) + 2 + sum(r.count(b"\0\x04") for r in rows) * weapon_max

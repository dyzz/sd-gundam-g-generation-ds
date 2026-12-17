"""How a Chinese edition's text becomes the payloads of its data tree: stage lines, event lines,
chapter cards and save-list titles.

build/import_zh.py lays the Simplified text into data/zh; build/zh_hant/build_rom.py lays a
Traditional corpus into its clone with that edition's own code table and atlas.
"""
from __future__ import annotations

import itertools
import re
import struct

from utils import font_atlas, text_codec as T
from utils.stage_text import ALIGNED_TABLE_SLOTS, STAGE_RAM_BASE

ROW_CODES = 18          # MsgWin draws at most 18 codes a row (gate dialogue_row_codes)
STG_CAP = 0x13400       # a stage file's script-buffer cap (gate stage_file_structure)


def codes(text: str) -> int:
    """MsgWin codes of a row: an escape is one"""
    return len(re.sub(r"\{[^}]*\}", "\0", text))


def encode_hanzi_two_byte(text: str, cm: T.Charmap) -> bytes | None:
    """A character of the ZH table as its 2-byte cell (the Chinese face), anything else (kana,
    punctuation, Latin, escapes) as text_codec.encode does; None where one has no cell."""
    out = bytearray()
    for piece in re.findall(r"\{[^}]*\}|.", text, re.S):
        slot = cm.two_byte_zh.get(piece)
        got = (T.encode_slot(slot) if slot is not None else
               T.encode(piece, cm, surface="stage") if len(piece) > 1 else T.encode_char(piece, cm, surface="stage"))
        if got is None:
            return None
        out += got
    return bytes(out)


class Layout:
    """One edition's encoder: its code table and the atlas that table draws from"""

    def __init__(self, cm: T.Charmap, atlas: bytes):
        self.cm, self.notes, size = cm, [], font_atlas.CELL_BYTES
        self.twins = {c for c, one in cm.one_byte.items() if (two := cm.two_byte_zh.get(c)) is not None
                      and atlas[one * size:(one + 1) * size] == atlas[two * size:(two + 1) * size]}

    def encode(self, text: str, short: bool = False) -> bytes:
        """renderA bytes: a character's one-byte code where that cell is the same picture as its
        registered one; ``short`` takes every one-byte code (the game's own cell of the character)"""
        out = bytearray()
        for piece in re.findall(r"\{[^}]*\}|[^{]", text):
            one = self.cm.one_byte.get(piece)
            got = (bytes([one]) if one is not None and (short or piece in self.twins)
                   else encode_hanzi_two_byte(piece, self.cm))
            if got is None:
                raise SystemExit(f"no atlas cell for {piece!r} of {text!r}")
            out += got
        return bytes(out)

    # ---- stage lines -------------------------------------------------------------------------

    def line(self, e: dict, start: int, text: str, where: str) -> tuple:
        """``text`` ({00} between rows) as the line whose 0x15 sits at ``start`` of the edit's bytes: the
        record for ``fit_stage``, as (edit, full bytes, the shortest bytes, upper-case hex)"""
        head = bytes.fromhex(e["zh_hex"])[:start + 1]
        body = self.encode(text)
        if T.decode(body, self.cm) != text:
            raise SystemExit(f"{where}: {text!r} does not read back")
        brief = min(self.encode(text, True), body, key=len)
        return e, head + body + b"\0\0", head + brief + b"\0\0", any(c in "ABCDEF" for c in e["zh_hex"])

    def fit_stage(self, stem: str, jp: bytes, doc: dict, touched: list) -> int:
        """Record lengths of one file; the bytes over the cap that remain (0: it fits). A line's record
        keeps its Japanese length or grows by what the line needs; when the file would pass the cap no
        record keeps padding, and when that is not enough the lines take every one-byte code. The last
        record in front of each 4-byte-aligned header table takes the zeros that keep it aligned."""
        delta = lambda e: len(e["zh_hex"]) // 2 - e["jp_len"]   # noqa: E731
        inserts = [(int(i["jp_offset"], 16), len(i["hex"]) // 2) for i in doc.get("inserts", [])]
        tables = sorted({t for s in ALIGNED_TABLE_SLOTS
                         if 0 < (t := struct.unpack_from("<I", jp, s)[0] - STAGE_RAM_BASE) < len(jp)})
        for how in ("padded", "unpadded", "short codes"):
            for e, full, brief, upper in touched:
                data = brief if how == "short codes" else full
                data += bytes(max(0, e["jp_len"] - len(data))) if how == "padded" else b""
                e["zh_hex"] = data.hex().upper() if upper else data.hex()
            done = 0
            for t in tables:
                before = [e for e in doc["edits"] if int(e["jp_offset"], 16) + e["jp_len"] <= t]
                odd = -(sum(map(delta, before)) + sum(n for at, n in inserts if at <= t)) % 4
                if odd:
                    last = [e for e, *_ in touched
                            if done <= int(e["jp_offset"], 16) and int(e["jp_offset"], 16) + e["jp_len"] <= t]
                    if not last:
                        raise SystemExit(f"{stem}: no line record to align the table at {t:#x}")
                    last[-1]["zh_hex"] += "00" * odd
                done = t
            size = doc["source_size"] + sum(map(delta, doc["edits"])) + sum(n for _at, n in inserts)
            if size <= STG_CAP:
                break
            self.notes.append(f"{stem}: {size - STG_CAP} B over the cap {how}")
        doc["built_size"] = size
        return max(0, size - STG_CAP)

    # ---- event lines and their pool ----------------------------------------------------------

    def lay_events(self, doc: dict, bank: dict, fragments: list[dict], rows_of: dict[str, list[str]]) -> int:
        """Lay the event strings out anew: the fewest pool bytes per record, equal strings shared.
        ``doc`` is event_text.json, ``bank`` briefing_blobs.json, ``fragments`` the files that own a
        part of the bank; the count of records whose text changed."""
        base, size = int(bank["ram_base"], 16), int(bank["size"], 16)
        drawn = T.drawn_blobs(doc, bank)
        kept = [e for e in bank["entries"] if e["offset"] not in drawn]
        used = bytearray(size)
        for e in kept + [x for f in fragments for x in f["entries"] if "payload_hex" in x]:
            o, n = int(e["offset"], 16), len(e["payload_hex"]) // 2
            used[o:o + n] = b"\1" * n
        placed: dict[bytes, int] = {}
        fresh, at, changed = [], 1, 0

        def place(text: str, data: bytes) -> int:
            nonlocal at
            if data in placed:
                return placed[data]
            p = at
            while p & 0xFF in (0, 0x15) or p >> 8 & 0xFF in (0x15,) or used[p - 1] or any(used[p:p + len(data) + 1]):
                p += 1
                if p + len(data) + 1 >= size:
                    raise SystemExit("the briefing pool is full")
            used[p:p + len(data)] = b"\1" * len(data)
            fresh.append({"offset": f"0x{p:X}", "text": text, "payload_hex": data.hex()})
            placed[data] = p
            at = p + len(data)
            return p

        for e in doc["entries"]:
            rows = rows_of[e["offset"]]
            own = bytes.fromhex(e["payload_hex"])
            if any(p in T.EV03_POINTERS for _s, _e, p in T.iter_event_lines(own) if p):
                if " / ".join(rows) != e["zh"]:
                    self.notes.append(f"event {e['offset']} is drawn from ev_extra_text.json: wants {' / '.join(rows)}")
                continue
            data = [self.encode(r) for r in rows]
            room = len(own) - (own[:1] == b"\x15") - 1
            best = min((sum(len(d) + 1 for d, k in zip(data, pick) if k), pick)
                       for pick in itertools.product((False, True), repeat=len(rows))
                       if sum((4 if k else len(d)) + 1 for d, k in zip(data, pick)) <= room)[1]
            pad = room - sum((4 if k else len(d)) + 1 for d, k in zip(data, best))
            out = bytearray(own[:1] if own[:1] == b"\x15" else b"")
            for k, (text, d, far) in enumerate(zip(rows, data, best)):
                line = struct.pack("<I", base + place(text, d)) if far else d
                if far and k == max(i for i, b in enumerate(best) if b):
                    line += b"\1" * pad                 # a pointer line's padding is never drawn
                out += line + b"\0"
            out += bytes(len(own) - len(out))
            text = " / ".join(rows)
            changed += text != e["zh"]
            e["zh"], e["payload_hex"] = text, out.hex()
        bank["entries"] = sorted(kept + fresh, key=lambda x: int(x["offset"], 16))
        self.notes.append(f"briefing pool: {used.count(0)} of {size} B free")
        return changed

    # ---- chapter titles ----------------------------------------------------------------------

    def lay_cards(self, titles: dict) -> None:
        """the chapter-card strings, one copy each, packed into their fragment of the briefing bank"""
        bank, placed = titles["bank"], {}
        at, end, ram = (int(bank[k], 16) for k in ("fragment_offset", "fragment_end", "ram_base"))
        for t in titles["entries"]:
            if "payload_hex" not in t:
                continue
            old = bytes.fromhex(t["payload_hex"])
            data = old if T.decode(old[:-1], self.cm) == t["zh"] else T.encode(t["zh"], self.cm) + b"\0"
            if data not in placed:
                placed[data], at = at, at + len(data)
            t["payload_hex"], t["offset"], t["ptr"] = data.hex(), f"0x{placed[data]:X}", f"0x{ram + placed[data]:08X}"
        if at > end:
            raise SystemExit(f"the chapter titles need {at - end} B more than their fragment holds")
        titles["counts"].update(unique_payloads=len(placed), payload_bytes=sum(map(len, placed)),
                                save_slot_strings=len({t["ptr"] for t in titles["entries"] if t["view"] == "save_slot"}))

    @staticmethod
    def lay_slots(titles: dict, labels: dict) -> None:
        """The save-list titles, one renderB string each in the atlas_tail_labels pool. A new title takes
        the place of a string no title draws any more, else the pool's free tail.
        build/encode_renderb_names.py writes the bytes."""
        base = 0x02000000 + int(labels["file_offset"], 16)
        slots = [t for t in titles["entries"] if t["view"] == "save_slot"]
        fixed = {int(t["ptr"], 16) - base for t in titles["extra_pointer_entries"]}
        at = {int(e["offset"], 16): e for e in labels["entries"]}
        owned = {int(t["ptr"], 16) - base for t in slots} - fixed
        place = {at[o]["text"]: o for o in sorted(owned | fixed, reverse=True)}
        wanted = {t["zh"] for t in slots}
        spare = sorted((o for o in owned if at[o]["text"] not in wanted), key=lambda o: len(at[o]["payload_hex"]))
        for t in slots:
            if t["zh"] not in place:
                need = 2 * len(t["zh"].replace("{01}", " ")) + 1
                o = next((o for o in spare if len(at[o]["payload_hex"]) // 2 >= need), None)
                if o is None:
                    o = max(x + len(e["payload_hex"]) // 2 for x, e in at.items())
                    if base + o + need > 0x02000000 + int(labels["end"], 16):
                        raise SystemExit("the atlas_tail_labels pool is full")
                    at[o] = {"offset": f"0x{o:X}", "text": "", "payload_hex": "00" * need}
                else:
                    spare.remove(o)
                at[o]["text"] = t["zh"]
                place[t["zh"]] = o
            t["ptr"] = f"0x{base + place[t['zh']]:08X}"
        for o in spare:
            del at[o]
        labels["entries"] = [at[o] for o in sorted(at)]

#!/usr/bin/env python3
"""Rewrite briefing / event text rows without the old byte budget.

    python build/rewrite_briefing.py check "就目前而言、 / 我军的战力还不足以对抗木马。"
    python build/rewrite_briefing.py apply rewrites.json --rom ZH.nds [--dry-run]

An event_text record (data/zh/event_text.json) is a fixed-size block in the code
image; each of its rows is either inline text or a pointer line, a pool-B address
into the briefing bank (data/zh/placements/briefing_blobs.json) that the briefing hook
draws instead (utils/text_codec.iter_event_lines).  The number of rows is fixed; each
row holds at most 18 codes.

``apply`` takes ``[{"offset": "0x1985A4", "text": "row1 / row2"}, ...]`` and, per
changed row:
  * a pointer row whose string only this row draws is rewritten in place when the new
    text fits there;
  * otherwise the text goes to free bank space (the bank's tail, or the strings this
    run freed) and the row's pointer is re-aimed; an inline row of at least 4 bytes
    becomes a pointer row the same way (address + 0x01 padding).
A string is freed only when nothing else in the code image (``--rom``, the build the
data describes) holds its address.  A new string never starts on a 0x00 address byte
(the pointer would end the row), its previous byte is 0x00 and a 0x00 follows it.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build" / "zh_hant"))

from utils import text_codec as T  # noqa: E402

EVENTS = REPO / "data/zh/event_text.json"
BANK = REPO / "data/zh/placements/briefing_blobs.json"
ROW_CODES = 18
SEP = " / "


def encode_row(text: str, cm) -> bytes | None:
    from build_rom import encode_hanzi_two_byte
    if "{" in text:
        return None
    return encode_hanzi_two_byte(text, cm)


def problems(text: str, cm) -> list[str]:
    out = []
    for k, row in enumerate(text.split(SEP)):
        enc = encode_row(row, cm)
        if enc is None:
            bad = "".join(ch for ch in set(row) if encode_row(ch, cm) is None)
            out.append(f"row {k + 1}: no glyph {bad}" if bad else f"row {k + 1}: escape")
            continue
        n = len(list(T.iter_tokens(enc)))
        if n > ROW_CODES:
            out.append(f"row {k + 1}: {n} codes (> {ROW_CODES})")
        if 0 in enc:
            out.append(f"row {k + 1}: a token holds a 0x00 byte")
    return out


def cmd_check(args) -> int:
    cm = T.load_charmap()
    bad = 0
    for text in args.text:
        p = problems(text, cm)
        print(("OK  " if not p else "BAD ") + text + ("" if not p else "  <- " + "; ".join(p)))
        bad += bool(p)
    return 1 if bad else 0


class Bank:
    def __init__(self, rom_arm9: bytes):
        self.doc = json.loads(BANK.read_text(encoding="utf-8"))
        self.base = int(self.doc["ram_base"], 16)
        self.size = int(self.doc["size"], 16)
        self.used = bytearray(self.size)          # 1 = a byte some entry writes
        self.frag = []
        for rel in self.doc.get("fragments", []):
            for e in json.loads((REPO / "data" / rel).read_text(encoding="utf-8"))["entries"]:
                if "payload_hex" in e and "offset" in e:
                    self.frag.append((int(e["offset"], 16), len(e["payload_hex"]) // 2))
        for e in self.doc["entries"]:
            self._mark(int(e["offset"], 16), len(e["payload_hex"]) // 2, 1)
        for o, n in self.frag:
            self._mark(o, n, 1)
        # every address held anywhere in the code image (event payloads included)
        lo, hi = self.base, self.base + self.size
        self.refs: dict[int, int] = {}
        for i in range(len(rom_arm9) - 3):
            if rom_arm9[i + 3] == 0x02 and rom_arm9[i + 2] == 0x12:
                v = struct.unpack_from("<I", rom_arm9, i)[0]
                if lo <= v < hi:
                    self.refs[v - lo] = self.refs.get(v - lo, 0) + 1

    def _mark(self, o: int, n: int, v: int) -> None:
        for i in range(o, o + n):
            self.used[i] = v

    def entry_at(self, t: int):
        for e in self.doc["entries"]:
            o = int(e["offset"], 16)
            if o <= t < o + len(e["payload_hex"]) // 2:
                return e
        return None

    def sole(self, e) -> bool:
        """Only one address in the code image aims into this entry."""
        o, n = int(e["offset"], 16), len(e["payload_hex"]) // 2
        return sum(c for t, c in self.refs.items() if o <= t <= o + n) == 1

    def free(self, e) -> None:
        o, n = int(e["offset"], 16), len(e["payload_hex"]) // 2
        self._mark(o, n, 0)
        self.doc["entries"].remove(e)

    def place(self, payload: bytes, text: str) -> int | None:
        n = len(payload)
        for p in range(1, self.size - n - 1):
            if (p & 0xFF) == 0 or self.used[p - 1] or self.used[p + n]:
                continue
            if any(self.used[p:p + n]):
                continue
            self._mark(p, n, 1)
            self.doc["entries"].append({"offset": f"0x{p:X}", "text": text, "payload_hex": payload.hex()})
            return p
        return None


def cmd_apply(args) -> int:
    import ndspy.rom
    cm = T.load_charmap()
    rom = ndspy.rom.NintendoDSRom.fromFile(args.rom)
    bank = Bank(bytes(rom.arm9))
    ev = json.loads(EVENTS.read_text(encoding="utf-8"))
    by_off = {int(e["offset"], 16): e for e in ev["entries"]}
    todo = json.loads(Path(args.file).read_text(encoding="utf-8"))
    failed, done, moved, in_place = [], 0, 0, 0
    for r in todo:
        e = by_off.get(int(r["offset"], 16))
        where = f"event @{r['offset']}"
        if e is None:
            failed.append(f"{where}: no record")
            continue
        p = problems(r["text"], cm)
        if p:
            failed.append(f"{where}: " + "; ".join(p))
            continue
        raw = bytearray.fromhex(e["payload_hex"])
        lines = list(T.iter_event_lines(bytes(raw)))
        old_rows = e["zh"].split(SEP)
        new_rows = r["text"].split(SEP)
        if len(new_rows) != len(lines) or len(old_rows) != len(lines):
            failed.append(f"{where}: {len(new_rows)} rows, the record has {len(lines)}")
            continue
        plan, ok = [], True
        for (s, end, ptr), old, new in zip(lines, old_rows, new_rows):
            if old == new:
                continue
            enc = encode_row(new, cm)
            if ptr is not None and not (bank.base <= ptr < bank.base + bank.size):
                ok = False
                failed.append(f"{where}: row aims outside pool B")
                break
            if ptr is None and end - s < 4:
                ok = False
                failed.append(f"{where}: inline row of {end - s} B can not hold a pointer")
                break
            plan.append((s, end, ptr, enc, new))
        if not ok:
            continue
        for s, end, ptr, enc, new in plan:
            target = None
            if ptr is not None:
                t = ptr - bank.base
                old_e = bank.entry_at(t)
                if old_e is not None and bank.sole(old_e):
                    o = int(old_e["offset"], 16)
                    room = o + len(old_e["payload_hex"]) // 2 - t
                    if len(enc) <= room:
                        head = bytes.fromhex(old_e["payload_hex"])[:t - o]
                        bank._mark(o, len(old_e["payload_hex"]) // 2, 0)
                        old_e["payload_hex"] = (head + enc).hex()
                        old_e["text"] = new if not head.strip(b"\x01") else old_e["text"]
                        bank._mark(o, len(head) + len(enc), 1)
                        in_place += 1
                        continue
                    bank.free(old_e)
            target = bank.place(enc, new)
            if target is None:
                failed.append(f"{where}: no bank space for {len(enc)} B")
                continue
            raw[s:end] = struct.pack("<I", bank.base + target) + b"\x01" * (end - s - 4)
            moved += 1
        e["payload_hex"] = raw.hex()
        e["zh"] = r["text"]
        done += 1
    bank.doc["entries"].sort(key=lambda x: int(x["offset"], 16))
    if not args.dry_run:
        EVENTS.write_text(json.dumps(ev, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        BANK.write_text(json.dumps(bank.doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tail = max(i for i in range(bank.size) if bank.used[i]) + 1
    print(f"{done} records rewritten: {in_place} rows in place, {moved} rows moved; "
          f"bank used to 0x{tail:X} of 0x{bank.size:X}" + (" (dry run)" if args.dry_run else ""))
    for f in failed:
        print("  FAIL", f)
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("text", nargs="+")
    c.set_defaults(func=cmd_check)
    a = sub.add_parser("apply")
    a.add_argument("file")
    a.add_argument("--rom", required=True, help="the Simplified build the data describes")
    a.add_argument("--dry-run", action="store_true")
    a.set_defaults(func=cmd_apply)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

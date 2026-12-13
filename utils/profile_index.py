"""Profile lists (おまけ › プロフィール) in alphabetical order with letter index tabs.

The JP lists are in 50音 order behind 12 kana buttons (ア行 … ワ行, 英数, 記号). Three things
make that order:
  * the list files 322.bin (characters) and b38.bin (units): 0x14-byte records, record 0
    holds the count; the list shows records 1.. in file order;
  * two 16-byte tables of names per button in ARM9 (g_ProfileRowCounts 0x021B6350,
    g_UnitRowCounts 0x021B6360): [0] = 1 for record 0, [1..12] the buttons in grid order
    (column by column, 4 rows each), [13..15] 0;
  * the button art in 43a.bin (BG2 of both lists: 442.bin only covers the title on the
    unit list, so both lists share the 12 labels).

Each build sorts the records by its own key (English: the shown name; Chinese: pinyin from
data/zh/profile_index.json, keyed by record id so the Traditional builds sort the same),
fills the count tables from its 12 letter groups and redraws the buttons with the labels'
pre-rendered rows (build/generate_profile_index.py).

Order is safe for the unlock rules (rest_G.c / rest_H.c): every record lists its own
character / mecha in its alias list, so the "entry index" fallback never applies, and
reorder() checks that each record's unlock bit (the +0C / +0A of the LAST record whose
alias list holds it) is the one it had in the JP order, or one that is always set with it.
Bios use the record's own number.
"""
from __future__ import annotations

import copy
import string
import struct
import unicodedata

from utils import static_graphics as SG

REC = 0x14
FILES = {"chars": "322.bin", "units": "b38.bin"}
COUNTS = {"chars": 0x1B6350, "units": 0x1B6360}          # ARM9 file offsets, 16 bytes each
_FIELDS = {"chars": (0x0A, 0x0C, 0x0E), "units": (0x08, 0x0A, 0x0C)}   # id, no, alias[3]
SPECIAL = {"∀": "turn a ", "ν": "nu ", "Ν": "nu ", "α": "alpha ", "Α": "alpha "}
LAST = "~"                                              # no letter: sorts into the last group

# 43a.bin button boxes (outer border, px): x by grid column, y by grid row
TAB_COLS = ((6, 37), (40, 71), (75, 106))
TAB_TOPS = (32, 56, 80, 104)
INK, SHADOW = 15, 3                                     # the JP labels' indices


def sort_key(text: str) -> str:
    """Lower-case ASCII letters, digits and single spaces; Greek / ∀ spelt out."""
    out = []
    for ch in text:
        ch = SPECIAL.get(ch, ch)
        ch = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        out.append(ch.lower())
    s = "".join(c if c in string.ascii_lowercase + string.digits else " " for c in "".join(out))
    s = " ".join(s.split())
    return s if s and s[0] in string.ascii_lowercase else LAST + s


def group_of(key: str, groups: list[str]) -> int:
    """Index of the label whose first letter is the last one at or before the key's."""
    if key.startswith(LAST):
        return len(groups) - 1
    first = key[0].upper()
    return max(i for i, g in enumerate(groups) if g[0] <= first or i == 0)


def _records(data: bytes) -> list[bytes]:
    n = struct.unpack_from("<H", data, 8)[0]
    return [bytes(data[i * REC:(i + 1) * REC]) for i in range(n)]


def _field(rec: bytes, kind: str) -> tuple[int, int, tuple[int, int, int]]:
    i, n, a = _FIELDS[kind]
    return (struct.unpack_from("<H", rec, i)[0], struct.unpack_from("<H", rec, n)[0],
            struct.unpack_from("<3H", rec, a))


def _identity(rec: bytes, kind: str) -> tuple:
    return _field(rec, kind)                            # name offsets differ between builds


def unlock_bits(recs: list[bytes], kind: str) -> dict[tuple, int]:
    """record identity -> the unlock bit ProfChr/ProfUnit_IsEntryUnlocked reads for it"""
    fields = [_field(r, kind) for r in recs]
    out = {}
    for i in range(1, len(recs)):
        ident = fields[i][0]
        bit = i if kind == "chars" else None
        for j in range(1, len(recs)):
            if ident in fields[j][2]:
                bit = fields[j][1]
        if bit is None:
            raise ValueError(f"{FILES[kind]} record {i}: no record unlocks it")
        out[_identity(recs[i], kind)] = bit
    return out


def _setters(recs: list[bytes], kind: str) -> dict[int, frozenset]:
    """unlock bit -> the characters / mecha whose arrival sets it (Gallery_Find*Entry sets
    the bit of every record that lists the arrival). Two bits with the same setters are
    always set together, so reading either gives the same answer."""
    out: dict[int, set] = {}
    for r in recs[1:]:
        _, no, alias = _field(r, kind)
        out.setdefault(no, set()).update(a for a in alias if a)
    return {k: frozenset(v) for k, v in out.items()}


def reorder(data: bytes, jp_data: bytes, kind: str, key_of, groups: list[str]) -> tuple[bytes, bytes]:
    """(sorted list file, 16-byte count table). key_of(id) -> sort key (sort_key form).

    A record that another one lists (a base character and its variant, e.g. アスラン・ザラ /
    アスラン（SEED）) reads the bit of the last record that lists it. Where the sorted order
    would make it read a bit with other setters, the record the JP order read last moves
    to just after the other one (and counts in that tab)."""
    recs = _records(data)
    jp = _records(jp_data)
    if sorted(_identity(r, kind) for r in recs[1:]) != sorted(_identity(r, kind) for r in jp[1:]):
        raise ValueError(f"{FILES[kind]}: records differ from the JP list")
    rows = []
    for r in recs[1:]:
        ident, no, _ = _field(r, kind)
        k = key_of(ident)
        rows.append([group_of(k, groups), k, no, r])
    rows.sort(key=lambda row: row[:3])
    jp_pos = {_identity(r, kind): i for i, r in enumerate(jp)}
    want = unlock_bits(jp, kind)
    setters = _setters(jp, kind)

    def same(a, b):
        return a == b or setters.get(a) == setters.get(b)

    for _ in range(len(rows)):
        got = unlock_bits([recs[0]] + [row[3] for row in rows], kind)
        bad = [i for i, row in enumerate(rows) if not same(want[_identity(row[3], kind)],
                                                          got[_identity(row[3], kind)])]
        if not bad:
            break
        i = bad[0]
        ident = _field(rows[i][3], kind)[0]
        listers = [j for j, row in enumerate(rows) if ident in _field(row[3], kind)[2]]
        last_jp = max(listers, key=lambda j: jp_pos[_identity(rows[j][3], kind)])
        after = max(j for j in listers if j != last_jp)
        row = rows.pop(last_jp)
        after -= last_jp < after
        row[0] = rows[after][0]
        rows.insert(after + 1, row)
    else:
        raise ValueError(f"{FILES[kind]}: unlock order does not settle")
    counts = [1] + [0] * 15
    for row in rows:
        counts[1 + row[0]] += 1
    if 0 in counts[1:1 + len(groups)]:
        raise ValueError(f"{FILES[kind]}: an empty tab in {groups} -> {counts}")
    out = bytearray(data)
    out[:REC * len(recs)] = recs[0] + b"".join(row[3] for row in rows)
    return bytes(out), bytes(counts)


# ---------------------------------------------------------------- tabs
def _clean(canvas) -> None:
    """Take the JP labels out: the face is constant along x + y, so each ink / shadow pixel
    takes the nearest clean pixel on its anti-diagonal inside the button."""
    for k in range(12):
        x0, x1 = TAB_COLS[k // 4]
        y0 = TAB_TOPS[k % 4]
        box = {(x, y) for y in range(y0 + 2, y0 + 14) for x in range(x0 + 2, x1 - 1)}
        ink = {p for p in box if canvas[p[1]][p[0]] in (INK, SHADOW)}
        for x, y in sorted(ink):
            for d in range(1, 40):
                hit = next(((x + s * d, y - s * d) for s in (1, -1)
                            if (x + s * d, y - s * d) in box and (x + s * d, y - s * d) not in ink), None)
                if hit:
                    canvas[y][x] = canvas[hit[1]][hit[0]]
                    break
            else:
                raise ValueError(f"tab {k}: pixel ({x},{y}) has no clean neighbour")


def _paint(canvas, rows_by_label: list[list[str]], offsets: list[int]) -> None:
    _clean(canvas)
    for k, rows in enumerate(rows_by_label):
        x0, x1 = TAB_COLS[k // 4]
        y0 = TAB_TOPS[k % 4]
        width = max(len(r) for r in rows)
        px = round((x0 + x1 + 1) / 2 - (width - 1) / 2) + offsets[k]   # last column is shadow
        ys = [y for y, r in enumerate(rows) if "#" in r]
        top = y0 + 2 + (12 - (ys[-1] - ys[0] + 1)) // 2 - ys[0]
        for y, r in enumerate(rows):
            for x, c in enumerate(r):
                if c != ".":
                    canvas[top + y][px + x] = INK if c == "#" else SHADOW


def _tiles(canvas, mapping) -> int:
    seen = set()
    for i in range(len(mapping.entries)):
        t = SG._encode_screen_cell(canvas, mapping, i)
        f = SG._flip_tile
        if not any(v in seen for v in (t, f(t, hflip=True), f(t, vflip=True),
                                       f(t, hflip=True, vflip=True))):
            seen.add(t)
    return len(seen)


def paint_tabs(data43a: bytes, rows_by_label: list[list[str]]) -> tuple[bytes, list[int]]:
    """43a.bin with the 12 labels, centred; when the file's tile budget runs short, single
    labels move 1-2 px (fewest, smallest moves) until it fits. -> (file, offsets)"""
    base, mapping = SG.decode_index_canvas(data43a)
    cap = mapping.gfx_len // 32
    offsets = [0] * 12

    def count(off):
        c = copy.deepcopy(base)
        _paint(c, rows_by_label, off)
        return _tiles(c, mapping)

    n = count(offsets)
    while n > cap:
        best = None
        for k in range(12):
            for d in (-1, 1, -2, 2):
                if offsets[k]:
                    continue
                off = offsets[:]
                off[k] = d
                m = count(off)
                if m < n:
                    rank = (m > cap, abs(d), m)
                    if best is None or rank < best[0]:
                        best = (rank, off, m)
        if best is None:
            raise ValueError(f"43a.bin: the tab labels need {n} tiles, the file holds {cap}")
        offsets, n = best[1], best[2]
    canvas = copy.deepcopy(base)
    _paint(canvas, rows_by_label, offsets)
    return SG.repack_canvas(data43a, canvas, mapping, where="43a.bin tabs"), offsets


def apply(files: dict[str, bytes], jp_files: dict[str, bytes], arm9: bytearray,
          keys: dict[str, callable], doc: dict) -> dict:
    """files: the build's 322.bin / b38.bin / 43a.bin (changed in place); arm9 gets the counts.
    keys[kind](id) -> sort key; doc: groups + tab rows. -> report"""
    groups = doc["groups"]
    report = {"groups": groups}
    for kind, name in FILES.items():
        files[name], counts = reorder(files[name], jp_files[name], kind, keys[kind], groups)
        arm9[COUNTS[kind]:COUNTS[kind] + 16] = counts
        report[kind] = list(counts[1:1 + len(groups)])
    files["43a.bin"], report["tab_offsets"] = paint_tabs(files["43a.bin"],
                                                         [doc["tabs"][g] for g in groups])
    return report


def zh_doc() -> dict:
    from pathlib import Path
    import json
    return json.loads((Path(__file__).resolve().parents[1] / "data/zh/profile_index.json")
                      .read_text(encoding="utf-8"))


def zh_sorted(name: str, data: bytes, jp_data: bytes) -> bytes:
    """322.bin / b38.bin in the Chinese builds' order (for checks)."""
    doc = zh_doc()
    kind = next(k for k, f in FILES.items() if f == name)
    return reorder(data, jp_data, kind, lambda i: doc[kind][str(i)]["key"], doc["groups"])[0]


def build_zh(game, jp_game, rom) -> dict[str, bytes]:
    """The Chinese builds' step (build/build.py, build/refresh_manifest.py; the Traditional
    builds run build.py on a clone, so they sort by the same pinyin): the new ARM9 and
    files of `game`, keyed "profiles:<name>" as the manifest records them."""
    doc = zh_doc()
    files = {n: rom.get_file(game, n) for n in ("322.bin", "b38.bin", "43a.bin")}
    jp = {n: rom.get_file(jp_game, n) for n in FILES.values()}
    arm9 = bytearray(game.arm9)
    apply(files, jp, arm9, {kind: (lambda i, kind=kind: doc[kind][str(i)]["key"]) for kind in FILES},
          doc)
    return {"profiles:arm9": bytes(arm9), **{f"profiles:{n}": d for n, d in files.items()}}


def store_zh(game, built: dict[str, bytes], rom) -> None:
    for key, data in built.items():
        name = key.split(":", 1)[1]
        if name == "arm9":
            game.arm9 = bytearray(data)
        else:
            rom.set_file(game, name, data)

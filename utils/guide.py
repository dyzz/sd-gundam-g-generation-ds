"""guide.bin: the in-game guide (攻略, the fifth item of the map START menu).

Source: data/zh/guide.json (the Traditional corpora carry its text like every other data/zh string; English:
data/en/guide.json). One entry is one block of the page:

  kind   R route, H hidden character / unit, W awakening, N note: a tag, a title (``text``) and lines
         E story event with EXP / gallery entry: lines only        P row of the progress page     S its headings
  show / done / miss   conditions; ``auto``: comes by itself        ``if`` of a line: shown while it holds
  exp, times, ev       story EXP amounts, how often, gallery entries (``events``: number -> gallery bit)
  steps (P)            the first step not ``done`` is named; "here" replaces it on one of its ``stages``;
                       ``count`` [c, n]: the text once per value n..0 of script counter c
  dead (P)             the words when the character can no longer join
  need, need_line      what the save must be for the entry to work (SP mode). While it is not, and the entry is
                       neither done nor missed, the entry stands without a status and says so first (``need_line``,
                       by default the ui string need_line); a progress row then names no step but ui ``need``

Conditions are worked out on the running save (data/patches/qol/guide_page.c): | or, & and, ! not, ( ) over
  fNN story flag 0xNN    vN gallery bit    eN event block N of the running stage is done    cK>=N script counter
  tN turn <= N    sNN stage number 0xNN (during a search the one to return to)    kN searches >= N

The file: Head (64 bytes, guide.h), the page code (data/patches/guide.json), index, texts, glyphs: the fixed part,
loaded at L.GUIDE_FILE_RAM, then progress and one block per stage. Two independent payloads follow.
Header words 14 and 15 locate the field icon bank. Words 12 and 13 locate the GP02 fire scene (nuke_fx.c). A text byte below 0x10 is a colour,
0x10..0x17 + a byte a glyph, 0x18.. one of the 232 most used glyphs; a glyph is a 12x12 cell of 36 bytes.
"""
from __future__ import annotations

import json
import re
import struct
from collections import Counter
from pathlib import Path

from . import font_atlas
from .extract import layout as L, map_icons

DATA = Path(__file__).resolve().parents[1] / "data"
FILE = "guide.bin"
SOURCE = "zh/guide.json"
SOURCE_EN = "en/guide.json"
GLYPHS = "font/guide_glyphs.json"          # cells of the characters the edition's atlas has not
CODE = "patches/guide.json"                # build_cave.py: the resident part and the page code
MAGIC = b"GDE2"
#: the strings the code names (order: the U_* numbers of guide_ui.h)
UI = ("guide", "stage", "progress", "done", "can", "missed", "auto", "tag_route", "tag_hidden", "tag_wake", "tag_note",
      "events", "slash", "ev", "foot", "none", "common", "route_a", "route_b", "route_3", "sp", "again", "first",
      "search", "check", "cross", "dot")
#: the strings the builder puts together
WORDS = ("exp", "times", "event", "join", "seen", "unseen", "here", "need", "need_line")
KIND = dict(R=1, H=2, W=3, N=4, E=5, P=6, S=7)
WHITE, GOLD, GREEN, RED, ORANGE, EXP = 1, 4, 7, 8, 9, 5
TEXT_W, EVENT_W, NOTE_W, RIGHT = 224, 228, 232, 248
PAGE_LINES = 10                            # 136 px of 13 px rows
TABLE, STRIDE, RECORDS = 0x17555C, 0x34, 101      # stage table: stage number, +0x20 / +0x24 code and title of the card
CARD = (0x20, 0x24)


# ---------------------------------------------------------------- conditions
_OP = dict(f=1, v=2, e=3, c=4, t=5, s=6, k=7)
_TERM = re.compile(r"[|&!()]|c\d+>=\d+|[fs][0-9A-F]+|[vetk]\d+")


def terms(expr: str) -> list[str]:
    out = _TERM.findall(expr)
    if "".join(out) != expr:
        raise ValueError(f"guide: condition {expr!r}")
    return out


def compile_expr(expr: str) -> bytes:
    """postfix bytes, 0-ended (b"" for no condition)"""
    if not expr:
        return b""
    tok, p = terms(expr), 0

    def either() -> bytes:
        nonlocal p
        out = both()
        while p < len(tok) and tok[p] == "|":
            p += 1
            out += both() + b"\x0a"
        return out

    def both() -> bytes:
        nonlocal p
        out = one()
        while p < len(tok) and tok[p] == "&":
            p += 1
            out += one() + b"\x09"
        return out

    def one() -> bytes:
        nonlocal p
        t = tok[p]
        p += 1
        if t == "!":
            return one() + b"\x08"
        if t == "(":
            out = either()
            if tok[p] != ")":
                raise ValueError(f"guide: condition {expr!r}")
            p += 1
            return out
        if t[0] == "c":
            return bytes([_OP["c"], *map(int, t[1:].split(">="))])
        return bytes([_OP[t[0]], int(t[1:], 16 if t[0] in "fs" else 10)])

    out = either()
    if p != len(tok):
        raise ValueError(f"guide: condition {expr!r}")
    return out + b"\0"


def holds(expr: str, true: set[str]) -> bool:
    """the condition with the terms of ``true`` true and the others false"""
    if not expr:
        return True
    word = {"|": " or ", "&": " and ", "!": " not ", "(": "(", ")": ")"}
    return bool(eval("".join(word.get(t, str(t in true)) for t in terms(expr))))    # only the words above


def most_rows(lines: list[tuple[str, str]]) -> int:
    """rows shown at once in the worst case, over every combination of the terms"""
    conds = Counter(c for c, _ in lines)
    atoms = sorted({t for c in conds for t in terms(c) if t not in "|&!()"})
    return max(sum(n for c, n in conds.items() if holds(c, {a for i, a in enumerate(atoms) if bits >> i & 1}))
               for bits in range(1 << len(atoms)))


# ---------------------------------------------------------------- glyphs and line breaks
def _rows(cell: bytes) -> list[list[int]]:
    return [[cell[(y * 12 + x) // 4] >> ((y * 12 + x) % 4 * 2) & 3 for x in range(12)] for y in range(12)]


def _pack(rows: list[list[int]]) -> bytes:
    raw = bytearray(36)
    for i in range(144):
        raw[i // 4] |= rows[i // 12][i % 12] << (i % 4 * 2)
    return bytes(raw)


def _ink(text: str) -> bytes:
    rows = text.split()
    return font_atlas.shadowed_cell([r.ljust(12, ".") for r in rows] + ["." * 12] * (12 - len(rows)))


#: guide-only signs, the same in every edition
MARKS = {
    "✓": _ink(". . .........## ........## .......## .#....## .##..## ..#### ...##"),
    "×": _ink(". . .##.....## ..##...## ...##.## ....### ...##.## ..##...## .##.....##"),
}


class FaceFont:
    """The English edition: utils.en_text.Face (MuzaiPixel), one letter a cell with the face's own advance."""
    NOHEAD, NOTAIL = frozenset(), frozenset()
    MARKS = {**MARKS, "・": _ink(". . . . . ..## ..##")}

    def __init__(self, face):
        self.face = face

    def has(self, ch: str) -> bool:
        return ch in self.MARKS or self.face.has(ch)

    def glyph(self, ch: str) -> tuple[bytes, int]:
        if ch in self.MARKS:
            return self.MARKS[ch], 12 if ch != "・" else 8
        if not self.face.has(ch) or self.face.adv(ch) > 12:
            raise ValueError(f"guide: the English face has no {ch!r}")
        return self.face.cell_bytes(ch), self.face.adv(ch)

    def tokens(self, text: str) -> list[str]:
        return re.findall(r" +|[^ ]+", text)


class HanFont:
    """The Chinese editions: the cells of the edition's dialogue atlas, letters and digits set by their ink."""
    FULL = set("、。，：；？！（）／〇・·“”《》～…＋　")
    NOHEAD, NOTAIL = set("、。，：；？！）／…"), set("（")
    TOKEN = re.compile(r"[A-Za-z0-9.%+Ⅰ-Ⅻ]+|.")

    def __init__(self, data_dir: Path = DATA):
        cm = json.loads((data_dir / "charmap.json").read_text(encoding="utf-8"))
        self.slots = {c: int(s) for k in ("one_byte", "two_byte_zh") for c, s in cm[k].items()}
        self.atlas = font_atlas.load_effective_atlas(data_dir)
        path = data_dir / GLYPHS
        self.own = {c: bytes.fromhex(h) for c, h in json.loads(path.read_text(encoding="utf-8"))["cells"].items()
                    } if path.is_file() else {}

    def has(self, ch: str) -> bool:
        return ch in self.slots or ch in MARKS or ch in self.own

    def glyph(self, ch: str) -> tuple[bytes, int]:
        if ch in MARKS:
            return MARKS[ch], 12
        if ch in self.slots:
            cell = self.atlas[self.slots[ch] * 36:self.slots[ch] * 36 + 36]
        elif ch in self.own:
            cell = self.own[ch]
        else:
            raise ValueError(f"guide: no glyph for {ch!r}: run build/generate_guide_glyphs.py")
        if "一" <= ch <= "鿿" or ch in self.FULL:
            return cell, 12
        rows = _rows(cell)
        cols = [x for r in rows for x, v in enumerate(r) if v == 1]
        if not cols:
            return cell, 6
        lo, hi = min(cols), max(cols)
        moved = _pack([[r[x + lo] if x + lo < 12 else 0 for x in range(12)] for r in rows])
        return moved, hi - lo + (3 if ch.isdigit() or ch in "%+" else 2)

    def tokens(self, text: str) -> list[str]:
        return self.TOKEN.findall(text)


# ---------------------------------------------------------------- the file
class Builder:
    def __init__(self, font):
        self.font = font
        self.known: dict[str, tuple[bytes, int]] = {}
        self.used: Counter = Counter()

    def glyph(self, ch: str) -> tuple[bytes, int]:
        if ch not in self.known:
            self.known[ch] = self.font.glyph(ch)
        return self.known[ch]

    def width(self, text: str) -> int:
        return sum(self.glyph(c)[1] for c in text if ord(c) >= 16)

    def wrap(self, tokens: list[str], px: int) -> list[str]:
        """rows of at most ``px``; a token stays whole; a colour goes on in the next row"""
        rows, cur = [], []
        marks = "".join(map(chr, range(1, 16)))
        for t in tokens:
            if cur and self.width("".join(cur) + t) > px:
                if not t.strip("　 "):
                    continue
                k = len(cur)
                if t.lstrip(marks)[:1] in self.font.NOHEAD:
                    k -= 1
                while k > 1 and cur[k - 1][-1] in self.font.NOTAIL:
                    k -= 1
                rows.append("".join(cur[:k]).rstrip(" 　"))
                cur = cur[k:] + [t if t.strip("　 " + marks) else t.strip("　 ")]       # no space opens a row
            else:
                cur.append(t)
        if cur:
            rows.append("".join(cur))
        out, colour = [], ""
        for r in rows:
            out.append(colour + r)
            colour = ([c for c in r if ord(c) < 16] or [colour])[-1]
            if self.width(r) > px:
                raise ValueError(f"guide: {r!r} is {self.width(r)} px wide, the row has {px}")
        return out

    def encode(self, text: str) -> bytes:
        out = bytearray()
        for c in text:
            if ord(c) < 16:
                out.append(ord(c))
                continue
            k = self.order[c]
            out += bytes([0x18 + k]) if k < 232 else bytes([0x10 + (k >> 8), k & 255])
        return bytes(out) + b"\0"


class Entry:
    def __init__(self, src: dict, title: str, lines: list[tuple[str, str]]):
        self.src, self.title, self.lines = src, title, lines


def _words(doc: dict) -> dict[str, str]:
    ui = {u["id"]: u["text"] for u in doc["ui"]}
    if set(ui) != set(UI) | set(WORDS):
        raise ValueError(f"guide: ui strings {sorted(set(ui) ^ (set(UI) | set(WORDS)))}")
    return ui


def _rewards(ui: dict, e: dict, events: dict[int, int]) -> list[tuple[str, list[str]]]:
    """(condition, tokens) of the EXP / gallery part"""
    exp = ui["exp"].format(n=ui["slash"].join(e["exp"])) if e.get("exp") else ""
    if e.get("times"):
        exp += ui["times"].format(n=e["times"])
    head = [exp] if exp else []
    if not e.get("ev"):
        return [("", head)] if head else []
    names = ui["join"].join(ui["event"].format(n=n) for n in e["ev"])
    seen = "&".join(f"v{events[n]}" for n in e["ev"])
    gap = ["　" if ui["join"] == "・" else "  "] if exp else []
    return [(seen, head + gap + [ui["seen"].format(ev=names)]),
            (f"!({seen})", head + gap + [ui["unseen"].format(ev=names)])]


def _all_of(*conds: str) -> str:
    return "&".join(f"({c})" for c in conds if c)


def _modes(ui: dict, e: dict) -> list[dict]:
    """an entry with ``need`` as two: with its status, and what it takes while the save is not so"""
    if "need" not in e or e["kind"] == "P":
        return [e]
    known = "|".join(f"({e[k]})" for k in ("need", "done", "miss") if e.get(k))
    other = {k: v for k, v in e.items() if k not in ("done", "miss", "auto")}
    first = {"text": chr(ORANGE) + (e["need_line"]["text"] if "need_line" in e else ui["need_line"])}
    return [{**e, "show": _all_of(e.get("show", ""), known)},
            {**other, "show": _all_of(e.get("show", ""), f"!({known})"), "lines": [first, *e["lines"]]}]


def _entry(b: Builder, ui: dict, e: dict, doc: dict, numbers: dict[str, list[int]]) -> Entry:
    events = {int(k): v for k, v in doc["events"].items()}
    kind, colour = e["kind"], chr(EXP)
    title, lines = e.get("text", ""), []
    tok = b.font.tokens
    if kind == "P":
        lines = [(e["done"], chr(GREEN) + ui["done"])]
        if "dead" in e:
            lines.append((e["dead"]["if"], chr(RED) + e["dead"]["text"]))
        if e.get("miss"):
            lines.append((e["miss"], chr(RED) + ui["missed"]))
        if e.get("need"):
            lines.append((f"!({e['need']})", chr(ORANGE) + ui["need"]))
        for s in e["steps"]:
            todo = f"!({s['done']})" if s.get("done") else ""
            join = "&" if todo else ""
            if "count" in s:
                c, top = s["count"]
                lines += [(f"{todo}{join}c{c}>={n}", chr(GOLD) + s["text"].format(n=n)) for n in range(top, -1, -1)]
                continue
            here = "(" + "|".join(f"s{n:02X}" for i in s["stages"] for n in numbers[i]) + ")"
            lines.append((todo + join + here, chr(GOLD) + (ui["here"].format(text=s["here"]["text"]) if "here" in s
                                                           else ui["stage"])))
            lines.append((todo, chr(WHITE) + s["text"]))
        room = RIGHT - 20 - 8 - max(b.width(t) for _, t in lines)
    elif kind == "E":
        (line,) = e["lines"]
        for cond, part in _rewards(ui, e, events):
            lines += [(cond, r) for r in b.wrap(tok(line["text"]) + [colour + " ", *part], EVENT_W)]
        room = 0
    else:
        px = NOTE_W if not title else TEXT_W
        for ln in e.get("lines", []):
            lines += [(ln.get("if", ""), r) for r in b.wrap(tok(ln["text"]), px)]
        for cond, part in _rewards(ui, e, events):
            lines += [(cond, r) for r in b.wrap([colour + part[0], *part[1:]], EVENT_W)]
        status = max(b.width(ui[k]) for k in ("done", "can", "missed", "auto"))
        room = RIGHT - 8 if kind == "S" else RIGHT - b.title_x - status - 8
    if kind != "P" and (most := most_rows(lines) + bool(title)) > PAGE_LINES - (kind == "E"):
        raise ValueError(f"guide: {e['id']}: {most} rows, a page has {PAGE_LINES}")
    if title and b.width(title) > room:
        raise ValueError(f"guide: {e['id']}: title {title!r} is {b.width(title)} px, the row has {room}")
    return Entry(e, title, lines)


def _block(b: Builder, entries: list[Entry]) -> bytes:
    """u16 n, pad; n x {u16 show, done, miss, title; u8 kind, rows; u16 pad; rows x {u16 expr, text}}; pool"""
    head = 4 + sum(12 + 4 * len(e.lines) for e in entries)
    pool, home = bytearray(), {}

    def put(raw: bytes) -> int:
        if not raw:
            return 0
        if raw not in home:
            home[raw] = head + len(pool)
            pool.extend(raw)
        return home[raw]

    out = bytearray(struct.pack("<HH", len(entries), 0))
    for e in entries:
        cond = [put(compile_expr(e.src.get(k, ""))) for k in ("show", "done", "miss")]
        out += struct.pack("<4HBBH", *cond, put(b.encode(e.title)) if e.title else 0,
                           KIND[e.src["kind"]] | (0x80 if e.src.get("auto") else 0), len(e.lines), 0)
        for expr, text in e.lines:
            out += struct.pack("<HH", put(compile_expr(expr)), put(b.encode(text)))
    raw = bytes(out + pool)
    return raw + bytes(-len(raw) % 4)


def build(doc: dict, titles: dict[int, tuple], font, code: bytes, scene: bytes, icons: bytes = b"") -> tuple[bytes, dict]:
    """guide.bin and a report; ``titles``: stage number -> (code, title) of its chapter card, or
    (code, title, shorter title, ..): the first that fits is taken"""
    b = Builder(font)
    ui = _words(doc)
    tag = max(b.width(ui[k]) for k in UI if k.startswith("tag_")) + 3
    b.title_x = 8 + tag + 5
    numbers = {s["id"]: s["numbers"] for s in doc["stages"]}
    blocks = [[_entry(b, ui, m, doc, numbers) for e in part for m in _modes(ui, e)]
              for part in [doc["progress"], *(s["entries"] for s in doc["stages"])]]
    gap = "　" if ui["join"] == "・" else "  "
    count = b.width(ui["slash"]) + 2 * b.width("8")       # "2／5" at the right end, "10／12" for long blocks
    room = min(RIGHT - count - 6 - b.width(ui["search"]), RIGHT - count - 2 * b.width("8") - 4) - 8
    heads = {}
    for n in (n for s in doc["stages"] for n in s["numbers"]):
        card, *words = titles[n]
        heads[n] = next((h for h in (card + gap + w for w in words) if b.width(h) <= room), None)
        if heads[n] is None:
            raise ValueError(f"guide: stage title {titles[n]!r} is too wide: {b.width(card + gap + words[-1])} px of {room}")
    if b.width(ui["foot"]) > 240 or b.width(ui["none"]) > 236:
        raise ValueError("guide: foot / none text too wide")
    bar = (6 + b.width(ui["guide"]) + 6 + b.width(ui["stage"]) + b.width(ui["progress"]) + 18 + 6
           + max(b.width(ui[k]) for k in ("common", "route_a", "route_b", "route_3")) + 6 + b.width(ui["sp"]) + 6
           + max(b.width(ui["again"]), b.width(ui["first"])))
    if bar > 250:
        raise ValueError(f"guide: the top bar needs {bar} px of 250")

    # glyph numbers: the digits first (the code counts on it), then by use
    texts = [ui[k] for k in UI] + list(heads.values())
    texts += [t for part in blocks for e in part for t in (e.title, *(x for _, x in e.lines))]
    use = Counter(c for t in texts for c in t if ord(c) >= 16)
    rest = sorted((c for c in use if c not in "0123456789"), key=lambda c: (-use[c], c))
    order = list("0123456789") + rest
    b.order = {c: k for k, c in enumerate(order)}
    if len(order) > 0x800:
        raise ValueError(f"guide: {len(order)} glyphs")
    if isinstance(font, FaceFont) and (bad := [c for c in order if c not in font.MARKS and (ord(c) > 0xFF00 or "\u3000" <= c <= "\u9fff")]):
        raise ValueError(f"guide: full-width characters in the English text: {bad}")

    pool, at = bytearray(), {}

    def text(t: str) -> int:
        if t not in at:
            at[t] = len(pool)
            pool.extend(b.encode(t))
        return at[t]

    ui_at = [text(ui[k]) for k in UI]
    head_at = {n: text(h) for n, h in sorted(heads.items())}
    raw = [_block(b, part) for part in blocks]
    for size, what, data in ((L.GUIDE_PROGRESS_END - L.GUIDE_PROGRESS_RAM, "progress", raw[0]),
                             *((L.GUIDE_PROGRESS_RAM - L.GUIDE_STAGE_RAM, s["id"], d) for s, d in zip(doc["stages"], raw[1:]))):
        if len(data) > size:
            raise ValueError(f"guide: block {what} has {len(data)} bytes, its buffer {size}")

    out = bytearray(L.GUIDE_HEAD) + code
    out += bytes(-len(out) % 4)

    def put(data: bytes) -> int:
        here = len(out)
        out.extend(data + bytes(-len(data) % 4))
        return here

    index_at = put(bytes(128 * 8))
    ui_tab = put(struct.pack(f"<{len(UI)}H", *ui_at))
    text_at = put(bytes(pool))
    adv_at = put(bytes(b.glyph(c)[1] for c in order))
    cell_at = put(b"".join(b.glyph(c)[0] for c in order))
    fixed = len(out)
    if fixed > min(0x10000, L.GUIDE_SAVE_RAM - L.GUIDE_FILE_RAM):
        raise ValueError(f"guide: fixed part {fixed:#x} bytes")
    progress = put(raw[0])
    for s, data in zip(doc["stages"], raw[1:]):
        here = put(data)
        for n in s["numbers"]:
            struct.pack_into("<IHH", out, index_at + 8 * n, here, len(data), head_at[n])
    mask = bytearray(16)
    for bit in doc["events"].values():
        mask[bit >> 3] |= 1 << (bit & 7)
    struct.pack_into("<4sI8HII16s", out, 0, MAGIC, fixed, ui_tab, text_at, adv_at, cell_at, index_at, tag, b.title_x, 0,
                     progress, len(raw[0]), bytes(mask))
    if icons:
        struct.pack_into("<II", out, 4 * L.MAP_ICON_HEAD_WORD, put(icons), len(icons))
    struct.pack_into("<II", out, 4 * L.NUKE_HEAD_WORD, put(scene), len(scene))
    return bytes(out), {"bytes": len(out), "fixed": fixed, "glyphs": len(order), "entries": sum(map(len, blocks)),
                        "largest_stage_block": max(map(len, raw[1:])), "progress_block": len(raw[0]),
                        "chars": "".join(order)}


# ---------------------------------------------------------------- what the editions hand in
def stage_records(jp_arm9: bytes) -> dict[int, int]:
    """stage number -> record of the stage table (ROM_STRUCTURE.md, 0x0217555C)"""
    out: dict[int, int] = {}
    for r in range(RECORDS):
        out.setdefault(jp_arm9[TABLE + r * STRIDE], r)
    return out


def zh_titles(data_dir: Path, jp_arm9: bytes) -> dict[int, tuple[str, str]]:
    """the chapter cards' own words (placements/stage_titles.json)"""
    doc = json.loads((data_dir / "zh/placements/stage_titles.json").read_text(encoding="utf-8"))
    card: dict[tuple[int, str], str] = {}
    for e in doc["entries"]:
        if e["view"] == "chapter_card":
            for r in e["record_ids"]:
                card[r, e["domain"]] = e["zh"].replace("{01}", "　")
    return {n: (card[r, "stage_title_prefix"], card[r, "stage_title_stream"]) for n, r in stage_records(jp_arm9).items()
            if (r, "stage_title_prefix") in card}


def carried_code(data_dir: Path = DATA) -> tuple[bytes, bytes]:
    """what build_cave.py compiled for the file: the page code, the GP02's fire scene"""
    spec = json.loads((data_dir / CODE).read_text(encoding="utf-8"))
    return bytes.fromhex(spec["page_hex"]), bytes.fromhex(spec["nuke_hex"])


def _icons(data_dir: Path, jp_arm9: bytes) -> bytes:
    bank = (data_dir / "patches/map_icons.bin").read_bytes()
    map_icons.validate(bank, jp_arm9)
    return bank


def build_zh(data_dir: Path, jp_arm9: bytes) -> tuple[bytes, dict]:
    doc = json.loads((data_dir / SOURCE).read_text(encoding="utf-8"))
    return build(doc, zh_titles(data_dir, jp_arm9), HanFont(data_dir), *carried_code(data_dir),
                 _icons(data_dir, jp_arm9))


def english_doc(data_dir: Path = DATA) -> dict:
    """data/zh/guide.json with the English words of data/en/guide.json; stops on a missing or stale line"""
    from . import zh_hant as Z      # its walk / locate name a string of a data/zh document

    doc = json.loads((data_dir / SOURCE).read_text(encoding="utf-8"))
    rows = {e["key"]: e for e in json.loads((data_dir / SOURCE_EN).read_text(encoding="utf-8"))["entries"]}
    strings = dict(Z.walk(doc))
    for key in set(rows) - set(strings):        # lines without Chinese characters: the fork's walk leaves them out
        node, at = Z.locate(doc, key)
        strings[key] = node[at]
    for key, text in strings.items():
        row = rows.get(key)
        if row is None or row["zh_hans_sha256"] != Z.sha(text):
            raise ValueError(f"guide: English {'missing' if row is None else 'stale'}: {key} {text!r}")
    for key, row in rows.items():
        node, at = Z.locate(doc, key)
        node[at] = row["text"]
    return doc


def en_titles(data_dir: Path, jp_arm9: bytes) -> dict[int, tuple]:
    """the chapter cards' English (data/en/labels.json, by pointer site), with its shorter candidates"""
    words = {}
    for e in json.loads((data_dir / "en/labels.json").read_text(encoding="utf-8"))["entries"]:
        for site in e["sites"]:
            words[int(site, 16)] = e.get("site_text", {}).get(site, e["text"])
    return {n: (words[at + CARD[0]][0], *words[at + CARD[1]]) for n, r in stage_records(jp_arm9).items()
            if (at := TABLE + r * STRIDE) + CARD[0] in words}


def build_en(data_dir: Path, jp_arm9: bytes, face) -> tuple[bytes, dict]:
    return build(english_doc(data_dir), en_titles(data_dir, jp_arm9), FaceFont(face), *carried_code(data_dir),
                 _icons(data_dir, jp_arm9))

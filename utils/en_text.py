"""English text on the NDS: proportional letters in multi-letter 12x12 cells, and reflow.

The English edition draws Latin text from the 12x12 atlas. One cell holds 1..3 letters (ink
<= 12px), and the per-code advance patch (`build/en/build_rom.py`) moves the pen by the cell's
real width, so a line is set proportionally. docs/EN.md has the method; this module is the
shared part: the face, the cell split and the page layout.

Variant A (owner 2026-12-12): MuzaiPixel 12px advance; the shadow column is the letter gap;
space 3px.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .font_atlas import shadowed_cell

ROW_PX = 216                    # message body: 27 tiles; JP sets 18 x 12px
ROW_CODES = 32                  # TextWork.codes[0x21] holds 33; MsgWin row clamp raised to 32
PLATE_PX, PLATE_CODES = 80, 10  # speaker plate: 10 tiles, Text_SetString(.., 0xA)
SPACE_PX = 3
MAX_LETTERS = 3                 # letters per cell


class Face:
    def __init__(self, ttf: Path | str):
        self.font = ImageFont.truetype(str(ttf), 12, layout_engine=ImageFont.Layout.BASIC)
        self.allowed: frozenset[str] | None = None   # two-byte multi-letter cells the inventory may use
        self.one_byte: frozenset[str] = frozenset()   # cells drawn at one-byte codes (font1 only)
        self.only: frozenset[str] | None = None      # once codes are assigned: the cells that have one
        # (allowed, one-byte cells, only) -> cell bytes, and the covers found, under those three sets
        self.covers: dict[tuple, tuple[dict[str, int], dict[str, tuple[str, ...]]]] = {}

    def _raster(self, ch: str):
        im = Image.new("1", (16, 16), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        d.text((3, 0), ch, font=self.font, fill=1)   # room for a negative left bearing (, ;)
        return [[im.getpixel((x, y)) for x in range(16)] for y in range(12)]

    @lru_cache(maxsize=None)
    def overhang(self, ch: str) -> int:
        """columns of ink left of the pen (MuzaiPixel's comma tail): drawn, and paid in advance"""
        cols = [x for row in [self._raster(ch)] for r in row for x, v in enumerate(r) if v]
        return max(0, 3 - min(cols)) if cols else 0

    @lru_cache(maxsize=None)
    def ink(self, ch: str) -> tuple[tuple[int, ...], ...]:
        g = self._raster(ch)
        shift = 3 - self.overhang(ch)
        return tuple(tuple(r[x + shift] if x + shift < 16 else 0 for x in range(16)) for r in g)

    @lru_cache(maxsize=None)
    def adv(self, ch: str) -> int:
        if ch == " ":
            return SPACE_PX
        return int(self.font.getlength(ch)) + self.overhang(ch)

    def has(self, ch: str) -> bool:
        return ch == " " or self.font.getmask(ch).getbbox() is not None

    @lru_cache(maxsize=None)
    def width(self, s: str) -> int:
        return sum(self.adv(c) for c in s)

    @lru_cache(maxsize=None)
    def tail(self, ch: str) -> int:
        """columns drawn past the advance, the shadow included: the em dash inks its whole advance"""
        ink = max((x + 1 for r in self.ink(ch) for x, v in enumerate(r) if v), default=-1)
        return max(0, ink + 1 - self.adv(ch))

    def fits_cell(self, s: str) -> bool:
        return self.width(s) <= 12

    def cell_bytes(self, s: str) -> bytes:
        """the 36-byte 2bpp atlas cell: stroke 1, right/down shadow 2 (the JP grammar)"""
        rows = [["."] * 12 for _ in range(12)]
        x0 = 0
        for ch in s:
            g = self.ink(ch)
            for y in range(12):
                for x in range(16):
                    if g[y][x] and x0 + x < 12:
                        rows[y][x0 + x] = "#"
            x0 += self.adv(ch)
        return shadowed_cell(["".join(r) for r in rows])


class Macro(str):
    """a dictionary macro inside an encoded row: one F-ref code (2 bytes) that the game
    expands into the macro's own cells"""


class Macros:
    """English dictionary macros, matched at word starts: text -> entry index"""

    def __init__(self, face: "Face", index: dict[str, int]):
        self.index = dict(index)
        self.codes = {m: len(cells_of(face, m)) for m in index}
        self.by_word: dict[str, list[str]] = {}
        for m in sorted(index, key=len, reverse=True):
            self.by_word.setdefault(m.split(" ", 1)[0], []).append(m)

    def at(self, s: str, i: int) -> list[str]:
        if i and s[i - 1] != " ":
            return []
        j = s.find(" ", i)
        return [m for m in self.by_word.get(s[i:] if j < 0 else s[i:j], ()) if s.startswith(m, i)]


def _cell_bytes(face: Face, c: str, one: frozenset[str]) -> int:
    """bytes the cell c costs; 0: not in the inventory; -1: too wide, as is any longer cell"""
    if len(c) > 1 and not face.fits_cell(c):
        return -1
    if len(c) > 1 and c not in one and face.allowed is not None and c not in face.allowed:
        return 0
    if face.only is not None and c not in face.only:
        return 0
    return 1 if c in one else 2


def units_of(face: Face, s: str, one_byte: bool = True, macros: Macros | None = None) -> list[str]:
    """the cheapest cells covering s: fewest bytes, then fewest codes. A cell is 1..3 letters
    and <= 12px. A multi-letter cell must be allowed (face.allowed) or a one-byte cell
    (face.one_byte, 1 byte instead of 2). one_byte=False: font0 text (names), which draws
    one-byte codes from renderB and so may only use two-byte cells. With macros, a Macro
    unit (2 bytes, its own cells' codes) may cover a phrase that starts at a word start."""
    one = face.one_byte if one_byte else frozenset()
    costs, covers = face.covers.setdefault((face.allowed, one, face.only), ({}, {}))
    if macros is None and s in covers:
        return list(covers[s])
    n = len(s)
    inf = (10 ** 9, 0)
    best = [(0, 0)] + [inf] * n
    back: list[tuple[int, bool]] = [(0, False)] * (n + 1)
    for i in range(n):
        if best[i] == inf:
            continue
        spent, codes = best[i]
        for k in range(1, MAX_LETTERS + 1):
            if i + k > n:
                break
            c = s[i:i + k]
            size = costs.get(c)
            if size is None:
                size = costs[c] = _cell_bytes(face, c, one)
            if size < 0:
                break
            if not size:
                continue
            cost = (spent + size, codes + 1)
            if cost < best[i + k]:
                best[i + k], back[i + k] = cost, (k, False)
        if macros is not None:
            for m in macros.at(s, i):
                cost = (spent + 2, codes + macros.codes[m])
                if cost < best[i + len(m)]:
                    best[i + len(m)], back[i + len(m)] = cost, (len(m), True)
    if best[n] == inf:
        raise ValueError(f"no cells cover {s!r}")
    out, j = [], n
    while j:
        k, is_macro = back[j]
        out.append(Macro(s[j - k:j]) if is_macro else s[j - k:j])
        j -= k
    out.reverse()
    if macros is None:
        covers[s] = tuple(out)
    return out


def _all_single(face: Face, s: str, one_byte: bool) -> bool:
    """every letter of s has a cell of its own, so some cover of s exists"""
    one = face.one_byte if one_byte else frozenset()
    return all(_cell_bytes(face, c, one) > 0 for c in set(s))


def cells_of(face: Face, s: str, one_byte: bool = True) -> list[str]:
    """units_of without macros: the cells a string is drawn with"""
    return units_of(face, s, one_byte)


def codes_of(units: list[str], macros: Macros | None) -> int:
    return sum(macros.codes[u] if isinstance(u, Macro) else 1 for u in units)


# ---------------------------------------------------------------- reflow
_FOLD = (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("…", "..."), ("–", "-"),
         (" ", " "), ("！", "!"), ("？", "?"))


def normalize(s: str) -> str:
    """one paragraph: the source's line breaks only mirror the Japanese, English is refilled"""
    s = s.replace("\\n", " ").replace("\n", " ")
    s = s.replace("{01}", " ")      # the JP full-width blank (after ！, quote indents): a space
    for a, b in _FOLD:
        s = s.replace(a, b)
    return " ".join(s.split())


def atoms(s: str) -> list[tuple[str, str]]:
    """(text, joiner-before) units a line may break between: spaces, and after an em dash"""
    out = []
    for w in s.split(" "):
        parts = w.split("—")
        for k, p in enumerate(parts):
            piece = p + ("—" if k < len(parts) - 1 else "")
            if piece:
                out.append((piece, " " if (k == 0 and out) else ""))
    return out


def _join(at) -> str:
    return "".join((j if i else "") + t for i, (t, j) in enumerate(at))


def line_ok(face: Face, s: str, px: int = ROW_PX, codes: int = ROW_CODES, one_byte: bool = True,
            wide: tuple[str, int, int] | None = None) -> bool:
    """wide = (token, px, codes): each token in s is drawn as a run of that width and code count
    (a bark's weapon-name insert); a cell may not join across it, so it costs one code more"""
    if wide and wide[0] in s:
        n, r = s.count(wide[0]), s.replace(wide[0], "")
        return (face.width(r) + n * wide[1] + face.tail(s[-1]) <= px
                and (len(cells_of(face, r, one_byte)) if r else 0) + n * (wide[2] + 1) <= codes)
    if s and face.width(s) + face.tail(s[-1]) > px:
        return False
    if len(s) <= codes and _all_single(face, s, one_byte):
        return True                 # a cell holds at least one letter: never more cells than letters
    return len(cells_of(face, s, one_byte)) <= codes


def break_penalty(word: str) -> int:
    w = word.rstrip('"\')')
    if w.endswith("...") or w[-1:] in ".!?":
        return 0
    if w[-1:] in ",;:—":
        return 10
    return 30


def _width(face: Face, s: str, wide) -> int:
    if wide and wide[0] in s:
        return face.width(s.replace(wide[0], "")) + s.count(wide[0]) * wide[1]
    return face.width(s)


def paginate(face: Face, text: str, wide: tuple[str, int, int] | None = None) -> list[list[str]]:
    """pages of 1..2 lines. Fewest pages first; then page breaks at sentence ends, then clause
    ends; pages filled; no scrap of a last page or of a second line. Each page fills line 1,
    then wraps."""
    at = atoms(text)
    n = len(at)
    if n == 0:
        return [[""]]

    @lru_cache(maxsize=None)
    def first_row(i: int) -> int:
        """atoms the greedy first row takes from atom i on, for every page that starts there"""
        k = 1
        while i + k < n and line_ok(face, _join(at[i:i + k + 1]), wide=wide):
            k += 1
        return k

    @lru_cache(maxsize=None)
    def page(i: int, j: int):
        seg = at[i:j]
        whole = _join(seg)
        if line_ok(face, whole, wide=wide):
            return (whole,)
        k = first_row(i)         # < len(seg): the whole run does not fit
        l1, l2 = _join(seg[:k]), _join(seg[k:])
        if not line_ok(face, l1, wide=wide) or not line_ok(face, l2, wide=wide):
            return None
        return (l1, l2)

    @lru_cache(maxsize=None)
    def best(i: int):
        if i == n:
            return (0, ())
        cand = None
        for j in range(i + 1, n + 1):
            p = page(i, j)
            if p is None:          # a longer run never fits again
                break
            cost = 1000
            if len(p) == 2 and _width(face, p[1], wide) < ROW_PX // 5:
                cost += 20
            used = sum(_width(face, ln, wide) for ln in p)
            if j != n:
                cost += break_penalty(at[j - 1][0]) + round(40 * (1 - used / (2 * ROW_PX)))
            elif i != 0 and used < ROW_PX // 2:
                cost += round(40 * (1 - used / (ROW_PX // 2)))
            rest = best(j)
            if rest is None:
                continue
            if cand is None or cost + rest[0] < cand[0]:
                cand = (cost + rest[0], (p,) + rest[1])
        return cand

    res = best(0)
    if res is None:
        raise ValueError(f"a word does not fit a row: {text!r}")
    return [list(p) for p in res[1]]


# Talk_DrawBlock rows: one sprite row each. The JP sizes a row by codes (18 x 12 px, utils/talk_blocks.py);
# the English ROM sizes it by pixels (build/en/talk_block.py), so a row is <= 216 px and <= 32 codes
# (TextWork.codes[0x21])
TALK_PX, TALK_CODES = 216, ROW_CODES


def talk_rows(face: Face, text: str, max_rows: int) -> list[str]:
    """a narration (talk) block: one block of at most max_rows rows (the JP row count: the script
    places the block for it), each <= TALK_PX / TALK_CODES. Fewest rows, then the most even ones."""
    at = atoms(text)
    n = len(at)
    if n == 0:
        return [""]

    @lru_cache(maxsize=None)
    def best(i: int, left: int):
        if i == n:
            return (0, 0, ())
        if left == 0:
            return None
        cand = None
        for j in range(i + 1, n + 1):
            row = _join(at[i:j])
            if not line_ok(face, row, TALK_PX, TALK_CODES):
                break
            rest = best(j, left - 1)
            if rest is None:
                continue
            slack = (TALK_PX - face.width(row)) ** 2
            c = (rest[0] + 1, rest[1] + slack, (row,) + rest[2])
            if cand is None or c[:2] < cand[:2]:
                cand = c
        return cand

    res = best(0, max_rows)
    if res is None:
        need = len(wrap(face, text, TALK_PX))
        raise ValueError(f"narration needs {need} rows of {TALK_PX} px / {TALK_CODES} codes, "
                         f"the JP block has {max_rows}: {text!r}")
    return list(res[2])


CREDIT_GAP = " " * 4            # 12 px between the two names of a row


def credit_rows(face: Face, text: str, n_rows: int) -> list[str]:
    """a staff credits block: its own rows, a blank one "". The source pads a row with {01} to fill
    the Japanese columns; the game centres a row by its pixels, so the pads at its ends go and the
    run between two names becomes CREDIT_GAP (two pads are a space where a longer run parts names)."""
    out = []
    for raw in text.replace("\\n", "\n").split("\n"):
        r = raw.replace("{01}", "\x01").strip("\x01 ")
        parts = re.split("\x01{3,}" if "\x01" * 3 in r else "\x01{2,}", r)
        row = CREDIT_GAP.join(normalize(p.replace("\x01", " ")) for p in parts)
        if not line_ok(face, row, TALK_PX, TALK_CODES):
            raise ValueError(f"credits row over {TALK_PX} px / {TALK_CODES} codes: {row!r}")
        out.append(row)
    if len(out) != n_rows:
        raise ValueError(f"credits block of {len(out)} rows, the JP has {n_rows}: {text!r}")
    return out


def is_choice(raw: bytes) -> bool:
    """a JP choice block: every segment is wrapped in 0x0C..0x0D, and there are at least two"""
    segs = [x for x in raw[1:].split(b"\0") if x]
    return len(segs) >= 2 and all(x[0] == 0x0C and x[-1] == 0x0D for x in segs)


def choice_options(text: str) -> list[str]:
    return [normalize(x).strip("'\"") for x in text.replace("\\n", "\n").split("\n") if x.strip()]


# ---------------------------------------------------------------- speaker plate
# Applied one at a time, in order, only until the name fits the plate (80px, 10 codes).
# A corpus entry's "short" overrides them.
PLATE_RULES = (
    (" (Drug Withdrawal)", ""), (" (ZERO System)", " (ZERO)"), (" (Hyper Mode)", " (Hyper)"),
    (" (Meikyo Shisui)", " (Meikyo)"), ("Public Corporation ", ""), (" Corps", ""),
    (" Faction", ""), (" Army", ""), (" Fleet", ""), (" Empire", ""), ("Vice Foreign Minister", "Vice Minister"),
    ("Lieutenant General", "Lt. Gen."), ("Federation", "Fed."), ("Senior", "Sr."),
    ("Government", "Gov't"), ("Military", "Mil."), ("Seasoned", "Vet."), ("Enhanced", "Enh."),
    (" System", ""), ("Veteran Soldier", "Veteran"), ("Specials Soldier", "Specials"),
    ("Marine Officer", "Marine"), ("Crack Soldier", "Ace"), ("Official", "Off."),
    ("Ghingham ", ""), (" Forces", ""), ("Vice Minister", "Vice Min."),
    ("Enh. Soldier", "Enhanced"), ("Vet. Soldier", "Veteran"), ("Officer", "Off."),
    ("Enhanced", "Enh."), ("Heero Yuy", "Heero"), (" (Resonance)", " (Res.)"), (" (Crying)", " (Cry)"),
    ("Vet. Off.", "Veteran"), ("Newtype", "NT"), ("Guardsman", "Guard"),
)


# unit / weapon names: renderB surfaces sized for 8 px codes (TEXT_SYSTEM.md section 6);
# unit 13 codes / 104 px, weapon 12 codes / 96 px (the pre-battle current-weapon row)
UNIT_PX, UNIT_CODES = 104, 13
WEAPON_PX, WEAPON_CODES = 96, 12
UNIT_RULES = (
    ("/Phase Shift Down", " (PS Down)"), (" (Moonlight Butterfly)", " (Moonlight)"),
    ("/Moonlight Butterfly", " (Moonlight)"), ("Mass Production Type ", "Mass Prod. "),
    (" Mass Production Type", " Mass Prod."), ("Mass Production Type", "Mass Prod."),
    (" Late Production Type", " Late Type"), ("High Mobility Type", "Hi-Mobility"),
    ("/Type 1 Armament", " Arm. 1"), ("/Type 2 Armament", " Arm. 2"),
    ("/Satellite Cannon", " (SC)"), ("Full Armor ", "FA "), ("(Half-Destroyed)", "(Damaged)"),
    ("'s Unit", ""), ("Crossbone Gundam", "Crossbone"), ("Production Type", "Prod."),
    ("Mass Prod.", "MP"), (" (PS Down)", " (PSD)"), ("Wing Gundam Zero", "Wing Zero"),
)
WEAPON_RULES = (
    ("Mega Particle Cannon", "Mega Cannon"), ("Hyper Velocity", "HV"),
    ("Secondary ", "Sub "), ("2-Barrel", "Twin"), ("3-Tube Guided Missiles", "3-Tube Missiles"),
    ("Single-Barrel", "1-Barrel"), ("Particle Accelerator", "Particle"),
    ("Heavy Assault Machine Gun", "Heavy Assault MG"), ("Super-Large", "Huge"),
    (" with Bayonet", " + Bayonet"), ("Prototype", "Proto"), ("Destruction", "Destroy"),
    ("Launcher", "Lchr."), ("Large ", "Big "), ("Anti-Air", "AA"), ("Variable", "Var."),
    ("Diffuse", "Diff."), ("Shield", "Shld."), ("Wired", "Wire"), ("Muramasa ", ""),
    ("Bakunetsu! ", ""), ("Rolling Twin", "Rolling"), ("3-Tube Missiles", "Missiles"),
    ("Machine Gun", "MG"), ("3-Barrel", "Triple"), ("1-Barrel ", ""), ("Focused", "Focus"),
)


def name_span(face: Face, s: str) -> tuple[int, int]:
    """(px, codes) of a font0 name: every renderB surface is opaque and the trampoline draws
    a 12 px cell from the pen, so the last cell reaches its pen x + 12"""
    cells = cells_of(face, s, one_byte=False)
    return sum(face.width(c) for c in cells[:-1]) + 12, len(cells)


def name_fits(face: Face, s: str, px: int, codes: int) -> bool:
    w, n = name_span(face, s)
    return w <= px and n <= codes


# Short forms for names too wide for their field, after the usual Gundam shorthand: "Mega Cannon"
# for mega particle cannon, MP for mass production, FA for full armor, MG for machine gun,
# Twin for 連装, PS Down for Phase Shift Down, the official kit names where Bandai has one
# (Muramasa Blaster).  Checked before the rules.
NAME_SHORT = {
    "Aegis Gundam/Phase Shift Down": "Aegis (PS Down)",
    "Aile Strike/Phase Shift Down": "Aile Strike (PS Down)",
    "Strike Rouge/Phase Shift Down": "Rouge (PS Down)",
    "Gundam X/Satellite Cannon": "Gundam X (Satellite)",
    "High Mobility Type Gelgoog": "High Mobility Gelgoog",
    "Xeku Eins/Type 1 Armament": "Xeku Eins (Type 1)",
    "Xeku Eins/Type 2 Armament": "Xeku Eins (Type 2)",
    "Mass Production Type Bawoo": "Bawoo MP Type",
    "Qubeley Mass Production Type": "Qubeley MP Type",
    "F91 Mass Production Type": "F91 MP Type",
    "Musai Late Production Type": "Musai (Late Type)",
    "Beam Rifle with Bayonet": "Bayonet Beam Rifle",
    "Wired Mega Arm Cannon": "Wired Arm Cannon",
    "Secondary Mega Particle Cannon": "Sub Mega Cannon",
    "2-Barrel Mega Particle Cannon": "Twin Mega Cannon",
    "Beam Muramasa Blaster": "Muramasa Blaster",
    "Destruction Manipulator": "Crusher Manipulator",
    "Large Missile Launcher": "Lg. Missile Launcher",
    "Sniper Beam Launcher": "Sniper Launcher",
    "Dual Hyper Velocity Shield Cannon": "Twin HV Shield Gun",
    "3-Barrel Beam Cannon": "Triple Beam Cannon",
}


def fit_name(face: Face, name: str, rules, px: int, codes: int) -> str:
    """the name, its NAME_SHORT form, or rules applied in order until it fits; may still not fit"""
    if not name_fits(face, name, px, codes) and name in NAME_SHORT:
        return NAME_SHORT[name]
    s = name
    for a, b in rules:
        if name_fits(face, s, px, codes):
            break
        s = s.replace(a, b)
    return s


# ID-command names: every surface truncates the stored line at runtime by code count, on a JP
# field of 8 px a code (docs/TEXT_SYSTEM.md, ID-command names; decomp call sites):
#   pre-battle current ID (bfx_H)            8 codes, field 64 px
#   配属, map detail lower, BackStage, pilot  9 codes; a line of more than 9 codes gets the ～ tile
#     page, unit list (mui_C/H, bs_D/H)       64 px after the text start, over the 9th code
#   map unit detail upper (mui_A)            14 codes; over 14, ～ 104 px after the start
#   map ID menu (rest_B)                     15 codes, field 120 px
# The trampoline draws a code's whole 12 px cell from its pen, so a field of F px holds codes
# whose last pen is <= F - 12; under a ～ the codes drawn must end by the tile.
ID_SURFACES = (8, 9, 14, 15)
ID_CODES = ID_SURFACES[-1]
ID_WORD_CUT = {8: 6}            # word-gap bonus per surface (default 3): the battle row has no ～


def id_step_ok(k: int, end: bool, px: int, w: int) -> bool:
    """placing code number k (1-based) of width w at pen px; end: it is the last code"""
    if k <= 8 and (end or k == 8) and px > 52:
        return False
    if k == 9 and (px > 60 if end else px + w > 64):
        return False
    if 10 <= k <= 13 and end and px > 100:
        return False
    if k == 14 and (px > 100 if end else px + w > 104):
        return False
    return not (k == 15 and px > 108)


def id_ok(widths: list[int]) -> bool:
    px = 0
    for k, w in enumerate(widths, 1):
        if k > ID_CODES or not id_step_ok(k, k == len(widths), px, w):
            return False
        px += w
    return True


def all_cells(face: Face, s: str) -> frozenset[str]:
    """every run of s that fits a cell"""
    return frozenset(c for L in (1, 2, 3) for i in range(len(s) - L + 1) if face.fits_cell(c := s[i:i + L]))


def id_name_cells(face: Face, s: str, cells) -> list[str]:
    """the cells of an ID name's stored prefix (at most ID_CODES codes), every surface within
    id_step_ok, chosen to show the most characters on each surface (a cut at a word gap counts
    3 more; on the 8-code battle row, which cuts without a ～ tile, 6 more, so a line there
    rather stops after a whole word unless that costs more than a few letters)"""
    import functools
    n = len(s)
    lens = sorted({len(c) for c in cells})

    def gain(pos: int, N: int) -> int:
        gap = pos == n or s[pos - 1] in " ,.!?…" or s[pos] == " "
        return pos + (ID_WORD_CUT.get(N, 3) if gap else 0)

    @functools.lru_cache(maxsize=None)
    def best(pos: int, k: int, px: int):
        if pos == n:
            return sum(gain(n, N) for N in ID_SURFACES if N > k), ()
        if k == ID_CODES:
            return 0, ()
        top = None
        for L in lens:
            c = s[pos:pos + L]
            if len(c) < L or c not in cells:
                continue
            w = face.width(c)
            if not id_step_ok(k + 1, pos + L == n, px, w):
                continue
            sc, rest = best(pos + L, k + 1, px + w)
            if k + 1 in ID_SURFACES:
                sc += gain(pos + L, k + 1)
            if top is None or sc > top[0]:
                top = (sc, (c,) + rest)
        return top if top is not None else (-10**9, ())

    sc, path = best(0, 0, 0)
    if sc < 0 or not path:
        raise ValueError(f"no ID-name cells for {s!r}")
    return list(path)


def id_shown(face: Face, cells: list[str]) -> dict[int, str]:
    """what each surface shows (before its ～); raises if the cells break id_step_ok"""
    if not id_ok([face.width(c) for c in cells]):
        raise ValueError(f"{''.join(cells)!r} overruns an ID surface")
    return {N: "".join(cells[:N]) for N in ID_SURFACES}


# ID-command summaries (IDCmdTable +8): the ID list column, 8 renderB codes / 64 px, clipped by
# the selection bracket (docs/TEXT_SYSTEM.md).  The rules shorten in order until a summary fits;
# SUMMARY_SHORT gives the rest.  Seals read "No X", Negate Sp. Def. "Pierce", Perfect Evasion
# "Dodge" (the map-menu detail says it in full).
SUMMARY_PX, SUMMARY_CODES = 64, 8
SUMMARY_RULES = (
    (" Up", "↑"), (" Down", "↓"), (" ↑", "↑"), (" ↓", "↓"), (" & ", "&"), (" + ", "+"),
    ("Greatly↑", "↑↑"), ("Command Range ", "Cmd "), ("Accuracy", "Acc"), ("Evasion", "Eva"),
    ("Combat Power", "Power"), ("Full Recovery", "Full Heal"), ("Recovery", "Heal"),
    ("Scatter Seal", "No Scat."), ("Negate Sp. Def.", "Pierce"), ("Negate Armor", "No Armor"),
    ("Army ", "All "), ("Reaction", "React"), ("Defense", "Def"), ("Offense", "Off"),
    ("Critical", "Crit"), ("First Strike", "1st Strike"), ("Damage Reduction", "Dmg Cut"),
    ("Desperate Attack", "Desperate"), ("Capture Rate", "Capture"), ("ID Seal", "No ID"),
    ("Power", "Pow"), ("Full Heal", "Heal"), ("1st Strike", "1st"), ("Armor", "Arm"),
    ("No Scat.", "No Sct."),
)
SUMMARY_SHORT = {
    "Accuracy ↑ + Action Seal": "Acc↑+No Act",
    "Accuracy ↑ + Negate Sp. Def.": "Acc↑+Pierce",
    "Critical + Hold Back": "Crit+Mercy",
    "Critical + Negate Sp. Def.": "Crit+Pierce",
    "Critical + Perfect Evasion": "Crit+Dodge",
    "Destroy + Scatter Seal": "Kill+No Scat.",
    "Flay's Protection": "Flay's Guard",
    "Forced Scatter": "Force Scat.",
    "ID Seal + Combat Power ↑": "No ID+Pow↑",
    "ID Seal + Perfect Evasion": "No ID+Dodge",
    "Microwave Reception": "Microwave In",
    "Moonlight Butterfly Activation": "M.Butterfly",
    "Movement & ID Seal": "No Move/ID",
    "Negate Defenses + Perfect Evasion": "No Def+Dodge",
    "Negate Sp. Def. + Critical": "Pierce+Crit",
    "Negate Special Defense": "Pierce",
    "No Effect Description": "No Effect",
    "Offense ↑ + Negate Sp. Def.": "Off↑+Pierce",
    "Offense ↑ + Perfect Evasion": "Off↑+Dodge",
    "Personality Shift: Glasses": "Glasses Mode",
    "Personality Shift: Saint": "Saint Mode",
    "Power Up + Destroy": "Pow↑+Kill",
    "Power ↑ & Scatter Seal": "Pow↑&No Sct.",
    "Power ↑ & Negate Sp. Def.": "Pow↑&Pierce",
    "Power ↑ + Scatter Seal": "Pow↑+No Sct.",
    "Power ↑ + Movement Seal": "Pow↑+Bind",
    "Power ↑ + Negate Defenses": "Pow↑+No Def",
    "Power ↑ + Negate Sp. Def.": "Pow↑+Pierce",
    "Power ↑ + Perfect Evasion": "Pow↑+Dodge",
    "SEED Activation": "SEED Mode",
    "Satellite Deployment": "Sat. Deploy",
    "Scatter & Movement Seal": "No Scat/Move",
    "Scatter/ID/Action Seal": "Triple Seal",
    "State of Meikyo Shisui": "Meikyo Shisui",
}


SUMMARY_ALWAYS = (("Army ", "All "), ("ID Seal", "No ID"))     # one word for one thing


def summary_name(face: Face, s: str) -> str:
    if not name_fits(face, s, SUMMARY_PX, SUMMARY_CODES) and s in SUMMARY_SHORT:
        return SUMMARY_SHORT[s]
    for a, b in SUMMARY_ALWAYS:
        s = s.replace(a, b)
    return fit_name(face, s, SUMMARY_RULES, SUMMARY_PX, SUMMARY_CODES)


# ID-command map-menu details (DETAIL_OFFTAB[didx], font1): IDCmdMenu_DrawRows draws up to three
# lines at x=8 in a 27-tile window (208 px); Text_SetString(n=0) parses a line into
# TextWork.codes[0x21] unchecked, so a line keeps to 32 codes.  The first line is the
# "Use / Target" head; the effect wraps into the other two, without "(Effect) " when it must.
DETAIL_PX, DETAIL_CODES, DETAIL_LINES = 208, 32, 3
DETAIL_SHORT = {      # effects that need more than two lines even without "(Effect) "
    144: "(Effect) Melee greatly up; can't evade enemy attacks; not destroyed until the battle ends",
    162: "(Effect) Attack & Accuracy up, seals enemy Scatter, always destroys targets at 30% HP or less",
    165: "(Effect) Indirect attacks seal enemy Scatter; seals the Movement of opponents hit for 1 turn",
    192: "(Effect) All attacks Critical; seals the ID of opponents hit for 1 turn; always evades",
    193: "(Effect) Attack up; seals the ID of opponents hit for 1 turn; always evades; strikes first",
    194: "(Effect) Attack greatly up; seals the ID of opponents hit; strikes first; always evades",
    204: "(Effect) Attack greatly up; negates enemy Special Defense; always evades enemy attacks",
    209: "(Effect) Attack +20%, negates enemy Armor; indirect attacks seal enemy Scatter",
    215: "(Effect) Attack greatly up; always evades; negates enemy Special Defense and Armor",
    248: "(Effect) Accuracy & Attack +40%; always evades; negates enemy Special Defense",
}


def wrap(face: Face, text: str, px: int) -> list[str]:
    rows = [""]
    for w in text.split(" "):
        cand = (rows[-1] + " " + w).strip()
        if face.width(cand) <= px or not rows[-1]:
            rows[-1] = cand
        else:
            rows.append(w)
    return rows


def detail_rows(face: Face, didx: int, text: str) -> list[str]:
    """the lines of a detail; raises when they do not fit"""
    head, _, body = text.replace("\\n", "\n").partition("\n")
    head = normalize(head)
    body = " ".join(normalize(DETAIL_SHORT.get(didx, body)).split())
    for b in (body, body.replace("(Effect) ", "", 1)):
        rows = [head] + (wrap(face, b, DETAIL_PX) if b else [])
        if len(rows) == 3:          # two effect lines: the even split
            w = b.split(" ")
            cuts = [(max(face.width(" ".join(w[:i])), face.width(" ".join(w[i:]))), i)
                    for i in range(1, len(w))]
            _, i = min(c for c in cuts if c[0] <= DETAIL_PX) if any(c[0] <= DETAIL_PX for c in cuts) else (0, 0)
            if i:
                rows = [head, " ".join(w[:i]), " ".join(w[i:])]
        if len(rows) <= DETAIL_LINES and all(face.width(r) <= DETAIL_PX for r in rows):
            return rows
    raise ValueError(f"didx {didx}: {text!r} does not fit {DETAIL_LINES} x {DETAIL_PX} px")


def plate_fits(face: Face, s: str) -> bool:
    return name_fits(face, s, PLATE_PX, PLATE_CODES)


def plate_name(face: Face, name: str) -> str:
    return fit_name(face, name, PLATE_RULES, PLATE_PX, PLATE_CODES)


# ---------------------------------------------------------------- UI labels
# A label may hold "{01}" (the JP blank code: 12 px in font1, 8 px in font0), "{-}" (a cell
# break: the text either side is cut into cells apart, to set a word in an exact code count) and "{PAD:n}"
# (blanks and 3 px space cells up to pen x n, rounded up to the space step), for the readers
# that wrap a text sprite at a fixed pixel or draw digits over a gap (docs/EN.md, UI labels).
BLANK = None                    # the 0x01 code in a label's units


def _label_parts(s: str):
    i = 0
    while i < len(s):
        j = s.find("{", i)
        if j < 0:
            yield ("text", s[i:]); return
        if j > i:
            yield ("text", s[i:j])
        k = s.index("}", j)
        tag = s[j + 1:k]
        if tag == "01":
            yield ("blank", 0)
        elif tag == "-":
            pass                # a cell break: the text either side is cut into cells apart
        elif tag.startswith("PAD:"):
            yield ("pad", int(tag[4:]))
        else:
            raise ValueError(f"label {s!r}: unknown tag {{{tag}}}")
        i = k + 1


def label_segments(s: str) -> list[str]:
    """the text runs of a label (what the cell inventory must cover)"""
    return [t for k, t in _label_parts(s) if k == "text" and t]


def label_units(face: Face, s: str, mode: int) -> list:
    """the codes a label is set with: two-byte cells (str) and BLANK; mode 1 = font1 (a blank
    is 12 px), 0 = font0 (8 px)"""
    blank = 12 if mode == 1 else 8
    out, pen, end = [], 0, 0
    for kind, v in _label_parts(s):
        if kind == "text":
            for c in cells_of(face, v, one_byte=False):
                out.append(c)
                end, pen = pen + 12, pen + face.width(c)
        elif kind == "blank":
            out.append(BLANK)
            pen += blank
        else:       # the cells before a pad must end by it: what follows (digits, line 2) starts there
            if end > v:
                raise ValueError(f"label {s!r}: a cell reaches {end} px, past {{PAD:{v}}}")
            n, rest = divmod(v - pen, blank)
            out += [BLANK] * n + [" "] * -(-rest // SPACE_PX)
            pen += n * blank + -(-rest // SPACE_PX) * SPACE_PX
    return out


def label_span(face: Face, units: list, mode: int) -> tuple[int, int]:
    """(px, codes): the last cell's pen x + 12 (a cell, a space too, draws 12 px from its pen
    on an opaque font0 surface) and the code count; blanks reach no further than their pen"""
    blank = 12 if mode == 1 else 8
    pen, end = 0, 0
    for u in units:
        if u is BLANK:
            pen += blank
        else:
            end = max(end, pen + 12)
            pen += face.width(u)
    return end, len(units)


# ---------------------------------------------------------------- encyclopedia bios
BIO_PX, BIO_CODES, BIO_LINES = 216, 18, 6      # Prof_DrawBioPage: TextSprite_RenderMain(2, 0x12), 6 lines


def bio_lines(face: Face, text: str) -> list[str]:
    """greedy fill of one bio page's text, breaks at spaces / after em dashes"""
    rows: list[list] = [[]]
    for a in atoms(normalize(text)):
        cand = rows[-1] + [a]
        if line_ok(face, _join(cand), BIO_PX, BIO_CODES) or not rows[-1]:
            rows[-1] = cand
        else:
            rows.append([(a[0], "")])
    out = [_join(r) for r in rows]
    for ln in out:
        if not line_ok(face, ln, BIO_PX, BIO_CODES):
            raise ValueError(f"a word does not fit a bio line: {ln!r}")
    return out


#: words whose period is no sentence end (a page break after "Dr." splits a name)
_ABBREV = {"Dr.", "Mr.", "Mrs.", "Ms.", "Lt.", "Col.", "Gen.", "Capt.", "Maj.", "Adm.", "Sgt.", "Cmdr.",
           "St.", "vs.", "No.", "Mt.", "Prof.", "Jr.", "Sr.", "e.g.", "i.e.", "approx.", "Lt.Cmdr."}


def _sentences(text: str) -> list[str]:
    out, cur = [], []
    for w in normalize(text).split(" "):
        cur.append(w)
        bare = w.lstrip('"\'(')
        if bare in _ABBREV or (len(bare) == 2 and bare[0].isupper() and bare[1] == "."):
            continue
        if w.rstrip('"\')').endswith((".", "!", "?", "...")):
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def bio_pages(face: Face, pages: list[str]) -> list[list[str]]:
    """each source page (a JP page break) starts a page; a page over BIO_LINES lines is split at
    sentence ends where a run of sentences fills at most BIO_LINES lines, else by lines"""
    out = []
    for text in pages:
        if not text.strip():
            continue
        cur: list[str] = []
        for s in _sentences(text):
            cand = " ".join(cur + [s])
            if len(bio_lines(face, cand)) <= BIO_LINES:
                cur.append(s)
                continue
            if cur:
                out.append(bio_lines(face, " ".join(cur)))
            ls = bio_lines(face, s)
            while len(ls) > BIO_LINES:
                out.append(ls[:BIO_LINES])
                ls = bio_lines(face, " ".join(ls[BIO_LINES:]))
            cur = [" ".join(ls)]
        if cur:
            out.append(bio_lines(face, " ".join(cur)))
    return out

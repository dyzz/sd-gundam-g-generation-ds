#!/usr/bin/env python3
"""Build a Traditional Chinese (Taiwan) ROM in a clone of this checkout (work/zh-hant/).

The clone gets:
* the Traditional text: every data/zh string a data/zh-hant entry covers is replaced by
  its Taiwan text.  This first stage keeps every byte budget: a string whose Taiwan text
  has another length gets, instead, the Simplified string with each character in the form
  its cell draws in the Traditional font (the same bytes);
* the Traditional 12x12 font (data/zh-hant/_font/charmap.json + atlas12.bin, from
  build/zh_hant/make_font.py);
* the renderB name glyphs regenerated from the Traditional names by the fork's own
  tools (build/encode_idcmd_details.py, build/generate_idname_glyphs.py,
  build/encode_renderb_names.py), with the MuzaiPixel font.

Payloads stored as bytes (stage dialogue, event text, placements) are not re-encoded in
this stage: their cells draw the primary Traditional form of each Simplified character
(發 for 发, 後 for 后), so a secondary form (頭髮, 皇后) or a changed wording is not shown
yet.

    python build/zh_hant/build_rom.py --jp <JP ROM> --zh-rom <built Simplified ROM> \
        --muzai MZPXorig.ttf [--out sd-gundam-g-generation-zh-hant.nds]

Needs Pillow and ndspy.  The font tables of the built ROM (code table, atlas, renderB
name glyphs, Latin layer) are copied to data/zh-hant/_font/rom/.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402

WORK = REPO / "work" / Z.HANT.name
FONT = Z.HANT / "_font"


def clone(work: Path) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for d in ("build", "utils", "data", "test"):
        subprocess.run(["cp", "-c", "-R", str(REPO / d), str(work / d)], check=True)
    for corpus in Z.CORPORA.values():
        if (work / "data" / corpus.name).exists():
            shutil.rmtree(work / "data" / corpus.name)
    # the drawings of the image text, shared by both regions (utils/edition.py)
    shutil.copytree(REPO / "data/zh-hant/_drawings", work / "data/zh-hant/_drawings")


# image text drawn at build time from atlas cells: its pinned output facts (tile count,
# sizes, hashes) describe the Simplified drawing, so the clone drops them
PINNED_DRAWINGS = ("battle_system_menu.json", "map_command_menu.json", "files/graphics/c34.json",
                   "files/graphics/3e3.json", "files/graphics/3e4.json")


def _unpin(node) -> None:
    if isinstance(node, dict):
        node.pop("expected", None)
        node.pop("expected_used_tiles", None)
        for v in node.values():
            _unpin(v)
    elif isinstance(node, list):
        for v in node:
            _unpin(v)


HEX_FIELDS = ("zh_hex", "payload_hex", "hex")
ATLAS_ONLY = ("stages/", "event_text.json", "files/barks/", "files/library/",
              "placements/briefing_blobs.json", "placements/idcmd_detail_pool.json",
              "placements/idcmd_detail_overflow.json")


# Text the build (or the encoders of pass 1/2) encodes from its annotation into packed banks:
# barks and effect records grow (utils/data_files.bark_layout / bank_layout), hangar texts and
# the development-tree names are laid out anew, ID details and names go to their own banks.
# A string of another length is simply taken; a bank that overflows fails the build.
ENCODED_AT_BUILD = ("files/barks/", "files/battle/", "files/hangar/", "files/system/",
                    "files/library/weapon_names.json",
                    "idcmd_details.json", "team_attack.json", "system_text.json")


# name pools the encoders refill from the records that point at them (units, characters, ui,
# hangar texts): their own text is an annotation (the cheat page's labels are not: cheat_label)
DERIVED_POOLS = tuple(f"placements/{p}.json" for p in (
    "resident_caves", "atlas_tail_labels", "ui_names_bank", "post_dict_labels",
    "battle_name_pool", "retired_atlas_labels"))


def encoded_at_build(rel: str, key: str, parent) -> bool:
    if rel == "characters.json":        # ID-command names: the idcmd_names bank
        return ".ids[" in key and key.endswith("].name.zh") and "ptr" not in parent
    return rel.startswith(ENCODED_AT_BUILD) and not rel.endswith("cutin_quotes.json")


class TokenPatcher:
    """Same-length Taiwan text over a stored payload: each 2-byte glyph token whose
    Simplified character differs from the Taiwan character at the same place gets the
    Taiwan character's token.  Used only where the payload decodes (Simplified table) to
    exactly the Simplified text, so every token lines up with one character."""

    def __init__(self):
        from utils import text_codec as T
        self.T = T
        self.simp = T.Charmap(REPO / "data/charmap.json")
        trad = json.loads((FONT / "charmap.json").read_text(encoding="utf-8"))
        self.trad, self.trad_one = dict(trad["two_byte_zh"]), trad["one_byte"]
        alias = json.loads((FONT / "font_report.json").read_text(encoding="utf-8"))["alias"]
        taken = set(self.trad.values()) | {int(x) for x in alias}
        self.free = [x for x in range(2196, 4320) if x not in taken and self.simp_safe(x)]
        self.promoted: dict[int, int] = {}      # JP-band cell -> ZH-band cell
        self.counts = {"patched": 0, "same": 0, "unaligned": 0, "no_cell": 0}

    def patch(self, raw: bytes, simp: str, tw: str, atlas_only: bool = False) -> bytes | None:
        """The payload with the Taiwan tokens, or None where the Simplified text is not a
        run of whole tokens of it (decoded with the Simplified table)."""
        T = self.T
        toks = list(T.iter_tokens(raw))
        pieces = [T.decode(raw[off:off + ln], self.simp) for off, _, ln in toks]
        # an annotation may name trailing escapes the stored bytes leave to the reader
        plain = "".join(pieces)
        while simp not in plain and simp.endswith("}") and tw.endswith(simp[simp.rindex("{"):]):
            cut = len(simp) - simp.rindex("{")
            simp, tw = simp[:-cut], tw[:-cut]
            if simp in plain:
                break
        if simp not in plain:
            # a trampoline record: its one-byte codes are renderB glyphs
            pieces = [self.simp._renderb_char.get(tok, p) if ln == 1 and tok >= 0x02 else p
                      for (off, tok, ln), p in zip(toks, pieces)]
            atlas_only = False
        starts, pos = [], 0
        for piece in pieces:
            starts.append(pos)
            pos += len(piece)
        text = "".join(pieces)
        at = text.find(simp)
        while at >= 0 and at not in starts:
            at = text.find(simp, at + 1)
        if at < 0:
            self.counts["unaligned"] += 1
            return None
        out, n = bytearray(raw), 0
        for (off, tok, ln), piece, st in zip(toks, pieces, starts):
            if st < at or st >= at + len(simp):
                continue
            i = st - at
            if tw[i:i + len(piece)] == piece:
                continue
            if ln == 1 and len(piece) == 1 and self.trad_one.get(tw[i]) == tok:
                continue                    # the one-byte cell draws the Taiwan form
            if not (ln == 2 and T.GLYPH_TOKEN_BASE <= tok < T.MACRO_TOKEN_BASE and len(piece) == 1):
                self.counts["unaligned"] += 1
                return None
            old = tok - T.GLYPH_TOKEN_BASE + T.TWO_BYTE_SLOT_OFFSET
            if not atlas_only and old >= 2196:
                self.promote(tw[i])
            slot = self.trad.get(tw[i])
            # a trampoline surface draws a JP-band slot from the renderB font: the band
            # must not change there; a stage surface draws every slot from the atlas
            if slot is None or not self.simp_safe(slot) or (
                    not atlas_only and (old >= 2196) != (slot >= 2196)):
                self.counts["no_cell"] += 1
                return None
            out[off:off + 2] = T.encode_slot(slot)
        self.counts["patched" if out != raw else "same"] += 1
        return bytes(out)

    def promote(self, ch: str) -> None:
        """A trampoline surface draws ``ch``: move it from the JP band to the ZH band
        (every payload token follows, resolve_aliases)."""
        slot = self.trad.get(ch)
        if slot is not None and slot < 2196:
            new = self.free.pop(0)
            self.promoted[slot] = new
            self.trad[ch] = new

    def promote_text(self, simp: str, tw: str) -> None:
        """Same-length text of a non-atlas source (a label pool may be encoded from its text
        at build time): where the Simplified character sits in the ZH band, so must the
        Taiwan one."""
        for a, b in zip(simp, tw):
            if a != b and self.simp.two_byte_zh.get(a, 0) >= 2196:
                self.promote(b)

    @staticmethod
    def simp_safe(slot: int) -> bool:
        return ((slot - 224) & 0xFF) not in (0x00, 0x15)


def resolve_aliases(work: Path, promoted: dict[int, int]) -> int:
    """A token of an alias cell (make_font: a Simplified-only character whose primary form
    has its own cell) in a payload the token patch did not reach: re-aim it at that cell
    (same band, so the same font on every surface)."""
    from utils import text_codec as T
    rep = json.loads((FONT / "font_report.json").read_text(encoding="utf-8"))
    table = json.loads((FONT / "charmap.json").read_text(encoding="utf-8"))["two_byte_zh"]
    swap = {}
    for slot, ch in rep["alias"].items():
        old, new = int(slot), table[ch]
        if (old >= 2196) != (new >= 2196):
            raise SystemExit(f"alias {old} -> {ch} {new} changes band")
        swap[old] = new
    swap.update(promoted)       # JP band -> ZH band: the ZH band draws the same everywhere
    count = 0

    def fix(node) -> None:
        nonlocal count
        if isinstance(node, dict):
            for k, v in node.items():
                if k in HEX_FIELDS and isinstance(v, str):
                    raw = bytearray(bytes.fromhex(v))
                    for off, tok, ln in T.iter_tokens(bytes(raw)):
                        slot = tok - T.GLYPH_TOKEN_BASE + T.TWO_BYTE_SLOT_OFFSET
                        if ln == 2 and slot in swap:
                            raw[off:off + 2] = T.encode_slot(swap[slot])
                            count += 1
                    h = raw.hex()
                    node[k] = h.upper() if any(c in "ABCDEF" for c in v) else h
                else:
                    fix(v)
        elif isinstance(node, list):
            for v in node:
                fix(v)

    for path in sorted((work / "data/zh").rglob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        before = count
        fix(doc)
        if count != before:
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return count


def cell_forms() -> dict[str, str]:
    """What a Simplified-coded byte draws in the Traditional font: a handed cell its primary
    form, a one-byte cell its redrawn form, every other cell itself."""
    rep = json.loads((FONT / "font_report.json").read_text(encoding="utf-8"))
    simp = {v: k for k, v in json.loads((REPO / "data/charmap.json").read_text(encoding="utf-8"))
            ["two_byte_zh"].items()}
    alias = {simp[int(x)]: ch for x, ch in rep["alias"].items() if int(x) in simp}
    return {**rep["handed"], **alias, **rep["one_byte_forms"]}


def encode_hanzi_two_byte(text: str, cm) -> bytes | None:
    """The fork's stage encoding: a character of the ZH table as its 2-byte cell (the Chinese
    face), anything else (kana, punctuation, Latin, escapes) as text_codec.encode does."""
    from utils import text_codec as T
    out, i = bytearray(), 0
    while i < len(text):
        ch = text[i]
        if ch == "{":
            j = text.index("}", i)
            out += T.encode(text[i:j + 1], cm, surface="stage")
            i = j + 1
            continue
        slot = cm.two_byte_zh.get(ch)
        if slot is not None:
            out += T.encode_slot(slot)
        else:
            b = T.encode_char(ch, cm, surface="stage")
            if b is None:
                return None
            out += b
        i += 1
    return bytes(out)


STG_CAP = 0x13400       # a stage file's script-buffer cap (gate stage_file_structure)
ROW_CODES = 18          # MsgWin draws at most 18 codes a row (gate dialogue_row_codes)


def pieces_of(text: str) -> list[str]:
    out, i = [], 0
    while i < len(text):
        j = text.index("}", i) + 1 if text[i] == "{" else i + 1
        out.append(text[i:j])
        i = j
    return out


def rows_fit(data: bytes) -> bool:
    from utils import text_codec as T
    row = 0
    for _, t, ln in T.iter_tokens(data):
        row = 0 if (ln == 1 and t == 0x00) else row + 1
        if row > ROW_CODES:
            return False
    return True


BREAK_AFTER = set("、，。！？…—）』」：；,.!?")
OPENERS = set("『「（(")
CLOSERS = set("、，。！？』」）：；,.!?")
PARTICLES = set("的了是在和與与就也都而著着過过吧呢嗎吗啊")


def rebreak(simp: str, text: str, more_rows: bool = False) -> str | None:
    """``text`` with its {00} row breaks where ``simp`` has them (same length without
    breaks), else refilled within as many rows as ``simp`` (at least the two of a box,
    with ``more_rows``: a record that may grow); None
    where that does not work or ``text`` carries other escapes."""
    sp, tp = pieces_of(simp), [p for p in pieces_of(text) if p != "{00}"]
    if any(p.startswith("{") and p != "{01}" for p in tp):
        return None
    plain_s = [p for p in sp if p != "{00}"]
    out: list[str] = []
    if len(plain_s) == len(tp):
        i = 0
        for p in sp:
            if p == "{00}":
                out.append(p)
            else:
                out.append(tp[i])
                i += 1
    else:
        rows = sp.count("{00}") + 1
        if more_rows:               # a record that may grow fills a whole box: two rows
            rows = max(rows, 2)
        if len(tp) > rows * ROW_CODES:
            return None
        k = 0
        while len(tp) - k > ROW_CODES:
            left = -(-(len(tp) - k) // ROW_CODES)           # rows the rest needs
            even = (len(tp) - k) / left
            best = None
            # any cut that keeps this row within 18 codes and the rest within the rows it
            # needs: after punctuation first, then after a particle, then the most even
            for j in range(max(k + 1, len(tp) - (left - 1) * ROW_CODES), k + ROW_CODES + 1):
                if tp[j] in CLOSERS or tp[j - 1] in OPENERS:
                    continue                # no row opens on a closing mark or ends on 『
                score = (2 if tp[j - 1] in BREAK_AFTER and any(x not in BREAK_AFTER for x in tp[j:])
                         else 1 if tp[j - 1] in PARTICLES else 0, -abs((j - k) - even))
                if best is None or score > best[0]:
                    best = (score, j)
            cut = best[1] if best else k + ROW_CODES
            out += tp[k:cut] + ["{00}"]
            k = cut
        out += tp[k:]
    return "".join(out)


def reencode_dialogue(raw: bytes, simp: str, text: str, simp_cm, cm,
                      rewrap: bool = True, room: list[int] | None = None) -> tuple[bytes, str] | None:
    """A stage dialogue record: the script bytes up to its last 0x15 marker stay (the
    annotation spells 0x15 as ぁ); in the text after it every token of an unchanged character
    stays as the fork wrote it, and only the changed run is encoded anew (a ZH-table
    character as its 2-byte cell).  A record that still fits is padded with {00} to its own
    length (at least the two that end it), so no offset moves; a longer one grows, and the
    stage builder moves everything after it (STAGE_FORMAT §4), while ``room`` (the file's
    bytes left under the script-buffer cap, and the bytes grown so far) lasts; a record
    grows by whole words.  None where it does not fit, a row passes
    18 codes, or a character has no cell."""
    from difflib import SequenceMatcher
    from utils import text_codec as T
    text0 = text
    toks = list(T.iter_tokens(raw))
    marks = [k for k, (o, t, ln) in enumerate(toks) if ln == 1 and t == 0x15]
    start = marks[-1] + 1 if marks else 0
    s_tail = (simp.rsplit("ぁ", 1)[-1] if marks else simp).replace(" ", "{01}")
    t_tail = (text.rsplit("ぁ", 1)[-1] if marks else text).replace(" ", "{01}")
    if not s_tail.startswith("{01}"):
        # a tutorial banner's leading {01} run (it centres the title) is not in the
        # annotation: it stays with the head
        while start < len(toks) and toks[start][1:] == (0x01, 1):
            start += 1
    head = raw[:toks[start][0]] if start < len(toks) else raw
    body, have = [], ""
    for o, t, ln in toks[start:]:
        if have == s_tail:
            break
        piece = T.decode(raw[o:o + ln], simp_cm)
        rest = s_tail[len(have):]
        if rest.startswith("{") and not rest.startswith(piece):
            # the annotation spells this cell as an escape ({SLOT:n}): keep its spelling
            esc = rest[:rest.index("}") + 1]
            try:
                if T.encode(esc, simp_cm, surface="stage") == raw[o:o + ln]:
                    piece = esc
            except ValueError:
                pass
        if piece == "…" and body and body[-1][0] == "…" and not rest.startswith("…"):
            body[-1] = ("…", body[-1][1] + raw[o:o + ln])   # a two-cell … spelled once
            continue
        body.append((piece, raw[o:o + ln]))
        have += piece
    if have != s_tail:
        return None
    sp, tp = [p for p, _ in body], pieces_of(t_tail)
    if "".join(sp) != s_tail:
        return None
    ops = SequenceMatcher(None, sp, tp, autojunk=False).get_opcodes()

    def assemble(two_byte: bool) -> bytes | None:
        out = bytearray()
        for op, i1, i2, j1, j2 in ops:
            if op == "equal":
                out += b"".join(raw_ for _, raw_ in body[i1:i2])
                continue
            run = "".join(tp[j1:j2])
            if two_byte:
                enc = encode_hanzi_two_byte(run, cm)
            else:                   # the shorter one-byte cells where the 2-byte ones do not fit
                try:
                    enc = T.encode(run, cm, surface="stage")
                except ValueError:
                    enc = None
            if enc is None:
                return None
            out += enc
        return bytes(out)

    out = assemble(True)
    if out is not None and len(head) + len(out) + 2 - len(raw) > (room[0] if room is not None else 0):
        out = assemble(False) or out    # the 2-byte cells would not fit even by growing
    if out is None:
        return None
    if not rows_fit(bytes(out)):
        again = rebreak(s_tail, t_tail, more_rows=room is not None)
        if not rewrap or again is None:
            return None
        # the draft moved a break past a renamed word: put the breaks back where the
        # Simplified line has them, or fill the rows anew
        lead = text.rsplit("ぁ", 1)[0] + "ぁ" if marks and "ぁ" in text else ""
        return reencode_dialogue(raw, simp, lead + again, simp_cm, cm, rewrap=False, room=room)
    grow = len(head) + len(out) + 2 - len(raw)      # {00}{00} ends the text (one is a row break)
    if grow > 0:
        # in front of a header table, whole words: the table stays 4-byte aligned
        word = room[2] if len(room) > 2 else 4
        grow = -(-grow // word) * word
        if room is None or grow > room[0]:
            return None
        room[0] -= grow
        room[1] += grow
        return head + bytes(out) + bytes(len(raw) + grow - len(head) - len(out)), text0
    return head + bytes(out) + bytes(len(raw) - len(head) - len(out)), text0


BIO_KIND = {"files/library/character_bios.json": "char", "files/library/unit_bios.json": "unit"}


def _reflow_bios():
    global _REFLOW
    if _REFLOW is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("reflow_bios", REPO / "build/reflow_bios.py")
        _REFLOW = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_REFLOW)
    return _REFLOW


_REFLOW = None


def relayout_bio(text: str, kind: str, cm) -> str | None:
    """build/reflow_bios.py's layout of a bio's prose (18 cells a line, 6 lines a page, even
    widths), or None where it breaks a rule or passes the load buffer."""
    from utils import text_codec as T
    R = _reflow_bios()
    try:
        quote, pages = R.parse(text)
        laid = R.layout(quote, pages)
        for page in R.page_lines(quote, pages):
            if any(ln and ln[0] in R.NO_START for ln, _ in page):
                return None
        size = -(-len(T.encode(laid, cm, allow_low15=True)) // 4) * 4
    except ValueError:
        return None
    return laid if size <= R.BYTE_LIMIT[kind] else None


def pointed_inside(work: Path) -> set[int]:
    """Pool-B strings an event_text pointer lands inside of (not at their start)."""
    import bisect
    from utils import text_codec as T
    base = T.BRIEFING_POINTER_RANGE[0]
    starts = sorted(int(e["offset"], 16) for e in json.loads(
        (work / "data/zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))["entries"])
    out = set()
    for e in json.loads((work / "data/zh/event_text.json").read_text(encoding="utf-8"))["entries"]:
        for _, _, ptr in T.iter_event_lines(bytes.fromhex(e["payload_hex"])):
            if ptr is not None:
                i = bisect.bisect_right(starts, ptr - base) - 1
                if i >= 0 and starts[i] != ptr - base:
                    out.add(starts[i])
    return out


def reencode_run(raw: bytes, simp: str, text: str, simp_cm, cm) -> bytes | None:
    """A payload of another length: unchanged characters keep their tokens, the changed run is
    encoded anew.  None where the payload is not the Simplified text token for token."""
    from difflib import SequenceMatcher
    from utils import text_codec as T
    while simp.endswith("{01}") and text.endswith("{01}"):
        simp, text = simp[:-4], text[:-4]
    body = [(T.decode(raw[o:o + ln], simp_cm), raw[o:o + ln]) for o, _, ln in T.iter_tokens(raw)]
    sp = [p for p, _ in body]
    if "".join(sp) != simp:
        return None
    tp = pieces_of(text)
    out = bytearray()
    for op, i1, i2, j1, j2 in SequenceMatcher(None, sp, tp, autojunk=False).get_opcodes():
        if op == "equal":
            out += b"".join(r for _, r in body[i1:i2])
            continue
        enc = encode_hanzi_two_byte("".join(tp[j1:j2]), cm)
        if enc is None:
            return None
        out += enc
    return bytes(out)


class PoolB:
    """Pool-B strings of another length.  A string that fits its entry stays there,
    NUL-padded; a longer one moves to free room of the pool (the tail past the last entry,
    or an entry another move vacated) and the one event_text line that names it is re-aimed.
    Only strings an event_text pointer reaches at their start, and nothing else reaches, move."""

    def __init__(self, work: Path):
        from utils import text_codec as T
        self.T, self.base = T, T.BRIEFING_POINTER_RANGE[0]
        self.size = T.BRIEFING_POINTER_RANGE[1] - self.base
        doc = json.loads((work / "data/zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))
        end = max(int(e["offset"], 16) + len(e["payload_hex"]) // 2 for e in doc["entries"])
        self.free = [(end + 1, self.size)]
        self.refs = Counter()
        for e in json.loads((work / "data/zh/event_text.json").read_text(encoding="utf-8"))["entries"]:
            for _, _, ptr in T.iter_event_lines(bytes.fromhex(e["payload_hex"])):
                if ptr is not None:
                    self.refs[ptr - self.base] += 1
        self.other = set()
        for f in ("placements/stage_titles.json", "ui.json"):
            text = (work / "data/zh" / f).read_text(encoding="utf-8")
            self.other |= {int(x, 16) - self.base for x in re.findall(r'"(0x[0-9A-Fa-f]+)"', text)}
        self.want: list[tuple[dict, bytes]] = []
        self.moved: dict[int, int] = {}

    def movable(self, rec: dict) -> bool:
        at = int(rec["offset"], 16)
        n = len(rec["payload_hex"]) // 2
        return (self.refs[at] == 1 and not any(self.refs[k] for k in range(at + 1, at + n))
                and not any(k in self.other for k in range(at, at + n)))

    def settle(self) -> None:
        """Homes for the strings queued in ``want``, the longest first (each vacates room for
        the next).  No home starts on a low byte 00 (the event block's own terminator)."""
        for rec, data in sorted(self.want, key=lambda x: -len(x[1])):
            need = len(data) + 1                # its NUL
            for lo, hi in sorted(self.free, key=lambda r: r[1] - r[0]):
                at = lo + (lo & 0xFF == 0)
                if at + need <= hi:
                    break
            else:
                raise SystemExit(f"pool B: no room for {rec['text']!r} ({need} B)")
            self.free.remove((lo, hi))
            self.free.append((at + need, hi))
            old = int(rec["offset"], 16)
            self.free.append((old, old + len(rec["payload_hex"]) // 2))
            self.moved[old] = at
            rec["offset"], rec["payload_hex"] = f"0x{at:X}", (data + b"\0").hex()

    def reaim(self, work: Path) -> None:
        path = work / "data/zh/event_text.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        for e in doc["entries"]:
            raw = bytearray(bytes.fromhex(e["payload_hex"]))
            for st, _, ptr in list(self.T.iter_event_lines(bytes(raw))):
                if ptr is not None and ptr - self.base in self.moved:
                    raw[st:st + 4] = (self.base + self.moved[ptr - self.base]).to_bytes(4, "little")
                    e["payload_hex"] = bytes(raw).hex()
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def cheat_label(work: Path, entries: list[dict], rec: dict, text: str, cm) -> None:
    """A 金手指 page label of another length: only the cheat cave's address table names it.
    It stays in place NUL-padded where it fits, else it moves past the pool's last entry and
    the cave's one word for it (and its ``string_refs``) is re-aimed."""
    from utils import arm9_layout as AL
    from utils import text_codec as T
    new, n = T.encode(text, cm, surface="bank") + b"\0", len(rec["payload_hex"]) // 2
    if len(new) <= n:
        rec["payload_hex"] = new.ljust(n, b"\0").hex()
        return
    lo, hi = AL.ATLAS_TAIL_LABELS_BAND
    at = max(int(e["offset"], 16) + len(e["payload_hex"]) // 2 for e in entries)
    if lo + at + len(new) > hi:
        raise SystemExit(f"cheat page: no room for {text!r}")
    path = work / "data/patches/code_patches.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    cave = next(e for e in doc["entries"] if "string_refs" in e)
    old = 0x02000000 + lo + int(rec["offset"], 16)
    home = 0x02000000 + lo + at
    body, word = bytes.fromhex(cave["new_hex"]), old.to_bytes(4, "little")
    if body.count(word) != 1 or int(cave["string_refs"][rec["cheat_page"]], 16) != old:
        raise SystemExit(f"cheat page: {text!r} is not named once by the cave")
    cave["new_hex"] = body.replace(word, home.to_bytes(4, "little")).hex()
    cave["string_refs"][rec["cheat_page"]] = f"0x{home:08X}"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rec["offset"], rec["payload_hex"] = f"0x{at:X}", new.hex()


_BLOBS: dict[int, str] = {}


def event_lines(work: Path, rec: dict, simp: str, text: str, tp, form: dict) -> None:
    """An event_text record: its annotation (and inline payload lines) after the text."""
    from utils import text_codec as T
    base = T.BRIEFING_POINTER_RANGE[0]
    if not _BLOBS:
        for b in json.loads((work / "data/zh/placements/briefing_blobs.json").read_text(
                encoding="utf-8"))["entries"]:
            t = b["text"]
            while t.endswith("{01}"):
                t = t[:-4]
            _BLOBS[int(b["offset"], 16)] = t
    raw = bytearray(bytes.fromhex(rec["payload_hex"]))
    lines = list(T.iter_event_lines(bytes(raw)))
    s_lines, t_lines = simp.split(" / "), text.split(" / ")
    cell = lambda t: "".join(form.get(c, c) for c in t)      # noqa: E731
    if not (len(lines) == len(s_lines) == len(t_lines)):
        rec["zh"] = cell(simp)
        return
    out = []
    for (st, en, ptr), sl, tl in zip(lines, s_lines, t_lines):
        if ptr is not None:
            at = ptr - base
            if at in _BLOBS:
                out.append(_BLOBS[at])
            else:               # inside a string: it draws that string's tail
                import bisect
                starts = sorted(_BLOBS)
                i = bisect.bisect_right(starts, at) - 1
                bt = _BLOBS[starts[i]] if i >= 0 else ""
                out.append(next((c for c in (tl, cell(sl), sl) if bt.endswith(c)), cell(sl)))
        elif sl == tl:
            out.append(tl)
        elif len(sl) == len(tl) and (new := tp.patch(bytes(raw[st:en]), sl, tl, True)) is not None:
            raw[st:en] = new
            out.append(tl)
        else:
            out.append(cell(sl))
    h = bytes(raw).hex()
    rec["payload_hex"] = h.upper() if any(c in "ABCDEF" for c in rec["payload_hex"]) else h
    rec["zh"] = " / ".join(out)


def repin_team_pool(work: Path, jp: str) -> int:
    """test/special_team_check.py pins the Simplified TEAM pool's exact size; pin the
    clone's to the Traditional pool it builds (a pinned output fact, like PINNED_DRAWINGS)."""
    code = ("import json,sys; sys.path.insert(0,'.'); from pathlib import Path; import ndspy.rom; "
            "from utils import team_attack as A, text_codec as T; "
            "a9 = ndspy.rom.NintendoDSRom.fromFile(sys.argv[1]).arm9; "
            "t = A.build_team_bank(a9, json.load(open('data/zh/team_attack.json')), "
            "json.load(open('data/zh/ev_extra_text.json')), T.Charmap(Path('data/charmap.json'))); "
            "print(-(-len(t['bytes']) // 4) * 4)")
    size = int(subprocess.run([sys.executable, "-c", code, jp], cwd=work, check=True,
                              capture_output=True, text=True).stdout.split()[-1])
    path = work / "test/special_team_check.py"
    src = path.read_text(encoding="utf-8")
    new = re.sub(r"^(BANK_RAM, BANK_SIZE = 0x[0-9A-Fa-f]+, )\d+", rf"\g<1>{size}", src, count=1, flags=re.M)
    if new == src and f", {size}" not in src:
        raise SystemExit("test/special_team_check.py: BANK_SIZE pin not found")
    path.write_text(new, encoding="utf-8")
    return size


class Caves:
    """Room in the resident name caves for a pilot/unit name whose text changed length.

    A shorter name is NUL-padded in place when no pointer lands inside it; any other goes
    to a new home: bytes the gates hold dead (gate bark_map_row_liveness, LESSONS G10) --
    inside the bark id-map below 0x190000 (the name-pointer band), each byte a cell's
    unread high half or the low half of a JP-zero cell whose row no battle slot can
    carry (col 0 of every row), zero in the Simplified build, after a JP-zero byte (the
    preceding terminator survives, gate placement_span_safety) and one byte clear of
    every other string.  Every ``ptr`` naming the old home is re-aimed."""

    BASE = 0x186000                     # resident_caves.json offsets are relative to this
    TOP = 0x190000                      # unit/pilot name pointers must stay below 0x02190000

    def __init__(self, work: Path, jp: str, zh: str):
        import struct
        sys.path.insert(0, str(work / "test"))
        import run_static as RS         # noqa: E402  the gates' own liveness rules
        ctx = RS.build_context(Path(zh), Path(jp))
        self.RS, self.struct = RS, struct
        self.aj, self.az = ctx["jp_a9"], ctx["a9"]
        self.deployable = RS._deployable_cids(ctx)
        self.doc_path = work / "data/zh/placements/resident_caves.json"
        self.used = set()
        for e in json.loads(self.doc_path.read_text(encoding="utf-8"))["entries"]:
            o = self.BASE + int(e["offset"], 16)
            self.used.update(range(o - 1, o + len(e["payload_hex"]) // 2 + 1))
        spec = json.loads((work / "test/golden/arm9_allowed_regions.json").read_text(encoding="utf-8"))
        self.windows = [(int(r["lo"], 16), int(r["hi"], 16)) for r in spec["regions"]]
        self.forbidden = [(int(r["lo"], 16), int(r["hi"], 16)) for r in spec["forbidden"]]
        self.moved: dict[int, int] = {}       # old string RAM -> new
        self.added: list[dict] = []             # new resident_caves entries
        self.ends: list[tuple[int, int]] | None = None

    def dead(self, o: int) -> bool:
        RS = self.RS
        if not (RS.BARK_MAP_OFF <= o < self.TOP) or self.az[o] or o in self.used:
            return False
        if not any(lo <= o < hi for lo, hi in self.windows) or any(
                lo <= o < hi for lo, hi in self.forbidden):
            return False                # gate code_image_parity: annotated windows only
        cell, b = divmod(o - RS.BARK_MAP_OFF, 4)
        if b >= 2:
            return True
        row, col = divmod(cell, RS.BARK_COLS)
        jp_u16 = self.struct.unpack_from("<H", self.aj, RS.BARK_MAP_OFF + cell * 4)[0]
        return jp_u16 == 0 and (col == 0 or row not in self.deployable)

    def take(self, n: int) -> int | None:
        """A file offset for ``n`` bytes (NUL included), or None."""
        o = max(self.RS.BARK_MAP_OFF, self.BASE) + 1    # inside the cave pool (offsets >= 0)
        while o + n < self.TOP:
            if self.aj[o - 1] == 0 and self.az[o - 1] == 0 and o - 1 not in self.used:
                bad = next((k for k in range(o, o + n + 1) if not self.dead(k)), None)
                if bad is None:
                    self.used.update(range(o - 1, o + n + 1))
                    return o
                o = bad + 1
            else:
                o += 1
        return None


def reaim_pointers(work: Path, moved: dict[int, int]) -> int:
    """Rewrite every ``ptr`` naming a moved string; the count of fields rewritten."""
    if not moved:
        return 0
    n = 0

    def walk(node):
        nonlocal n
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "ptr" and isinstance(v, str) and v.startswith("0x") and int(v, 16) in moved:
                    node[k] = f"0x{moved[int(v, 16)]:X}"
                    n += 1
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    for f in (work / "data/zh").rglob("*.json"):
        doc = json.loads(f.read_text(encoding="utf-8"))
        before = n
        walk(doc)
        if n != before:
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return n


def drop_vacated(work: Path, old: set[int]) -> int:
    """Drop the placement entries of moved names that nothing reaches any more: their bytes
    go back to what the Japanese image holds there."""
    from utils import renderb_names as RN
    live = {(t["pool"], t["index"]) for t in RN.targets(work / "data")}
    n = 0
    for stem in RN.POOLS:
        path = work / f"data/zh/placements/{stem}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        base = RN._pool_base(doc)
        keep = [e for i, e in enumerate(doc["entries"])
                if base + int(e["offset"], 16) not in old or (stem, i) in live]
        if len(keep) != len(doc["entries"]):
            n += len(doc["entries"]) - len(keep)
            doc["entries"] = keep
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return n


def name_home(work: Path, caves: Caves, rec: dict, text: str) -> str | None:
    """Room for ``text`` as the renderB name ``rec["ptr"]`` aims at (build/encode_renderb_names.py
    encodes it there from this annotation, NUL-padded to the entry): the entry itself where it
    is long enough, else a new resident-cave entry the pointer is re-aimed at.  The kind, or
    None (no room)."""
    from utils import renderb_names as RN
    ptr = int(rec["ptr"], 16)
    if ptr in caves.moved:
        rec["ptr"] = f"0x{caves.moved[ptr]:X}"
        return "names moved"
    if caves.ends is None:
        caves.ends = []
        for stem in RN.POOLS:
            doc = json.loads((work / f"data/zh/placements/{stem}.json").read_text(encoding="utf-8"))
            base = RN._pool_base(doc)
            caves.ends += [(base + int(e["offset"], 16), base + int(e["offset"], 16)
                            + len(e["payload_hex"]) // 2) for e in doc["entries"]]
    end = next((hi for lo, hi in caves.ends if lo <= ptr < hi), None)
    if end is None or "{" in text:
        return None

    def width(ch: str) -> int:
        try:
            return len(RN.encode(ch, work / "data"))
        except Exception:               # a glyph the regenerated face adds: one 2-byte token
            return 2
    need = sum(width(c) for c in text) + 1
    if need <= end - ptr:
        return "names in place"
    at = caves.take(need)
    if at is None:
        return None
    caves.added.append({"offset": f"0x{at - caves.BASE:X}", "text": text, "payload_hex": "00" * need})
    caves.moved[ptr] = 0x02000000 + at
    rec["ptr"] = f"0x{caves.moved[ptr]:X}"
    return "names moved"


def stage_tables(jp: str) -> dict[str, int]:
    """Per stage file (by stem), the end of its last 4-byte-aligned header table in the JP
    file: a record before it grows by whole words, one after it by the bytes it needs."""
    import struct
    import ndspy.rom
    from utils.stage_text import ALIGNED_TABLE_SLOTS, STAGE_RAM_BASE
    rom = ndspy.rom.NintendoDSRom.fromFile(jp)
    out = {}
    for f in (REPO / "data/zh/stages").glob("*.json"):
        d = rom.getFileByName(f.stem + ".bin")
        tabs = [struct.unpack_from("<I", d, s)[0] - STAGE_RAM_BASE for s in ALIGNED_TABLE_SLOTS]
        out[f.stem] = max([t for t in tabs if 0 <= t < len(d)], default=0)
    return out


def materialize(work: Path, caves: "Caves | None" = None, tables: dict | None = None) -> dict:
    form = cell_forms()
    tp = TokenPatcher()
    from utils import text_codec as T
    trad_cm = T.Charmap(FONT / "charmap.json")
    simp_cm = T.Charmap(REPO / "data/charmap.json")
    inner = pointed_inside(work)
    pool_b = PoolB(work)
    counts = {"taiwan": 0, "same_bytes": 0}
    kept: list[str] = []
    # event_text last: its pointer lines read the pool-B strings as materialized
    for rel in sorted(Z.sources(), key=lambda r: r.as_posix() == "event_text.json"):
        path = work / "data/zh" / rel
        doc = json.loads(path.read_text(encoding="utf-8"))
        bios = BIO_KIND.get(rel.as_posix())
        # a stage file grows up to the script-buffer cap (less a margin for the builder's
        # table-alignment bytes)
        room = ([STG_CAP - doc["built_size"], 0, 4]
                if isinstance(doc, dict) and "built_size" in doc else None)
        for e in Z.load_corpus(rel)["entries"]:
            parent, last = Z.locate(doc, e["key"])
            simp = parent[last]
            if room is not None and isinstance(parent, dict) and "jp_offset" in parent:
                end = (tables or {}).get(path.stem, 1 << 30)
                room[2] = 4 if int(parent["jp_offset"], 16) < end else 1
            if rel.as_posix() == "event_text.json":
                # line by line: a pointer line draws its pool-B string as materialized, an
                # inline line is patched in place or keeps its bytes
                event_lines(work, parent, simp, e["text"], tp, form)
                counts["taiwan" if parent[last] == e["text"] else "same_bytes"] += 1
            elif bios and e["text"] != simp:
                # a bio is encoded at build time: lay the Taiwan prose out anew
                laid = relayout_bio(e["text"], bios, trad_cm)
                parent[last] = laid or "".join(form.get(c, c) for c in simp)
                counts["bios laid out" if laid else "same_bytes"] = counts.get(
                    "bios laid out" if laid else "same_bytes", 0) + 1
            elif len(e["text"]) == len(simp):
                parent[last] = e["text"]
                counts["taiwan"] += 1
                if e["text"] != simp and not rel.as_posix().startswith(ATLAS_ONLY):
                    tp.promote_text(simp, e["text"])
                missed = False
                if isinstance(parent, dict) and e["text"] != simp:
                    for h in HEX_FIELDS:
                        if isinstance(parent.get(h), str):
                            new = tp.patch(bytes.fromhex(parent[h]), simp, e["text"],
                                           rel.as_posix().startswith(ATLAS_ONLY))
                            if new is None and h == "zh_hex" and last == "zh_text":
                                got = reencode_dialogue(bytes.fromhex(parent[h]), simp, e["text"], simp_cm, trad_cm, room=room)
                                new = None
                                if got is not None:
                                    new, parent[last] = got
                                    counts["dialogue re-encoded"] = counts.get("dialogue re-encoded", 0) + 1
                            if new is not None:
                                parent[h] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent[h]) else new.hex()
                            elif (h == "zh_hex" and last == "zh_text") or rel.as_posix() in (
                                    "event_text.json", "placements/briefing_blobs.json"):
                                missed = True       # a payload the game draws as stored
                if missed:
                    # a stored payload that could not take the new text keeps its bytes: the
                    # annotation says what they draw
                    parent[last] = "".join(form.get(c, c) for c in simp)
                    counts["taiwan"] -= 1
                    counts["same_bytes"] += 1
            elif (isinstance(parent, dict) and last == "zh_text" and isinstance(parent.get("zh_hex"), str)
                  and (got := reencode_dialogue(bytes.fromhex(parent["zh_hex"]), simp, e["text"], simp_cm, trad_cm, room=room))):
                # stage dialogue: a line of another length, the record grown where it must
                new, parent[last] = got
                parent["zh_hex"] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent["zh_hex"]) else new.hex()
                counts["taiwan"] += 1
                counts["dialogue re-encoded"] = counts.get("dialogue re-encoded", 0) + 1
            elif (rel.as_posix() == "placements/briefing_blobs.json"
                  and int(parent["offset"], 16) not in inner
                  and (new := reencode_run(bytes.fromhex(parent["payload_hex"]), simp, e["text"],
                                           simp_cm, trad_cm)
                       or encode_hanzi_two_byte(e["text"], trad_cm)) is not None
                  and (len(new) <= len(parent["payload_hex"]) // 2 or pool_b.movable(parent))):
                # a pool-B string of another length: NUL-padded in place (no pointer lands
                # inside it), or given a new home once every string of the pool is known
                old = len(parent["payload_hex"]) // 2
                parent[last] = e["text"]
                counts["taiwan"] += 1
                if len(new) <= old:
                    new += bytes(old - len(new))
                    parent["payload_hex"] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent["payload_hex"]) else new.hex()
                    counts["pool strings re-encoded"] = counts.get("pool strings re-encoded", 0) + 1
                else:
                    pool_b.want.append((parent, new))
                    counts["pool strings moved"] = counts.get("pool strings moved", 0) + 1
            elif (rel.name == "cutin_quotes.json"
                  and (new := reencode_run(bytes.fromhex(parent["zh_hex"]), simp, e["text"],
                                           simp_cm, trad_cm)) is not None):
                # a cut-in quote: the bank and its offset table are packed from the records
                parent[last], parent["zh_hex"] = e["text"], new.hex()
                counts["taiwan"] += 1
                counts["quotes re-encoded"] = counts.get("quotes re-encoded", 0) + 1
            elif rel.name == "atlas_tail_labels.json" and "cheat_page" in parent:
                cheat_label(work, doc["entries"], parent, e["text"], trad_cm)
                parent[last] = e["text"]
                counts["taiwan"] += 1
                counts["cheat page labels re-encoded"] = counts.get("cheat page labels re-encoded", 0) + 1
            elif encoded_at_build(rel.as_posix(), e["key"], parent):
                parent[last] = e["text"]
                counts["taiwan"] += 1
                counts["other length, encoded by the build"] = counts.get(
                    "other length, encoded by the build", 0) + 1
            elif (caves is not None and isinstance(parent, dict) and isinstance(parent.get("ptr"), str)
                  and (home := name_home(work, caves, parent, e["text"])) is not None):
                # a renderB name of another length, encoded from this text by the build
                parent[last] = e["text"]
                counts["taiwan"] += 1
                counts[home] = counts.get(home, 0) + 1
            else:
                parent[last] = "".join(form.get(c, c) for c in simp)
                counts["same_bytes"] += 1
                if not rel.as_posix().startswith(DERIVED_POOLS):
                    kept.append(f"{rel}:{e['key']} {e['text']}")
        if rel.as_posix() == "placements/briefing_blobs.json" and pool_b.want:
            pool_b.settle()
            pool_b.reaim(work)
            doc["entries"].sort(key=lambda x: int(x["offset"], 16))
        if room is not None and room[1]:
            doc["built_size"] += room[1]
            counts["stage bytes grown"] = counts.get("stage bytes grown", 0) + room[1]
        if rel.as_posix() in PINNED_DRAWINGS:
            _unpin(doc)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if caves is not None and caves.moved:
        path = work / "data/zh/placements/resident_caves.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["entries"] += caves.added
        doc["entries"].sort(key=lambda x: int(x["offset"], 16))
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        counts["name pointers re-aimed"] = reaim_pointers(work, caves.moved)
        counts["old name homes dropped"] = drop_vacated(work, set(caves.moved))
    counts["payload tokens"] = tp.counts
    for line in kept:
        print("KEPT in the Simplified wording:", line)
    counts["moved to the ZH band"] = "".join(c for c, x in tp.trad.items() if x in tp.promoted.values())
    return counts, tp


LEDGER_RE = re.compile(r"(\w+) \[(0x[0-9a-f]+),(0x[0-9a-f]+)\) overlaps another ledger allocation")


def fit_ledger(work: Path, pool: str, lo: int, hi: int) -> bool:
    """A build-time bank of another size: give its one ledger allocation the new size, if
    that touches no other allocation."""
    path = work / "data/zh/placements/relocation_ledger.json"
    ledger = json.loads(path.read_text(encoding="utf-8"))
    mine = [a for a in ledger["allocations"] if a.get("pool") == pool and a.get("ram")
            and int(a["ram"], 16) == lo]
    if len(mine) != 1:
        return False
    for a in ledger["allocations"]:
        if a is mine[0] or a.get("ram") is None:
            continue
        a_lo = int(a["ram"], 16)
        a_hi = a_lo + int(a.get("reserved", a.get("bytes", 0)))
        if max(a_lo, lo) < min(a_hi, hi):
            return False
    print(f"  ledger: {pool} {mine[0].get('reserved')} -> {hi - lo} bytes")
    mine[0]["bytes"] = mine[0]["reserved"] = hi - lo
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return True


def build(work: Path, jp: str, out: str) -> None:
    for _ in range(20):
        print("+ build/build.py", flush=True)
        r = subprocess.run([sys.executable, "build/build.py", jp, out, "--skip-verify"],
                           cwd=work, capture_output=True, text=True)
        if r.returncode == 0:
            print("\n".join(l for l in r.stdout.splitlines() if "mismatch" not in l)[-3000:])
            return
        m = LEDGER_RE.search(r.stderr)
        if not (m and fit_ledger(work, m.group(1), int(m.group(2), 16), int(m.group(3), 16))):
            sys.stderr.write(r.stdout[-3000:] + r.stderr[-6000:])
            raise SystemExit("build failed")
    raise SystemExit("build failed: too many ledger refits")


def run(work: Path, *argv: str) -> None:
    print("+", " ".join(argv[:2]), flush=True)
    subprocess.run([sys.executable, *argv], cwd=work, check=True)


BASELINE = "63d481a0361c645d75a173233653f3d636204c14"   # regenerate_gamehanfont_atlas.BASELINE_COMMIT
KEEP = ("data/charmap.json", "data/font/atlas12.bin", "data/font/gamehanfont_cells.json",
        "data/font/idname_glyphs.json", "data/font/latin_glyphs.json")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--zh-rom", required=True, type=Path,
                    help="a Simplified ROM built from the current data (first renderB scan)")
    ap.add_argument("--fusion", required=True, type=Path,
                    help="fusion-pixel-12px-proportional-zh_hans.ttf")
    ap.add_argument("--muzai", required=True, type=Path, help="MuzaiPixel MZPXorig.ttf")
    ap.add_argument("--out", type=Path, default=REPO / f"sd-gundam-g-generation-{Z.HANT.name}.nds")
    args = ap.parse_args()
    rep = Z.check()
    if any(rep.values()):
        raise SystemExit("data/zh-hant is out of step with data/zh: run build/zh_hant/sync.py")
    jp, zh, mz, fp = (str(p.resolve()) for p in (args.jp, args.zh_rom, args.muzai, args.fusion))
    out = str(args.out.resolve())
    first = str(WORK.parent / f"{Z.HANT.name}-pass1.nds")

    # pass 1: the Traditional text over the make_font code table
    clone(WORK)
    counts, tp = materialize(WORK, Caves(WORK, jp, zh), stage_tables(jp))
    print("text:", counts)
    print("alias tokens re-aimed:", resolve_aliases(WORK, tp.promoted))
    cm = json.loads((FONT / "charmap.json").read_text(encoding="utf-8"))
    cm["two_byte_zh"] = dict(sorted(tp.trad.items(), key=lambda kv: kv[1]))
    (WORK / "data/charmap.json").write_text(json.dumps(cm, ensure_ascii=False, indent=1) + "\n",
                                            encoding="utf-8")
    shutil.copy(FONT / "atlas12.bin", WORK / "data/font/atlas12.bin")
    run(WORK, "build/encode_idcmd_details.py")
    run(WORK, "build/generate_idname_glyphs.py", "--font", mz, "--rom", zh, "--jp", jp)
    run(WORK, "build/encode_renderb_names.py", "--jp", jp)
    build(WORK, jp, first)

    # pass 2: the fork's own canonical re-layout (bands by surface, packed, payloads
    # re-aimed), the atlas redrawn, the renderB names re-scanned on the Traditional ROM
    base = WORK.parent / "base_atlas12.bin"
    base.write_bytes(subprocess.run(["git", "-C", str(REPO), "show",
                                     f"{BASELINE}:data/font/atlas12.bin"],
                                    check=True, capture_output=True).stdout)
    forms = "".join(json.loads((FONT / "font_report.json").read_text(encoding="utf-8"))
                    ["one_byte_forms"].values())
    atlas = ("build/zh_hant/fusion_atlas.py", "--fusion", fp, "--base-atlas", str(base),
             "--jp", jp, "--one-byte", forms)
    run(WORK, "build/relayout_renderA.py", first, "--jp", jp)
    run(WORK, *atlas)
    run(WORK, "build/generate_latin_glyphs.py", "--jp", jp)
    run(WORK, *atlas)
    run(WORK, "build/encode_idcmd_details.py")
    run(WORK, "build/zh_hant/make_force_hud.py", "--jp", jp)   # 478 labels from the final atlas
    run(WORK, "build/generate_cutin_labels.py", "--jp", jp, "--edition", "zh-hant")   # 4af, same
    run(WORK, "build/generate_spdef_labels.py", "--jp", jp, "--edition", "zh-hant")    # 320
    run(WORK, "build/generate_pack_labels.py", "--jp", jp, "--edition", "zh-hant")     # packed buttons
    run(WORK, "build/zh_hant/make_title_menu.py", "--jp", jp)  # 42d title buttons, same
    # the rest of the image text (icons, banners, pop-ups, titles): the Simplified generators with
    # the Traditional drawings (utils/edition.py); sprite labels copy tiles of the obj labels' 426
    for tool in ("icon_glyphs", "obj_labels", "sprite_labels", "event_exp_label", "italic_titles"):
        run(WORK, f"build/generate_{tool}.py", "--jp", jp, "--edition", "zh-hant")
    run(WORK, "build/zh_hant/make_jp_forms.py", "--jp", jp)    # 英數 / 記號 (43a), 萬 (48a)
    scan = first
    for _ in range(3):                  # renderB slots: re-scan until the table holds
        glyphs = (WORK / "data/font/idname_glyphs.json").read_bytes()
        run(WORK, "build/generate_idname_glyphs.py", "--font", mz, "--rom", scan, "--jp", jp)
        run(WORK, "build/encode_renderb_names.py", "--jp", jp)
        build(WORK, jp, out)
        if scan == out and (WORK / "data/font/idname_glyphs.json").read_bytes() == glyphs:
            break
        scan = out
    (FONT / "rom").mkdir(exist_ok=True)
    for rel in KEEP:
        shutil.copy(WORK / rel, FONT / "rom" / Path(rel).name)
    import ndspy.rom
    from utils import talk_blocks as TB      # narration rows (gate talk_block_rows)
    n, bad = TB.check_rom(ndspy.rom.NintendoDSRom.fromFile(jp), ndspy.rom.NintendoDSRom.fromFile(out))
    if bad:
        raise SystemExit("narration rows overflow Talk_DrawBlock:\n  " + "\n  ".join(bad[:20]))
    print(f"narration: {n} blocks within the JP rows and 18 codes a row")
    print("TEAM pool pinned at", repin_team_pool(WORK, jp), "bytes in the clone's check")
    print(f"wrote {args.out}; its font tables copied to {(FONT / 'rom').relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

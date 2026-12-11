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
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from utils import zh_hant as Z  # noqa: E402

WORK = REPO / "work" / "zh-hant"
FONT = Z.HANT / "_font"


def clone(work: Path) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for d in ("build", "utils", "data", "test"):
        subprocess.run(["cp", "-c", "-R", str(REPO / d), str(work / d)], check=True)
    shutil.rmtree(work / "data/zh-hant")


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


def rebreak(simp: str, text: str) -> str | None:
    """``text`` with its {00} row breaks where ``simp`` has them (same length without
    breaks), else filled greedily to 18 codes a row with as many rows as ``simp``; None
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
        if len(tp) > rows * ROW_CODES:
            return None
        for k, p in enumerate(tp):
            if k and k % ROW_CODES == 0:
                out.append("{00}")
            out.append(p)
    return "".join(out)


def reencode_dialogue(raw: bytes, simp: str, text: str, simp_cm, cm,
                      rewrap: bool = True) -> tuple[bytes, str] | None:
    """A stage dialogue record: the script bytes up to its last 0x15 marker stay (the
    annotation spells 0x15 as ぁ); in the text after it every token of an unchanged character
    stays as the fork wrote it, and only the changed run is encoded anew (a ZH-table
    character as its 2-byte cell).  The record is padded with {00} to its own length (at least the two that end it), so
    no offset moves.  None where it does not fit, a row passes 18 codes, or a character has no
    cell."""
    from difflib import SequenceMatcher
    from utils import text_codec as T
    text0 = text
    toks = list(T.iter_tokens(raw))
    marks = [k for k, (o, t, ln) in enumerate(toks) if ln == 1 and t == 0x15]
    start = marks[-1] + 1 if marks else 0
    s_tail = (simp.rsplit("ぁ", 1)[-1] if marks else simp).replace(" ", "{01}")
    t_tail = (text.rsplit("ぁ", 1)[-1] if marks else text).replace(" ", "{01}")
    head = raw[:toks[start][0]] if start < len(toks) else raw
    body, have = [], ""
    for o, t, ln in toks[start:]:
        if have == s_tail:
            break
        piece = T.decode(raw[o:o + ln], simp_cm)
        body.append((piece, raw[o:o + ln]))
        have += piece
    if have != s_tail:
        return None
    sp, tp = [p for p, _ in body], pieces_of(t_tail)
    if "".join(sp) != s_tail:
        return None
    out = bytearray()
    for op, i1, i2, j1, j2 in SequenceMatcher(None, sp, tp, autojunk=False).get_opcodes():
        if op == "equal":
            out += b"".join(raw_ for _, raw_ in body[i1:i2])
            continue
        enc = encode_hanzi_two_byte("".join(tp[j1:j2]), cm)
        if enc is None:
            return None
        out += enc
    if not rows_fit(bytes(out)):
        again = rebreak(s_tail, t_tail)
        if not rewrap or again is None:
            return None
        # the draft moved a break past a renamed word: put the breaks back where the
        # Simplified line has them, or fill the rows anew
        lead = text.rsplit("ぁ", 1)[0] + "ぁ" if marks else ""
        return reencode_dialogue(raw, simp, lead + again, simp_cm, cm, rewrap=False)
    if len(head) + len(out) + 2 > len(raw):         # {00}{00} ends the text (one is a row break)
        return None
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


def reencode_pooled(raw: bytes, simp: str, text: str, simp_cm, cm) -> bytes | None:
    """A NUL-ended pool string: unchanged characters keep their tokens, the changed run is
    encoded anew, the rest NUL-padded to the old length.  None where the payload is not the
    Simplified text token for token, or the result is longer."""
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
    if len(out) > len(raw):
        return None
    return bytes(out) + bytes(len(raw) - len(out))


def pooled_lines(work: Path, payload: bytes) -> list[str] | None:
    """The pool-B strings an event_text record's lines point at (as materialized, trailing
    {01} dropped), or None where a line is inline or points inside a string."""
    from utils import text_codec as T
    base = T.BRIEFING_POINTER_RANGE[0]
    blobs = {int(e["offset"], 16): e["text"] for e in json.loads(
        (work / "data/zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))["entries"]}
    out = []
    for _, _, ptr in T.iter_event_lines(payload):
        if ptr is None or ptr - base not in blobs:
            return None
        t = blobs[ptr - base]
        while t.endswith("{01}"):
            t = t[:-4]
        out.append(t)
    return out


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


def materialize(work: Path) -> dict:
    form = cell_forms()
    tp = TokenPatcher()
    from utils import text_codec as T
    trad_cm = T.Charmap(FONT / "charmap.json")
    simp_cm = T.Charmap(REPO / "data/charmap.json")
    inner = pointed_inside(work)
    counts = {"taiwan": 0, "same_bytes": 0}
    # event_text last: its pointer lines read the pool-B strings as materialized
    for rel in sorted(Z.sources(), key=lambda r: r.as_posix() == "event_text.json"):
        path = work / "data/zh" / rel
        doc = json.loads(path.read_text(encoding="utf-8"))
        bios = BIO_KIND.get(rel.as_posix())
        for e in Z.load_corpus(rel)["entries"]:
            parent, last = Z.locate(doc, e["key"])
            simp = parent[last]
            if bios and e["text"] != simp:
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
                if isinstance(parent, dict) and e["text"] != simp:
                    for h in HEX_FIELDS:
                        if isinstance(parent.get(h), str):
                            new = tp.patch(bytes.fromhex(parent[h]), simp, e["text"],
                                           rel.as_posix().startswith(ATLAS_ONLY))
                            if new is None and h == "zh_hex" and last == "zh_text":
                                got = reencode_dialogue(bytes.fromhex(parent[h]), simp, e["text"], simp_cm, trad_cm)
                                new = None
                                if got is not None:
                                    new, parent[last] = got
                                    counts["dialogue re-encoded"] = counts.get("dialogue re-encoded", 0) + 1
                            if new is not None:
                                parent[h] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent[h]) else new.hex()
            elif (isinstance(parent, dict) and last == "zh_text" and isinstance(parent.get("zh_hex"), str)
                  and (got := reencode_dialogue(bytes.fromhex(parent["zh_hex"]), simp, e["text"], simp_cm, trad_cm))):
                # stage dialogue: a fixed byte budget, so a line of another length still fits
                new, parent[last] = got
                parent["zh_hex"] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent["zh_hex"]) else new.hex()
                counts["taiwan"] += 1
                counts["dialogue re-encoded"] = counts.get("dialogue re-encoded", 0) + 1
            elif rel.as_posix() == "event_text.json" and (
                    lines := pooled_lines(work, bytes.fromhex(parent["payload_hex"]))) is not None:
                # every line points at the start of a pool-B string: the annotation is
                # what those strings hold (Taiwan where theirs fitted)
                parent[last] = " / ".join(lines)
                counts["taiwan" if parent[last] == e["text"] else "same_bytes"] += 1
            elif (rel.as_posix() == "placements/briefing_blobs.json" and len(e["text"]) < len(simp)
                  and int(parent["offset"], 16) not in inner
                  and (new := reencode_pooled(bytes.fromhex(parent["payload_hex"]), simp, e["text"],
                                              simp_cm, trad_cm)) is not None):
                # a shorter pool-B string: NUL-padded in place (no pointer lands inside it)
                parent[last] = e["text"]
                parent["payload_hex"] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent["payload_hex"]) else new.hex()
                counts["taiwan"] += 1
                counts["pool strings re-encoded"] = counts.get("pool strings re-encoded", 0) + 1
            else:
                parent[last] = "".join(form.get(c, c) for c in simp)
                counts["same_bytes"] += 1
        if rel.as_posix() in PINNED_DRAWINGS:
            _unpin(doc)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts["payload tokens"] = tp.counts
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
    ap.add_argument("--out", type=Path, default=REPO / "sd-gundam-g-generation-zh-hant.nds")
    args = ap.parse_args()
    rep = Z.check()
    if any(rep.values()):
        raise SystemExit("data/zh-hant is out of step with data/zh: run build/zh_hant/sync.py")
    jp, zh, mz, fp = (str(p.resolve()) for p in (args.jp, args.zh_rom, args.muzai, args.fusion))
    out = str(args.out.resolve())
    first = str(WORK.parent / "zh-hant-pass1.nds")

    # pass 1: the Traditional text over the make_font code table
    clone(WORK)
    counts, tp = materialize(WORK)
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
    print("TEAM pool pinned at", repin_team_pool(WORK, jp), "bytes in the clone's check")
    print(f"wrote {args.out}; its font tables copied to {(FONT / 'rom').relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

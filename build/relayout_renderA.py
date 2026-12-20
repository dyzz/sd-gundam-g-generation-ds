#!/usr/bin/env python3
"""Re-lay the renderA code table (data/charmap.json ``two_byte_zh``) contiguously.

The renderA table maps each character to ONE 12x12 atlas cell.  This tool
rebuilds it in canonical order and rewrites every committed payload to match:

* **ZH band (slot >= 2196)** — at least ``ZH_FREE`` cells of it stay free (a mode1-only
  hanzi goes to the block to keep them so); it holds every character some non-mode1 source draws
  (trampoline banks, dictionary edits, labels, chapter cards, hangar/library
  banks …) plus every non-hanzi: packed from 2196 upward with no holes, the
  non-hanzi first, then the hanzi in code-point order.  The free cells form
  one run at the top of the band.
* **renderA-only block (JP band)** — every hanzi only ``utils.capacity.MODE1_ONLY``
  sources draw (dialogue, briefings, events, cut-ins, barks, bios, ID details),
  in code-point order, in the highest JP-band cells no text draws
  (``utils.capacity.glyph_report`` jp_free, plus the cells the table itself
  holds now): it ends at 2195, right under the ZH band, so the table is one
  run and the free JP-band cells (its headroom) lie below it.  The renderB path never reads these numbers as atlas cells.

Characters nothing uses are unregistered (their cells return to the JP ROM's
own cell / a blank cell when the atlas is regenerated), the bank-only cells
(``two_byte_zh_bank``) disappear (every bank character is ZH-band now) and the
decode-only ``slot_chars_extra`` labels go (the regenerator blanks every free
ZH cell).

Payload rewrite, per source surface (``utils.capacity``):
* mode1 sources: every renderA token (ZH band or a JP-band registration) is
  re-aimed; event_text pointer lines (``iter_event_lines``) are never touched;
  stage ``script`` edits only inside their 0x15 text blocks (opened right after
  ``33 02 00 01|02`` or a ``00 00`` the edit wrote);
* other sources: ZH-band tokens only (a JP-band byte there is renderB / JP);
* mode0 system lists and renderB-name targets (utils/renderb_names) are not
  touched (the latter are re-encoded by build/encode_renderb_names.py);
* ``{SLOT:n}`` escapes in text fields follow the same rules.
Every rewritten text region decodes to the same text under the new table.
The trampoline support cave's 攻/全 literals (code patch 0x11C3F0) follow.

Then run: build/regenerate_gamehanfont_atlas.py, build/generate_latin_glyphs.py,
build/encode_idcmd_details.py, build/encode_renderb_names.py, the build and the
render-equivalence check (every text line renders the same pixels).

    python build/relayout_renderA.py BUILT.nds --jp JP.nds [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import ndspy.rom  # noqa: E402

from utils import capacity as C  # noqa: E402
from utils import renderb_names as RN  # noqa: E402
from utils import speaker_plate  # noqa: E402
from utils import text_codec as tc  # noqa: E402
from utils.extract import layout as L  # noqa: E402

DATA = REPO / "data"
CHARMAP = DATA / "charmap.json"
ZH = L.TRAMPOLINE_SPLIT                      # 2196
SLOTS = C.ATLAS_SLOTS                        # 4320
#: token-safe ZH-band cells the table leaves free: the English edition letters its text in them
#: (build/en/build_rom.py, 1..3 letters a cell) and does not fit in the 532 a full band left
ZH_FREE = 860
NOTE_KEYS = {"_about", "what", "why", "note", "vacated", "src"}
LEDGER = "placements/relocation_ledger.json"
#: sources whose text is renderB text (utils/renderb_names, utils/gallery_titles,
#: utils/system_text RENDERB_FILES): no byte of theirs is a renderA token.
#: Every utils.capacity.MODE0_ONLY source (name lists, description banks,
#: hangar parts) is one too.
RENDERB_TEXT = {"characters.json", "units.json", "gallery.json"}
#: sources whose strings only annotate bytes committed elsewhere (a placement
#: ``payload_hex``, a renderB name target): their hex is scanned, their text
#: is not a use; profile_index is a generated sort table (the names it lists are
#: drawn from characters / units)
#: (guide.json: guide.bin carries its own copies of the cells, build/generate_guide_glyphs.py)
ANNOTATED = {"ui.json", "profile_index.json", "guide.json", "placements/stage_titles.json"} | {f"placements/{p}.json" for p in RN.POOLS}
#: sources that feed only mode1 pools (idcmd_details -> idcmd_detail_* pools)
MODE1_FEEDS = {"idcmd_details.json"}
#: BG / OBJ label painters: they copy a character's 12x12 cell into tile art
#: at build time, so the character needs a cell (either band), not a token
PAINTERS = {"battle_system_menu.json", "map_command_menu.json", "pack_menu_labels.json",
            "italic_titles.json", "obj_labels.json", "sprite_labels.json", "cutin_labels.json",
            "spdef_labels.json"}
#: system_text.json by section: win / lose conditions are mode1 (g_CondTexts),
#: terrain names are renderB text
SYSTEM_TEXT = "system_text.json"
SYSTEM_TEXT_ROLE = {"conditions": "mode1", "terrain": None}
SUPPORT_CAVE = "0x11C3F0"
SUPPORT_CAVE_CHARS = "攻全"
HANZI = re.compile(r"[㐀-鿿豈-﫿]")


def is_hanzi(ch: str) -> bool:
    return bool(HANZI.fullmatch(ch))


def safe(slot: int) -> bool:
    return ((slot - 224) & 0xFF) not in (0x00, 0x15)


def mode1(rel: str) -> bool:
    return C._rel_match(rel, C.MODE1_ONLY)


def renderb(rel: str) -> bool:
    return rel in RENDERB_TEXT or C._rel_match(rel, C.MODE0_ONLY)


def mode1_field(rel: str, o) -> bool:
    """Is the hex field of object ``o`` drawn by mode1 readers only?  A source
    of utils.capacity.MODE1_ONLY, or a chapter-card record of stage_titles
    (``surface`` "stage")."""
    return mode1(rel) or (rel == C.STAGE_TITLES and isinstance(o, dict)
                          and o.get("surface") == "stage")


# ---------------------------------------------------------------------------
# walking the sources
# ---------------------------------------------------------------------------

def documents():
    for p in sorted((DATA / "zh").rglob("*.json")):
        rel = str(p.relative_to(DATA / "zh"))
        if rel.startswith("files/graphics/") or rel == LEDGER:
            continue
        yield rel, p


def hex_fields(rel, doc):
    """(locator, dict, key) of every writable hex field."""
    stack = [(doc, ())]
    while stack:
        o, loc = stack.pop()
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and k.endswith("hex") and not k.startswith(("jp", "old")):
                    yield loc, o, k
                elif isinstance(v, (dict, list)):
                    stack.append((v, loc + (k,)))
        elif isinstance(o, list):
            for i, x in enumerate(o):
                stack.append((x, loc + (i,)))


def text_fields(doc):
    """(dict|list, key) of every string field that is not hex, a note or JP."""
    stack = [doc]
    while stack:
        o = stack.pop()
        items = o.items() if isinstance(o, dict) else enumerate(o)
        for k, v in items:
            if isinstance(k, str) and (k in NOTE_KEYS or k.startswith("jp") or k.endswith("hex")):
                continue
            if isinstance(v, str):
                yield o, k
            elif isinstance(v, (dict, list)):
                stack.append(v)


def is_target(rel, loc, skip):
    return (rel.startswith("placements/") and len(loc) == 2 and loc[0] == "entries"
            and (rel[len("placements/"):-len(".json")], loc[1]) in skip)


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------

def text_role(rel: str, doc) -> list[tuple[str, str]]:
    """(text, role) of every string of ``doc`` that is a use of the renderA
    table.  Roles: "mode1" (a mode1 reader draws it), "cell" (a painter copies
    the cell), "shared" (a trampoline reader may draw it: ZH band).  renderB
    text and annotations are no use at all."""
    if renderb(rel) or rel in ANNOTATED:
        return []
    if rel == SYSTEM_TEXT:
        out = []
        for key, role in SYSTEM_TEXT_ROLE.items():
            if role:
                out += [(o[k], role) for o, k in text_fields(doc[key])]
        return out
    role = ("mode1" if mode1(rel) or rel in MODE1_FEEDS else
            "cell" if rel in PAINTERS else "shared")
    return [(o[k], role) for o, k in text_fields(doc)]


def usage(cm: dict) -> dict[str, set[tuple[str, str]]]:
    """{character: {(source, role)}} over data/zh: the strings of ``text_role``
    and every renderA token of a writable hex field (a ZH-band token anywhere,
    a JP-band registration in a mode1 field).  A use whose role is "shared"
    keeps the character in the ZH band."""
    tz = {c: int(s) for c, s in cm["two_byte_zh"].items()}
    s2c = {s: c for c, s in tz.items()}
    s2c.update({int(s): c for c, s in cm.get("two_byte_zh_bank", {}).items()})
    chars = set(tz)
    use: dict[str, set[tuple[str, str]]] = {c: set() for c in chars}
    for c in SUPPORT_CAVE_CHARS:           # Thumb literals of code patch 0x11C3F0
        if c in use:
            use[c].add((f"code_patches {SUPPORT_CAVE}", "shared"))
    for name in speaker_plate.names(DATA):  # renderB text everywhere else; the dialogue plate draws it
        for c in set(name) & chars:
            use[c].add(("characters.json (speaker plate)", "mode1"))
    skip = RN.skip_entries()
    for rel, p in documents():
        doc = json.loads(p.read_text(encoding="utf-8"))
        for v, role in text_role(rel, doc):
            for c in set(v) & chars:
                use[c].add((rel, role))
            for m in re.findall(r"\{SLOT:(\d+)\}", v):
                if int(m) in s2c and (int(m) >= ZH or role == "mode1"):
                    use[s2c[int(m)]].add((rel, role))
        if renderb(rel):
            continue
        for loc, o, k in hex_fields(rel, doc):
            if is_target(rel, loc, skip):
                continue
            try:
                raw = bytes.fromhex(o[k])
            except ValueError:
                continue
            m1 = mode1_field(rel, o)
            for a, b in regions_of(rel, o, raw):
                for _o, t, n in tc.iter_tokens(raw[a:b]):
                    s = t - 0xE000 + 224
                    if n == 2 and 0xE000 <= t < 0xF000 and s in s2c and (s >= ZH or m1):
                        use[s2c[s]].add((rel, "mode1" if m1 else "shared"))
    return use


def shared(uses) -> bool:
    return any(role == "shared" for _rel, role in uses)


def promotions(cm: dict) -> dict[str, set[str]]:
    """Decode-only ZH cells (``slot_chars_extra``) whose character is not
    registered but whose token a text region draws: {char: sources}.  They
    become registered characters (one GameHanFont cell like every other)."""
    tz = cm["two_byte_zh"]
    extra = {int(s): c for s, c in cm.get("slot_chars_extra", {}).items()
             if int(s) >= ZH and c not in tz and is_hanzi(c)}
    out: dict[str, set[str]] = {}
    for rel, p in documents():
        if renderb(rel):
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        for _loc, o, k in hex_fields(rel, doc):
            try:
                raw = bytes.fromhex(o[k])
            except ValueError:
                continue
            for s, e in regions_of(rel, o, raw):
                for _o, t, n in tc.iter_tokens(raw[s:e]):
                    slot = t - 0xE000 + 224
                    if n == 2 and 0xE000 <= t < 0xF000 and slot in extra:
                        out.setdefault(extra[slot], set()).add(rel)
    return out


def referenced_jp_cells(cm: dict) -> set[int]:
    """JP-band slots committed text draws as JP glyphs: every ``{SLOT:n}``
    escape and every glyph token of a text region, except a mode1 source's
    token of a registered character (its own cell, which moves).  The block
    never takes one (2026-12-09: the weapon list's 主动炮 / 巨炮改 and the
    dictionary's D+细胞 drew mints 唐 / 乐 / 寄 painted over 924 / 472 / 237)."""
    tz = {int(s) for s in cm["two_byte_zh"].values()}
    skip = RN.skip_entries()
    out: set[int] = set()
    for rel, p in documents():
        # renderB text: a JP-band number there is a renderB cell
        if renderb(rel):
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        if rel.startswith("placements/") and isinstance(doc.get("entries"), list):
            doc = {**doc, "entries": [e for n, e in enumerate(doc["entries"])
                                      if (rel[len("placements/"):-len(".json")], n) not in skip]}
        # an annotation's escape describes bytes the hex scan below reads
        for o, k in ([] if rel in ANNOTATED else text_fields(doc)):
            own = mode1_field(rel, o)
            for m in re.findall(r"\{SLOT:(\d+)\}", o[k]):
                n = int(m)
                if n < ZH and not (own and n in tz):
                    out.add(n)
        for _loc, o, k in hex_fields(rel, doc):
            try:
                raw = bytes.fromhex(o[k])
            except ValueError:
                continue
            own = mode1_field(rel, o)
            for a, b in regions_of(rel, o, raw):
                for _o, t, n in tc.iter_tokens(raw[a:b]):
                    s = t - 0xE000 + 224
                    if n == 2 and 0xE000 <= t < 0xF000 and s < ZH and not (own and s in tz):
                        out.add(s)
    return out


def menu_help() -> set[str]:
    """The characters of the briefing-bank strings ui.json points at (the BackStage menu help).
    Gate pool_trampoline_tokens holds every ``ptr`` string of ui.json to the ZH band."""
    bank = json.loads((DATA / "zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))
    base = int(bank["ram_base"], 16)
    ptrs = {int(p, 16) for p in re.findall(r'"ptr": "(0x[0-9A-Fa-f]+)"',
                                           (DATA / "zh/ui.json").read_text(encoding="utf-8"))}
    return {c for e in bank["entries"] if base + int(e["offset"], 16) in ptrs for c in e["text"]}


def plan(cm: dict, built: Path, jp: Path) -> tuple[dict[str, int], list[str]]:
    promote = promotions(cm)
    if promote:
        print(f"promoting decode-only cells to registered characters: {''.join(sorted(promote))}")
    cm = {**cm, "two_byte_zh": {**cm["two_byte_zh"], **{c: -1 for c in promote}}}
    tz = {c: int(s) for c, s in cm["two_byte_zh"].items()}
    use = usage(cm)
    for c, rels in promote.items():
        use[c] |= {(r, "shared") for r in rels}
    unused = sorted(c for c in tz if not use[c])
    live = [c for c in tz if use[c]]
    # a hanzi no trampoline reader draws may live in either band (the two
    # bands of the renderA table draw the same on the mode1 path): it keeps
    # the band it is in, so a re-layout moves a character only when a new use
    # forces it into the ZH band, or when the band is short of ZH_FREE cells:
    # then its last mode1-only hanzi go to the block
    # (never one of ui.json or of a briefing-bank string it points at: the menu help)
    only1 = [c for c in live if is_hanzi(c) and not shared(use[c])]
    block_set = {c for c in only1 if 0 <= tz[c] < ZH}
    menu = menu_help()
    movable = sorted(c for c in only1 if c not in menu and "ui.json" not in {rel for rel, _role in use[c]})
    over = len(live) - len(block_set) - (sum(map(safe, range(ZH, SLOTS))) - ZH_FREE)
    if over > 0:
        block_set |= set([c for c in movable if c not in block_set][-over:])
    only1 = sorted(block_set)
    rest = [c for c in live if c not in block_set]
    order = sorted((c for c in rest if not is_hanzi(c)), key=ord) + \
        sorted((c for c in rest if is_hanzi(c)), key=ord)
    zh_slots = [s for s in range(ZH, SLOTS) if safe(s)]
    if len(order) > len(zh_slots):
        raise SystemExit(f"{len(order)} shared characters exceed the ZH band ({len(zh_slots)})")

    protected = referenced_jp_cells(cm)
    a9 = bytes(ndspy.rom.NintendoDSRom.fromFile(str(built)).arm9)
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(jp))
    j9 = bytes(jrom.arm9)
    rep = C.glyph_report(a9, j9, DATA, jp_file=jrom.getFileByName)
    held = {s for s in tz.values() if s < ZH}
    cand = sorted(s for s in (rep["_sets"]["jp_free"] | held) - protected if safe(s))
    n = len(only1)
    if n > len(cand):
        raise SystemExit(f"{n} renderA-only characters, {len(cand)} free JP-band cells")
    # the n highest free cells: the block ends at 2195, right under the ZH
    # band, so the renderA table is one run and its free cells stay below it
    block = cand[len(cand) - n:]
    new = {c: s for c, s in zip(order, zh_slots)}
    new.update({c: s for c, s in zip(only1, block)})
    for c in SUPPORT_CAVE_CHARS:
        if new[c] < ZH:
            raise SystemExit(f"{c!r} (support cave literal) left the ZH band")
    drawn = sum(1 for c in order if shared(use[c]) or not is_hanzi(c))
    print(f"ZH band: {drawn} characters a trampoline reader draws (or non-hanzi), "
          f"{len(order) - drawn} mode1-only hanzi")
    print(f"ZH band: {len(order)} chars at {ZH}..{zh_slots[len(order) - 1]} "
          f"({len(zh_slots) - len(order)} free above); renderA-only block: {n} chars at "
          f"{block[0] if block else '-'}..{block[-1] if block else '-'}; "
          f"unregistered {len(unused)}: {''.join(unused)}")
    return new, unused


# ---------------------------------------------------------------------------
# rewrite
# ---------------------------------------------------------------------------

class Remap:
    def __init__(self, cm: dict, new: dict[str, int]):
        # decode-only ZH cells whose label is a registered character: legacy
        # tokens of that character (a duplicate cell), re-aimed at its one cell
        self.old = {int(s): c for s, c in cm.get("slot_chars_extra", {}).items()
                    if int(s) >= ZH and c in new}
        self.old.update({int(s): c for c, s in cm["two_byte_zh"].items()})
        self.old.update({int(s): c for c, s in cm.get("two_byte_zh_bank", {}).items()})
        self.new = new
        self.inv = {v: c for c, v in new.items()}
        self.count = 0

    @staticmethod
    def labels(raw: bytes, table: dict[int, str]) -> list:
        """Token list with ZH-band glyphs as characters, everything else as bytes."""
        out = []
        for o, t, n in tc.iter_tokens(raw):
            s = t - 0xE000 + 224
            out.append(table[s] if n == 2 and 0xE000 <= t < 0xF000 and s >= ZH else raw[o:o + n])
        return out

    def slot(self, s: int, m1: bool, where: str) -> int:
        if s >= ZH or (m1 and s in self.old):
            if s not in self.old:
                raise SystemExit(f"{where}: ZH-band token {s} draws no registered character")
            c = self.old[s]
            if c not in self.new:
                raise SystemExit(f"{where}: {c!r} (slot {s}) is in use but was unregistered")
            return self.new[c]
        return s

    def region(self, raw: bytes, m1: bool, where: str) -> bytes:
        out = bytearray()
        for _o, t, n in tc.iter_tokens(raw):
            if n == 2 and 0xE000 <= t < 0xF000:
                s = t - 0xE000 + 224
                ns = self.slot(s, m1, where)
                if ns != s:
                    self.count += 1
                out += tc.encode_slot(ns)
            else:
                out += raw[_o:_o + n]
        return bytes(out)

    def escapes(self, text: str, m1: bool, where: str) -> str:
        def sub(m):
            s = int(m.group(1))
            return "{SLOT:%d}" % self.slot(s, m1, where)
        return re.sub(r"\{SLOT:(\d+)\}", sub, text)


has_window_command = C.has_window_command
script_regions = C.script_regions
regions_of = C.regions_of


def rewrite_hex(rel: str, loc, o: dict, k: str, rm: Remap, old_cm, new_cm) -> bool:
    raw = bytes.fromhex(o[k])
    m1 = mode1_field(rel, o)
    where = f"{rel}{list(loc)}.{k}"
    regions = regions_of(rel, o, raw)
    out = bytearray(raw)
    for s, e in sorted(regions, reverse=True):
        piece = rm.region(raw[s:e], m1, where)
        if len(piece) != e - s:
            raise SystemExit(f"{where}: length drift")
        if m1:      # every glyph token of a mode1 region is atlas text
            want = rm.escapes(tc.decode(raw[s:e], old_cm), m1, where)
            got = tc.decode(piece, new_cm)
        else:       # JP-band bytes there are renderB / JP, compared as numbers
            want, got = rm.labels(raw[s:e], rm.old), rm.labels(piece, rm.inv)
        if got != want:
            raise SystemExit(f"{where}: decode drift {want[:40]!r}")
        out[s:e] = piece
    if bytes(out) != raw:
        o[k] = bytes(out).hex()
        return True
    return False


def rewrite_sources(cm: dict, new: dict[str, int], dry: bool) -> None:
    new_cm_doc = new_charmap(cm, new)
    tmp = REPO / ".relayout_charmap.json"
    tmp.write_text(json.dumps(new_cm_doc, ensure_ascii=False), encoding="utf-8")
    try:
        new_cm = tc.Charmap(tmp)
    finally:
        tmp.unlink()
    old_cm = tc.Charmap(CHARMAP)
    rm = Remap(cm, new)
    skip = RN.skip_entries()
    files = 0
    for rel, p in documents():
        if renderb(rel):
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        changed = False
        for loc, o, k in list(hex_fields(rel, doc)):
            if is_target(rel, loc, skip) or not o[k]:
                continue
            changed |= rewrite_hex(rel, loc, o, k, rm, old_cm, new_cm)
        for o, k in list(text_fields(doc)):
            v = rm.escapes(o[k], mode1_field(rel, o), rel)
            if v != o[k]:
                o[k] = v
                changed = True
        if changed:
            files += 1
            if not dry:
                indent = 1 if p.read_text(encoding="utf-8").startswith('{\n "') else 2
                p.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + "\n",
                             encoding="utf-8")
    print(f"re-aimed {rm.count} tokens in {files} source files")

    cp_path = DATA / "patches/code_patches.json"
    cp = json.loads(cp_path.read_text(encoding="utf-8"))
    entry = next(e for e in cp["entries"] if e["file_offset"] == SUPPORT_CAVE)
    code = bytearray.fromhex(entry["new_hex"])
    for c in SUPPORT_CAVE_CHARS:
        o, n = int(cm["two_byte_zh"][c]), new[c]
        pat = bytes([o >> 6, 0x21, 0x89, 0x01, o & 63, 0x31])
        if code.count(pat) != 1:
            raise SystemExit(f"support cave literal for {c!r} ({o}) not found once")
        at = code.index(pat)
        code[at:at + 6] = bytes([n >> 6, 0x21, 0x89, 0x01, n & 63, 0x31])
    entry["new_hex"] = code.hex()
    if not dry:
        cp_path.write_text(json.dumps(cp, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def new_charmap(cm: dict, new: dict[str, int]) -> dict:
    out = {}
    for k, v in cm.items():
        if k == "two_byte_zh":
            out[k] = {c: s for c, s in sorted(new.items(), key=lambda x: x[1])}
        elif k in ("two_byte_zh_bank", "slot_chars_extra"):
            continue                 # retired: one table, one cell per character
        else:
            out[k] = v
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("built", type=Path, help="ROM built from the current tree")
    ap.add_argument("--jp", type=Path, required=True, help="original JP ROM")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cm = json.loads(CHARMAP.read_text(encoding="utf-8"))
    new, _unused = plan(cm, args.built, args.jp)
    rewrite_sources(cm, new, args.dry_run)
    if not args.dry_run:
        CHARMAP.write_text(json.dumps(new_charmap(cm, new), ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8")
        print("wrote data/charmap.json; now regenerate the atlas and the encoders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

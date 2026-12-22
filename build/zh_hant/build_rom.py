#!/usr/bin/env python3
"""Build a Traditional Chinese (Taiwan) ROM in a clone of this checkout (work/zh-hant/).

The clone gets:
* the Traditional text: every data/zh string takes its corpus text (materialize);
* the Traditional 12x12 font (data/zh-hant/_font/charmap.json + atlas12.bin, from
  build/zh_hant/make_font.py);
* the renderB name glyphs regenerated from the Traditional names by the fork's own
  tools (build/encode_idcmd_details.py, build/generate_idname_glyphs.py,
  build/encode_renderb_names.py), with the MuzaiPixel font.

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
sys.path[:0] = [str(REPO), str(REPO / "build")]
from utils import zh_hant as Z  # noqa: E402

WORK = REPO / "work" / Z.HANT.name
FONT = Z.HANT / "_font"


def clone(work: Path) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for d in ("build", "utils", "data", "test"):
        # a copy-on-write clone where the file system has one: -c on macOS, --reflink on Linux
        cow = ["-c"] if sys.platform == "darwin" else ["--reflink=auto"]
        subprocess.run(["cp", *cow, "-R", str(REPO / d), str(work / d)], check=True)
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
# laid out anew by build/text_layout.py
LAID_OUT = ("stages/", "event_text.json", "files/battle/cutin_quotes.json", "placements/stage_titles.json")
ATLAS_ONLY = ("stages/", "files/barks/", "files/library/",
              "placements/briefing_blobs.json", "placements/idcmd_detail_pool.json",
              "placements/idcmd_detail_overflow.json")


# Text the build (or the encoders of pass 1/2) encodes from its annotation into packed banks:
# barks and effect records grow (utils/data_files.bark_layout / bank_layout), hangar texts and
# the development-tree names are laid out anew, ID details and names go to their own banks.
# A string of another length is simply taken; a bank that overflows fails the build.
ENCODED_AT_BUILD = ("files/barks/", "files/battle/", "files/hangar/", "files/system/",
                    "files/library/weapon_names.json",
                    "guide.json", "idcmd_details.json", "team_attack.json", "system_text.json")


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
                if k == "hex" and "jp" in node and "zh" not in node:
                    continue        # a name list entry kept in Japanese: the source file's bytes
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
        if path.relative_to(work / "data/zh").as_posix().startswith(("stages/", "event_text.json")):
            continue        # laid out in this table; script bytes and pointers are not tokens
        doc = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and doc.get("format") == "graphics":
            continue        # pixels: a byte pair may look like a token (444.bin, SE模式)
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


def name_bytes(work: Path, text: str) -> int:
    """the bytes of a renderB string, its NUL included"""
    from utils import renderb_names as RN

    def width(ch: str) -> int:
        try:
            return len(RN.encode(ch, work / "data"))
        except Exception:               # a glyph the regenerated face adds: one 2-byte token
            return 2
    return sum(map(width, text)) + 1


def cheat_label(work: Path, entries: list[dict], rec: dict, text: str) -> None:
    """A 金手指 page label of another length: only the cheat cave's address table names it.
    It stays in place where it fits, else it moves past the pool's last entry and the cave's one
    word for it (and its ``string_refs``) is re-aimed. build/encode_renderb_names.py writes the bytes."""
    from utils import arm9_layout as AL
    need = name_bytes(work, text)
    if need <= len(rec["payload_hex"]) // 2:
        return
    lo, hi = AL.ATLAS_TAIL_LABELS_BAND
    at = max(int(e["offset"], 16) + len(e["payload_hex"]) // 2 for e in entries)
    if lo + at + need > hi:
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
    rec["offset"], rec["payload_hex"] = f"0x{at:X}", "00" * need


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

    need = name_bytes(work, text)
    if need <= end - ptr:
        return "names in place"
    at = caves.take(need)
    if at is None:
        return None
    caves.added.append({"offset": f"0x{at - caves.BASE:X}", "text": text, "payload_hex": "00" * need})
    caves.moved[ptr] = 0x02000000 + at
    rec["ptr"] = f"0x{caves.moved[ptr]:X}"
    return "names moved"


def materialize(work: Path, jp_rom: str, caves: Caves | None = None) -> tuple[dict, TokenPatcher]:
    """The corpus over the clone's data/zh.  Stage lines, event text, cut-ins and chapter titles are laid
    out anew (build/text_layout.py, as build/import_zh.py does for the Simplified text); bios and
    the surfaces the build encodes take the text; any other payload is patched token by token."""
    import reflow_bios
    from import_master import Japanese, stage_edits
    from text_layout import Layout
    from utils import text_codec as T
    form, tp = cell_forms(), TokenPatcher()
    cm, jp = T.Charmap(FONT / "charmap.json"), Japanese(Path(jp_rom))
    lay = None
    starts: dict[str, dict[str, int]] = {}
    for stem, e, _at, _payload, start in stage_edits(jp):
        starts.setdefault(stem, {})[e["jp_offset"]] = start
    counts, kept = Counter(), []

    def load(rel: str) -> dict:
        return json.loads((work / "data/zh" / rel).read_text(encoding="utf-8"))

    def save(rel: str, doc) -> None:
        (work / "data/zh" / rel).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # what is laid out comes after the surfaces that move characters to the ZH band, and event_text
    # last: its strings go around the menu help and the chapter cards of the same bank
    for rel in sorted(Z.sources(), key=lambda r: (r.as_posix().startswith(LAID_OUT), r.as_posix() == "event_text.json")):
        name, doc = rel.as_posix(), load(rel.as_posix())
        if lay is None and name.startswith(LAID_OUT):
            for slot, new in tp.promoted.items():
                cm.two_byte_zh[cm.slot_to_char[slot]] = cm.stage_zh[cm.slot_to_char[slot]] = new
                cm.slot_to_char[new] = cm.slot_to_char[slot]
            lay = Layout(cm, (FONT / "atlas12.bin").read_bytes())
        stage = starts.get(rel.stem, {}) if name.startswith("stages/") else {}
        for e in Z.load_corpus(rel)["entries"]:
            parent, last = Z.locate(doc, e["key"])
            simp, text = parent[last], e["text"]
            record = isinstance(parent, dict)
            if (name in ("event_text.json", "placements/stage_titles.json") or name.startswith("files/library/")
                    and name.endswith("_bios.json") or stage and parent.get("jp_offset") in stage):
                parent[last] = text                 # laid out below, or encoded by the build
                counts["laid out"] += 1
            elif name == "files/battle/cutin_quotes.json":
                parent[last] = text                 # the bank and its offset table are packed from the records
                if text != simp:
                    parent["zh_hex"] = lay.encode(text).hex()
                counts["laid out"] += 1
            elif len(text) == len(simp):
                parent[last] = text
                counts["same length"] += 1
                if text == simp:
                    continue
                if not name.startswith(ATLAS_ONLY):
                    tp.promote_text(simp, text)
                for h in HEX_FIELDS if record else ():
                    if not isinstance(parent.get(h), str):
                        continue
                    new = tp.patch(bytes.fromhex(parent[h]), simp, text, name.startswith(ATLAS_ONLY))
                    if new is not None:
                        parent[h] = new.hex().upper() if any(ch in "ABCDEF" for ch in parent[h]) else new.hex()
                    elif (h == "zh_hex" and last == "zh_text") or name == "placements/briefing_blobs.json":
                        # a payload the game draws as stored keeps its bytes: say what they draw
                        parent[last] = "".join(form.get(c, c) for c in simp)
                        kept.append(f"{rel}:{e['key']} {text}")
            elif name == "placements/atlas_tail_labels.json" and "cheat_page" in parent:
                cheat_label(work, doc["entries"], parent, text)
                parent[last] = text
                counts["cheat page labels re-encoded"] += 1
            elif encoded_at_build(name, e["key"], parent):
                parent[last] = text
                counts["other length, encoded by the build"] += 1
            elif (caves is not None and record and isinstance(parent.get("ptr"), str)
                  and (home := name_home(work, caves, parent, text)) is not None):
                # a renderB name of another length, encoded from this text by the build
                parent[last] = text
                counts[home] += 1
            else:
                parent[last] = "".join(form.get(c, c) for c in simp)
                counts["cell forms"] += 1
                if not name.startswith(DERIVED_POOLS):
                    kept.append(f"{rel}:{e['key']} {text}")
        if stage:
            lines = [lay.line(e, stage[e["jp_offset"]], e["zh_text"].rsplit("ぁ", 1)[-1], f"{rel.stem} {e['jp_offset']}")
                     for e in doc["edits"] if e["jp_offset"] in stage]
            over = lay.fit_stage(rel.stem, jp.file(rel.stem + ".bin"), doc, lines)
            if over:
                raise SystemExit(f"{rel.stem}: {over} B over the stage buffer: shorten lines in the text master")
        elif name == "event_text.json":
            bank = load("placements/briefing_blobs.json")
            fragments = [json.loads((work / "data" / f).read_text(encoding="utf-8")) for f in bank.get("fragments", [])]
            lay.lay_events(doc, bank, fragments, {e["offset"]: e["zh"].split(" / ") for e in doc["entries"]})
            save("placements/briefing_blobs.json", bank)
        elif name == "placements/stage_titles.json":
            labels = load("placements/atlas_tail_labels.json")
            lay.lay_slots(doc, labels)
            lay.lay_cards(doc)
            save("placements/atlas_tail_labels.json", labels)
        elif name.endswith("_bios.json"):
            kind = "unit" if "unit" in name else "char"
            for r in doc["records"]:
                if r.get("zh"):
                    quote, pages = reflow_bios.parse(r["zh"])
                    if bad := reflow_bios.problems({"quote": quote, "pages": pages}, kind, cm):
                        raise SystemExit(f"{name} {r['index']}: {'; '.join(bad)}")
        if name in PINNED_DRAWINGS:
            _unpin(doc)
        save(name, doc)
    if caves is not None and caves.moved:
        doc = load("placements/resident_caves.json")
        doc["entries"] += caves.added
        doc["entries"].sort(key=lambda x: int(x["offset"], 16))
        save("placements/resident_caves.json", doc)
        counts["name pointers re-aimed"] = reaim_pointers(work, caves.moved)
        counts["old name homes dropped"] = drop_vacated(work, set(caves.moved))
    for line in kept:
        print("KEPT in the Simplified wording:", line)
    print("\n".join(lay.notes))
    print("payload tokens:", tp.counts)
    print("moved to the ZH band:", "".join(c for c, x in tp.trad.items() if x in tp.promoted.values()))
    return dict(counts), tp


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
    counts, tp = materialize(WORK, jp, Caves(WORK, jp, zh))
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
    run(WORK, "build/generate_guide_glyphs.py", "--fusion", fp, "--jp", jp)
    build(WORK, jp, first)

    # pass 2: the fork's own canonical re-layout (bands by surface, packed, payloads
    # re-aimed), the atlas redrawn, the renderB names re-scanned on the Traditional ROM
    base = WORK.parent / f"{Z.HANT.name}-base_atlas12.bin"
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
    run(WORK, "build/generate_guide_glyphs.py", "--fusion", fp, "--jp", jp)      # guide.bin's own cells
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

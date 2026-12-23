"""English dictionary macros: reclaim DICT_TEXT entries that no kept text can reach and
refill them with English phrases (docs/EN.md, "Dictionary macros").

The dialogue font (font1, the atlas path) expands a code >= 0xF000 into entry
code - 0xF000 of g_TextMacroTables[1] (DICT_TEXT, 0x0212D770: u16 byte offsets from the
table start, then 0-terminated byte strings). Text_PushCode / Text_ParseString
(inf_E.c:836-862) are the only readers, and Text_FormatAndDraw's %C (bs_A.c:605) is the
only path that pushes a code from code: no format string in the game uses it.

An entry is live if a text the English build keeps references it, directly or through
another live entry. The sources are every text the code reads with font1 or with an
unproven font (text/inventory/code_text_sources.tsv in the sdgundam repo):
  * the fork's own sources (data/zh, all of them, the dialogue English replaces included);
  * JP bytes the fork keeps (capacity.jp_kept) and every ARM9 pointer string;
  * the ARM9 script library and string pool, scanned as text runs end to end;
  * the text data files (barks, cut-ins, bios, names, EV titles), scanned end to end;
  * stage files: every display block a linear or candidate scan finds in the JP bytes
    outside the fork's edits (unreachable templates included);
  * any entry holding a byte an ARM9 word points at.
The rest are free: their payload bytes take the English phrases.
"""
from __future__ import annotations

import collections
import json
import re
import struct
from pathlib import Path

from . import capacity, data_files
from . import text_codec as tc
from .extract import walkers as W

RAM = 0x02000000
MACRO_TABLES = 0x16B868                     # g_TextMacroTables (file offset): [0] font0, [1] font1
F_BASE = 0xF000
ARM9_TEXT = ((0x194000, 0x1AE000),          # ARM9 script library (BackStage, EV, unlock notes)
             (0x14ACAA, 0x14B58C))          # ARM9 string pool
ENGLISH_FILES = ("1dc.bin", "0.bin", "1.bin", "1dd.bin", "1de.bin", "c4f.bin", "31e.bin",
                 "322.bin", "323.bin", "b38.bin", "b39.bin", "43f.bin", "440.bin",
                 "44a.bin", "b40.bin", "b74.bin", "324.bin", "c4b.bin")  # rewritten whole by the English build
#: name lists the English build rewrites but whose "hex" entries (JP bytes) it keeps: only those
#: entries are scanned (every "zh" entry has English)
KEPT_HEX_LISTS = ("44a.bin", "b40.bin", "b74.bin")
EXTRA_TEXT_FILES = ("322.bin", "323.bin", "b38.bin", "b39.bin", "43f.bin", "440.bin")
ZH_STAGES = Path(__file__).resolve().parents[1] / "data/zh/stages"


class Dict:
    def __init__(self, arm9: bytes | bytearray):
        arm9 = bytes(arm9)
        self.base = struct.unpack_from("<I", arm9, MACRO_TABLES + 4)[0] - RAM
        self.n = struct.unpack_from("<H", arm9, self.base)[0] // 2
        self.offs = list(struct.unpack_from(f"<{self.n}H", arm9, self.base))
        ex = tc.make_macro_expander(arm9, self.base)
        self.body = [ex(i) or b"" for i in range(self.n)]
        self.span = [(self.base + o, self.base + o + len(b) + 1) for o, b in zip(self.offs, self.body)]
        self.lo = self.base + 2 * self.n
        self.hi = max(e for _s, e in self.span)

    def refs(self, raw: bytes, acc: set[int]) -> set[int]:
        i = 0
        while i < len(raw):
            b = raw[i]
            if b >= 0xE0 and i + 1 < len(raw):
                t = (b << 8) | raw[i + 1]
                if t >= F_BASE and t - F_BASE < self.n:
                    acc.add(t - F_BASE)
                i += 2
            else:
                i += 1
        return acc

    def closure(self, seeds: set[int]) -> set[int]:
        live, todo = set(seeds), list(seeds)
        while todo:
            for k in self.refs(self.body[todo.pop()], set()) - live:
                live.add(k)
                todo.append(k)
        return live


def _runs(d: Dict, raw: bytes, acc: set[int], lo: int = 0, hi: int | None = None):
    for s, n in W.text_runs(raw, lo, hi):
        d.refs(raw[s:s + n], acc)


def stage_leftovers(jrom) -> dict[str, bytes]:
    """JP stage files with the fork's edits blanked: the bytes the fork never rewrote"""
    out = {}
    for src in sorted(ZH_STAGES.glob("_STG*.json")):
        raw = bytearray(jrom.getFileByName(src.stem + ".bin"))
        for e in json.loads(src.read_text())["edits"]:
            o = int(e["jp_offset"], 16)
            raw[o:o + e["jp_len"]] = bytes(e["jp_len"])
        out[src.stem] = bytes(raw)
    return out


def live_entries(arm9: bytes, rom, jrom, english_files: tuple[str, ...] = (),
                 english_spans: tuple[tuple[int, int], ...] = ()) -> tuple[set[int], dict[str, set[int]]]:
    """(live entries, direct references by source) of the DICT_TEXT in arm9; rom supplies
    the data files (the Simplified ROM, or a built English ROM, whose English_files hold
    English that may use the macros and are left out); english_spans: arm9 [lo, hi) spans of
    English event pages, left out of the script-library scan"""
    arm9 = bytes(arm9)
    scan = bytearray(arm9)
    for lo, hi in english_spans:
        scan[lo:hi] = bytes(hi - lo)
    d = Dict(arm9)
    src: dict[str, set[int]] = collections.defaultdict(set)
    for _label, raw in capacity.jp_kept(jrom.getFileByName):
        d.refs(raw, src["jp_kept"])
    for _path, _label, raw in capacity.sources():
        d.refs(raw, src["fork_sources"])
    for _label, raw, _path in capacity.pointer_strings(arm9):
        d.refs(raw, src["pointer_strings"])
    for lo, hi in ARM9_TEXT:
        _runs(d, bytes(scan), src["arm9_text"], lo, hi)
    files = [n for n, rel in data_files.DATA_FILE_TABLES.items() if not rel.startswith("graphics/")]
    for name in files + list(EXTRA_TEXT_FILES):
        if name in english_files:
            if name in KEPT_HEX_LISTS:
                table = json.loads((ZH_STAGES.parent / f"files/system/{name[:-4]}.json").read_text())
                for e in table["entries"]:
                    if "hex" in e:
                        d.refs(bytes.fromhex(e["hex"]), src["text_files"])
            continue
        _runs(d, bytes(rom.getFileByName(name)), src["text_files"])
    for raw in stage_leftovers(jrom).values():
        blocks = capacity.script_regions(raw) + W._linear_stage_blocks(raw) + W._candidate_stage_blocks(raw)
        for s, e in blocks:
            d.refs(raw[s:e], src["stage_leftovers"])
    pointed = [v - RAM for (v,) in struct.iter_unpack("<I", arm9[:len(arm9) & ~3])
               if d.lo <= v - RAM < d.hi]
    src["pointed_at"] = {i for i, (s, e) in enumerate(d.span) for p in pointed if s <= p < e}
    return d.closure(set().union(*src.values())), dict(src)


def free_runs(d: Dict, live: set[int]) -> list[list[int]]:
    """[start, end) byte runs made of free entries only (gaps between entries stay)"""
    runs: list[list[int]] = []
    for s, e, i in sorted((s, e, i) for i, (s, e) in enumerate(d.span)):
        if i in live:
            continue
        if runs and runs[-1][1] == s:
            runs[-1][1] = e
        elif not runs or runs[-1][1] <= s:
            runs.append([s, e])
    return runs


def pack(blobs: dict[str, bytes], runs: list[list[int]]) -> dict[str, int]:
    """best fit, longest first: phrase -> file offset; a phrase that fits nowhere is left out"""
    room = [list(r) for r in runs]
    at = {}
    for ph in sorted(blobs, key=lambda p: (-len(blobs[p]), p)):
        need = len(blobs[ph])
        fit = [r for r in room if r[1] - r[0] >= need]
        if not fit:
            continue
        r = min(fit, key=lambda r: (r[1] - r[0], r[0]))
        at[ph] = r[0]
        r[0] += need
    return at


_WORD = re.compile(r"\S+")


def _cut(pieces: list[str], match) -> list[str]:
    out = []
    for p in pieces:
        last, i = 0, 0
        for w in _WORD.finditer(p):
            if w.start() < i:
                continue
            m = match(p, w.start())
            if m:
                if p[last:w.start()].strip():
                    out.append(p[last:w.start()].strip())
                i = last = w.start() + len(m)
        if p[last:].strip():
            out.append(p[last:].strip())
    return out


def choose(rows: list[str], cost, budget: int, max_ids: int, max_words: int = 12,
           per_round: int = 64, min_net: int = 8, run=lambda f, items: [f(x) for x in items]) -> list[str]:
    """greedy phrase macros over the English rows, by bytes saved: a phrase is whole words
    (optionally with its trailing space), used n times it saves n * (cost - 2) bytes and
    costs cost + 1 payload bytes. cost(phrase) = its encoded bytes. run(f, items) = [f(x) for x in
    items], for a caller that can share the first round's costs out."""
    pieces = [[r] for r in rows]
    words = [frozenset(_WORD.findall(r)) for r in rows]       # cuts only take words away
    chosen: list[str] = []
    used = 0
    cache: dict[str, int] = {}
    cnt: collections.Counter = collections.Counter()

    def count(ps: list[str], step: int) -> None:
        for p in ps:
            ws = [(w.start(), w.end()) for w in _WORD.finditer(p)]
            for a in range(len(ws)):
                for b in range(a, min(len(ws), a + max_words)):
                    ph = p[ws[a][0]:ws[b][1]]
                    cnt[ph] += step
                    if ws[b][1] < len(p):
                        cnt[ph + " "] += step

    for ps in pieces:
        count(ps, 1)
    todo = [ph for ph, n in cnt.items() if n >= 2 and n * (2 * len(ph) - 2) - 3 >= min_net]
    cache.update(zip(todo, run(cost, todo)))
    left = todo            # the phrases that may still be worth it: a cut only lowers counts, so one that
    while len(chosen) < max_ids:                      # saves too little now never comes back
        scored = []
        for ph in left:
            n = cnt[ph]
            if n < 2 or n * (2 * len(ph) - 2) - 3 < min_net:
                continue
            c = cache[ph]
            net = n * (c - 2) - (c + 1)
            if net >= min_net:
                scored.append((net, ph, c))
        left = [ph for _net, ph, _c in scored]
        scored.sort(key=lambda t: (-t[0], t[1]))
        pick: list[str] = []
        for _net, ph, c in scored:
            if used + c + 1 > budget:
                continue
            if any(ph in q or q in ph for q in pick):
                continue
            pick.append(ph)
            used += c + 1
            if len(pick) >= per_round or len(chosen) + len(pick) >= max_ids:
                break
        if not pick:
            break
        chosen += pick
        first: dict[str, list[str]] = {}
        for ph in sorted(pick, key=len, reverse=True):
            first.setdefault(ph.split(" ", 1)[0], []).append(ph)

        def match(p, i, first=first):
            j = p.find(" ", i)
            for ph in first.get(p[i:] if j < 0 else p[i:j], ()):
                if p.startswith(ph, i):
                    return ph
            return None
        for k, ps in enumerate(pieces):      # recount only the rows a phrase was cut from
            if len(chosen) > len(pick) and words[k].isdisjoint(first):
                continue                     # nothing to cut (the first round also strips every row)
            new = _cut(ps, match)
            if new != ps:
                count(ps, -1)
                count(new, 1)
                pieces[k] = new
    return chosen

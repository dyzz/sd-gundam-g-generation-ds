#!/usr/bin/env python3
"""Lay out library (図鑑) bio prose into the bio_bank break grammar.

A bio record is authored as plain text: an optional opening quote (character
bios: 「…」) and one or more pages of prose.  The viewer draws 18 cells per
line (17 on the quote's indented continuations) and 6 lines per page, with
explicit breaks ({00}· continuation, {00}·{01} indented quote continuation,
{00}々 page break, {00}{01} end; docs/TEXT_SYSTEM.md).  ``layout`` keeps each
block at exactly as many lines as a greedy fill-then-wrap at the full width (the
count gate bio_line_geometry ratchets against) and fills every line of the
record to one common width, the narrowest that keeps those counts (owner,
2026-12-10: within a bio every line as wide as the others; bios may differ), so
only a block's last line is shorter; a line never starts with 、。！？…）』」· and
never ends on 「『（.  A page whose text needs more than 6 lines is split at its
last sentence end that fits.

    python build/reflow_bios.py check  draft.json     # report layout + glyph problems
    python build/reflow_bios.py apply  draft.json     # write drafts into the bio banks

Draft format: {"char"|"unit": [{"index": k, "quote": "「…」"|null,
"pages": ["…", …]}, …]}.  ``apply`` replaces the zh of each listed record.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import text_codec  # noqa: E402

LINE, QUOTE_LINE, PAGE_LINES = 18, 17, 6
# Omake_LoadUnitBio/LoadCharBio copy a record to g_AuxWorkBuf (0x0641C000, OBJ VRAM
# bank B, which ends at 0x06420000) + 0x3E50 / + 0x3DBC: bytes past these limits
# land in unmapped VRAM and read back as 0 (melonDS-verified), so the terminator is lost.
BYTE_LIMIT = {"unit": 0x4000 - 0x3E50, "char": 0x4000 - 0x3DBC}   # 432 / 580
NO_START = set("、。！？…）』」·")
NO_END = set("「『（")
SENTENCE_END = set("。！？")
CLOSERS = set("」』）")
BANKS = {"char": REPO / "data" / "zh" / "files" / "library" / "character_bios.json",
         "unit": REPO / "data" / "zh" / "files" / "library" / "unit_bios.json"}
FORBIDDEN = set("，～ 　,.!?()~")


def _greedy(text: str, lim: int, extra_backoff: bool) -> list[str]:
    chars, lines, j = list(text), [], 0
    n = len(chars)
    while j < n:
        start = j
        j = min(n, j + lim)
        if j < n and j - start > 1 and chars[j] in NO_START:
            j -= 1
            if extra_backoff:
                while j - start > 1 and chars[j] in NO_START:
                    j -= 1
        if j < n and j - start > 1 and chars[j - 1] in NO_END:
            j -= 1
        lines.append("".join(chars[start:j]))
    return lines


def fill(text: str, lim: int) -> list[str]:
    """Greedy fill-then-wrap at ``lim`` cells: a line never starts with a no-start
    mark and never ends on an opener."""
    return _greedy(text, lim, True) if text else []


def _split_page(prose: str, room: int) -> tuple[str, str]:
    """The longest sentence-final prefix of ``prose`` that fits ``room`` lines."""
    best = None
    for m in re.finditer(r"[。！？][」』）]*", prose):
        head = prose[:m.end()]
        if len(fill(head, LINE)) <= room:
            best = m.end()
    if best is None or best >= len(prose):
        raise ValueError(f"no sentence break fits {room} line(s): {prose[:24]}…")
    return prose[:best], prose[best:]


def _blocks(quote: str | None, pages: list[str]) -> list[tuple[str | None, list[str]]]:
    """Per displayed page: (quote or None, prose blocks) as laid out at the full
    width (the page split and every block's line count)."""
    out = []
    queue = list(pages)
    first = True
    while queue:
        prose = queue.pop(0)
        q = quote if first and quote else None
        first = False
        used = len(fill(q, QUOTE_LINE)) if q else 0
        if used + len(fill(prose, LINE)) > PAGE_LINES:
            prose, rest = _split_page(prose, PAGE_LINES - used)
            queue.insert(0, rest)
        out.append((q, prose))
    return out


ALNUM = re.compile(r"[0-9A-Za-z０-９Ａ-Ｚａ-ｚ]")


def _hard_ok(lines: list[str]) -> bool:
    """No line starts with a no-start mark or ends on an opener."""
    return all(a and b and b[0] not in NO_START and a[-1] not in NO_END
               for a, b in zip(lines, lines[1:]))


def _splits(lines: list[str]) -> int:
    """Breaks that split a run of Latin letters / digits (ZZ, MS, 0079)."""
    return sum(1 for a, b in zip(lines, lines[1:])
               if ALNUM.match(a[-1]) and ALNUM.match(b[0]))


def _even_width(texts: list[str], full: int) -> int:
    """The width every line of the record is filled to: of the widths that keep
    every text at its full-width line count (so pages do not change), the one
    splitting the fewest Latin/digit runs, then the narrowest.  Every line is
    then as wide as the others (only each block's last line is shorter), so no
    short line sits inside a paragraph."""
    texts = [t for t in texts if t]
    if not texts:
        return full
    want = [len(fill(t, full)) for t in texts]
    best = None
    for w in range(1, full + 1):
        laid = [fill(t, w) for t in texts]
        if [len(x) for x in laid] != want or not all(_hard_ok(x) for x in laid):
            continue
        key = (sum(_splits(x) for x in laid), w)
        if best is None or key < best:
            best = key
    return best[1] if best else full


def page_lines(quote: str | None, pages: list[str]) -> list[list[tuple[str, bool]]]:
    """Lines (text, indented) per displayed page.  The prose of one record is
    filled to one common width, its quote to one width of its own (each the
    narrowest that keeps the full-width line counts, so pages do not change)."""
    blocks = _blocks(quote, pages)
    width = _even_width([p for _, p in blocks], LINE)
    qwidth = _even_width([quote] if quote else [], QUOTE_LINE)
    out = []
    for q, prose in blocks:
        lines: list[tuple[str, bool]] = []
        if q:
            ql = fill(q, qwidth)
            lines += [(ql[0], False)] + [(ln, True) for ln in ql[1:]]
        lines += [(ln, False) for ln in fill(prose, width)]
        out.append(lines)
    return out


def layout(quote: str | None, pages: list[str]) -> str:
    parts = []
    for p, lines in enumerate(page_lines(quote, pages)):
        for i, (text, indent) in enumerate(lines):
            if i == 0:
                parts.append(text if p == 0 else "{00}々" + text)
            else:
                parts.append(("{00}·{01}" if indent else "{00}·") + text)
    return "".join(parts) + "{00}{01}"


def parse(zh: str) -> tuple[str | None, list[str]]:
    """Inverse of layout for an existing record: (quote, pages)."""
    body = zh.removesuffix("{00}{01}")
    pages = body.split("{00}々")
    quote = None
    first = re.split(r"(\{00\}·\{01\}|\{00\}·)", pages[0])
    if first[0].startswith("「") and len(first) > 1 and \
            (first[0].endswith("」") or first[1] == "{00}·{01}"):
        q, k = [first[0]], 1
        while k < len(first) and first[k] == "{00}·{01}":
            q.append(first[k + 1])
            k += 2
        quote = "".join(q)
        pages[0] = "".join(first[k + 1::2]) if k < len(first) else ""
    pages = [re.sub(r"\{00\}·(\{01\})?", "", p) for p in pages]
    return quote, [p for p in pages if p] or [""]


def problems(rec: dict, kind: str | None = None, cm: text_codec.Charmap | None = None) -> list[str]:
    out = []
    text = (rec.get("quote") or "") + "".join(rec["pages"])
    # "." is the JP one-byte dot: allowed only inside numbers and initialisms (39.2m, S.U.M.O.)
    loose = re.sub(r"(?<=[0-9A-Za-z])\.(?=[0-9A-Za-z]|$|[^0-9A-Za-z])", "", text)
    bad = sorted({c for c in loose if c in FORBIDDEN})
    if bad:
        out.append(f"forbidden {''.join(bad)!r}")
    for c in sorted(set(text)):
        try:
            text_codec.encode(c, cm, allow_low15=True)
        except ValueError:
            out.append(f"no glyph {c!r}")
    if text.count("…") % 2:
        out.append("odd …")
    try:
        lines = page_lines(rec.get("quote"), rec["pages"])
        for pg in lines:
            for ln, _ in pg:
                if ln and ln[0] in NO_START:
                    out.append(f"line starts with {ln[0]}: {ln}")
        if kind in BYTE_LIMIT:
            size = -(-len(text_codec.encode(layout(rec.get("quote"), rec["pages"]), cm,
                                            allow_low15=True)) // 4) * 4
            if size > BYTE_LIMIT[kind]:
                out.append(f"{size} B > {BYTE_LIMIT[kind]} B load buffer")
    except ValueError as e:
        out.append(str(e))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("mode", choices=("check", "apply", "show"))
    ap.add_argument("draft", type=Path)
    args = ap.parse_args()
    draft = json.loads(args.draft.read_text(encoding="utf-8"))
    bad = 0
    for kind, recs in draft.items():
        if kind not in BANKS:
            continue
        for rec in recs:
            errs = problems(rec, kind)
            if errs:
                bad += 1
                print(f"{kind} {rec['index']}: " + "; ".join(errs))
            elif args.mode == "show":
                size = len(text_codec.encode(layout(rec.get("quote"), rec["pages"]),
                                             allow_low15=True))
                print(f"--- {kind} {rec['index']}  {size} B / {BYTE_LIMIT[kind]} B")
                for pg in page_lines(rec.get("quote"), rec["pages"]):
                    for ln, ind in pg:
                        print(("  " if ind else "") + ln)
                    print("  ~")
    if args.mode == "apply":
        if bad:
            raise SystemExit(f"{bad} record(s) with problems; nothing written")
        for kind, recs in draft.items():
            if kind not in BANKS:
                continue
            table = json.loads(BANKS[kind].read_text(encoding="utf-8"))
            by_index = {r["index"]: r for r in table["records"]}
            for rec in recs:
                by_index[rec["index"]]["zh"] = layout(rec.get("quote"), rec["pages"])
            BANKS[kind].write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n",
                                   encoding="utf-8")
            print(f"{BANKS[kind].relative_to(REPO)}: {len(recs)} record(s) written")
    print(f"{sum(len(v) for k, v in draft.items() if k in BANKS)} record(s), {bad} with problems")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

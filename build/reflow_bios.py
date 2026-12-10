#!/usr/bin/env python3
"""Lay out library (図鑑) bio prose into the bio_bank break grammar.

A bio record is authored as plain text: an optional opening quote (character
bios: 「…」) and one or more pages of prose.  The viewer draws 18 cells per
line (17 on the quote's indented continuations) and 6 lines per page, with
explicit breaks ({00}· continuation, {00}·{01} indented quote continuation,
{00}々 page break, {00}{01} end; docs/TEXT_SYSTEM.md).  ``layout`` gives each
block exactly as many lines as a greedy fill-then-wrap (the count gate
bio_line_geometry ratchets against) and, within that count, picks the breaks by
dynamic programming: sentence ends first, then 、, short lines penalised; a line
never starts with 、。！？…）』」· and never ends on 「『（.  A page whose text needs more
than 6 lines is split at its last sentence end that fits.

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


def _break_cost(chars: list[str], i: int, length: int, lim: int) -> float:
    """Cost of ending a (non-final) line after chars[i-1]."""
    c = chars[i - 1]
    if c in SENTENCE_END or (c in CLOSERS and i > 1 and chars[i - 2] in SENTENCE_END | {"…"}):
        cost = 0.0
    elif c == "、":
        cost = 1.0
    elif c in CLOSERS or c == "…":
        cost = 1.5
    else:
        # a break inside a phrase on a short line (捷多成长到极 / 限的…) reads as a
        # broken line: past 2 cells of slack it costs more than a second
        # mid-phrase break, so such a line is never traded for a sentence end
        # further on
        cost = 4.0 + max(0, lim - length - 2) ** 2
    return cost + 0.15 * (lim - length)


def fill(text: str, lim: int) -> list[str]:
    """As few lines as a greedy fill-then-wrap (gate bio_line_geometry), broken
    preferably at sentence ends, then at 、, and never before a no-start mark or
    after an opener; falls back to the greedy lines when no such break set exists."""
    base = _greedy(text, lim, False)
    chars, n, want = list(text), len(text), len(base)
    if n == 0:
        return []
    inf = float("inf")
    best = [[inf] * (want + 1) for _ in range(n + 1)]
    back = [[0] * (want + 1) for _ in range(n + 1)]
    best[0][0] = 0.0
    for k in range(1, want + 1):
        for i in range(1, n + 1):
            if i < n and (chars[i] in NO_START or chars[i - 1] in NO_END):
                continue
            for j in range(max(0, i - lim), i):
                if best[j][k - 1] == inf:
                    continue
                cost = best[j][k - 1] + (0.0 if i == n else _break_cost(chars, i, i - j, lim))
                if cost < best[i][k]:
                    best[i][k], back[i][k] = cost, j
    if best[n][want] == inf:
        return base
    lines, i = [], n
    for k in range(want, 0, -1):
        j = back[i][k]
        lines.append(text[j:i])
        i = j
    return lines[::-1]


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


def page_lines(quote: str | None, pages: list[str]) -> list[list[tuple[str, bool]]]:
    """Lines (text, indented) per displayed page."""
    out = []
    queue = list(pages)
    first = True
    while queue:
        prose = queue.pop(0)
        lines: list[tuple[str, bool]] = []
        if first and quote:
            q = fill(quote, QUOTE_LINE)
            lines += [(q[0], False)] + [(ln, True) for ln in q[1:]]
        first = False
        body = fill(prose, LINE) if prose else []
        if len(lines) + len(body) > PAGE_LINES:
            head, rest = _split_page(prose, PAGE_LINES - len(lines))
            body = fill(head, LINE)
            queue.insert(0, rest)
        out.append(lines + [(ln, False) for ln in body])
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


def problems(rec: dict, kind: str | None = None) -> list[str]:
    out = []
    text = (rec.get("quote") or "") + "".join(rec["pages"])
    # "." is the JP one-byte dot: allowed only inside numbers and initialisms (39.2m, S.U.M.O.)
    loose = re.sub(r"(?<=[0-9A-Za-z])\.(?=[0-9A-Za-z]|$|[^0-9A-Za-z])", "", text)
    bad = sorted({c for c in loose if c in FORBIDDEN})
    if bad:
        out.append(f"forbidden {''.join(bad)!r}")
    for c in sorted(set(text)):
        try:
            text_codec.encode(c, allow_low15=True)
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
            size = -(-len(text_codec.encode(layout(rec.get("quote"), rec["pages"]),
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

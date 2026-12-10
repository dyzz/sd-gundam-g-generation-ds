#!/usr/bin/env python3
"""Apply (or check) the terminology sweeps of data/term_sweeps.json.

Every rule's ``old`` form is replaced by ``new`` in
  * data/zh text fields (any string value outside prose / JP / provenance keys,
    list items included);
  * the decoded text of encoded payloads (``zh_hex`` / ``payload_hex``): the
    payload is split into tokens, each glyph token read as its character, the
    old character run replaced by the encoding of the new form (stage surface)
    and the rest kept byte-exact.  Any payload outside the stage files only
    when the length stays the same, otherwise it is reported for a manual fix.
    Stage edits of every kind may change length (the stage builder relocates;
    script edits keep their JP operand bytes, and only a run of glyph tokens
    spelling ``old`` is touched).

``--check`` lists every remaining occurrence (the same scan as gate
``term_sweeps``) and exits 1 if there is one.
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from utils import text_codec as tc  # noqa: E402

DATA = REPO / "data"
RULES = DATA / "term_sweeps.json"
SKIP_KEYS = {"what", "why", "_about", "note", "notes", "jp", "jp_text", "jp_hex", "old_hex",
             "old_ptr", "reason"}
PAYLOAD_KEYS = {"zh_hex", "payload_hex"}
HEXRE = re.compile(r"[0-9a-fA-F]*")
# A term broken across a display row is still the old term on screen: the check
# also reads the text with row breaks removed ({00}, {00}· / {00}々 / {00}·{01} in
# bios, {00}。 in barks; a lone NUL between two glyphs in a decoded payload).
TEXT_BREAK = re.compile(r"\{00\}(?:·\{01\}|·|々|。)?")
PAYLOAD_BREAK = re.compile(r"(?<=[^\0])\0[·々。]?(?=[^\0])")


def load_rules() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _units(raw: bytes, cm: tc.Charmap) -> list[tuple[bytes, str | None]]:
    """(token bytes, its single character or None) for every token."""
    out = []
    for off, tok, ln in tc.iter_tokens(raw):
        piece = raw[off:off + ln]
        ch = None
        if ln == 2 and tok < tc.MACRO_TOKEN_BASE:
            ch = cm.slot_to_char.get(tok - tc.GLYPH_TOKEN_BASE + tc.TWO_BYTE_SLOT_OFFSET)
        elif ln == 1 and tok >= 0x02:
            ch = cm.slot_to_char.get(tok)
        out.append((piece, ch))
    return out


def sweep_payload(raw: bytes, rules: list[dict], cm: tc.Charmap) -> bytes:
    units = _units(raw, cm)
    for rule in rules:
        old = list(rule["old"])
        i = 0
        while i + len(old) <= len(units):
            if [u[1] for u in units[i:i + len(old)]] == old:
                new = [(tc.encode(ch, cm, allow_low15=True, surface="stage"), ch)
                       for ch in rule["new"]]
                units[i:i + len(old)] = new
                i += len(new)
            else:
                i += 1
    return b"".join(u[0] for u in units)


def payload_text(raw: bytes, cm: tc.Charmap) -> str:
    return "".join(ch if ch is not None else "\0" for _p, ch in _units(raw, cm))


def _event_sweep(raw: bytes, rules: list[dict], cm: tc.Charmap, apply: bool):
    """(decoded inline text, swept payload) of an event_text block: pointer
    lines hold a pool-B address, never text, so only inline lines are read."""
    out, text = bytearray(raw), []
    for s, e, ptr in reversed(list(tc.iter_event_lines(raw))):
        if ptr is None:
            text.append(payload_text(raw[s:e], cm))
            if apply:
                out[s:e] = sweep_payload(raw[s:e], rules, cm)
    return "\0".join(text), bytes(out)


def _briefing_split_terms(events: dict, rules: list[dict], cm: tc.Charmap) -> list[str]:
    """Old forms that only appear once an event's lines are read together.

    A briefing record is a run of lines, each inline text or a pointer into
    pool B (placements/briefing_blobs.json), drawn one below the other; a name
    broken across two of them (…地球的德卡 / 契总统) is still the old name on
    screen, but no single payload holds it.  Always manual: moving a break
    means rewriting two equal-length strings."""
    blobs = json.loads((DATA / "zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))
    pool = {int(e["offset"], 16): bytes.fromhex(e["payload_hex"]) for e in blobs["entries"]}
    starts = sorted(pool)
    base = tc.BRIEFING_POINTER_RANGE[0]
    out = []
    for e in events["entries"]:
        raw = bytes.fromhex(e["payload_hex"])
        lines = []
        for s, end, ptr in tc.iter_event_lines(raw):
            if ptr is None:
                lines.append(payload_text(raw[s:end], cm))
                continue
            at = ptr - base
            i = bisect.bisect_right(starts, at) - 1
            if i < 0:
                continue
            blob = pool[starts[i]]          # each payload stops before its NUL
            if at - starts[i] < len(blob):
                lines.append(payload_text(blob[at - starts[i]:], cm))
        if len(lines) < 2:
            continue
        joined = PAYLOAD_BREAK.sub("", "".join(lines))
        for r in rules:
            if r["old"] in joined and not any(r["old"] in line for line in lines):
                out.append(f"event_text.json@{e['offset']}: {r['old']} split across "
                           "briefing lines (manual)")
    return out


def iter_docs(spec: dict):
    exempt = set(spec["exempt_files"])
    for path in sorted((DATA / "zh").rglob("*.json")):
        rel = str(path.relative_to(DATA / "zh"))
        if rel in exempt:
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and doc.get("format") == "graphics":
            continue
        yield path, rel, doc


def run(apply: bool, extra_rules: list[dict] | None = None) -> list[str]:
    spec = load_rules()
    rules = spec["rules"] + list(extra_rules or [])
    skip = SKIP_KEYS | set(spec["exempt_keys"])
    cm = tc.load_charmap()
    from utils import renderb_names as RN
    registry = RN.skip_entries()     # renderB names: payload encoded from text
    bank_sources = {"files/" + RN.BANK_SOURCE_DIR + stem + ".json"
                    for stem in RN.BANK_FILES.values()}
    left: list[str] = []
    for path, rel, doc in iter_docs(spec):
        changed = [False]
        growth = [0]                 # stage edits: bytes the built file gains
        # a renderB name's payload_hex is renderB bytes generated from its
        # text (build/encode_renderb_names.py): the text is checked, the
        # bytes are not read through the renderA table
        renderb = ({id(e) for n, e in enumerate(doc.get("entries", []))
                    if (path.stem, n) in registry}
                   if path.parent.name == "placements" else set())
        # the description banks' zh_hex is renderB text encoded from zh
        # (gate idcmd_name_glyphs (5b)); the renderA table would misread it
        if rel in bank_sources:
            renderb |= {id(e) for e in doc.get("edits", [])}

        def fix_text(s: str, where: str) -> str:
            for r in rules:
                if r["old"] in s:
                    if apply:
                        s = s.replace(r["old"], r["new"])
                        changed[0] = True
                    else:
                        left.append(f"{rel}{where}: text {r['old']}")
            joined = TEXT_BREAK.sub("", s)
            for r in rules:
                if r["old"] not in s and r["old"] in joined:
                    left.append(f"{rel}{where}: text {r['old']} split by a line break (manual)")
            return s

        def walk(v, where, kind=None):
            if isinstance(v, dict):
                kind = v.get("kind", kind)
                for k, child in list(v.items()):
                    if k in skip:
                        continue
                    w = f"{where}.{k}"
                    if (isinstance(child, str) and k.endswith("hex") and len(child) % 2 == 0
                            and HEXRE.fullmatch(child)):
                        if k not in PAYLOAD_KEYS or id(v) in renderb:
                            continue
                        raw = bytes.fromhex(child)
                        if rel == "event_text.json":
                            text, swept = _event_sweep(raw, rules, cm, apply)
                        else:
                            text, swept = payload_text(raw, cm), None
                        hit = [r["old"] for r in rules if r["old"] in text]
                        joined = PAYLOAD_BREAK.sub("", text)
                        split = [r["old"] for r in rules
                                 if r["old"] not in text and r["old"] in joined]
                        if split:
                            left.append(f"{rel}{w}: payload {','.join(split)} split by a "
                                        "line break (manual)")
                        if not hit:
                            continue
                        new = (swept if swept is not None else
                               sweep_payload(raw, rules, cm)) if apply else raw
                        flexible = rel.startswith("stages/")   # the stage builder relocates
                        if apply and (flexible or len(new) == len(raw)):
                            v[k] = new.hex()
                            changed[0] = True
                            growth[0] += len(new) - len(raw)
                        else:
                            left.append(f"{rel}{w}: payload {','.join(hit)}"
                                        + ("" if not apply else
                                           f" (length {len(raw)}->{len(new)}: manual)"))
                    elif isinstance(child, str):
                        v[k] = fix_text(child, w)
                    else:
                        walk(child, w, kind)
            elif isinstance(v, list):
                for i, child in enumerate(v):
                    if isinstance(child, str):
                        v[i] = fix_text(child, f"{where}[{i}]")
                    else:
                        walk(child, f"{where}[{i}]", kind)
        walk(doc, "")
        if rel == "event_text.json":
            left += _briefing_split_terms(doc, rules, cm)
        if growth[0] and "built_size" in doc:
            doc["built_size"] += growth[0]
        if apply and changed[0]:
            text = path.read_text(encoding="utf-8")
            indent = 1 if text.startswith("{\n \"") else 2
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=indent) + "\n",
                            encoding="utf-8")
    return left


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    left = run(apply=not args.check)
    for line in left:
        print(line)
    print(f"{len(left)} occurrence(s) {'left' if args.check else 'need a manual fix'}")
    return 1 if (args.check and left) else 0


if __name__ == "__main__":
    raise SystemExit(main())

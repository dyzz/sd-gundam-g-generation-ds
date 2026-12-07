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
    left: list[str] = []
    for path, rel, doc in iter_docs(spec):
        changed = [False]
        growth = [0]                 # stage edits: bytes the built file gains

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
                        if k not in PAYLOAD_KEYS:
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

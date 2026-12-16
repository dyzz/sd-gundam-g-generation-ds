"""The Traditional Chinese corpora: data/zh-hant/ (Taiwan) and data/zh-hant-hk/ (Hong Kong),
parallel to data/zh/.  The environment variable ZH_HANT_REGION picks one (``tw``, the default, or
``hk``); every build/zh_hant tool works on that one.  Like Super Robot Wars Z (corpus/zh-hant and
corpus/zh-hant-hk), the two are independent text sets: Hong Kong is drafted with its own name and
wording tables, then maintained by hand.

Each data/zh JSON file with translated text has a counterpart data/zh-hant/<same path> holding
only that text, one entry per string:

    {"key": "edits[jp_offset=0x111e].zh_text", "zh_hans_sha256": "…", "status": "draft", "text": "……情況如何？"}

* ``key``: where the string sits in the Simplified file.  A list of objects is keyed by its
  first identity field (ID_FIELDS) that is present and unique in every row, so entries survive
  reordering (placements are sorted by offset); other lists by position.
* ``zh_hans_sha256``: the Simplified string this entry was written against.  When the Simplified
  string changes the entry is *stale* and must be followed by hand.
* ``status``: ``draft`` (machine draft, may be redrafted), ``edited`` (changed by hand) or
  ``reviewed`` (approved).  Tools never overwrite edited or reviewed text.

The approach follows Super Robot Wars Z's Taiwan corpus (srwz-zh corpus/zh-hant,
docs/ZH_HANT_SINGLE_DISC_M3_20261116.md §10): a parallel text set per language, drafted once from
Simplified with OpenCC s2tw (characters only, never s2twp, whose computer-term table rewrites prose)
plus fixed name and wording tables (data/zh-hant/_tables/), then maintained by hand.

Only strings with a Han character under a text field (TEXT_KEYS) are corpus entries: escapes,
pointers, hex payloads, Japanese and notes stay out.  data/zh/placements/relocation_ledger.json is a
history record, not text.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ZH = REPO / "data/zh"
REGION = os.environ.get("ZH_HANT_REGION", "tw")
if REGION not in ("tw", "hk"):
    raise SystemExit(f"ZH_HANT_REGION={REGION!r}: tw or hk")
CORPORA = {"tw": REPO / "data/zh-hant", "hk": REPO / "data/zh-hant-hk"}
HANT = CORPORA[REGION]
TABLES = HANT / "_tables"
EXCLUDE = {"placements/relocation_ledger.json",
           "cutin_labels.json", "spdef_labels.json"}    # carry their own Traditional words ("zh-hant")
TEXT_KEYS = {"zh_text", "zh", "text", "lines", "source_zh", "draw", "ch", "render",
             "display_zh", "gallery_zh", "yes_text", "no_text"}
ID_FIELDS = ("jp_offset", "offset", "utid", "cid", "slot", "index", "id", "jp")
STATUSES = ("draft", "edited", "reviewed")
HAN = re.compile("[㐀-鿿豈-﫿]")
KANA = re.compile("[ぁ-ゖァ-ヺ]")        # not ー or ・, which Chinese text uses


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sources() -> list[Path]:
    """The data/zh files that hold corpus text, as paths relative to data/zh."""
    out = []
    for p in sorted(ZH.rglob("*.json")):
        rel = p.relative_to(ZH).as_posix()
        if rel not in EXCLUDE and any(True for _ in walk(json.loads(p.read_text(encoding="utf-8")))):
            out.append(p.relative_to(ZH))
    return out


def _id_field(rows: list) -> str | None:
    if not rows or not all(isinstance(r, dict) for r in rows):
        return None
    for f in ID_FIELDS:
        vals = [json.dumps(r.get(f), ensure_ascii=False) for r in rows if f in r]
        if len(vals) == len(rows) and len(set(vals)) == len(rows):
            return f
    return None


def _ident(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def walk(doc, path: str = "", in_text: bool = False):
    """Yield (key, string) for every corpus string of a Simplified document."""
    if isinstance(doc, str):
        if in_text and HAN.search(doc):
            yield path, doc
    elif isinstance(doc, dict):
        for k, v in doc.items():
            step = f"[{json.dumps(k, ensure_ascii=False)}]" if re.search(r'[.\[\]="]', k) else (
                f".{k}" if path else k)
            yield from walk(v, path + step, in_text=k in TEXT_KEYS)
    elif isinstance(doc, list):
        f = _id_field(doc)
        for i, v in enumerate(doc):
            yield from walk(v, f"{path}[{f}={_ident(v[f])}]" if f else f"{path}[{i}]", in_text)


_STEP = re.compile(r'\.?([^.\[]+)|\[("(?:[^"\\]|\\.)*")\]|\[([^\]=]+)=([^\]]*)\]|\[(\d+)\]')


def locate(doc, key: str):
    """(container, index) of ``key`` in a Simplified-shaped document."""
    node, steps = doc, [m for m in _STEP.finditer(key)]
    for n, m in enumerate(steps):
        if m.group(1) is not None:
            idx = m.group(1)
        elif m.group(2) is not None:
            idx = json.loads(m.group(2))
        elif m.group(5) is not None:
            idx = int(m.group(5))
        else:
            field, want = m.group(3), m.group(4)
            idx = next(i for i, r in enumerate(node) if _ident(r.get(field)) == want)
        if n == len(steps) - 1:
            return node, idx
        node = node[idx]
    raise KeyError(key)


def corpus_path(rel: Path) -> Path:
    return HANT / rel


def load_corpus(rel: Path) -> dict:
    p = corpus_path(rel)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"language": "zh-Hant", "region": REGION.upper(), "source": f"data/zh/{rel.as_posix()}", "entries": []}


def save_corpus(rel: Path, doc: dict) -> None:
    p = corpus_path(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = [f'  {json.dumps(e, ensure_ascii=False)}' for e in doc["entries"]]
    head = {k: v for k, v in doc.items() if k != "entries"}
    body = json.dumps(head, ensure_ascii=False, indent=1)[:-2]
    p.write_text(body + ',\n "entries": [\n' + ",\n".join(lines) + "\n ]\n}\n", encoding="utf-8")


def check() -> dict[str, list[str]]:
    """missing / stale / orphan / bad entries of the whole corpus against data/zh."""
    report: dict[str, list[str]] = {"missing": [], "stale": [], "orphan": [], "bad": []}
    seen = set()
    for rel in sources():
        seen.add(rel.as_posix())
        simp = dict(walk(json.loads((ZH / rel).read_text(encoding="utf-8"))))
        doc = load_corpus(rel)
        have = {e["key"]: e for e in doc["entries"]}
        for key, text in simp.items():
            e = have.get(key)
            if e is None:
                report["missing"].append(f"{rel}:{key}")
            elif e.get("zh_hans_sha256") != sha(text):
                report["stale"].append(f"{rel}:{key}")
            if e is not None and (e.get("status") not in STATUSES or not e.get("text")):
                report["bad"].append(f"{rel}:{key}")
        report["orphan"] += [f"{rel}:{k}" for k in have if k not in simp]
    for p in sorted(HANT.rglob("*.json")):
        rel = p.relative_to(HANT).as_posix()
        if not rel.startswith(("_tables/", "_font/", "_drawings/")) and rel not in seen:
            report["orphan"].append(rel)
    return report


def traditional_doc(rel: Path) -> dict:
    """The Simplified document with every corpus string replaced by its Taiwan text."""
    doc = json.loads((ZH / rel).read_text(encoding="utf-8"))
    for e in load_corpus(rel)["entries"]:
        node, idx = locate(doc, e["key"])
        node[idx] = e["text"]
    return doc


# --- the Japanese a string translates (for name checks) -------------------------------------

def _jp(rel: str) -> dict:
    p = REPO / "data/jp" / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def japanese_index(rel: Path) -> dict[str, str]:
    """key -> the Japanese source text, where the file pairs with data/jp (stage scripts, event
    text, bios, unit and pilot names).  Other files have no entry."""
    r = rel.as_posix()
    out: dict[str, str] = {}
    if r.startswith("stages/"):
        j = _jp(r)
        by_off = {int(b["off"], 16): b["text"] for b in j.get("blocks", []) + j.get("briefing", [])}
        doc = json.loads((ZH / rel).read_text(encoding="utf-8"))
        for e in doc.get("edits", []):
            t = by_off.get(int(e["jp_offset"], 16))
            if t:
                out[f"edits[jp_offset={e['jp_offset']}].zh_text"] = t
    elif r == "event_text.json":
        by_off = {int(b["off"], 16): b["text"] for b in _jp(r).get("blocks", [])}
        for e in json.loads((ZH / rel).read_text(encoding="utf-8"))["entries"]:
            t = by_off.get(int(e["offset"], 16))
            if t:
                out[f"entries[offset={e['offset']}].zh"] = t
    elif r == "placements/briefing_blobs.json":
        # a pool-B string has no Japanese of its own: an event_text line points at it, so
        # it takes that event's Japanese (name rows only test that the word occurs in it)
        from utils import text_codec
        base = text_codec.BRIEFING_POINTER_RANGE[0]
        by_off = {int(b["off"], 16): b["text"] for b in _jp("event_text.json").get("blocks", [])}
        owner: dict[int, str] = {}
        for e in json.loads((ZH / "event_text.json").read_text(encoding="utf-8"))["entries"]:
            t = by_off.get(int(e["offset"], 16))
            raw = bytes.fromhex(e["payload_hex"])
            for _, _, ptr in text_codec.iter_event_lines(raw):
                if t and ptr is not None:
                    owner[ptr - base] = owner.get(ptr - base, "") + t
        import bisect
        entries = json.loads((ZH / rel).read_text(encoding="utf-8"))["entries"]
        starts = sorted(int(e["offset"], 16) for e in entries)
        got: dict[int, str] = {}
        for at, t in owner.items():         # a pointer may land inside a string
            i = bisect.bisect_right(starts, at) - 1
            if i >= 0:
                got[starts[i]] = got.get(starts[i], "") + t
        for e in entries:
            t = got.get(int(e["offset"], 16))
            if t:
                out[f"entries[offset={e['offset']}].text"] = t
    elif r in ("files/library/unit_bios.json", "files/library/character_bios.json"):
        rows = _jp("units.json" if "unit" in r else "characters.json")
        rows = rows.get("units") or rows.get("characters") or []
        bios = {u["bio"]["index"]: u["bio"]["text"] for u in rows if isinstance(u.get("bio"), dict)}
        for e in json.loads((ZH / rel).read_text(encoding="utf-8"))["records"]:
            if e["index"] in bios:
                out[f"records[index={e['index']}].zh"] = bios[e["index"]]
    elif r == "units.json":
        for u in _jp(r).get("units", []):
            out[f"units[utid={u['utid']}].zh"] = u["name"]["text"]
            for w in u.get("weapons", []):
                out[f"units[utid={u['utid']}].weapons[slot={w['slot']}].zh"] = w["text"]
    elif r == "characters.json":
        for c in _jp(r).get("characters", []):
            if isinstance(c.get("name"), dict):
                out[f"characters[cid={c['cid']}].zh"] = c["name"]["text"]
    return out

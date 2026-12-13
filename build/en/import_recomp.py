#!/usr/bin/env python3
"""Draft data/en from the sdgundam-recomp English (docs/EN.md, "Corpus").

    python build/en/import_recomp.py --jp JP.nds [--recomp ~/sdgundam-recomp] [--check]

Sources, in order:
  * stage dialogue: recomp local/i18n/work/stages/<STG>.tsv (id = jp_offset, or the line start
    ``text_at`` of a mixed block, see ``text_at`` and ``script_line``), then
    content/locales/en/stages/<STG>.tsv (offset = jp_offset or jp_offset + 1), then any other
    block anywhere with the same Japanese bytes (the route-end messages repeat in every stage);
  * names: work/names.tsv pilot rows, by cid, then by the Japanese name;
  * unit and weapon names: work/names.tsv unit / weapon rows, by the Japanese name;
  * ID cut-in quotes: work/id-commands.tsv cutin rows, by record, then by the Japanese text;
  * ID-command names: work/id-commands.tsv idname rows, by the Japanese text;
  * ID summaries and map-menu details: work/id-effects.tsv idsummary / iddetail rows, by the
    Japanese text.

`draft` and `todo` entries are rewritten; `edited` and `reviewed` entries are never touched.
--check writes nothing: it lists todo, orphan and changed-Japanese entries and exits 1 if any
entry is stale or orphaned.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import ndspy.rom  # noqa: E402

ZH = REPO / "data/zh"
JP = REPO / "data/jp"
EN = REPO / "data/en"
KEEP = ("edited", "reviewed")


def sha(b: bytes | str) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def tsv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))   # a field may start with "


def stage_sources(recomp: Path, stem: str) -> tuple[dict[int, str], dict[int, str]]:
    work = {int(r["id"], 16): r["en"] for r in tsv(recomp / f"local/i18n/work/stages/{stem}.tsv")
            if not r["key"].startswith("event") and r["en"].strip()}
    content = {int(r["offset"], 16): r["en"]
               for r in tsv(recomp / f"content/locales/en/stages/{stem}.tsv") if r["en"].strip()}
    return work, content


STAGE_RAM_BASE, STAGE_SPAN = 0x0232C800, 0x40000


def text_at(raw: bytes, off: int) -> int | None | str:
    """the JP offset of the line in a mixed block, else None. 55 Simplified records start at a
    0x15 that is an operand byte (``06 15 02``): script commands follow, with pointer operands
    ``13 <u32 into the stage buffer> xx``, and the real line is the 0x15 after the last of them,
    running to the block end (the recomp keys it there: all 52 it has agree). "none": the block
    is commands only (STG03_2 0xa6d0), there is no line to translate"""
    ptrs = [i for i in range(1, len(raw) - 5) if raw[i] == 0x13
            and STAGE_RAM_BASE <= int.from_bytes(raw[i + 1:i + 5], "little") < STAGE_RAM_BASE + STAGE_SPAN]
    if not ptrs:
        return None
    k = ptrs[-1] + 6
    while k < len(raw) and raw[k] != 0x15:
        k += 1
    return off + k if k < len(raw) else "none"


def script_line(jp: bytes, off: int, e: dict) -> int | None:
    """the JP offset of the line in a Simplified "script" edit that carries Simplified text, else
    None. 520 such edits are mixed blocks too: pointer commands ``13 <u32> xx yy`` (the first
    opcode may sit up to four bytes before the edit, its first bytes a separate 1-byte edit), then the line
    from the 0x15 after the last of them to the block end. Only an edit whose bytes before that
    0x15 are the JP bytes counts (the Simplified changed the line only)."""
    zh = bytes.fromhex(e["zh_hex"])
    if not any(b >= 0xE0 for b in zh) or e["jp_len"] < 6:
        return None
    n = e["jp_len"]
    ptrs = [i for i in range(-4, n - 5) if jp[off + i] == 0x13
            and STAGE_RAM_BASE <= int.from_bytes(jp[off + i + 1:off + i + 5], "little") < STAGE_RAM_BASE + STAGE_SPAN]
    if not ptrs:
        return None
    k = ptrs[-1] + 6
    while k < n and jp[off + k] != 0x15:
        k += 1
    if k >= n or zh[:k] != bytes(jp[off:off + k]) or not any(b >= 0xE0 for b in zh[k:]):
        return None
    return off + k


def zh_line(e: dict) -> tuple[int, int] | None:
    """[start, end) of the line in a Simplified "script" edit that rewrote JP commands into a
    line of its own (3 in STG98: subroutine calls became ``00 00 15 <line> 00 00``): the build
    keeps the Simplified bytes around it and replaces the line only"""
    zh = bytes.fromhex(e["zh_hex"])
    for i in range(len(zh) - 3):
        if zh[i] == 0x15 and (i == 0 or zh[i - 2:i] == b"\0\0") and zh[i + 1] >= 0xE0:
            k = i + 1
            while k + 1 < len(zh) and zh[k:k + 2] != b"\0\0":
                k += 2 if zh[k] >= 0xE0 else 1
            return (i, k + 2) if zh[k:k + 2] == b"\0\0" else None
    return None


def save(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


def merge(old: dict | None, fresh: list[dict]) -> tuple[list[dict], list[str]]:
    """keep hand-touched entries; report the ones whose Japanese changed"""
    prev = {e["key"]: e for e in (old or {}).get("entries", [])}
    out, stale = [], []
    for e in fresh:
        p = prev.pop(e["key"], None)
        if p and p["status"] in KEEP:
            if p["jp_sha256"] != e["jp_sha256"]:
                stale.append(e["key"])
            for k in ("text_at", "zh_line"):   # derived from the bytes, not a hand choice
                if k in e:
                    p[k] = e[k]
            out.append(p)
        else:
            out.append(e)
    orphans = [k for k, p in prev.items() if p["status"] in KEEP]
    return out, stale + [f"orphan {k}" for k in orphans]


def build_stages(jrom, recomp: Path) -> dict[Path, dict]:
    docs, by_raw, pending = {}, {}, []
    for src in sorted((ZH / "stages").glob("_STG*.json")):
        stem = src.stem[1:]
        jp = jrom.getFileByName(src.stem + ".bin")
        work, content = stage_sources(recomp, stem)
        entries = []
        for e in json.loads(src.read_text())["edits"]:
            off = int(e["jp_offset"], 16)
            span = None
            if e["kind"] == "script":
                head = script_line(jp, off, e)
                if head is None and any(b >= 0xE0 for b in bytes.fromhex(e["zh_hex"])):
                    span = zh_line(e)
                if head is None and span is None:
                    continue
            elif e["kind"] != "dialogue":
                continue
            raw = bytes(jp[off:off + e["jp_len"]])
            if e["kind"] == "dialogue":
                head = text_at(raw, off)
            en, origin = work.get(off) or (work.get(head) if isinstance(head, int) else None), \
                "recomp:work"
            if not en:
                en, origin = content.get(off) or content.get(off + 1), "recomp:content"
            if head == "none":
                en = None
            ent = {"key": f"edits[jp_offset={e['jp_offset']}]", "jp_sha256": sha(raw),
                   "status": "draft" if en else "todo", "origin": origin if en else "",
                   "text": en or ""}
            if span:
                ent["zh_line"] = list(span)
            if head == "none":
                ent["no_line"] = True
            elif head:
                ent["text_at"] = hex(head)
            if en:
                by_raw.setdefault(raw, en)
            elif head != "none":
                pending.append((ent, raw))
            entries.append(ent)
        docs[EN / f"stages/{src.name}"] = {"language": "en", "source": f"data/zh/stages/{src.name}",
                                           "entries": entries}
    for ent, raw in pending:               # same Japanese block elsewhere
        if raw in by_raw:
            ent.update(status="draft", origin="same-jp", text=by_raw[raw])
    return docs


def build_names(recomp: Path) -> dict:
    rows = [r for r in tsv(recomp / "local/i18n/work/names.tsv") if r["context"] == "pilot"]
    by_cid = {int(r["id"][3:]): r["en"] for r in rows if r["id"].startswith("cid") and r["en"]}
    by_ja = {}
    for r in rows:
        if r["en"]:
            by_ja.setdefault(r["ja"], r["en"])
    jp = {int(c["cid"]): c["name"].get("text", "") for c in
          json.loads((JP / "characters.json").read_text())["characters"]}
    entries = []
    for c in json.loads((ZH / "characters.json").read_text())["characters"]:
        cid = c["cid"]
        ja = jp.get(cid, "")
        en, origin = by_cid.get(cid), "recomp:cid"
        if not en:
            en, origin = by_ja.get(ja), "recomp:ja"
        entries.append({"key": f"characters[cid={cid}].zh", "jp": ja, "jp_sha256": sha(ja),
                        "status": "draft" if en else "todo", "origin": origin if en else "",
                        "text": en or ""})
    return {"language": "en", "source": "data/zh/characters.json", "entries": entries}


def build_unit_weapon_names(recomp: Path) -> dict:
    """unit and weapon names, one entry per distinct Japanese name (master table +0 and the
    weapon sub-records), from work/names.tsv by the Japanese text"""
    by = {}
    for r in tsv(recomp / "local/i18n/work/names.tsv"):
        dom = r["key"].split(":", 1)[0]
        if dom in ("unit", "weapon") and r["en"]:
            by.setdefault((dom, r["ja"]), r["en"])
    seen = {}
    for u in json.loads((JP / "units.json").read_text())["units"]:
        seen.setdefault(("unit", u["name"]["text"]), None)
        for w in u.get("weapons", []):
            seen.setdefault(("weapon", w["text"]), None)
    entries = []
    for dom, ja in seen:
        en = by.get((dom, ja)) or by.get((dom, ja.replace("·", "・")))
        if en and not any(q in ja for q in "「」『』\"＂"):
            en = en.replace('"', "")       # the recomp's quoted weapon names: no quotes in the JP
        entries.append({"key": f"{dom}:{ja}", "jp": ja, "jp_sha256": sha(ja),
                        "status": "draft" if en else "todo", "origin": "recomp:ja" if en else "",
                        "text": en or ""})
    return {"language": "en", "source": "data/jp/units.json", "entries": entries}


def build_cutins(recomp: Path) -> dict:
    """ID cut-in quotes (1dc.bin records): work/id-commands.tsv cutin rows by record, then by
    the Japanese text"""
    rows = [r for r in tsv(recomp / "local/i18n/work/id-commands.tsv") if r["key"].startswith("cutin")]
    by_id = {int(r["id"][5:]): r["en"] for r in rows if r["en"]}
    by_ja = {}
    for r in rows:
        if r["en"]:
            by_ja.setdefault(r["ja"], r["en"])
    entries = []
    for rec in json.loads((JP / "cutins.json").read_text())["records"]:
        ja = rec["text"]
        en, origin = by_id.get(rec["record"]), "recomp:work"
        if not en:
            en, origin = by_ja.get(ja.replace("{00}", "\\n")), "same-jp"
        entries.append({"key": f"cutins[record={rec['record']}]", "jp": ja, "jp_sha256": sha(ja),
                        "status": "draft" if en else "todo", "origin": origin if en else "",
                        "text": en or ""})
    return {"language": "en", "source": "data/jp/cutins.json", "entries": entries}


def build_id_names(recomp: Path) -> dict:
    """ID-command names (IDCmdTable +0, the signature line): work/id-commands.tsv idname rows,
    by the Japanese text (the 1,410 records hold 640 distinct lines)"""
    by_ja = {}
    for r in tsv(recomp / "local/i18n/work/id-commands.tsv"):
        if r["key"].startswith("idname") and r["en"]:
            by_ja.setdefault(r["ja"], r["en"])
    entries = []
    for ch in json.loads((JP / "characters.json").read_text())["characters"]:
        for i in ch.get("ids", []):
            if not i.get("name"):
                continue
            ja = i["name"]["text"]
            en = by_ja.get(ja)
            entries.append({"key": f"ids[idn={i['idn']}]", "jp": ja, "jp_sha256": sha(ja),
                            "status": "draft" if en else "todo",
                            "origin": "recomp:work" if en else "", "text": en or ""})
    return {"language": "en", "source": "data/jp/characters.json ids[].name", "entries": entries}


def _jp_key(s: str) -> str:
    return re.sub(r"\{0[01]\}|\\n|\s|　", "", s)


def build_id_effects(recomp: Path) -> tuple[dict, dict]:
    """ID summaries (IDCmdTable +8) and map-menu details (DETAIL_OFFTAB[didx]):
    work/id-effects.tsv idsummary / iddetail rows, by the Japanese text"""
    rows = tsv(recomp / "local/i18n/work/id-effects.tsv")
    summ = {r["ja"]: r["en"] for r in rows if r["key"].startswith("idsummary") and r["en"]}
    det = {_jp_key(r["ja"]): r["en"] for r in rows if r["key"].startswith("iddetail") and r["en"]}
    s_entries, d_entries, seen = [], [], set()
    for ch in json.loads((JP / "characters.json").read_text())["characters"]:
        for i in ch.get("ids", []):
            if i.get("summary"):
                ja = i["summary"]["text"]
                en = summ.get(ja)
                s_entries.append({"key": f"ids[idn={i['idn']}]", "jp": ja, "jp_sha256": sha(ja),
                                  "status": "draft" if en else "todo",
                                  "origin": "recomp:work" if en else "", "text": en or ""})
            d = i.get("detail")
            if d and d["didx"] not in seen:
                seen.add(d["didx"])
                ja = d["text"]
                en = det.get(_jp_key(ja))
                d_entries.append({"key": f"details[didx={d['didx']}]", "jp": ja, "jp_sha256": sha(ja),
                                  "status": "draft" if en else "todo",
                                  "origin": "recomp:work" if en else "", "text": en or ""})
    d_entries.sort(key=lambda e: int(e["key"].split("=")[1].rstrip("]")))
    return ({"language": "en", "source": "data/jp/characters.json ids[].summary", "entries": s_entries},
            {"language": "en", "source": "data/jp/characters.json ids[].detail", "entries": d_entries})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--recomp", type=Path, default=Path.home() / "sdgundam-recomp")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    fresh = build_stages(jrom, args.recomp)
    fresh[EN / "characters.json"] = build_names(args.recomp)
    fresh[EN / "names.json"] = build_unit_weapon_names(args.recomp)
    fresh[EN / "cutins.json"] = build_cutins(args.recomp)
    fresh[EN / "idnames.json"] = build_id_names(args.recomp)
    fresh[EN / "idsummaries.json"], fresh[EN / "iddetails.json"] = build_id_effects(args.recomp)
    problems, todo, total = [], 0, 0
    for path, doc in fresh.items():
        old = json.loads(path.read_text()) if path.exists() else None
        doc["entries"], bad = merge(old, doc["entries"])
        problems += [f"{path.relative_to(REPO)}: {b}" for b in bad]
        todo += sum(e["status"] == "todo" for e in doc["entries"])
        total += len(doc["entries"])
        if not args.check:
            save(path, doc)
    print(f"{total} entries, {todo} todo, {len(problems)} stale/orphan")
    for p in problems:
        print(" ", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

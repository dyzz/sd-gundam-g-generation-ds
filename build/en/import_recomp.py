#!/usr/bin/env python3
"""Draft data/en from the translation master (docs/EN.md, "Corpus"; docs/TEXT_MASTER.md).

    python build/en/import_recomp.py --jp JP.nds [--recomp ~/sdgundam-recomp] [--check]

Every text comes from sdgundam-recomp content/locales/en, keyed by the Japanese:
  * stage dialogue: the line at jp_offset (or at ``text_at`` of a mixed block, see
    utils/stage_lines), else the same Japanese line in another stage;
  * pilot, unit and weapon names, ID names, summaries, details and cut-in quotes, event lines,
    barks, bios and win / lose conditions: the Japanese text.

`draft` and `todo` entries are rewritten; `edited` and `reviewed` entries are never touched, except
that an `edited` one the master now words the same way becomes a `draft` again.
--check writes nothing: it lists todo, orphan and changed-Japanese entries and exits 1 if any
entry is stale or orphaned.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "build")]

import ndspy.rom  # noqa: E402

from utils import en_barks  # noqa: E402
from utils.stage_lines import script_line, text_at, zh_line  # noqa: E402
from utils.text_master import RECOMP, Master, sha  # noqa: E402

ZH = REPO / "data/zh"
JP = REPO / "data/jp"
EN = REPO / "data/en"
KEEP = ("edited", "reviewed")


def flat(text: str) -> str:
    """the words alone: the build refills every row"""
    return " ".join(re.sub(r"\\n|\n|\{01\}", " ", text).split())


def save(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


def merge(old: dict | None, fresh: list[dict]) -> tuple[list[dict], list[str]]:
    """Fresh entries over the old ones. A hand-touched entry stays, and is reported when its Japanese
    changed; a draft the master no longer has stays and is reported; an unchanged draft stays as it is"""
    prev = {e["key"]: e for e in (old or {}).get("entries", [])}
    out, problems = [], []
    for e in fresh:
        p = prev.pop(e["key"], None)
        if p and p["status"] == "edited" and e["text"] and flat(p["text"]) == flat(e["text"]) and p["jp_sha256"] == e["jp_sha256"]:
            p = {**p, "status": "draft", "text": e["text"], "origin": e["origin"]}
        if p and p["status"] in KEEP:
            if p["jp_sha256"] != e["jp_sha256"]:
                problems.append(e["key"])
        elif p and p["text"] and not e["text"]:
            problems.append(f"not in the master: {e['key']}")
        elif not p or (p["text"], p["jp_sha256"]) != (e["text"], e["jp_sha256"]):
            p = e
        for k in ("text_at", "zh_line"):   # derived from the bytes, not a hand choice
            if k in e:
                p[k] = e[k]
        out.append(p)
    orphans = [k for k, p in prev.items() if p["status"] in KEEP]
    return out, problems + [f"orphan {k}" for k in orphans]


def entry(key: str, ja: str, text: str | None) -> dict:
    return {"key": key, "jp": ja, "jp_sha256": sha(ja), "status": "draft" if text else "todo",
            "origin": "recomp:content" if text else "", "text": text or ""}


def build_stages(jrom, master: Master) -> dict[Path, dict]:
    docs = {}
    for src in sorted((ZH / "stages").glob("_STG*.json")):
        stem = src.stem[1:]
        jp = jrom.getFileByName(src.stem + ".bin")
        entries = []
        for e in json.loads(src.read_text())["edits"]:
            off, span, head = int(e["jp_offset"], 16), None, None
            raw = bytes(jp[off:off + e["jp_len"]])
            if e["kind"] == "script":
                head = script_line(jp, off, e)
                if head is None and any(b >= 0xE0 for b in bytes.fromhex(e["zh_hex"])):
                    span = zh_line(e)
                if head is None and span is None:
                    continue
            elif e["kind"] == "dialogue":
                head = text_at(raw, off)
            else:
                continue
            at = head if isinstance(head, int) else off
            en = None if head == "none" or span else master.line(stem, at, raw[at + 1 - off:])
            ent = {"key": f"edits[jp_offset={e['jp_offset']}]", "jp_sha256": sha(raw),
                   "status": "draft" if en else "todo", "origin": "recomp:content" if en else "",
                   "text": en or ""}
            if span:
                ent["zh_line"] = list(span)
            if head == "none":
                ent["no_line"] = True
            elif head:
                ent["text_at"] = hex(head)
            entries.append(ent)
        docs[EN / f"stages/{src.name}"] = {"language": "en", "source": f"data/zh/stages/{src.name}",
                                           "entries": entries}
    return docs


def build_names(master: Master) -> dict:
    jp = {int(c["cid"]): c["name"].get("text", "") for c in
          json.loads((JP / "characters.json").read_text())["characters"]}
    entries = [entry(f"characters[cid={c['cid']}].zh", jp.get(c["cid"], ""), master.get("pilot", jp.get(c["cid"], "")))
               for c in json.loads((ZH / "characters.json").read_text())["characters"]]
    return {"language": "en", "source": "data/zh/characters.json", "entries": entries}


def build_unit_weapon_names(master: Master) -> dict:
    """unit and weapon names, one entry per distinct Japanese name (master table +0 and the
    weapon sub-records)"""
    seen = {}
    for u in json.loads((JP / "units.json").read_text())["units"]:
        seen.setdefault(("unit", u["name"]["text"]), None)
        for w in u.get("weapons", []):
            seen.setdefault(("weapon", w["text"]), None)
    entries = []
    for dom, ja in seen:
        en = master.get(dom, ja)
        if en and not any(q in ja for q in "「」『』\"＂"):
            en = en.replace('"', "")       # the recomp's quoted weapon names: no quotes in the JP
        entries.append(entry(f"{dom}:{ja}", ja, en))
    return {"language": "en", "source": "data/jp/units.json", "entries": entries}


def build_cutins(master: Master) -> dict:
    """ID cut-in quotes (1dc.bin records)"""
    entries = [entry(f"cutins[record={r['record']}]", r["text"], master.get("cutin", r["text"]))
               for r in json.loads((JP / "cutins.json").read_text())["records"]]
    return {"language": "en", "source": "data/jp/cutins.json", "entries": entries}


def build_ids(master: Master) -> dict[Path, dict]:
    """ID-command names (IDCmdTable +0, the signature line), summaries (+8) and map-menu details
    (DETAIL_OFFTAB[didx])"""
    names, summaries, details = [], [], {}
    for ch in json.loads((JP / "characters.json").read_text())["characters"]:
        for i in ch.get("ids", []):
            for part, domain, out in (("name", "idname", names), ("summary", "idsummary", summaries)):
                if i.get(part):
                    ja = i[part]["text"]
                    out.append(entry(f"ids[idn={i['idn']}]", ja, master.get(domain, ja)))
            d = i.get("detail")
            if d:
                details.setdefault(d["didx"], d["text"])
    detail_entries = [entry(f"details[didx={n}]", ja, master.get("iddetail", ja)) for n, ja in sorted(details.items())]
    return {EN / f"{name}.json": {"language": "en", "source": f"data/jp/characters.json ids[].{part}", "entries": rows}
            for name, part, rows in (("idnames", "name", names), ("idsummaries", "summary", summaries),
                                     ("iddetails", "detail", detail_entries))}


def import_rest(jp_path: Path, master: Master, write: bool) -> tuple[int, int]:
    """Event lines, barks, conditions and bios: files laid out by record, whose text alone is the
    master's. (replaced, kept as edited)"""
    from import_master import Japanese, classify, english
    docs = {n: json.loads((EN / f"{n}.json").read_text()) for n in ("event_text", "barks", "conditions", "bios")}
    find = {"event": {e["offset"]: e for e in docs["event_text"]["entries"]},
            "bark": {e["key"]: e for e in docs["barks"]["entries"]},
            "condition": {f"index={e['index']}": e for e in docs["conditions"]["entries"]},
            "bio-char": {f"index={e['index']}": e for e in docs["bios"]["characters"]},
            "bio-unit": {f"index={e['index']}": e for e in docs["bios"]["units"]}}
    done = kept = 0
    for row in english(Japanese(jp_path), master):
        e = find.get(row.surface, {}).get(row.key)
        if e is None or row.master is None:
            continue
        classify(row, True)
        if row.kind == "same" and not (row.surface == "condition" and row.nds != row.master):
            if e.get("status") == "edited":
                e["status"], done = "draft", done + 1
            continue
        if e.get("status") in KEEP:
            kept += 1
            continue
        if row.surface.startswith("bio"):
            e["pages"] = row.master.split("\\p")
        elif row.surface == "bark":
            e["text"] = flat(row.master).replace("{weapon}", en_barks.W)
        else:                   # a condition's two rows may be two conditions: the build keeps the break
            e["text"] = row.master
        if "origin" in e:
            e["origin"] = "recomp:content"
        done += 1
    for name, doc in docs.items():
        if write and doc != json.loads((EN / f"{name}.json").read_text()):
            save(EN / f"{name}.json", doc)
    return done, kept


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--recomp", type=Path, default=RECOMP)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    jrom = ndspy.rom.NintendoDSRom.fromFile(str(args.jp))
    master = Master("en", args.recomp)
    fresh = build_stages(jrom, master)
    fresh[EN / "characters.json"] = build_names(master)
    fresh[EN / "names.json"] = build_unit_weapon_names(master)
    fresh[EN / "cutins.json"] = build_cutins(master)
    fresh.update(build_ids(master))
    problems, todo, total = [], 0, 0
    for path, doc in fresh.items():
        old = json.loads(path.read_text()) if path.exists() else None
        doc["entries"], bad = merge(old, doc["entries"])
        problems += [f"{path.relative_to(REPO)}: {b}" for b in bad]
        todo += sum(e["status"] == "todo" for e in doc["entries"])
        total += len(doc["entries"])
        if not args.check:
            save(path, doc)
    done, kept = import_rest(args.jp, master, not args.check)
    print(f"event lines, barks, conditions, bios: {done} {'differ' if args.check else 'taken'}, {kept} kept as edited")
    print(f"{total} entries, {todo} todo, {len(problems)} stale/orphan")
    for p in problems:
        print(" ", p)
    return 1 if problems or args.check and done else 0


if __name__ == "__main__":
    sys.exit(main())

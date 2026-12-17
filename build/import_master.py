#!/usr/bin/env python3
"""Compare the NDS text with the sdgundam-recomp translation master (docs/TEXT_MASTER.md).

    python build/import_master.py --jp JP.nds [--recomp ../sdgundam-recomp] [--out work/master] [EDITION ...]

EDITION is zh-Hans, zh-Hant (Taiwan) or en; default all three. Read-only: no file under data/ changes.
Writes to <out>/<edition>/:
  report.md       counts per surface, what does not fit its box, missing glyphs, samples
  <surface>.tsv   every string whose NDS text is not the master's

Each string is in one class:
  same     the master's text in NDS notation
  layout   the same wording: only punctuation, spaces or row breaks differ
  changed  another wording
  absent   the master has no row for this Japanese
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import ndspy.rom  # noqa: E402

from utils import en_barks, text_codec, text_master as M, zh_hant  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402
from utils.stage_lines import script_line, text_at  # noqa: E402

EDITIONS = ("zh-Hans", "zh-Hant", "en")
CLASSES = ("same", "layout", "changed", "absent")
# surface -> (columns, rows) of the box its reader draws (docs/TEXT_SYSTEM.md §5)
BOX = {"stage": (18, 2), "event": (18, 2), "bark": (18, 2), "cutin": (18, 2), "iddetail": (20, 3),
       "condition": (18, 2)}
ATLAS = {*BOX, "bio-char", "bio-unit"}      # mode1 surfaces, drawn from the atlas table; the rest use renderB
SPARE = "欠番"                              # a spare character record: its NDS name is the NDS's own
STAGE_CAP = 0x13400                         # gate stage_file_structure


@dataclass
class Row:
    surface: str
    file: str
    key: str
    ja: str
    master: str | None
    nds: str = ""
    size: int = 0                           # stage lines: bytes the NDS record holds now,
    floor: int = 0                          # and the bytes the Japanese one held
    kind: str = field(default="", init=False)
    fit: str = field(default="", init=False)
    missing: str = field(default="", init=False)


def load(rel: str):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


class Japanese:
    """The Japanese side: ROM bytes and data/jp"""

    def __init__(self, path: Path):
        self.rom = ndspy.rom.NintendoDSRom.fromFile(str(path))
        self.game = GameROM(path)
        self.decode = M.quote_decoder(self.game)
        self.characters = load("data/jp/characters.json")
        self.units = load("data/jp/units.json")
        self.lines = {p.stem[1:]: {int(b["off"], 16): b["text"] for b in load(f"data/jp/stages/{p.name}")["blocks"]}
                      for p in sorted((REPO / "data/jp/stages").glob("_STG*.json"))}

    def file(self, name: str) -> bytes:
        return bytes(self.rom.getFileByName(name))


def stage_edits(jp: Japanese):
    """(file stem, edit, line offset, payload, (start, end) of the line in zh_hex) of every Simplified
    stage edit that holds a line"""
    for path in sorted((REPO / "data/zh/stages").glob("_STG*.json")):
        raw = jp.file(path.stem + ".bin")
        for e in load(f"data/zh/stages/{path.name}")["edits"]:
            off, size = int(e["jp_offset"], 16), e["jp_len"]
            block = raw[off:off + size]
            own = bytes.fromhex(e["zh_hex"])
            if e["kind"] == "dialogue":
                at = text_at(block, off)
                if at == "none":
                    continue
                start = 0 if at is None else max(own.rfind(b"\x15"), 0)
                at = off if at is None else at
            elif e["kind"] == "script":
                at = script_line(raw, off, e)
                if at is None:
                    continue              # commands only, or a line the Simplified added (zh_line)
                start = at - off
            else:
                continue
            yield path.stem, e, at, raw[at + 1:off + size], start


def bio_text(text: str) -> str:
    """a library record as the master writes it: \\p between paragraphs, no row breaks"""
    text = re.sub(r"\{00\}々", r"\\p", text)
    return re.sub(r"\{00\}·|\{[0-9A-F]{2}\}", "", text).lstrip("·々")


def renderb_text(text: str) -> str:
    """{SLOT:n} of a renderB string -> its character"""
    return re.sub(r"\{SLOT:(\d+)\}", lambda m: renderb_text.slots.get(m[1], {}).get("char") or m[0], text)


renderb_text.slots = load("data/renderb_charset.json")["slots"]


def chinese(jp: Japanese, master: M.Master, taiwan: bool):
    """Rows of a Chinese edition, from data/zh or the Taiwan corpus laid over it"""
    doc = (lambda rel: zh_hant.traditional_doc(Path(rel))) if taiwan else (lambda rel: load(f"data/zh/{rel}"))
    cm = charmap("zh-Hant" if taiwan else "zh-Hans")
    br = lambda t: t.replace("{00}", "\\n")     # noqa: E731

    texts = {}
    for stem, e, at, payload, start in stage_edits(jp):
        if stem not in texts:
            texts[stem] = {x["jp_offset"]: x.get("zh_text") for x in doc(f"stages/{stem}.json")["edits"]}
        nds = texts[stem][e["jp_offset"]]
        if nds is None or "ぁ" in nds:          # a mixed block: decode the line itself
            nds = text_codec.decode(bytes.fromhex(e["zh_hex"])[start + 1:], cm) if nds is None else nds.rsplit("ぁ", 1)[1]
        nds = re.sub(r"(\{00\})+$", "", nds)
        yield Row("stage", stem, e["jp_offset"], jp.lines[stem[1:]].get(at, ""),
                  master.line(stem[1:], at, payload), br(nds), len(e["zh_hex"]) // 2 - start, len(payload) + 1)

    blocks = {int(b["off"], 16): b["text"] for b in load("data/jp/event_text.json")["blocks"]}
    for e in doc("event_text.json")["entries"]:
        ja = blocks.get(int(e["offset"], 16))
        if ja:
            yield Row("event", "event_text", e["offset"], ja, master.get("event", ja), e["zh"].replace(" / ", "\\n"))

    people = {c["cid"]: c for c in doc("characters.json")["characters"]}
    details = {d["didx"]: d["zh"] for d in doc("idcmd_details.json")["details"]}
    cutins = {g["group"]: g["zh"] for g in doc("files/battle/cutin_quotes.json")["groups"]}
    seen = set()
    for c in jp.characters["characters"]:
        own = people.get(c["cid"], {})
        if c["name"]["text"] != SPARE:
            yield Row("pilot", "characters", f"cid={c['cid']}", c["name"]["text"],
                      master.get("pilot", c["name"]["text"]), own.get("zh", ""))
        ids = {i["idn"]: i for i in own.get("ids", [])}
        for i in c.get("ids", []):
            for part, surface in (("name", "idname"), ("summary", "idsummary")):
                ja = i.get(part, {}).get("text")
                if ja:
                    yield Row(surface, "characters", f"idn={i['idn']}", ja, master.get(surface, ja),
                              renderb_text(ids.get(i["idn"], {}).get(part, {}).get("zh", "")))
            d = i.get("detail")
            if d and ("d", d["didx"]) not in seen:
                seen.add(("d", d["didx"]))
                yield Row("iddetail", "idcmd_details", f"didx={d['didx']}", d["text"], master.get("iddetail", d["text"]),
                          br(re.sub(r"(\{01\})+", " ", details.get(d["didx"], ""))))
    for r in load("data/jp/cutins.json")["records"]:
        if r["record"] in cutins:
            yield Row("cutin", "cutin_quotes", f"record={r['record']}", r["text"], master.get("cutin", r["text"]),
                      cutins[r["record"]].replace("{00}。", "\\n"))

    machines = {u["utid"]: u for u in doc("units.json")["units"]}
    for u in jp.units["units"]:
        own = machines.get(u["utid"], {})
        yield Row("unit", "units", f"utid={u['utid']}", u["name"]["text"], master.get("unit", u["name"]["text"]), own.get("zh", ""))
        weapons = {w["slot"]: w.get("zh", "") for w in own.get("weapons", [])}
        for w in u.get("weapons", []):
            yield Row("weapon", "units", f"utid={u['utid']} slot={w['slot']}", w["text"], master.get("weapon", w["text"]),
                      weapons.get(w["slot"], ""))

    for kind, table, source in (("char", "character_bios", jp.characters["characters"] + jp.characters.get("unassigned_bios", [])),
                                ("unit", "unit_bios", jp.units["units"] + jp.units.get("unassigned_bios", []))):
        bios = {b["index"]: b["text"] for x in source for b in [x.get("bio") or x] if "index" in b and "text" in b}
        for r in doc(f"files/library/{table}.json")["records"]:
            ja = bios.get(r["index"])
            if ja and r.get("zh"):
                yield Row(f"bio-{kind}", table, f"index={r['index']}", ja, master.get(f"bio-{kind}", ja), bio_text(r["zh"]))

    for bank in en_barks.FILES:
        raw = jp.file(bank)
        for e in doc(f"files/barks/{bank[:-4]}.json")["edits"]:
            off = int(e["offset"], 16)
            pages = M.quote_pages(raw[off:off + e["size"]], jp.decode)
            if pages:
                yield bark_row(master, bank, e["offset"], pages, "//",
                               e["zh"].replace("{00}{02}", "//").replace("{00}。", "\\n").replace("{00}·", "{weapon}"))

    parts = {r["index"]: r.get("zh") for r in doc("files/hangar/part_names.json")["entries"]}
    for p in load("data/jp/parts.json")["parts"]:
        if parts.get(p["index"]):
            ja = p["name"]["text"]
            yield Row("part", "part_names", f"index={p['index']}", ja, master.get("part", ja),
                      parts[p["index"]].replace("{01}", ""))
    series = {s["series_id"]: s["zh"] for s in doc("gallery.json")["series"]}
    for s in load("data/jp/gallery.json")["series"]:
        yield Row("series", "gallery", s["series_id"], s["jp"], master.get("series", s["jp"]), series.get(s["series_id"], ""))
    titles = {d["index"]: d["title"] for p in (REPO / "data/jp/stages").glob("_STG*.json")
              for d in load(f"data/jp/stages/{p.name}")["descriptors"] if d.get("title")}
    for t in doc("placements/stage_titles.json")["entries"]:
        if t["domain"] == "stage_title_stream" and (ja := titles.get(t["record_ids"][0])):
            yield Row("title", "stage_titles", t["id"], ja, master.get("stage", ja), t["zh"])
    for c in doc("system_text.json")["conditions"]:
        ja = "\\n".join(c["jp"]).removesuffix("\\n")
        yield Row("condition", "system_text", f"index={c['index']}", ja, master.get("condition", ja),
                  "\\n".join(c["lines"]).removesuffix("\\n"))


def bark_row(master, bank, key, pages, sep, nds) -> Row:
    """a bark is several master rows, one per page; absent unless every page has one"""
    got = [master.get("quote", p) for p in pages]
    return Row("bark", bank, key, sep.join(pages), sep.join(got) if all(got) else None, nds)


def english(jp: Japanese, master: M.Master):
    """Rows of the English edition, from data/en"""
    def entries(rel):
        return {e["key"]: e["text"] for e in load(f"data/en/{rel}.json")["entries"]}

    stage = {}
    for stem, e, at, payload, _ in stage_edits(jp):
        if stem not in stage:
            stage[stem] = entries(f"stages/{stem}")
        yield Row("stage", stem, e["jp_offset"], jp.lines[stem[1:]].get(at, ""), master.line(stem[1:], at, payload),
                  stage[stem].get(f"edits[jp_offset={e['jp_offset']}]", ""))
    for e in load("data/en/event_text.json")["entries"]:
        if e["jp"]:
            yield Row("event", "event_text", e["offset"], e["jp"], master.get("event", e["jp"]), e["text"])
    pilots, names = entries("characters"), entries("names")
    idnames, summaries, details, cutins = map(entries, ("idnames", "idsummaries", "iddetails", "cutins"))
    seen = set()
    for c in jp.characters["characters"]:
        ja = c["name"]["text"]
        yield Row("pilot", "characters", f"cid={c['cid']}", ja, master.get("pilot", ja), pilots.get(f"characters[cid={c['cid']}].zh", ""))
        for i in c.get("ids", []):
            for part, surface, table in (("name", "idname", idnames), ("summary", "idsummary", summaries)):
                ja = i.get(part, {}).get("text")
                if ja:
                    yield Row(surface, surface, f"idn={i['idn']}", ja, master.get(surface, ja), table.get(f"ids[idn={i['idn']}]", ""))
            d = i.get("detail")
            if d and d["didx"] not in seen:
                seen.add(d["didx"])
                yield Row("iddetail", "iddetails", f"didx={d['didx']}", d["text"], master.get("iddetail", d["text"]),
                          details.get(f"details[didx={d['didx']}]", ""))
    for r in load("data/jp/cutins.json")["records"]:
        yield Row("cutin", "cutins", f"record={r['record']}", r["text"], master.get("cutin", r["text"]), cutins.get(f"cutins[record={r['record']}]", ""))
    for key, text in names.items():
        domain, ja = key.split(":", 1)
        yield Row(domain, "names", key, ja, master.get(domain, ja), text)
    bios = load("data/en/bios.json")
    for kind, group, source in (("char", "characters", jp.characters), ("unit", "units", jp.units)):
        rows = source[group] + source.get("unassigned_bios", [])
        text = {b["index"]: b["text"] for x in rows for b in [x.get("bio") or x] if "index" in b and "text" in b}
        for r in bios[group]:
            ja = text.get(r["index"], "")
            yield Row(f"bio-{kind}", "bios", f"index={r['index']}", ja, master.get(f"bio-{kind}", ja), "\\p".join(r["pages"]))
    barks = {e["jp"]: e for e in load("data/en/barks.json")["entries"]}
    seen = set()
    for bank, records in en_barks.jp_records(jp.game, jp.rom).items():
        for raw, segs in records:
            for a, b in zip(segs, en_barks.parse_record(jp.game, raw, jp.decode)):
                key = en_barks.seg_key(a)
                pages = ["\\n".join(p).replace(en_barks.W, "{weapon}") for p in b["pages"]]
                pages = [p for p in (re.sub(r"(\\n)+$", "", p) for p in pages) if p]
                if key in barks and key not in seen and pages:
                    seen.add(key)
                    yield bark_row(master, bank, barks[key]["key"], pages, " ", barks[key]["text"].replace(en_barks.W, "{weapon}"))
    for c in load("data/en/conditions.json")["entries"]:
        ja = "\\n".join(c["jp"]).removesuffix("\\n")
        yield Row("condition", "conditions", f"index={c['index']}", ja, master.get("condition", ja), c["text"])


def charmap(edition: str) -> text_codec.Charmap:
    return text_codec.Charmap(REPO / ("data/zh-hant/_font/charmap.json" if edition == "zh-Hant" else "data/charmap.json"))


def classify(row: Row, english: bool) -> None:
    if row.master is None:
        row.kind = "absent"
        return
    want, have = row.master, row.nds
    if english:                             # the English build refills every row
        flat = lambda t: " ".join(re.sub(r"\\n|\{01\}", " ", t).split())  # noqa: E731
        want, have = flat(want), flat(have)
    else:
        want = M.to_nds(want, row.ja)
    row.kind = "same" if want == have else "layout" if M.rough(want) == M.rough(have) else "changed"


def measure(row: Row, cm) -> None:
    """whether the master's text has its glyphs and fits the box"""
    if row.master is None or row.surface not in ATLAS:
        return
    text = M.to_nds(row.master)
    row.missing = "".join(dict.fromkeys(c for c in re.sub(r"\\[np]|//|\{\w+\}| ", "", text) if cm.slot_of(c) is None))
    if row.surface in BOX:
        got = [M.fit(p.replace("{weapon}", ""), *BOX[row.surface]) for p in text.split("//")]
        row.fit = max(got, key=("fits", "rewrap", "over").index)


def stage_sizes(rows: list[Row], cm) -> dict[str, int]:
    """estimated built size of every stage file once its lines carry the master's text: a record never
    gets shorter than the Japanese one, and a character without a cell counts as two bytes"""
    sizes = {p.stem: load(f"data/zh/stages/{p.name}")["built_size"] for p in (REPO / "data/zh/stages").glob("_STG*.json")}
    for r in rows:
        if r.surface == "stage" and r.master and r.kind != "same":
            text = M.to_nds(r.master)
            text = M.CONTROL.sub("\0", text)
            need = 3 + sum(1 if (s := cm.slot_of(c)) is not None and s < 0xE0 else 2 for c in text.replace("\\n", "")) + text.count("\\n")
            sizes[r.file] += max(r.floor, need) - r.size
    return sizes


def table(head: list[str], body: list[list]) -> list[str]:
    return ["| " + " | ".join(map(str, x)) + " |" for x in (head, ["---"] * len(head), *body)] + [""]


def cell(text: str, width: int = 90) -> str:
    text = text.replace("|", "\\|")
    return text if len(text) <= width else text[:width - 1] + "…"


def report(edition: str, revision: str, rows: list[Row], out: Path, cm) -> Counter:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.tsv"):
        old.unlink()
    surfaces = list(dict.fromkeys(r.surface for r in rows))
    count = Counter((r.surface, r.kind) for r in rows)
    lines = [f"# {edition}: NDS text against the master", "", f"Master: sdgundam-recomp {revision}", "",
             "Records; a text that several records repeat counts once for each.", ""]
    lines += table(["surface", "records", *CLASSES],
                   [[s, sum(count[s, k] for k in CLASSES), *(count[s, k] for k in CLASSES)] for s in surfaces])
    if cm:
        fits = Counter((r.surface, r.fit) for r in rows if r.fit)
        lines += ["## Fit", "", "The master's text in the NDS box: with its own row breaks, after other breaks, or too long.", ""]
        lines += table(["surface", "box", "fits", "rewrap", "over"],
                       [[s, "{}×{}".format(*BOX[s]), *(fits[s, f] for f in ("fits", "rewrap", "over"))] for s in surfaces if s in BOX])
        need = Counter(c for r in rows for c in r.missing)
        lines += [f"Characters without an atlas cell: {len(need)}, in {sum(bool(r.missing) for r in rows)} records", "",
                  "".join(c for c, _ in need.most_common()) or "none", ""]
        big = {f: n for f, n in stage_sizes(rows, cm).items() if n > STAGE_CAP}
        lines += [f"Stage files over the 0x{STAGE_CAP:X} cap (estimate): "
                  + (", ".join(f"{f} +{n - STAGE_CAP} B" for f, n in sorted(big.items())) or "none"), ""]
    lines += ["## Samples", ""]
    pick = random.Random(0)
    for s in surfaces:
        groups: dict[tuple, list[Row]] = {}
        for r in rows:
            if r.surface == s and r.kind != "same":
                groups.setdefault((r.kind, r.ja, r.nds, r.master, r.fit, r.missing), []).append(r)
        if not groups:
            continue
        with (out / f"{s}.tsv").open("w", encoding="utf-8", newline="") as dest:
            w = csv.writer(dest, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, quotechar=None, escapechar="\\")
            dest.write("\t".join(("class", "records", "file", "key", "ja", "nds", "master", "fit", "missing")) + "\n")
            for (kind, ja, nds, text, fit, missing), same in groups.items():
                cells = (kind, len(same), same[0].file, same[0].key, ja, nds, text or "", fit, missing)
                dest.write("\t".join(str(c).replace("\t", " ").replace("\n", "\\n") for c in cells) + "\n")
        changed = [g for g in groups if g[0] == "changed"]
        if changed:
            lines += [f"### {s}", ""]
            lines += table(["ja", "nds", "master"], [[cell(g[1]), cell(g[2]), cell(g[3])] for g in pick.sample(changed, min(8, len(changed)))])
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("editions", nargs="*", metavar="EDITION", default=list(EDITIONS))
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--recomp", type=Path, default=M.RECOMP)
    ap.add_argument("--out", type=Path, default=REPO / "work/master")
    args = ap.parse_args(argv)
    if bad := set(args.editions) - set(EDITIONS):
        ap.error(f"no such edition: {', '.join(sorted(bad))} (Hong Kong has no master of its own)")
    if zh_hant.REGION != "tw":
        ap.error("unset ZH_HANT_REGION: the zh-Hant master is the Taiwan text")
    jp = Japanese(args.jp)
    for edition in args.editions:
        master = M.Master(edition, args.recomp)
        is_en = edition == "en"
        rows = list(english(jp, master) if is_en else chinese(jp, master, edition == "zh-Hant"))
        cm = None if is_en else charmap(edition)
        for r in rows:
            classify(r, is_en)
            if cm:
                measure(r, cm)
        count = report(edition, master.revision(), rows, args.out / edition, cm)
        total = Counter(r.kind for r in rows)
        print(f"{edition}: {len(rows)} records, " + ", ".join(f"{total[k]} {k}" for k in CLASSES)
              + f" -> {args.out / edition / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

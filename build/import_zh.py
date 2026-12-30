#!/usr/bin/env python3
"""Import the Simplified text from the master (sdgundam-recomp content/locales/zh-Hans).

    python build/import_zh.py --jp JP.nds [--recomp ../sdgundam-recomp] [--check]

Every string of data/zh that the master also holds takes the master's wording in NDS notation
(utils/text_master.to_nds), laid out for its box:

* stage lines      the bytes after the line's 0x15 (data/zh/stages); a record grows by what it
                   needs, and in a file that would pass the 0x13400 cap the records shrink again
* event text       data/zh/event_text.json and the pool-B strings of its pointer lines, the whole
                   set laid out anew: a row stays inline where the record holds it
* cut-ins, barks   data/zh/files/battle/cutin_quotes.json, data/zh/files/barks
* bios             data/zh/files/library, through build/reflow_bios.layout
* ID command       names, summaries (data/zh/characters.json) and details
* conditions, chapter titles, series and part names

``data/text_master.json`` lists the strings that keep a text of their own, each with the hash of the
master text it stands for and the reason; a master text that changed under an override is reported.
Characters without an atlas cell are registered in data/charmap.json at free ZH-band cells first.
The run records the master's commit there. Afterwards: build/relayout_renderA.py
and the font tools (AGENTS.md "Glyph minting"), then the build.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "build")]

import reflow_bios  # noqa: E402
from gamehanfont import is_hanzi  # noqa: E402
from import_master import Japanese, load, stage_edits  # noqa: E402
from text_layout import ROW_CODES, Layout, codes  # noqa: E402
from utils import en_barks, font_atlas, text_codec as T, text_master as M  # noqa: E402

ZH = REPO / "data/zh"
RECORD = REPO / "data/text_master.json"
CHARMAP = REPO / "data/charmap.json"
L_ZH = 2196



class Importer:
    """The Simplified edition; build/zh_hant/import_corpus.py is the same for a Traditional corpus."""

    RECORD = RECORD

    def __init__(self, jp: Japanese, master: M.Master, dry: bool):
        self.jp, self.master, self.dry = jp, master, dry
        self.record = json.loads(self.RECORD.read_text(encoding="utf-8"))
        self.over = {(e["surface"], e["file"], e["key"]): e for e in self.record["overrides"]}
        self.used: set[tuple] = set()
        self.notes: list[str] = []
        self.words = tuple({self.nds(w, "") for (d, _k), t in master.text.items() if d in ("pilot", "unit", "weapon")
                            for w in (t, *t.split("·")) if len(w) > 1} | {"可能"})
        self.count: Counter = Counter()
        self.changed: list[str] = []

    def save(self, rel: str, doc) -> None:
        path, text = ZH / rel, json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
        if json.loads(path.read_text(encoding="utf-8")) != doc:
            self.changed.append(rel)
            if not self.dry:
                path.write_text(text, encoding="utf-8")

    # ---- text --------------------------------------------------------------------------------

    def text(self, surface: str, file: str, key: str, ja: str, master: str | None) -> str | None:
        """the NDS text of one string (\\n row breaks), None where the master has none"""
        if master is None:
            return None
        own = self.over.get((surface, file, key))
        if own:
            self.used.add((surface, file, key))
            if own["master"] != M.sha(master)[:16]:
                self.notes.append(f"override {surface} {file} {key}: the master text changed: {master}")
            return own["text"]
        return self.nds(master, ja)

    def nds(self, text: str, ja: str) -> str:
        """a master text in this edition's wording and the NDS notation"""
        return M.to_nds(text, ja)

    def doc(self, rel: str) -> dict:
        """a data/zh file with this edition's text"""
        return load(f"data/zh/{rel}")

    def rows(self, text: str, height: int, where: str) -> list[str]:
        """the rows of a box: the master's own breaks, else the best ones that fit"""
        rows = text.replace(" ", "{01}").split("\\n")
        if len(rows) <= height and all(codes(r) <= ROW_CODES for r in rows):
            return rows
        again = M.wrap(text, ROW_CODES, height, self.words)
        if again is None:
            raise SystemExit(f"{where}: {text!r} does not fit {height} rows of {ROW_CODES}; "
                             f"shorten it in the master or add an override")
        self.notes.append(f"rewrapped {where}: {' / '.join(again)}")
        return [r.replace(" ", "{01}") for r in again]

    @staticmethod
    def blanks(own: str, text: str) -> str:
        """the NDS text where the master's differs from it only by the {01} blanks: the master's battle
        quotes do not carry the Japanese blank after ！ or ？"""
        return own if own.replace("{01}", "") == text.replace("{01}", "") else text

    # ---- glyphs ------------------------------------------------------------------------------

    def register(self, text: str) -> None:
        """give every hanzi of ``text`` without a cell the first free ZH-band cell"""
        raw = json.loads(CHARMAP.read_text(encoding="utf-8"))
        self.cm = T.Charmap(CHARMAP)
        self.lay = Layout(self.cm, font_atlas.load_effective_atlas(REPO / "data"))
        new = [c for c in dict.fromkeys(text) if self.cm.slot_of(c) is None]
        carried = {e["char"] for e in load("data/font/nonhanzi_cells.json")["cells"]}
        other = [c for c in new if not is_hanzi(c) and c not in carried]
        if other:
            raise SystemExit(f"no cell for {other}: map the mark in text_master.to_nds or add it to nonhanzi_cells.json")
        taken, slot = set(raw["two_byte_zh"].values()), L_ZH
        for c in sorted(new):
            while slot in taken or T.Charmap._token_hazard(slot):
                slot += 1
            raw["two_byte_zh"][c] = slot
            taken.add(slot)
        if new and not self.dry:
            CHARMAP.write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for c in new:
            self.cm.two_byte_zh[c] = self.cm.stage_zh[c] = raw["two_byte_zh"][c]
            self.cm.slot_to_char[raw["two_byte_zh"][c]] = c
        self.count["new glyphs"] = len(new)

    # ---- surfaces ----------------------------------------------------------------------------

    def plan(self) -> None:
        """collect every target text first, so that all new characters get their cells"""
        ja_lines = self.jp.lines
        self.stage = []                                 # (stem, jp_offset, start, rows)
        for stem, e, at, payload, start in stage_edits(self.jp):
            ja = ja_lines[stem[1:]].get(at, "")
            text = self.text("stage", stem, e["jp_offset"], ja, self.master.line(stem[1:], at, payload))
            if text is None:
                self.notes.append(f"stage {stem} {e['jp_offset']}: the master has no such line")
                continue
            credit = text.count("\\n") > 1              # a staff card: as many rows as the Japanese
            height = max(2, ja.count("{00}") + 1) if credit else 2
            rows = self.rows(text, height, f"{stem} {e['jp_offset']}")
            self.stage.append((stem, e["jp_offset"], start, M.credit_columns(rows) if credit else rows))

        blocks = {int(b["off"], 16): b["text"] for b in load("data/jp/event_text.json")["blocks"]}
        self.events = {}
        for e in self.doc("event_text.json")["entries"]:
            ja = blocks.get(int(e["offset"], 16))
            text = ja and self.text("event", "event_text", e["offset"], ja, self.master.get("event", ja))
            self.events[e["offset"]] = self.rows(text, 2, f"event {e['offset']}") if text else e["zh"].split(" / ")

        self.cutins = {}
        for r in load("data/jp/cutins.json")["records"]:
            text = self.text("cutin", "cutin_quotes", f"record={r['record']}", r["text"], self.master.get("cutin", r["text"]))
            if text is not None:
                self.cutins[r["record"]] = "{00}。".join(self.rows(text, 2, f"cut-in {r['record']}"))

        self.barks = {}
        for bank in en_barks.FILES:
            raw = self.jp.file(bank)
            for e in self.doc(f"files/barks/{bank[:-4]}.json")["edits"]:
                off = int(e["offset"], 16)
                ja = M.quote_pages(raw[off:off + e["size"]], self.jp.decode)
                got = [self.text("bark", bank, f"{e['offset']}#{k}", p, self.master.get("quote", p)) for k, p in enumerate(ja)]
                own = e["zh"].split("{00}{02}")
                if not any(got) or len(own) != len(got):
                    continue
                pages = [o if t is None else self.blanks(o, "{00}。".join(self.rows(
                    t.replace("{weapon}", "\1"), 2, f"bark {bank} {e['offset']}")).replace("\1", "{00}·")) for o, t in zip(own, got)]
                self.barks[bank, e["offset"]] = "{00}{02}".join(pages)

        self.bios = {}
        for kind, table, source in (("char", "character_bios", self.jp.characters), ("unit", "unit_bios", self.jp.units)):
            people = source["characters" if kind == "char" else "units"] + source.get("unassigned_bios", [])
            for x in people:
                b = x.get("bio") or x
                if "index" not in b or "text" not in b:
                    continue
                text = self.text(f"bio-{kind}", table, f"index={b['index']}", b["text"], self.master.get(f"bio-{kind}", b["text"]))
                if text is not None:
                    self.bios[kind, b["index"]] = self.bio(text, b["text"], kind, b["index"])

        self.details = {}
        self.names = {}
        for c in self.jp.characters["characters"]:
            for i in c.get("ids", []):
                for part, domain in (("name", "idname"), ("summary", "idsummary")):
                    ja = i.get(part, {}).get("text")
                    if ja and "予備" not in ja:
                        self.names[i["idn"], part] = self.text(domain, "characters", f"idn={i['idn']}", ja, self.master.get(domain, ja))
                if d := i.get("detail"):
                    self.details[d["didx"]] = self.text("iddetail", "idcmd_details", f"didx={d['didx']}", d["text"],
                                                        self.master.get("iddetail", d["text"]))

    def bio(self, text: str, ja: str, kind: str, index: int) -> str:
        pages = [p.replace("\\n", "").replace("{01}", "").replace(" ", "") for p in text.split("\\p")]
        quote = None
        if kind == "char" and ja.startswith("「") and (m := re.match(r"(「[^」]*」)(.*)", pages[0], re.S)):
            quote, pages[0] = m[1], m[2]
        pages = [p for p in pages if p]
        rec = {"index": index, "quote": quote, "pages": pages}
        self.bio_problems = getattr(self, "bio_problems", [])
        self.bio_problems.append((kind, rec))
        return reflow_bios.layout(quote, pages)

    # ---- writing -----------------------------------------------------------------------------

    def write_stages(self) -> None:
        by_stage: dict[str, list] = {}
        for stem, off, start, rows in self.stage:
            by_stage.setdefault(stem, []).append((off, start, rows))
        for stem, lines in by_stage.items():
            doc = load(f"data/zh/stages/{stem}.json")
            edits = {e["jp_offset"]: e for e in doc["edits"]}
            touched = []
            for off, start, rows in lines:
                e, text = edits[off], "{00}".join(rows)
                own = T.decode(bytes.fromhex(e["zh_hex"])[start + 1:], self.cm)
                self.count["stage"] += own.replace("{00}", "") != text.replace("{00}", "")
                touched.append(self.lay.line(e, start, text, f"{stem} {off}"))
                lead = e.get("zh_text", "").rsplit("ぁ", 1)
                e["zh_text"] = (lead[0] + "ぁ" if len(lead) > 1 else "") + text
            over = self.lay.fit_stage(stem, self.jp.file(stem + ".bin"), doc, touched)
            if over and not self.dry:
                raise SystemExit(f"{stem}: {over} B over the stage buffer")
            self.save(f"stages/{stem}.json", doc)

    def write_events(self) -> None:
        doc, bank = load("data/zh/event_text.json"), load("data/zh/placements/briefing_blobs.json")
        fragments = [load(f"data/{rel}") for rel in bank.get("fragments", [])]
        self.count["event"] += self.lay.lay_events(doc, bank, fragments, self.events)
        self.save("event_text.json", doc)
        self.save("placements/briefing_blobs.json", bank)

    def write_battle(self) -> None:
        doc = load("data/zh/files/battle/cutin_quotes.json")
        for g in doc["groups"]:
            text = self.cutins.get(g["group"])
            text = text and self.blanks(g["zh"], text)
            if text and text != g["zh"]:
                g["zh"], g["zh_hex"] = text, self.lay.encode(text).hex()
                self.count["cutin"] += 1
        self.save("files/battle/cutin_quotes.json", doc)
        for bank in en_barks.FILES:
            rel = f"files/barks/{bank[:-4]}.json"
            doc = load(f"data/zh/{rel}")
            for e in doc["edits"]:
                text = self.barks.get((bank, e["offset"]))
                if text and text != e["zh"]:
                    e["zh"] = text
                    self.count["bark"] += 1
            self.save(rel, doc)

    def write_bios(self) -> None:
        bad = [f"bio {kind} {rec['index']}: {'; '.join(p)}" for kind, rec in self.bio_problems
               if (p := [x for x in reflow_bios.problems(rec, kind) if not x.startswith("unencodable")])]
        for kind, table in (("char", "character_bios"), ("unit", "unit_bios")):
            doc = load(f"data/zh/files/library/{table}.json")
            for r in doc["records"]:
                text = self.bios.get((kind, r["index"]))
                if text and r.get("zh") and text != r["zh"]:
                    r["zh"] = text
                    self.count[f"bio-{kind}"] += 1
            self.save(f"files/library/{table}.json", doc)
        self.notes += bad

    def write_names(self) -> None:
        doc, glyphs = load("data/zh/characters.json"), load("data/renderb_charset.json")["slots"]
        for c in doc["characters"]:
            for i in c.get("ids", []):
                for part in ("name", "summary"):
                    text, own = self.names.get((i["idn"], part)), i.get(part, {}).get("zh")
                    if text is None or not own:
                        continue
                    if part == "name":          # breaks, blanks and … stay as they are
                        same, text = M.rough(own) == M.rough(text), text.replace("{01}", "")
                    else:                       # {SLOT:n}: the game's own 8x16 Latin
                        same = text == re.sub(r"\{SLOT:(\d+)\}", lambda m: glyphs[m[1]]["char"], own)
                    if not same:
                        i[part]["zh"] = text
                        self.count[f"id{part}"] += 1
        details = load("data/zh/idcmd_details.json")
        for d in details["details"]:
            text = self.details.get(d["didx"])
            if text and M.rough(text) != M.rough(d["zh"]):
                self.notes.append(f"ID detail {d['didx']} differs in wording: {text}")
        gallery, parts = load("data/zh/gallery.json"), load("data/zh/files/hangar/part_names.json")
        for s in load("data/jp/gallery.json")["series"]:
            for x in gallery["series"]:
                text = self.master.get("series", s["jp"])
                if x["series_id"] == s["series_id"] and text and x["zh"] != M.to_nds(text, s["jp"]):
                    x["zh"] = M.to_nds(text, s["jp"])
                    self.count["series"] += 1
        texts = load("data/zh/system_text.json")
        for c in texts["conditions"]:
            ja = "\\n".join(c["jp"]).removesuffix("\\n")
            text = self.text("condition", "system_text", f"index={c['index']}", ja, self.master.get("condition", ja))
            rows = (self.rows(text, 2, f"condition {c['index']}") + [""])[:2] if text else c["lines"]
            if rows != c["lines"]:
                c["lines"] = rows
                self.count["condition"] += 1
        titles, labels = load("data/zh/placements/stage_titles.json"), load("data/zh/placements/atlas_tail_labels.json")
        real = {d["index"]: d["title"] for p in (REPO / "data/jp/stages").glob("_STG*.json")
                for d in load(f"data/jp/stages/{p.name}")["descriptors"] if d.get("title")}
        for t in titles["entries"]:
            ja = real.get(t["record_ids"][0]) if t["domain"] == "stage_title_stream" else None
            text = ja and self.text("title", "stage_titles", t["id"], ja, self.master.get("stage", ja))
            if not text:
                continue
            t["jp"], text = ja, text.replace(" ", "{01}")
            if text != t["zh"]:
                self.notes.append(f"title {t['id']}: {t['zh']} -> {text}")
                t["zh"] = t["source_zh"] = text
                t["adjustments"] = []
                self.count["title"] += 1
        self.lay.lay_slots(titles, labels)
        self.lay.lay_cards(titles)
        self.save("characters.json", doc)
        self.save("gallery.json", gallery)
        self.save("system_text.json", texts)
        self.save("placements/stage_titles.json", titles)
        self.save("placements/atlas_tail_labels.json", labels)

    def run(self) -> None:
        self.register("".join(re.sub(r"\{[^}]*\}", "", t) for t in self.plan_texts()))
        self.write_stages()
        self.write_events()
        self.write_battle()
        self.write_bios()
        self.write_names()
        self.notes += self.lay.notes
        for key in sorted(self.over.keys() - self.used):
            self.notes.append(f"unused override {key}")
        if not self.dry:
            self.record["revision"] = self.master.revision()
            RECORD.write_text(json.dumps(self.record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def plan_texts(self):
        self.plan()
        for _s, _o, _p, rows in self.stage:
            yield from rows
        for rows in self.events.values():
            yield from rows
        yield from self.cutins.values()
        yield from self.barks.values()
        yield from self.bios.values()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--recomp", type=Path, default=M.RECOMP)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when data/zh differs from the master")
    args = ap.parse_args(argv)
    it = Importer(Japanese(args.jp), M.Master("zh-Hans", args.recomp), args.check)
    it.run()
    print(dict(it.count))
    print("\n".join(it.notes))
    print(f"{len(it.changed)} file(s) differ from the master" if args.check else f"{len(it.changed)} file(s) written")
    return 1 if args.check and it.changed else 0


if __name__ == "__main__":
    raise SystemExit(main())

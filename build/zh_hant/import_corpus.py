#!/usr/bin/env python3
"""Import the Taiwan text from the master (sdgundam-recomp content/locales/zh-Hant) into the corpus.

    python build/zh_hant/import_corpus.py --jp JP.nds [--recomp ../sdgundam-recomp] [--check]

With ZH_HANT_REGION=hk the Hong Kong corpus takes the same text in Hong Kong's names, wording and
characters (build/zh_hant/hong_kong.py).

Every corpus string the master also holds (stage lines, briefings, barks, cut-ins, bios, names, ID
command text, conditions, titles, series and parts) is written in the NDS notation, its rows broken
for the box, with status ``master``: change it in the master, not here.  What the master lacks (menus,
the battle effect banks, terrain, image text) stays a draft or a hand edit.  Run build/zh_hant/draft.py
--prune first when data/zh changed, so that every string has an entry.

``_tables/text_master.json`` holds the master commit and the overrides, as data/text_master.json does
for the Simplified text; Hong Kong also takes Taiwan's overrides where it has none.  Needs no third-party module but ndspy.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "build")]

from import_master import Japanese, load, stage_edits  # noqa: E402
from import_zh import Importer  # noqa: E402
from utils import text_codec as T, text_master as M, zh_hant as Z  # noqa: E402

NAME_QUOTES = str.maketrans("「」", "『』")      # the name face (renderB) has only these
MARK = re.compile(r"([！？…、。]+)(\{01\})?")


def like(own: str, text: str) -> str:
    """``text`` with the {01} blanks ``own`` has after its marks, when both have the same marks (the
    master's battle quotes and ID names do not carry the Japanese blank)"""
    a, b = MARK.findall(own), MARK.findall(text)
    if "{01}" in text or [m for m, _ in a] != [m for m, _ in b]:
        return text
    blanks = iter(x for _, x in a)
    return MARK.sub(lambda m: m[1] + next(blanks), text)


class Corpus(Importer):
    RECORD = Z.TABLES / "text_master.json"

    def __init__(self, jp: Japanese, master: M.Master, dry: bool):
        self.hk, self.taiwan = None, {}
        if Z.REGION == "hk":
            from hong_kong import HongKong
            self.hk = HongKong()
            tw = json.loads((Z.CORPORA["tw"] / "_tables/text_master.json").read_text(encoding="utf-8"))
            self.taiwan = {(e["surface"], e["file"], e["key"]): e["text"] for e in tw["overrides"]}
        super().__init__(jp, master, dry)
        self.words += tuple({n for _tw, n, _ja in self.hk.names if len(n) > 1}) if self.hk else ()
        self.docs: dict[str, dict] = {}
        self.new: dict[str, dict[str, str]] = {}

    def nds(self, text: str, ja: str) -> str:
        text = super().nds(text, ja)
        return self.hk.convert(text, ja) if self.hk else text

    def text(self, surface: str, file: str, key: str, ja: str, master: str | None) -> str | None:
        here = (surface, file, key)
        if master is not None and here in self.taiwan and here not in self.over:
            return self.hk.convert(self.taiwan[here], ja)
        return super().text(surface, file, key, ja, master)

    def doc(self, rel: str) -> dict:
        if rel not in self.docs:
            self.docs[rel] = Z.traditional_doc(Path(rel))
        return self.docs[rel]

    def blanks(self, own: str, text: str) -> str:
        return own if own.replace("{01}", "") == text.replace("{01}", "") else like(own, text)

    def put(self, rel: str, key: str, text: str | None) -> None:
        if text:
            self.new.setdefault(rel, {})[key] = text

    def collect(self) -> None:
        self.plan()
        lead = {}
        for stem, off, _start, rows in self.stage:
            rel = f"stages/{stem}.json"
            if rel not in lead:
                lead[rel] = {e["jp_offset"]: e.get("zh_text", "") for e in self.doc(rel)["edits"]}
            own = lead[rel][off]
            head = own.rsplit("ぁ", 1)[0] + "ぁ" if "ぁ" in own else ""
            self.put(rel, f"edits[jp_offset={off}].zh_text", head + "{00}".join(rows))
        for off, rows in self.events.items():
            self.put("event_text.json", f"entries[offset={off}].zh", " / ".join(rows))
        rel = "files/battle/cutin_quotes.json"
        for k, g in enumerate(self.doc(rel)["groups"]):
            if text := self.cutins.get(g["group"]):
                self.put(rel, f"groups[{k}].zh", self.blanks(g["zh"], text))
        for (bank, off), text in self.barks.items():
            self.put(f"files/barks/{bank[:-4]}.json", f"edits[offset={off}].zh", text)
        for (kind, index), text in self.bios.items():
            self.put(f"files/library/{'character' if kind == 'char' else 'unit'}_bios.json", f"records[index={index}].zh", text)
        self.collect_names()

    def collect_names(self) -> None:
        own = {c["cid"]: c for c in self.doc("characters.json")["characters"]}
        for c in self.jp.characters["characters"]:
            me, key = own.get(c["cid"]), f"characters[cid={c['cid']}]"
            if not me:
                continue
            ja = c["name"]["text"]
            if ja != "欠番" and me.get("zh"):
                self.put("characters.json", f"{key}.zh", self.text("pilot", "characters", f"cid={c['cid']}", ja, self.master.get("pilot", ja)))
            for k, i in enumerate(me.get("ids", [])):
                for part in ("name", "summary"):
                    text, old = self.names.get((i["idn"], part)), i.get(part, {}).get("zh")
                    if not text or not old:
                        continue
                    if part == "name":          # breaks, blanks and … stay as they are
                        text = old if M.rough(old) == M.rough(text) else text.replace("{01}", "")
                        text = text.translate(NAME_QUOTES)
                    elif text == self.renderb(old):
                        text = old
                    self.put("characters.json", f"{key}.ids[{k}].{part}.zh", text)
        rel = "idcmd_details.json"
        for k, d in enumerate(self.doc(rel)["details"]):
            text = self.details.get(d["didx"])
            if text:
                self.put(rel, f"details[{k}].zh", d["zh"] if M.rough(text) == M.rough(d["zh"]) and " " not in d["zh"] else text.replace("\\n", "{00}").replace(" ", "{01}{01}"))
        machines = {u["utid"]: u for u in self.doc("units.json")["units"]}
        for u in self.jp.units["units"]:
            me, key = machines.get(u["utid"], {}), f"units[utid={u['utid']}]"
            ja = u["name"]["text"]
            if me.get("zh"):
                self.put("units.json", f"{key}.zh", self.text("unit", "units", f"utid={u['utid']}", ja, self.master.get("unit", ja)))
            have = {w["slot"] for w in me.get("weapons", []) if w.get("zh")}
            for w in u.get("weapons", []):
                if w["slot"] in have:
                    self.put("units.json", f"{key}.weapons[slot={w['slot']}].zh",
                             self.text("weapon", "units", f"utid={u['utid']} slot={w['slot']}", w["text"], self.master.get("weapon", w["text"])))
        ja_of = {s["series_id"]: s["jp"] for s in load("data/jp/gallery.json")["series"]}
        for k, s in enumerate(self.doc("gallery.json")["series"]):
            if ja := ja_of.get(s["series_id"]):
                self.put("gallery.json", f"series[{k}].zh", self.text("series", "gallery", s["series_id"], ja, self.master.get("series", ja)))
        ja_of = {p["index"]: p["name"]["text"] for p in load("data/jp/parts.json")["parts"]}
        for e in self.doc("files/hangar/part_names.json")["entries"]:
            if (ja := ja_of.get(e["index"])) and (text := self.text("part", "part_names", f"index={e['index']}", ja, self.master.get("part", ja))):
                lead = re.match(r"(\{01\})*", e["zh"])[0]
                self.put("files/hangar/part_names.json", f"entries[index={e['index']}].zh", lead + text)
        for c in self.doc("system_text.json")["conditions"]:
            ja = "\\n".join(c["jp"]).removesuffix("\\n")
            text = self.text("condition", "system_text", f"index={c['index']}", ja, self.master.get("condition", ja))
            if text:
                for k, row in enumerate((self.rows(text, 2, f"condition {c['index']}") + [""])[:2]):
                    self.put("system_text.json", f"conditions[index={c['index']}].lines[{k}]", row)
        real = {d["index"]: d["title"] for p in (REPO / "data/jp/stages").glob("_STG*.json")
                for d in load(f"data/jp/stages/{p.name}")["descriptors"] if d.get("title")}
        for t in self.doc("placements/stage_titles.json")["entries"]:
            ja = real.get(t["record_ids"][0]) if t["domain"] == "stage_title_stream" else None
            text = ja and self.text("title", "stage_titles", t["id"], ja, self.master.get("stage", ja))
            for field in ("source_zh", "zh") if text else ():
                self.put("placements/stage_titles.json", f"entries[id={t['id']}].{field}", text.replace(" ", "{01}{01}"))

    @staticmethod
    def renderb(text: str) -> str:
        """{SLOT:n}: the game's own 8x16 Latin"""
        glyphs = Corpus.slots = getattr(Corpus, "slots", None) or load("data/renderb_charset.json")["slots"]
        return re.sub(r"\{SLOT:(\d+)\}", lambda m: glyphs[m[1]]["char"], text)

    def run(self) -> None:
        self.collect()
        for rel in Z.sources():
            name, strings, doc = rel.as_posix(), Z.strings(rel), Z.load_corpus(rel)
            new, have, simp = self.new.pop(name, {}), {e["key"]: e for e in doc["entries"]}, strings
            before = json.dumps(doc["entries"], ensure_ascii=False)
            for key, text in new.items():
                if key not in simp:             # no hanzi in the Simplified string, so no entry
                    if Z.HAN.search(text) and text != simp.get(key):
                        self.notes.append(f"{name}:{key} has no corpus entry: {text}")
                    continue
                e = have.get(key)
                if e is None:
                    raise SystemExit(f"{name}:{key} has no entry: run build/zh_hant/draft.py --prune")
                if e["status"] in ("edited", "reviewed") and e["text"] != text:
                    self.notes.append(f"{e['status']} text replaced {name}:{key}: {e['text']} -> {text}")
                self.count[name.split("/")[0] if name.startswith("stages") else name] += e["text"] != text
                e.update(zh_hans_sha256=Z.sha(simp[key]), status="master", text=text)
            for key, e in have.items():
                if e["status"] == "master" and key not in new:
                    self.notes.append(f"{name}:{key}: the master has no such text any more")
            if json.dumps(doc["entries"], ensure_ascii=False) != before:
                self.changed.append(name)
                if not self.dry:
                    Z.save_corpus(rel, doc)
        for key in sorted(self.over.keys() - self.used):
            self.notes.append(f"unused override {key}")
        if not self.dry:
            self.record["revision"] = self.master.revision()
            self.RECORD.write_text(json.dumps(self.record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jp", required=True, type=Path)
    ap.add_argument("--recomp", type=Path, default=M.RECOMP)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the corpus differs from the master")
    args = ap.parse_args(argv)
    it = Corpus(Japanese(args.jp), M.Master("zh-Hant", args.recomp), args.check)
    it.run()
    print({k: n for k, n in it.count.items() if n})
    print("\n".join(it.notes))
    print(f"{len(it.changed)} file(s) differ from the master" if args.check else f"{len(it.changed)} file(s) written")
    return 1 if args.check and it.changed else 0


if __name__ == "__main__":
    raise SystemExit(main())

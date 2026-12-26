"""English image text for the English build (docs/EN.md, "Image text").

Structured label tables (data/zh/files/graphics/*.json of format atlas_graphics,
settings_graphics, save_load_graphics) are rebuilt from the JP files with each label's
Simplified text swapped for English (data/en/image_text.json). The three builders draw a
label through utils.static_graphics.TEXT_RENDERER, set here to letter the whole string in
MuzaiPixel 12px with the JP drop shadow (stroke 1; shadow 2 right, below, below-right), so
English is laid out by its own advances, not in 12 px cells.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from utils import data_files, font_atlas, save_load_graphics, settings_graphics, static_graphics
from utils import en_text as T

REPO = Path(__file__).resolve().parents[2]
ZH_GFX = REPO / "data/zh/files/graphics"
EN_DOC = REPO / "data/en/image_text.json"
STRUCTURED = ("atlas_graphics", "settings_graphics", "save_load_graphics")
BUTTON_FACE = 26          # the settings button's interior between its 3 px borders


SQUEEZE = "\x01"           # trailing marks on a label text: px taken out of its widest letter gaps


def gaps(face: T.Face, text: str) -> list[int]:
    """the blank columns between each letter pair's strokes, row by row at their closest"""
    out = []
    for a, b in zip(text, text[1:]):
        ga, gb, g = face.ink(a), face.ink(b), 99
        for y in range(12):
            ra = [x for x in range(16) if ga[y][x]]
            rb = [x for x in range(16) if gb[y][x]]
            if ra and rb:
                g = min(g, face.adv(a) + min(rb) - max(ra) - 1)
        out.append(g)
    return out


def squeezable(face: T.Face, text: str) -> int:
    """px a word can lose and keep a blank column (its shadow) between every pair"""
    return sum(1 for g in gaps(face, text) if 2 <= g < 99)


def label_rows(face: T.Face, text: str) -> list[list[int]]:
    """12 rows of 0 / 1 / 2, as wide as the ink plus its shadow column"""
    squeeze = len(text) - len(text.rstrip(SQUEEZE))
    text = text.rstrip(SQUEEZE)
    if not text:
        return []
    order = sorted(range(len(text) - 1), key=lambda i: -gaps(face, text)[i])
    tight = set(order[:squeeze])
    if squeeze and min(gaps(face, text)[i] for i in tight) < 2:
        raise ValueError(f"{text!r}: no room to take {squeeze} px out")
    width = face.width(text) + 16
    ink = [[0] * width for _ in range(12)]
    pen = 0
    for i, ch in enumerate(text):
        g = face.ink(ch)
        for y in range(12):
            for x in range(16):
                if g[y][x]:
                    ink[y][pen + x] = 1
        pen += face.adv(ch) - (i in tight)
    rows = [r[:] for r in ink]
    for y in range(12):
        for x in range(width):
            if not ink[y][x] and any(0 <= y - dy and 0 <= x - dx and ink[y - dy][x - dx]
                                     for dy, dx in ((0, 1), (1, 0), (1, 1))):
                rows[y][x] = 2
    last = max((x for r in rows for x, v in enumerate(r) if v), default=-1)
    return [r[:last + 1] for r in rows]


def rows_width(face: T.Face, text: str) -> int:
    rows = label_rows(face, text)
    return len(rows[0]) if rows else 0


def _labels(table: dict):
    """(key, label, kind) for every lettered label of a structured table"""
    fmt = table["format"]
    if fmt == "atlas_graphics":
        for i, lab in enumerate(table["labels"]):
            yield i, lab, "atlas"
    elif fmt == "settings_graphics":
        for group in ("solid_labels", "transparent_labels", "pointed_labels"):
            for i, lab in enumerate(table.get(group, [])):
                yield f"{group}:{i}", lab, group
        for gi, grp in enumerate(table.get("button_groups", [])):
            for bi, btn in enumerate(grp["buttons"]):
                yield f"button:{gi}:{bi}", btn, "button"
    elif fmt == "save_load_graphics":
        for i, lab in enumerate(table["labels"]):
            yield i, lab, "save_load"


def _room(lab: dict, kind: str, left: bool, widen: int) -> tuple[int, int | None]:
    """(px the English may take, x to draw it at for a given width: None = the builder centres)"""
    if kind in ("atlas", "solid_labels"):
        c = lab["clear"]
        return int(c["width"]) + widen, int(c["x"])
    if kind == "transparent_labels":            # left-aligned descriptions; values centre
        c = lab["clear"]
        if int(lab["x"]) == int(c["x"]):
            return int(c["width"]) + widen, None
        return int(c["width"]) + widen, int(c["x"])
    if kind == "pointed_labels":
        b = lab["body"]
        return int(b["width"]), int(b["x"])
    if kind == "button":
        return BUTTON_FACE, None
    if kind == "save_load":
        boxes = [lab["box"]] if "box" in lab else lab["boxes"]
        return min(int(b["width"]) for b in boxes), None
    raise ValueError(kind)


def english_tables(face: T.Face, doc: dict) -> tuple[dict[str, dict], dict, list[str]]:
    """the English copy of every structured table, the chosen texts, and what does not fit"""
    st = doc["structured"]
    out, chosen, fails = {}, {}, []
    tables = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(ZH_GFX.glob("*.json"))}
    tables.update(st.get("tables", {}))     # files the Simplified left in JP, in the same table form
    for name, zt in sorted(tables.items()):
        if zt.get("format") not in STRUCTURED:
            continue
        t = copy.deepcopy(zt)
        # the Simplified output's fingerprints (tile counts, hashes); capacity is still checked
        t.pop("expected", None)
        t.pop("expected_used_tiles", None)
        if "chinese_layout" in t:
            t = settings_graphics.chinese_layout(t)
            # English has no name-size setting. Preserve the gap between the
            # message and field options. The original speed assets stay unused.
            if name == "3e3":
                t["transparent_labels"] = [v for v in t["transparent_labels"] if v["id"] != "dialogue_name_size"]
            elif name == "3e4":
                for group in t["button_groups"]:
                    if group["id"].endswith("_name_size_values"):
                        t["blank"].extend(dict(origin, width=64, height=16) for origin in group["origins"])
                t["button_groups"] = [v for v in t["button_groups"] if not v["id"].endswith("_name_size_values")]
        cands_of = {**st["global"], **st["files"].get(name, {})}
        left = set(st["left"].get(name, []))
        widen = {int(k): v for k, v in st["widen"].get(name, {}).items()}
        limit = st.get("limit", {}).get(name)
        for k, fields in st.get("label_set", {}).get(name, {}).items():
            t["labels"][int(k)].update(fields)
        extra = st.get("add", {}).get(name)
        if extra:
            t["button_groups"] = t.get("button_groups", []) + extra.get("button_groups", [])
            t["labels"] = t.get("labels", []) + copy.deepcopy(extra.get("labels", []))
            t["preserve_regions"] = [r for i, r in enumerate(t.get("preserve_regions", []))
                                     if i not in extra.get("drop_preserve", [])]
        merged_into = {}
        for group in st["merge"].get(name, []):
            first, *rest = group
            labs = t["labels"]
            for k in rest:
                merged_into[k] = first
            span = [labs[k]["clear"] for k in group]
            x0 = min(int(c["x"]) for c in span)
            x1 = max(int(c["x"]) + int(c["width"]) for c in span)
            labs[first]["clear"]["width"] = x1 - x0
            labs[first]["clear"]["x"] = x0
            labs[first]["text"] = "".join(zt["labels"][k]["text"] for k in group)
            if "tiles" in labs[first]:
                labs[first]["tiles"] = sorted({tl for k in group for tl in labs[k]["tiles"]})
        for key, lab, kind in _labels(t):
            if kind == "atlas" and key in merged_into:
                lab["text"] = ""
                continue
            zh = lab["text"]
            cands = cands_of.get(zh)
            if not cands:
                fails.append(f"{name} {key} {zh!r}: no English")
                continue
            room, at = _room(lab, kind, key in left, widen.get(key, 0) if isinstance(key, int) else 0)
            if kind == "atlas" and key in widen:
                lab["clear"]["width"] = int(lab["clear"]["width"]) + widen[key]
            if limit is not None and kind == "atlas":
                room = min(room, limit)
            pick = None
            for c in cands:
                over = rows_width(face, c) - room
                if over <= 0:
                    pick = c
                elif over <= min(2, squeezable(face, c)):
                    pick = c + SQUEEZE * over
                if pick:
                    break
            if pick is None:
                fails.append(f"{name} {key} {zh!r}: none of {cands} fits {room} px "
                             f"({[rows_width(face, c) for c in cands]})")
                continue
            w = rows_width(face, pick)
            if at is not None and kind in ("atlas", "solid_labels", "pointed_labels", "transparent_labels"):
                full = int(lab["clear"]["width"]) if kind == "atlas" else room
                lab["x"] = at if key in left else at + min((full - w) // 2, room - w)
            lab["text"] = pick
            chosen[f"{name}:{key}"] = [zh, pick, w, room]
        if merged_into:
            t["labels"] = [lab for k, lab in enumerate(t["labels"]) if k not in merged_into]
        out[name] = t
    return out, chosen, fails


def build_structured(face: T.Face, jrom) -> tuple[dict[str, bytes], dict]:
    doc = json.loads(EN_DOC.read_text(encoding="utf-8"))
    tables, chosen, fails = english_tables(face, doc)
    if fails:
        raise SystemExit(f"{len(fails)} image labels do not fit:\n  " + "\n  ".join(fails))
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    files = {}
    static_graphics.TEXT_RENDERER = lambda text: label_rows(face, text)
    try:
        for name, t in tables.items():
            jp = bytes(jrom.getFileByName(f"{name}.bin"))
            if t["format"] == "atlas_graphics":
                files[f"{name}.bin"] = static_graphics.repaint_atlas_text(jp, t, atlas=atlas, char_slots={})
            elif t["format"] == "settings_graphics":
                files[f"{name}.bin"] = settings_graphics.repaint_settings(jp, t, atlas=atlas, char_slots={})
            else:
                files[f"{name}.bin"] = save_load_graphics.repaint_save_load(jp, t, atlas=atlas, char_slots={})
    finally:
        static_graphics.TEXT_RENDERER = None
    return files, chosen

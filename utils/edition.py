"""Per-edition drawings of the image-text specs (obj_labels, sprite_labels, italic_titles,
pack_menu_labels).

data/zh/<spec>.json describes the Simplified drawings.  The Traditional editions use the same
boxes, tiles and styles; what they draw differently is in data/zh-hant/_drawings/image_text.json
(Taiwan and Hong Kong use the same words here), as spec -> file -> one object per entry of the
Simplified list, in order.  ``jp`` repeats the entry's JP text (checked); ``keep_jp`` keeps the JP
drawing (獲, 開, 軍 ... are already the Traditional forms); any other field replaces the Simplified
one, ``glyphs`` entry by entry.  ``extra`` objects after them are labels only this edition redraws
(the 条 of 勝利条件 is the Simplified form too).  ``strokes`` lists single pixels that turn a JP
character into the Traditional one (装 -> 裝), per file or per part of a pack.  ``same`` lists the
files whose Simplified drawing serves every edition (回合, BGM模式, SE模式): the clone keeps the
committed table.  A file that is not listed only takes its words from the clone's spec.  The words
themselves are never here: a Traditional build runs the generators in its clone, whose specs carry
the text of data/zh-hant or data/zh-hant-hk.
"""
from __future__ import annotations

import json
from pathlib import Path

EDITIONS = ("zh", "zh-hant")
DRAWINGS = Path(__file__).resolve().parents[1] / "data" / "zh-hant" / "_drawings" / "image_text.json"


def _doc() -> dict:
    return json.loads(DRAWINGS.read_text(encoding="utf-8"))


def same_drawing(name: str, edition: str) -> bool:
    """True when ``edition`` shows the Simplified drawing of this file."""
    return edition == "zh-hant" and name in _doc()["same"]


def strokes(name: str, edition: str):
    """``strokes`` of one file: [[x, y], ...], or part -> such a list for a pack."""
    return _doc()["strokes"].get(name) if edition == "zh-hant" else None


def add_strokes(canvas: list[list[int]], points: list[list[int]], stroke: int, shadow: int) -> None:
    """Set the points to ``stroke`` and give them the drop shadow (right, below, below-right)."""
    for x, y in points:
        if canvas[y][x] == stroke:
            raise ValueError(f"stroke at {x},{y} is there already")
        canvas[y][x] = stroke
    for x, y in points:
        for dx, dy in ((1, 0), (0, 1), (1, 1)):
            if canvas[y + dy][x + dx] != stroke:
                canvas[y + dy][x + dx] = shadow


def for_edition(spec: str, name: str, entries: list[dict], edition: str) -> list[dict]:
    """The entries of one file as ``edition`` draws them."""
    if edition == "zh":
        return entries
    own = _doc()[spec].get(name)
    if own is None:
        return entries
    extra = [o for o in own if o.get("extra")]
    own = [o for o in own if not o.get("extra")]
    if [o["jp"] for o in own] != [e["jp"] for e in entries]:
        raise ValueError(f"{DRAWINGS.name}: {spec} {name} does not follow the Simplified spec")
    out = []
    for entry, o in zip(entries, own):
        if o.get("keep_jp"):
            continue
        new = {**entry, **{k: v for k, v in o.items() if k != "glyphs"}}
        if "glyphs" in o:
            if len(o["glyphs"]) != len(entry["glyphs"]):
                raise ValueError(f"{DRAWINGS.name}: {spec} {name} {o['jp']}: glyph count")
            new["glyphs"] = [{**g, **h} for g, h in zip(entry["glyphs"], o["glyphs"])]
        out.append(new)
    return out + extra

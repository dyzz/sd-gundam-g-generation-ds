#!/usr/bin/env python3
"""Regenerate the packed-resource label tables (raw ``graphics`` format).

Some BG button labels and weapon-type icons live inside packed NitroFS
resources: u32 offset of a table, table[0] = LZSS chars (descriptor
``0x80000000 | size``), table[1] = palette, table[2..] = BG map parts.
``data/zh/pack_menu_labels.json`` names, per file, the labels to repaint
(utils/map_command_menu.paint_labels: 12x12 atlas glyphs or hand-drawn
drop-shadow masks on the reconstructed button face) and the 8px icon masks
(build/generate_icon_glyphs.GLYPHS) with their expected match counts over all
parts.  Every edit is written into the existing tiles (no part changes; a
part that shows a changed tile must itself be edited or be a palette variant
of the edited part), the chars are recompressed into their original block
(or, with ``append_chars``, into a new block after the end of the file), and
the byte difference is written to data/zh/files/graphics/<file>.json.

A Traditional build runs this inside its clone once the atlas is final (build/zh_hant/build_rom.py
pass 2) with --edition zh-hant: the clone's labels carry the Traditional characters, a label with
``keep_jp`` for the edition stays the JP drawing, and the icons use generate_icon_glyphs.HANT_GLYPHS
(間 stays the JP drawing). Its own masks come from data/zh-hant/_drawings (utils/edition.py).

    python build/generate_pack_labels.py --jp jp.nds [--edition zh]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build"))

import generate_icon_glyphs as icons  # noqa: E402
from utils import font_atlas  # noqa: E402
from utils import map_command_menu as M  # noqa: E402
from utils.edition import EDITIONS, add_strokes, for_edition, strokes  # noqa: E402
from utils.rom import load_rom  # noqa: E402

SPEC = REPO / "data" / "zh" / "pack_menu_labels.json"
OUT_DIR = REPO / "data" / "zh" / "files" / "graphics"


def char_slots() -> dict[str, int]:
    charmap = json.loads((REPO / "data" / "charmap.json").read_text(encoding="utf-8"))
    slots = {char: int(slot) for slot, char in charmap["jp_slot_chars"].items()}
    slots.update({char: int(slot) for char, slot in charmap["one_byte"].items()})
    slots.update({char: int(slot) for char, slot in charmap["two_byte_zh"].items()})
    return slots


def source_contract(data: bytes, first: int, last: int) -> dict:
    """The pack's own geometry as a map_command_menu source contract."""
    table = struct.unpack_from("<I", data, 0)[0]
    chars = struct.unpack_from("<I", data, table)[0]
    descriptor = struct.unpack_from("<I", data, chars)[0]
    if not descriptor & 0x80000000:
        raise ValueError("pack chars are not LZSS-compressed")
    block = data[chars:chars + 4 + (descriptor & 0xFFFF)]
    offsets = [struct.unpack_from("<I", data, table + 4 * i)[0] for i in range(first, last + 1)]
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    return {
        "arm9_base": "0x0",
        "graphics_offset": hex(chars),
        "graphics_descriptor": hex(descriptor),
        "graphics_block_sha256": sha(block),
        "decoded_sha256": sha(M.decompress_lzss(block[4:])),
        "pointer_table_offset": hex(table),
        "first_part": first,
        "last_part": last,
        "pointer_table_sha256": sha(data[table + 4 * first:table + 4 * (last + 1)]),
        "layout_start": hex(min(offsets)),
        "layout_end": hex(table),
        "layout_region_sha256": sha(data[min(offsets):table]),
    }


def build(name: str, spec: dict, jp: bytes, atlas: bytes, slots: dict[str, int],
          edition: str = "zh") -> bytes:
    src = source_contract(jp, spec["first_part"], spec["last_part"])
    chr_data, parts, stock = M.load(jp, src)
    tiles = {i: [v & 0x0FFF for v in p[2]] for i, p in parts.items()}
    labels = [dict(label, variants=[i for i in parts if tiles[i] == tiles[label["part"]]])
              for label in spec["labels"]]
    edits = M.paint_labels(dict(spec, labels=labels), stock, atlas=atlas, char_slots=slots)

    counts = {key: 0 for key in spec["icons"]}
    for index in sorted(parts):
        surface = [row[:] for row in stock[index]]
        for key in spec["icons"]:
            old, new = icons.glyphs(edition)[key]
            for x, y in icons._find(surface, old):
                icons._replace(surface, x, y, new)
                counts[key] += 1
        if surface != stock[index]:
            edits.append((f"icons@{index}", index, surface, None))
    for index, points in (strokes(name, edition) or {}).items():
        if any(e[1] == int(index) for e in edits):
            raise SystemExit(f"{name}: part {index} is already edited")
        surface = [row[:] for row in stock[int(index)]]
        add_strokes(surface, points, spec["palette_indices"]["stroke"], spec["palette_indices"]["shadow"])
        edits.append((f"strokes@{index}", int(index), surface, None))
    if counts != spec["icons"]:
        raise SystemExit(f"{name}: icon matches {counts} != expected {spec['icons']}")

    new_chr = M.write_back(chr_data, parts, stock, edits)
    return store_chars(name, jp, src, new_chr, append=bool(spec.get("append_chars")))


def store_chars(name: str, jp: bytes, src: dict, new_chr: bytes, *, append: bool) -> bytes:
    """The pack with ``new_chr`` recompressed into its original block, or with
    ``append`` into a new block after the end of the file."""
    offset = int(src["graphics_offset"], 0)
    capacity = int(src["graphics_descriptor"], 0) & 0xFFFF
    out = bytearray(jp)
    if append:
        # The redrawn chars outgrow their block: put a new block after the
        # end of the file (the loaders read the whole pack into the shared
        # file buffer, g_FileBuf, which is far larger) and re-point table[0].
        # The old block stays in place, unused.
        packed = M.compress_lzss_optimal(new_chr)
        if M.decompress_lzss(packed) != new_chr:
            raise AssertionError(f"{name}: LZSS round-trip failed")
        if len(packed) <= capacity:
            raise SystemExit(f"{name}: chars fit their block; drop append_chars")
        out += bytes(-len(out) % 4)
        struct.pack_into("<I", out, int(src["pointer_table_offset"], 0), len(out))
        out += struct.pack("<I", 0x80000000 | len(packed)) + packed
        out += bytes(-len(out) % 4)
        return bytes(out)
    out[offset:offset + 4 + capacity] = M.compress_into(capacity, new_chr)
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jp", required=True, type=Path, help="Japanese ROM")
    ap.add_argument("--edition", choices=EDITIONS, default="zh")
    args = ap.parse_args()
    rom = load_rom(str(args.jp))
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    atlas = font_atlas.load_effective_atlas(REPO / "data")
    slots = char_slots()
    for name, entry in spec["files"].items():
        jp = bytes(rom.files[rom.filenames.idOf(name)])
        if args.edition != "zh":
            own = icons.glyphs(args.edition)
            labels = for_edition("pack_menu_labels", name, entry["labels"], args.edition)
            entry = dict(entry, icons={k: n for k, n in (entry["icons"] | icons.HANT_EXTRA.get(name, {})).items()
                                       if k in own},
                         labels=[lab for lab in labels if args.edition not in lab.get("keep_jp", [])])
        # an edition that keeps every drawing of a file keeps its bytes
        zh = build(name, entry, jp, atlas, slots, args.edition) if entry["labels"] or entry["icons"] else jp
        table = {
            "file": name,
            "what": entry["what"] + " Generated by build/generate_pack_labels.py.",
            "format": "graphics",
            "regions": icons._regions(jp, zh[:len(jp)]),
        }
        if len(zh) > len(jp):
            table["append_hex"] = zh[len(jp):].hex()
        path = OUT_DIR / (name.removesuffix(".bin") + ".json")
        path.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.relative_to(REPO)}: {len(table['regions'])} region(s), "
              f"{sum(r['size'] for r in table['regions'])} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

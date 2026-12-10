"""ID-command effect details: text source, encoding and packing.

The in-battle ID detail panel (mode1, 12x12 atlas, three lines of at most 20
cells) draws ``DETAIL_BASE + u32 DETAIL_OFFTAB[didx]``: the offset table
itself is the base (file 0xF9048), every record is a stage-surface string
whose lines end in a single 0x00 and whose end is 00 00.

Source of truth: ``data/zh/idcmd_details.json`` (``details[].zh`` per didx,
``{00}`` = line break, ``{01}`` = the blank cell).  ``pack`` encodes every
record and lays them out, in didx order with identical texts shared, first in
the original pool (file 0xF9449..0xFC650, placement ``idcmd_detail_pool``)
and then in the overflow pool in hole A of the retired JP atlas (file
0x11B0A0..0x11BDFC, placement ``idcmd_detail_overflow``, ledger pool
``OVERFLOW_POOL``).  ``build/encode_idcmd_details.py`` writes both placements
and ``characters.json`` ``detail_offsets``; gate ``idcmd_detail_integrity``
checks the built records against this source.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import text_codec as tc
from .extract import layout as L

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SOURCE_REL = "zh/idcmd_details.json"
RAM_BASE = 0x02000000
DETAIL_BASE = L.DETAIL_OFFTAB                 # file offset the u32 offsets count from
PRIMARY = (0xF9449, 0xFC650)                  # file span of the original pool
OVERFLOW = (0x11B0A0, 0x11BDFC)               # hole A tail (retired JP atlas); the last
#                                               1 KB up to 0x11C1FC is the 1dd bark load buffer
OVERFLOW_POOL = "retired_atlas_idcmd_details"
PRIMARY_REL = "zh/placements/idcmd_detail_pool.json"
OVERFLOW_REL = "zh/placements/idcmd_detail_overflow.json"
END = b"\x00\x00"
MAX_LINES = 3
LINE_CELLS = 20


def load(data_dir: Path = DATA_DIR) -> dict[int, str]:
    doc = json.loads((data_dir / SOURCE_REL).read_text())
    out = {}
    for e in doc["details"]:
        if e["didx"] in out:
            raise ValueError(f"didx {e['didx']} listed twice")
        out[e["didx"]] = e["zh"]
    return out


def encode(text: str, cm: tc.Charmap | None = None) -> bytes:
    raw = tc.encode(text, cm or tc.load_charmap(), allow_low15=True, surface="stage")
    if END in _tokens_zero_pairs(raw):
        raise ValueError(f"{text!r}: encodes an interior 00 00 (would end the record)")
    return raw


def _tokens_zero_pairs(raw: bytes) -> bytes:
    """The one-byte stream of ``raw`` (two-byte tokens dropped): an interior
    standalone 00 00 there would end the record early."""
    out, i = bytearray(), 0
    while i < len(raw):
        if raw[i] >= 0xE0:
            out += b"\x01"
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return bytes(out)


def pack(data_dir: Path = DATA_DIR, cm: tc.Charmap | None = None) -> dict:
    """Lay every record out.  Returns {"primary": bytes, "overflow": bytes,
    "offsets": {didx: u32}, "texts": {didx: zh}}."""
    cm = cm or tc.load_charmap()
    texts = load(data_dir)
    pools = {"primary": bytearray(), "overflow": bytearray()}
    spans = {"primary": PRIMARY, "overflow": OVERFLOW}
    placed: dict[bytes, int] = {}
    offsets = {}
    for didx, text in sorted(texts.items()):
        blob = encode(text, cm) + END
        if blob not in placed:
            for name in ("primary", "overflow"):
                lo, hi = spans[name]
                if lo + len(pools[name]) + len(blob) <= hi:
                    placed[blob] = lo + len(pools[name]) - DETAIL_BASE
                    pools[name] += blob
                    break
            else:
                raise ValueError(f"didx {didx}: no room left in the detail pools "
                                 f"(primary {len(pools['primary'])} B, "
                                 f"overflow {len(pools['overflow'])} B)")
        offsets[didx] = placed[blob]
    return {"primary": bytes(pools["primary"]), "overflow": bytes(pools["overflow"]),
            "offsets": offsets, "texts": texts}

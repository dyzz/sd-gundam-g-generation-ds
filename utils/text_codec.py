"""Game text codec: decode/encode strings for the glyph-atlas text system.

The game stores text as a byte stream over a glyph atlas:

  * 1-byte codes ``0x02..0xDF`` — the code IS the glyph slot (atlas slots 2..223:
    punctuation, digits, kana, Latin, a few very common kanji).
    ``0x00`` = terminator / segment separator, ``0x01`` = control (layout) code,
    other non-glyph codes below 0xE0 that appear in script blocks are engine
    control codes, never produced by this encoder.
  * 2-byte tokens ``0xE0..0xEF`` high byte — glyph token: slot = ((hi-0xE0)<<8|lo)+224.
    Slots 224..2195 are the original Japanese glyphs; slots 2196+ are the added
    Chinese glyphs (see data/charmap.json).
  * 2-byte tokens ``0xF0..0xFF`` high byte — dictionary macro: index = token-0xF000
    into a u16-offset-table string dictionary inside the code binary (arm9). Used
    by the original game as text compression; expanded text is again this codec.

data/charmap.json holds the mapping tables (one_byte, two_byte_zh,
jp_slot_chars).  ``two_byte_zh`` is the renderA table: one 12x12 atlas cell per
character, laid out by build/relayout_renderA.py (ZH band = every character a
non-mode1 source draws; a JP-band block = hanzi only mode1 text draws).  There
are two ENCODE views of it, one per font path: ``Charmap.stage_zh`` (renderA:
every slot draws the 12x12 atlas) and ``Charmap.bank_zh`` (trampoline: slots
< 2196 draw renderB, so only its ZH-band cells).  ``slot_of(surface=...)`` picks the table; neither borrows from the
other.  This module is the ONE place that understands the byte format;
everything else (stage dialogue, name tables, UI labels) builds on it.
"""
from __future__ import annotations

import json
import struct
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

GLYPH_TOKEN_BASE = 0xE000     # first 2-byte glyph token
MACRO_TOKEN_BASE = 0xF000     # first 2-byte dictionary-macro token
TWO_BYTE_SLOT_OFFSET = 224    # token 0xE000 -> glyph slot 224
ZH_BAND_MIN = 2196            # atlas slots >= this: injected ZH glyph band
                              # (also the renderA/renderB trampoline split)
GLYPH_CELL_BYTES = 36         # one 12x12 1bpp-padded glyph bitmap in the atlas
CONTROL_BYTE = 0x01           # inline control/layout code (1 byte)
TERMINATOR = 0x00


def _is_cjk_ideograph(ch: str) -> bool:
    o = ord(ch) if len(ch) == 1 else -1
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF


class Charmap:
    """Bidirectional char <-> code tables loaded from data/charmap.json."""

    def __init__(self, path: Path | None = None):
        raw = json.loads((path or DATA_DIR / "charmap.json").read_text())
        # renderB one-byte identities (trampoline font): a one-byte code may
        # be REUSED on a bank surface only when it draws the same character
        # there.  charmap.one_byte is the STAGE (renderA atlas) table; the two
        # fonts disagree on most codes (atlas 0xD9=来 but renderB 0xD9=！ —
        # the 为何而来！→为何而！！ garble class).
        self._renderb_char: dict[int, str] = {}
        rb_path = (path or DATA_DIR / "charmap.json").parent / "renderb_charset.json"
        if rb_path.exists():
            rb = json.loads(rb_path.read_text())
            for code_s, e in rb.get("slots", {}).items():
                if isinstance(e, dict) and e.get("char"):
                    self._renderb_char[int(code_s)] = e["char"]
        # encode tables
        self.one_byte: dict[str, int] = raw["one_byte"]              # char -> 1-byte code
        self.two_byte_zh: dict[str, int] = raw["two_byte_zh"]        # renderA: char -> slot
        self.stage_zh, self.bank_zh = encode_tables(raw)
        # decode tables
        self.slot_to_char: dict[int, str] = {}
        for ch, code in self.one_byte.items():
            self.slot_to_char.setdefault(code, ch)                   # slot == code (<224)
        for slot_s, ch in raw["jp_slot_chars"].items():
            self.slot_to_char.setdefault(int(slot_s), ch)            # JP slots 224..2195
        # decode-side identities of ZH-band cells not (yet) in two_byte_zh.  JP-band
        # identities live only in jp_slot_chars (verified against the JP ROM's
        # bitmaps; gate jp_band_cells keeps those cells equal to the JP ROM).
        for slot_s, ch in raw.get("slot_chars_extra", {}).items():
            self.slot_to_char[int(slot_s)] = ch
        for ch, slot in self.two_byte_zh.items():
            self.slot_to_char[slot] = ch                             # ZH ROM wins
        # slot_chars_extra stays decode-only: entries whose identity has been
        # bitmap-verified get PROMOTED into two_byte_zh in data/charmap.json
        # (verification procedure: docs/LESSONS_LEARNED.md §G / AGENTS.md
        # "Glyph minting"); unverified/unsure entries must never become
        # encode targets.
        self.zh_extra_slots: dict[str, int] = {}   # deliberately empty (see above)
        # char -> JP slot (for chars only present as original Japanese glyphs).
        # Only a slot whose EFFECTIVE identity is still that character: a cell a
        # mint or registration took over (1136 draws 衍, not 浅; 294 draws 隶,
        # not v) would emit a token that draws another glyph — the 目光短衍 /
        # 传拶 garble class.  Hanzi never reach this table (see slot_of).
        # A registered cell belongs to its registration, and hanzi are never a
        # fallback target (slot_of), so neither enters the table.
        registered = set(self.two_byte_zh.values())
        self.jp_char_to_slot: dict[str, int] = {}
        for slot_s, ch in raw["jp_slot_chars"].items():
            slot = int(slot_s)
            if (slot >= TWO_BYTE_SLOT_OFFSET and slot not in registered
                    and not _is_cjk_ideograph(ch) and self.slot_to_char.get(slot) == ch):
                self.jp_char_to_slot.setdefault(ch, slot)
        self.text_bytes: set[int] = set(self.one_byte.values()) | {TERMINATOR}

    # -- helpers -------------------------------------------------------------
    @staticmethod
    def _token_hazard(slot: int, allow_low15: bool = False) -> bool:
        """A 2-byte glyph token whose low byte is 0x00 is misread as a
        terminator by every byte-walking consumer — never emit one.  A 0x15
        low byte is only dangerous inside stage-script files (0x15 is the
        show-dialogue opcode); flat text banks may use such tokens (and the
        shipped banks do, e.g. 糟 = 0xE915)."""
        if slot < TWO_BYTE_SLOT_OFFSET:
            return False
        lo = (slot - TWO_BYTE_SLOT_OFFSET + GLYPH_TOKEN_BASE) & 0xFF
        if lo == 0x00:
            return True
        return lo == 0x15 and not allow_low15

    def slot_of(self, ch: str, allow_low15: bool = False,
                surface: str = "stage",
                allowed_one_bytes: frozenset[int] = frozenset()) -> int | None:
        """Preferred encodable glyph slot for a character, PER SURFACE.

        surface="stage"  (renderA-direct: stage dialogue, barks, cut-ins,
            library banks): every slot renders from the 12x12 atlas,
            so the cheap one-byte codes (atlas slots 0..223) are preferred,
            then ZH slots, then JP slots.
        surface="bank"   (trampoline: data/zh/placements banks, the four battle
            effect banks, ID-command/ability panels, battle-info rows): slots
            < 2196 render from the renderB 8x16 JP UI font whose charset
            DIFFERS from the atlas (atlas 206 = 兵 but renderB 206 = 無).
            A one-byte code is only allowed when that byte value already
            occurs in the record's ORIGINAL JP span (`allowed_one_bytes`) —
            i.e. it is record structure (00/03-family framing) or a
            renderB-meaning byte the JP reader is known to accept.  Otherwise
            only the bank table (``bank_zh``: ZH-band slots >= 2196) is safe;
            JP-band two-byte slots are forbidden.  Returns None when the char
            has no bank-table cell: register it / rerun build/relayout_renderA.py
            (which moves a block character used by bank text into the ZH
            band), never fall back to the other
            table (that fallback is exactly the 吉翁海兵→吉翁海無 garble bug).

        Any slot whose 2-byte token would carry a forbidden low byte is
        skipped (see _token_hazard)."""
        if ch in self.one_byte:
            code = self.one_byte[ch]
            if surface == "stage":
                return code
            # bank surface: the byte must be JP-record-proven AND render the
            # SAME character in the renderB font (the two fonts share almost
            # no one-byte identities; e.g. 0xD9 is 来 on renderA but ！ on
            # renderB — emitting it for 来 garbles the nameplate)
            if code in allowed_one_bytes and self._renderb_char.get(code) == ch:
                return code
        # The surface's own table: JP-band registrations (mints) are renderA
        # cells, so the bank table never holds them — on a trampoline surface
        # that token would draw the renderB glyph of the SAME slot number.
        slot = (self.stage_zh if surface == "stage" else self.bank_zh).get(ch)
        if slot is not None and not self._token_hazard(slot, allow_low15):
            return slot
        if surface == "bank":
            # ZH-band only; bitmap-verified extras are the approved fallback
            slot = self.zh_extra_slots.get(ch)
            if slot is not None and not self._token_hazard(slot, allow_low15):
                return slot
            return None
        # A CJK ideograph is ONLY encoded through the registry (two_byte_zh,
        # GameHanFont cells): never through a native JP cell, whose label may
        # be wrong (844 is 拶, not 授), whose cell a later mint may repaint,
        # and whose shape is the Japanese face.  Unregistered -> None: register
        # it (charmap + build/regenerate_gamehanfont_atlas.py), never reword.
        slot = None if _is_cjk_ideograph(ch) else self.jp_char_to_slot.get(ch)
        if slot is not None and not self._token_hazard(slot, allow_low15):
            return slot
        # last resort on stage surfaces too (keeps proven JP bytes stable)
        slot = self.zh_extra_slots.get(ch)
        if slot is not None and not self._token_hazard(slot, allow_low15):
            return slot
        return None


def encode_tables(raw: dict) -> tuple[dict[str, int], dict[str, int]]:
    """The two encode tables of a charmap.json document: (renderA, bank).

    renderA = ``two_byte_zh`` (any band).  bank = its ZH-band (>= 2196) part
    (one atlas cell drawn the same on both paths).  Raises on a table that
    breaks the contract (a side table, a shared cell), so no build runs on it."""
    if raw.get("two_byte_zh_bank"):
        raise ValueError("two_byte_zh_bank is retired: a character bank text draws is "
                         "ZH-band in two_byte_zh (build/relayout_renderA.py)")
    stage = {ch: int(s) for ch, s in raw["two_byte_zh"].items()}
    if len(set(stage.values())) != len(stage):
        raise ValueError("two_byte_zh: two characters share one cell")
    bank = {ch: s for ch, s in stage.items() if s >= ZH_BAND_MIN}
    return stage, bank


@lru_cache(maxsize=None)
def load_charmap() -> Charmap:
    return Charmap()


def token_at(data: bytes, i: int) -> tuple[int, int]:
    """(token_value, byte_len) of the code unit at data[i] (grammar-aware)."""
    b = data[i]
    if b >= 0xE0:
        if i + 1 >= len(data):
            return b, 1                       # truncated tail byte; treat as raw
        return (b << 8) | data[i + 1], 2
    return b, 1


def iter_tokens(data: bytes):
    """Yield (offset, token_value, byte_len) over a text byte stream.

    IMPORTANT: any byte >= 0xE0 opens a 2-byte token whose LOW byte may be any
    value (including 0x00 and 0x15) — a byte-wise scan mis-parses such streams.
    """
    i = 0
    while i < len(data):
        tok, ln = token_at(data, i)
        yield i, tok, ln
        i += ln


def find_terminator(data: bytes, start: int) -> int:
    """Token-aware offset of the first standalone 00 00 pair at/after start.

    This is how the game's own text walker finds the end of a text block.
    Returns -1 if the stream ends first."""
    n = len(data)
    j = start
    while j < n - 1:
        if data[j] >= 0xE0:
            j += 2
            continue
        if data[j] == 0x00 and data[j + 1] == 0x00:
            return j
        j += 1
    return -1


def make_macro_expander(code_bin: bytes, table_off: int):
    """Expander for 0xF0xx macros: index -> raw entry bytes (this codec again).

    The dictionary is a u16[N] offset table at table_off inside the code binary;
    entry i lives at table_off + u16[i], NUL-terminated. N = u16[0] / 2.

    The terminator scan is TOKEN-AWARE: a 2-byte glyph token may carry a 0x00
    LOW byte inside a dictionary entry (the game's expander streams tokens, so
    the low byte is data, not a terminator).  A byte-wise find(0x00) truncated
    such entries mid-token — DICT_SYS 0x459 「完」 is stored E1 00, and the
    orphaned E1 then mis-decoded as renderB '0': the （未0） class."""
    n = struct.unpack_from("<H", code_bin, table_off)[0] // 2

    def expand(idx: int) -> bytes | None:
        if not (0 <= idx < n):
            return None
        off = struct.unpack_from("<H", code_bin, table_off + idx * 2)[0]
        s = table_off + off
        j = s
        while j < len(code_bin):
            b = code_bin[j]
            if b >= 0xE0 and j + 1 < len(code_bin):
                j += 2
                continue
            if b == 0x00:
                return code_bin[s:j]
            j += 1
        return code_bin[s:]

    return expand


def decode(data: bytes, charmap: Charmap | None = None, expander=None,
           control_escapes: bool = True) -> str:
    """Decode a text byte stream to readable text.

    Unknown/control code units become escapes like ``{01}`` / ``{F0:12}`` so the
    result is loss-aware but never crashes. Macros are expanded inline when an
    ``expander`` is supplied, else kept as ``{F0:idx}`` escapes."""
    cm = charmap or load_charmap()
    out: list[str] = []
    for _off, tok, ln in iter_tokens(data):
        if ln == 2:
            if tok >= MACRO_TOKEN_BASE:
                idx = tok - MACRO_TOKEN_BASE
                sub = expander(idx) if expander else None
                if sub is not None:
                    out.append(decode(sub, cm, expander, control_escapes))
                else:
                    out.append("{F0:%d}" % idx)
                continue
            slot = tok - GLYPH_TOKEN_BASE + TWO_BYTE_SLOT_OFFSET
            ch = cm.slot_to_char.get(slot)
            out.append(ch if ch is not None else "{SLOT:%d}" % slot)
            continue
        if tok == TERMINATOR:
            out.append("{00}")
            continue
        ch = cm.slot_to_char.get(tok)
        if ch is not None and tok >= 0x02:
            out.append(ch)
        else:
            out.append("{%02X}" % tok)
    return "".join(out)


def encode_char(ch: str, charmap: Charmap | None = None,
                allow_low15: bool = False, surface: str = "stage",
                allowed_one_bytes: frozenset[int] = frozenset()) -> bytes | None:
    """Encode ONE character to its preferred byte form (None if unencodable)."""
    cm = charmap or load_charmap()
    slot = cm.slot_of(ch, allow_low15, surface=surface,
                      allowed_one_bytes=allowed_one_bytes)
    if slot is None:
        return None
    return encode_slot(slot)


def encode_slot(slot: int) -> bytes:
    """Encode a glyph slot number to its byte form."""
    if slot < TWO_BYTE_SLOT_OFFSET:
        return bytes([slot])
    tok = slot - TWO_BYTE_SLOT_OFFSET + GLYPH_TOKEN_BASE
    return bytes([tok >> 8, tok & 0xFF])


def encode(text: str, charmap: Charmap | None = None,
           allow_low15: bool = False, surface: str = "stage",
           allowed_one_bytes: frozenset[int] = frozenset()) -> bytes:
    """Encode readable text (with {..} escapes as produced by decode()).

    surface="stage" for renderA-direct text (dialogue, barks, cut-ins,
    library banks); surface="bank" for trampoline surfaces (arena, battle
    effect and hangar parts banks) where one-byte and JP-band tokens render from the
    WRONG font — there a one-byte code is only used when its byte value
    occurs in the record's original JP span (`allowed_one_bytes`).  See
    Charmap.slot_of and AGENTS.md.

    Raises ValueError on unencodable characters — translation data must only
    use characters that exist in the glyph atlas (for the given surface)."""
    cm = charmap or load_charmap()
    out = bytearray()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "{":                                   # escape
            j = text.index("}", i)
            body = text[i + 1:j]
            i = j + 1
            if body.startswith("F0:"):
                idx = int(body[3:])
                tok = MACRO_TOKEN_BASE + idx
                out += bytes([tok >> 8, tok & 0xFF])
            elif body.startswith("SLOT:"):
                out += encode_slot(int(body[5:]))
            else:
                out.append(int(body, 16))
            continue
        b = encode_char(ch, cm, allow_low15, surface=surface,
                        allowed_one_bytes=allowed_one_bytes)
        if b is None:
            raise ValueError(
                f"unencodable character {ch!r} (U+{ord(ch):04X}) on surface {surface!r}")
        out += b
        i += 1
    return bytes(out)


def rendered_width(data: bytes, advance: int, expander=None, _depth: int = 0) -> int:
    """Summed glyph advance of a text byte stream (macros recurse via expander).

    Every glyph costs `advance` pixels (fixed-cell renderer); an unresolvable
    macro conservatively costs one cell."""
    w = 0
    for _off, tok, ln in iter_tokens(data):
        if ln == 1:
            if tok == TERMINATOR:
                continue
            w += advance
            continue
        if tok >= MACRO_TOKEN_BASE and _depth < 4:
            sub = expander(tok - MACRO_TOKEN_BASE) if expander else None
            w += rendered_width(sub, advance, expander, _depth + 1) if sub is not None else advance
        else:
            w += advance
    return w


#: The briefing hook (code_patches cave 0x18F480): a line whose source lies in
#: BRIEFING_SOURCE_RANGE and whose first u32 lies in BRIEFING_POINTER_RANGE is
#: drawn from that address (resident pool B, briefing_blobs.json); the return
#: fixup then skips the source to its NUL.  The four bounds are u32 literals at
#: BRIEFING_HOOK_LITERALS (source lo, source hi, pointer lo, pointer hi).
BRIEFING_SOURCE_RANGE = (0x021985A4, 0x021AD75E)
#: (hi = layout.EVENT_TEXT_HI: the whole inline story-text region, so the EV
#: replay scenes EV03 / EV40 / EV48 grow through pointer lines like briefings;
#: raised from 0x021ACE30 on 2026-12-10 — no byte position of the window
#: [0x1ACE30, 0x1AD75E) reads as a pool-B address in the JP image.)
BRIEFING_POINTER_RANGE = (0x02121000, 0x0212B3D8)      # pool B, whole
BRIEFING_HOOK_LITERALS = 0x18F4C4          # arm9 file offset
#: The EV03 decoder entry cave (code_patches 0x11CD00) resolves exactly these
#: four inline pointers into the EV-extra bank (data/zh/ev_extra_text.json,
#: RAM 0x0211C600) before the briefing hook sees the line.
EV03_POINTERS = frozenset({0x0211C601, 0x0211C607, 0x0211C616, 0x0211C61C})


def iter_event_lines(raw: bytes):
    """(start, end, pointer|None) for each line of a ``0x15 … 00 00`` event block
    payload (data/zh/event_text.json), read the way the briefing hook reads it:
    a line that opens with a pool-B address (or one of the four EV03
    pointers) is a pointer line (its bytes up to the NUL are the address plus
    0x01 padding, never text); any other line is inline text ending at its
    token-aware NUL.  ``end`` indexes that NUL."""
    import struct
    lo, hi = BRIEFING_POINTER_RANGE
    pos = 1 if raw[:1] == b"\x15" else 0
    while pos < len(raw) and raw[pos] != 0:
        ptr = struct.unpack_from("<I", raw, pos)[0] if pos + 4 <= len(raw) else 0
        if lo <= ptr < hi or ptr in EV03_POINTERS:
            end = raw.index(0, pos + 4)
            yield pos, end, ptr
        else:
            end = pos
            while end < len(raw) and raw[end] != 0:
                end += 2 if raw[end] >= 0xE0 else 1
            yield pos, end, None
        pos = end + 1


def drawn_blobs(doc: dict, bank: dict) -> set[str]:
    """the offsets of the briefing-bank strings an event_text pointer line draws"""
    import bisect
    base = int(bank["ram_base"], 16)
    entries = sorted((int(e["offset"], 16), len(e["payload_hex"]) // 2, e["offset"]) for e in bank["entries"])
    starts, out = [e[0] for e in entries], set()
    for e in doc["entries"]:
        for _s, _e, ptr in iter_event_lines(bytes.fromhex(e["payload_hex"])):
            if ptr is not None and (i := bisect.bisect_right(starts, ptr - base) - 1) >= 0:
                o, n, key = entries[i]
                if ptr - base < o + n:
                    out.add(key)
    return out


def mask_inline_bank_pointers(raw: bytes, banks: list[tuple[int, int]]) -> bytes:
    """Script operands are addresses, not atlas tokens.

    Replace complete inline bank references with padding before glyph scanning.
    The referenced placement payloads are checked separately by the same walk.
    """
    import struct
    out = bytearray(raw)
    pos = 0
    while pos < len(raw):
        if pos + 4 <= len(raw) and any(
            lo <= struct.unpack_from("<I", raw, pos)[0] < hi for lo, hi in banks
        ):
            out[pos:pos + 4] = b"\x01" * 4
            pos += 4
        else:
            pos += 1
    return bytes(out)

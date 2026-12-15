"""Read and repaint ``container_0_6`` OBJ banks (battle HUD / banner sprites).

Layout (ASGJ rev0, as decoded by sdgundam-recomp tools/hd/sdgds_hd/objbank.py):

    +0x00 u32 0, +0x04 u32 6
    +0x08 u32 gfx_off   4bpp tiles, 32 B each, tile 0 blank; uncompressed
    +0x0c u32 pal_off   RGB555 palette to the end of the file, 16 colours per bank
    +0x10 u32 n_anims, +0x14 u32 anim_rel[n] (self-relative)

    anim: u16 w, h, n_cells, mode, 16 bytes, u32 cell_rel[n_cells] (self-relative)
    cell: u8 duration, ?, ?, n_oam, u16 ?, off_a, off_oam, off_runs (from the cell)
          OAM entries are hardware-like (attr0, attr1, attr2, pad) with signed
          8-bit x/y from the sprite origin; attr2 & 0x3ff indexes the cell's
          slot list, attr2 >> 12 is the palette bank.  Slot runs are u16
          tokens: 0x8000|t, n = tiles t..t+n-1; 0x4000|t, n = tile t n times;
          any other value is that single tile.  ``Cell.slots`` reads a
          0x4000 run as tile 0 (the committed generator tables were made that
          way); the game copies tile t (SpriteS_CopyTilesBoundary 0x0200D9E0),
          see ``game_slots`` and ``run_slot_faults``.

Tiles are raw, so a repaint is a byte-for-byte rewrite of the tiles a drawing
shows (``graphics`` regions); the cell/OAM structure never changes.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

OBJ_SIZES = {
    (0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
    (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
    (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64),
}


@dataclass
class Oam:
    x: int
    y: int
    w: int
    h: int
    slot: int
    bank: int
    hflip: bool
    vflip: bool


@dataclass
class Cell:
    oams: list[Oam]
    slots: list[int]


class ObjBank:
    def __init__(self, data: bytes):
        if len(data) < 0x18 or data[:8] != b"\0\0\0\0\x06\0\0\0":
            raise ValueError("not a container_0_6 OBJ bank")
        self.data = data
        self.gfx_off, self.pal_off, n = struct.unpack_from("<III", data, 8)
        if (self.pal_off - self.gfx_off) % 32:
            raise ValueError("OBJ bank tile block is not whole tiles")
        self.tile_count = (self.pal_off - self.gfx_off) // 32
        self.anims: list[list[Cell]] = []
        for i in range(n):
            a = 0x14 + 4 * i + struct.unpack_from("<I", data, 0x14 + 4 * i)[0]
            n_cells = struct.unpack_from("<H", data, a + 4)[0]
            tab = a + 0x18
            self.anims.append([
                self._cell(tab + 4 * k + struct.unpack_from("<I", data, tab + 4 * k)[0])
                for k in range(n_cells)])

    def _cell(self, c: int) -> Cell:
        d = self.data
        n_oam = d[c + 3]
        off_oam, off_runs = struct.unpack_from("<2H", d, c + 8)
        oams, need = [], 0
        for i in range(n_oam):
            a0, a1, a2, _ = struct.unpack_from("<4H", d, c + off_oam + 8 * i)
            w, h = OBJ_SIZES.get((a0 >> 14, a1 >> 14), (8, 8))
            y, x = a0 & 0xFF, a1 & 0xFF
            y, x = (y - 256 if y >= 128 else y), (x - 256 if x >= 128 else x)
            affine = bool(a0 & 0x100)
            o = Oam(x, y, w, h, a2 & 0x3FF, a2 >> 12,
                    not affine and bool(a1 & 0x1000), not affine and bool(a1 & 0x2000))
            oams.append(o)
            need = max(need, o.slot + (w // 8) * (h // 8))
        slots: list[int] = []
        p = c + off_runs
        while len(slots) < need and p + 2 <= len(d):
            t = struct.unpack_from("<H", d, p)[0]
            p += 2
            if t & 0x8000:
                n = struct.unpack_from("<H", d, p)[0]
                p += 2
                slots.extend(range(t & 0x7FFF, (t & 0x7FFF) + n))
            elif t & 0x4000:
                n = struct.unpack_from("<H", d, p)[0]
                p += 2
                slots.extend([0] * n)
            else:
                slots.append(t)
        return Cell(oams, slots[:need] + [0] * max(0, need - len(slots)))

    def pixel(self, tiles: bytes | bytearray, tile: int, y: int, x: int) -> int:
        byte = tiles[self.gfx_off + tile * 32 + y * 4 + x // 2]
        return (byte >> 4) if x & 1 else (byte & 0xF)

    def compose(self, cell: Cell, box: tuple[int, int, int, int], tiles: bytes | bytearray | None = None,
                see_through: bool = False, appended_from: int | None = None,
                skip_tile0: bool = False):
        """Nibble image of ``cell`` inside ``box`` (x0, y0, x1, y1; sprite
        coordinates), per pixel the (tile, y, x) of the topmost OAM tile
        covering it (None where no tile covers it, or only a blank tile 0) and
        that OAM's palette bank.  Earlier OAM entries are drawn on top.  Tile 0
        counts when it is not blank: the game copies it like any other tile
        (SpriteS_CopyTilesBoundary), and 4d5.bin's first drawing starts there.
        With ``see_through`` a transparent pixel does not hide the OAMs under
        it, as on hardware (48b.bin lays blank bars over its title text).
        ``appended_from``: the first tile number past the original file.
        ``skip_tile0`` keeps the older rule (tile 0 never drawn) that
        build/generate_obj_labels.py's committed tables were made with."""
        tiles = self.data if tiles is None else tiles
        x0, y0, x1, y1 = box
        image = [[0] * (x1 - x0) for _ in range(y1 - y0)]
        owner: list[list[tuple[int, int, int] | None]] = [[None] * (x1 - x0) for _ in range(y1 - y0)]
        banks = [[0] * (x1 - x0) for _ in range(y1 - y0)]
        # the game reads tile t at gfx_off + 32 t without a bound (SpriteS_CopyTilesBoundary): tiles a
        # patch appended after the palettes (from tile ``appended_from`` on) count as well
        end = (len(tiles) - self.gfx_off) // 32
        for o in reversed(cell.oams):
            tw = o.w // 8
            for j in range(tw * (o.h // 8)):
                t = cell.slots[o.slot + j]
                ok = 0 <= t < self.tile_count or (appended_from is not None and appended_from <= t < end)
                if not ok or (t == 0 and (skip_tile0 or not any(
                        tiles[self.gfx_off:self.gfx_off + 32]))):
                    continue
                for yy in range(8):
                    for xx in range(8):
                        px, py = (j % tw) * 8 + xx, (j // tw) * 8 + yy
                        if o.hflip:
                            px = o.w - 1 - px
                        if o.vflip:
                            py = o.h - 1 - py
                        X, Y = o.x + px - x0, o.y + py - y0
                        if 0 <= X < x1 - x0 and 0 <= Y < y1 - y0:
                            v = self.pixel(tiles, t, yy, xx)
                            if see_through and v == 0 and owner[Y][X] is not None:  # paint goes to the tile below
                                continue
                            image[Y][X] = v
                            owner[Y][X] = (t, yy, xx)
                            banks[Y][X] = o.bank
        return image, owner, banks

    def color(self, bank: int, index: int) -> tuple[int, int, int]:
        at = self.pal_off + 2 * (bank * 16 + index)
        v = struct.unpack_from("<H", self.data, at)[0] if at + 2 <= len(self.data) else 0x7C1F
        return ((v & 31) * 8, ((v >> 5) & 31) * 8, ((v >> 10) & 31) * 8)

    def cell_box(self, cell: Cell) -> tuple[int, int, int, int]:
        return (min(o.x for o in cell.oams), min(o.y for o in cell.oams),
                max(o.x + o.w for o in cell.oams), max(o.y + o.h for o in cell.oams))


def set_pixel(tiles: bytearray, gfx_off: int, tile: int, y: int, x: int, value: int) -> None:
    at = gfx_off + tile * 32 + y * 4 + x // 2
    if x & 1:
        tiles[at] = (tiles[at] & 0x0F) | (value << 4)
    else:
        tiles[at] = (tiles[at] & 0xF0) | value


def game_slots(data: bytes, cell_at: int, need: int) -> list[tuple[int, int | None]]:
    """(tile, run base or None) per slot of the cell at ``cell_at``, as SpriteS_CopyTilesBoundary
    reads the list: 0x8000 | t, n = tiles t .. t + n - 1; 0x4000 | t, n = tile t n times (run
    base t); a bare t = tile t"""
    p, out = cell_at + struct.unpack_from("<H", data, cell_at + 10)[0], []
    while len(out) < need and p + 2 <= len(data):
        t = struct.unpack_from("<H", data, p)[0]
        p += 2
        if t & 0xC000:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            b = t & 0x3FFF
            out += [(b + k, None) for k in range(n)] if t & 0x8000 else [(b, b)] * n
        else:
            out.append((t, None))
    return out[:need]


def _cells(data: bytes, bank: ObjBank):
    for ai, cells in enumerate(bank.anims):
        a = 0x14 + 4 * ai + struct.unpack_from("<I", data, 0x14 + 4 * ai)[0]
        tab = a + 0x18
        for ci, c in enumerate(cells):
            need = max((o.slot + (o.w // 8) * (o.h // 8) for o in c.oams), default=0)
            yield ai, ci, game_slots(data, tab + 4 * ci + struct.unpack_from("<I", data, tab + 4 * ci)[0], need)


def run_slot_faults(jp: bytes, new: bytes) -> list[str]:
    """What a translated OBJ bank breaks in the 0x4000 runs of the JP one (both leaks came from
    reading a run as tile 0):
    * a run's tile t changed while drawings of more than one animation show t (4a2: PLAYER's
      text in tile 2, the gap tile of every phase banner, drew a 3-bar sign into all four);
    * a slot the JP fills from a run of tile t > 0 now shows tile 0 (489: the GAME OVER band's
      end ramps turned into tile 0 once its slot list was rewritten from Cell.slots)."""
    bj, bn = ObjBank(jp), ObjBank(new)
    out, shown = [], {}
    cells_new = {(ai, ci): s for ai, ci, s in _cells(new, bn)}
    for (ai, ci), s in cells_new.items():
        for t, _ in s:
            shown.setdefault(t, set()).add(ai)
    runs = {t for s in cells_new.values() for t, b in s if b is not None}
    for t in sorted(runs):
        if len(shown[t]) > 1 and new[bn.gfx_off + 32 * t:][:32] != jp[bj.gfx_off + 32 * t:][:32]:
            out.append(f"run tile {t} changed, shown by animations {sorted(shown[t])}")
    for ai, ci, s in _cells(jp, bj):
        got = cells_new.get((ai, ci), [])
        bad = [k for k, (t, b) in enumerate(s) if b and k < len(got) and got[k][0] == 0]
        if bad:
            out.append(f"anim {ai} cell {ci}: {len(bad)} slot(s) of a JP run now show tile 0 (first {bad[0]})")
    return out

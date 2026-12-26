"""Mint the optional 24px map bank from a local, hash-pinned HD pack.

Run only to change the art. The ROM build consumes the resulting compact bank.
ImageMagick 7 (Q16) scales every drawing to fill the 24px cell. The integer encoder selects at most
15 of 63 shared RGB555 inks per badge. This lets the same 4bpp tiles back both
moving OBJs and the two 8bpp field BGs. No extended VRAM banks are commandeered.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from utils.extract import layout as L, map_icons as jp  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402


# Index 0 is transparent. 1..11 are the acted ramp (0..60% luminance);
# the two badge inks are 1 and 15. The remaining families share the same
# physical 4 BG palettes on every map regardless of the visible units.
INKS = """
1b1830 292837 423f56 545475 686987 898ca8 a2a8c4 bbc1d9 d7dcf0 f1efff
430d20 7d1230 c51f32 f3373b ff7d74
ff43b5 a61c6b 57204e e394dc
473567 7746a4 9d79cb b8a4e1
101d53 22348b 3359c0 5281e5 85b5f6 187999 51d8f7
0a342f 185141 28765a 50a478 82cba9 15f880
293623 4a5c39 799557 afc983 d6f2bb
462719 76462b 996324 cb8431 f1ae43 ffda38 fff196
"""


CELL = 24
OPAQUE = 106  # the alpha from which a pixel is drawn
STRETCH = 1.12  # how much further the shorter side may grow to meet the cell's edge


def palette():
    cols = [(0, 0, 0)] + [(x,) * 3 for x in (0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 19)]
    cols += [(x,) * 3 for x in (22, 25, 28, 31)]
    cols += [tuple((v * 31 + 127) // 255 for v in bytes.fromhex(h)) for h in INKS.split()]
    if len(cols) != 64:
        raise ValueError(f"expected 64 shared inks, found {len(cols)}")
    return np.array(cols, dtype=np.int32)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def magick(*args):
    return subprocess.check_output(["magick", *map(str, args)])


def spans(mask):
    """First and last drawn column and row, the end exclusive."""
    x, y = np.flatnonzero(mask.any(0)), np.flatnonzero(mask.any(1))
    return [int(x[0]), int(y[0]), int(x[-1]) + 1, int(y[-1]) + 1]


def sample(path, flip):
    """The drawing scaled to fill the 24px cell.

    The longer side always spans the cell. The other one may stretch by STRETCH beyond that scale."""
    flop = ["-flop"] if flip else []
    size = int(magick("identify", "-format", "%w", path))
    alpha = np.frombuffer(magick(path, *flop, "-alpha", "extract", "-depth", "8", "gray:-"), np.uint8)
    box = spans(alpha.reshape(-1, size) >= OPAQUE)
    for _ in range(8):
        w, h = box[2] - box[0], box[3] - box[1]
        s = CELL / max(w, h)
        nw, nh = (min(CELL, round(v * s * STRETCH)) for v in (w, h))
        x, y = (CELL - nw) // 2, (CELL - nh) // 2
        raw = magick(
            path, *flop, "-crop", f"{w}x{h}+{box[0]}+{box[1]}", "+repage", "-filter", "Lanczos",
            "-resize", f"{nw}x{nh}!", "-channel", "RGB", "-unsharp", "0x0.68+0.69+0.025", "+channel",
            "-depth", "8", "rgba:-",
        )  # fmt: skip
        part = np.frombuffer(raw, np.uint8).reshape(nh, nw, 4).astype(np.int32)
        got = spans(part[:, :, 3] >= OPAQUE)
        # A tip too thin for the last pixel vanishes: cut it so that the drawing itself reaches the edge.
        short = [got[0], got[1], nw - got[2], nh - got[3]]
        if not any(short):
            break
        box = [v + d * bool(n) for v, d, n in zip(box, (2, 2, -2, -2), short)]
    frame = np.zeros((CELL, CELL, 4), np.int32)
    frame[y : y + nh, x : x + nw] = part
    return frame


def number_three(a, right):
    """X3 already has two HD sources. Preserve the small white 3 at native
    resolution instead of letting adjacent blue samples fill its counters."""
    x = 18 if right else 3
    if a[10:15, x : x + 3, 3].min() < OPAQUE:
        raise ValueError("X3 marking leaves the helmet")
    for y, row in enumerate(("111", "001", "011", "001", "111"), 10):
        for dx, bit in enumerate(row):
            a[y, x + dx, :3] = (255, 255, 255) if bit == "1" else (15, 40, 92)


def encode(a, pal):
    mask = a[:, :, 3] >= OPAQUE
    rgb = a[mask, :3]
    # Keep an ink contour on thin antennae. The DS has no partial coverage.
    rgb = rgb * np.minimum(255, a[mask, 3, None] + 40) // 255
    pixels = (rgb * 31 + 127) // 255
    diff = pixels[:, None, :] - pal[None, :, :]
    dist = (diff**2 @ [3, 4, 2]) + (
        (diff[:, :, 0] - diff[:, :, 1]) ** 2 + (diff[:, :, 1] - diff[:, :, 2]) ** 2
    )
    dist[:, 0] = 10**6
    # Forward selection by weighted reconstruction error: tiny coloured sensors
    # and eye slits get more say than large fields of desaturated armour.
    w = (2 + np.ptp(pixels, axis=1) // 6) ** 2
    chosen = [1, 15]
    best = dist[:, chosen].min(axis=1)
    while len(chosen) < 15:
        gain = w @ np.maximum(0, best[:, None] - dist)
        if not gain.max():
            break
        k = int(gain.argmax())
        chosen.append(k)
        best = np.minimum(best, dist[:, k])
    slots = np.zeros((24, 24), np.uint8)
    slots[mask] = 1 + dist[:, chosen].argmin(axis=1)
    if not mask.any() or slots.max() > 15:
        raise ValueError("empty or unrepresentable icon")
    buf = slots.reshape(3, 8, 3, 8).transpose(0, 2, 1, 3).flatten()
    packed = (buf[::2] | (buf[1::2] << 4)).tobytes()
    normal = np.zeros(16, np.uint8)
    normal[1 : 1 + len(chosen)] = chosen
    y = pal[normal] @ [299, 587, 114] * 6
    grey = np.abs(y[:, None] - pal[None, 1:12, 0] * 10000).argmin(axis=1) + 1
    grey[0] = 0
    return normal.tobytes() + grey.astype("u1").tobytes() + packed


def build(game, folder, out):
    manifest = json.loads((folder / "manifest.json").read_text())
    if hashlib.sha1(game.rom).hexdigest() != manifest["rom"]:
        raise ValueError("HD artwork catalog and game revision differ")
    pal = palette()
    ts = manifest["textures"]
    keys = sorted(map(int, ts))
    if (
        len(keys) != L.MAP_ICON_ART_COUNT
        or keys[L.MAP_ICON_X3 - 1] != 69
        or manifest["army_facing"] != ["L", "R", "L", "R"]
    ):
        raise ValueError("incompatible map art indices or army directions")
    rid_map = jp.slot_table(game.arm9)
    if sorted(manifest["reserved"]) != [i for i in range(1, len(rid_map)) if not rid_map[i]]:
        raise ValueError("HD pack and JP reserved records differ")
    if set(manifest["by_rid"]) != {str(i) for i, slot in enumerate(rid_map) if slot}:
        raise ValueError("HD pack covers different master records")
    for rid in range(1, len(rid_map)):
        icon = jp.icon_for(game.arm9, rid)
        if not rid_map[rid]:
            continue
        key = manifest["by_rid"][str(rid)]
        if key != keys[rid_map[rid] - 1]:
            raise ValueError(f"unexpected drawing {key} at RID {rid}")
        t = ts[str(key)]
        if digest(jp.tiles(game.arm9, icon)) != t["ds_resource_sha256"][str(icon)]:
            raise ValueError(f"unexpected JP icon {icon} at RID {rid}")
    data = bytearray(b"MI23") + (pal @ [1, 32, 1024]).astype("<u2").tobytes() + rid_map
    for key in keys + ["69R"]:
        t = ts["69"]["right_override"] if key == "69R" else ts[str(key)]
        p = folder / t["files"]["8x"]
        if digest(p.read_bytes()) != t["sha256"]["8x"]:
            raise ValueError(f"artwork differs from manifest: {key}")
        frame = sample(p, t.get("authored_facing") == "R")
        if key in (69, "69R"):
            number_three(frame, key == "69R")
        data += encode(frame, pal)
    jp.validate(data, game.arm9)
    print("X3 slot", keys.index(69) + 1, "bytes", len(data), "sha256", digest(data))
    out.write_bytes(data)


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("jp", type=Path)
    arg.add_argument("pack", type=Path)
    arg.add_argument("--out", type=Path, default=ROOT / "data/patches/map_icons.bin")
    opts = arg.parse_args()
    build(GameROM(opts.jp), opts.pack, opts.out)

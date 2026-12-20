"""ROM container helpers: load, patch components, save, verify.

The build treats the ROM as {code binary (arm9), NitroFS files, everything else
untouched}. ndspy handles the NDS container (header, FAT/FNT, overlay tables);
re-saving after replacing components reproduces the container deterministically.
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import ndspy.rom
from ndspy._common import crc16

from utils.extract.layout import FILE_COUNT, FILE_SIZE_TABLE

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"

PAD32M_SIZE = 33_554_432        # 32 MiB flash-cart image size
PAD_BYTE = 0xFF


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def load_rom(path: str | Path) -> ndspy.rom.NintendoDSRom:
    return ndspy.rom.NintendoDSRom.fromFile(str(path))


def load_manifest() -> dict:
    return json.loads((DATA_DIR / "manifest.json").read_text())


def file_index(rom: ndspy.rom.NintendoDSRom, name: str) -> int:
    """NitroFS file id for a filename (raises if unknown)."""
    idx = rom.filenames.idOf(name)
    if idx is None:
        raise KeyError(f"NitroFS file not found: {name}")
    return idx


def get_file(rom: ndspy.rom.NintendoDSRom, name: str) -> bytes:
    return bytes(rom.files[file_index(rom, name)])


def set_file(rom: ndspy.rom.NintendoDSRom, name: str, data: bytes) -> None:
    rom.files[file_index(rom, name)] = bytearray(data)


def stale_file_sizes(get, arm9: bytes) -> list[tuple[str, int, int]]:
    """(name, table word, real length) of every "%x.bin" resource whose g_FileSizes word is wrong;
    ``get(name)`` returns a file's bytes."""
    stale = []
    for i in range(FILE_COUNT):
        data = get(f"{i:x}.bin")
        word = struct.unpack_from("<I", arm9, FILE_SIZE_TABLE + 4 * i)[0]
        if word != len(data):
            stale.append((f"{i:x}.bin", word, len(data)))
    return stale


def store_file_sizes(rom: ndspy.rom.NintendoDSRom) -> list[str]:
    """Write the length of every resized resource into g_FileSizes; run once all files are final.
    Res_LoadToWork 0x0201F538 moves its work position on by the table's size, not the file's, so
    the next resource loaded overwrites the tail (the palettes) of one that grew."""
    arm9 = bytearray(rom.arm9)
    stale = stale_file_sizes(lambda name: get_file(rom, name), arm9)
    for name, _, size in stale:
        struct.pack_into("<I", arm9, FILE_SIZE_TABLE + 4 * int(name[:-4], 16), size)
    rom.arm9 = arm9
    return [name for name, _, _ in stale]


def add_file(rom: ndspy.rom.NintendoDSRom, name: str, data: bytes) -> None:
    """A resource of our own in the root folder, after the cartridge's files: every file id, overlay and the
    path -> id table stay as they are."""
    if rom.filenames.idOf(name) is not None:
        raise ValueError(f"{name} is already in the ROM")
    if rom.filenames.firstID + len(rom.filenames.files) != len(rom.files):
        raise ValueError("the root folder does not end at the last file id")
    rom.filenames.files.append(name)
    rom.files.append(data)


def check_component(name: str, data: bytes, manifest: dict) -> None:
    """Assert a built component matches its recorded sha1 (loud, actionable)."""
    expect = manifest["components"][name]
    got = sha1(data)
    if got != expect:
        raise AssertionError(
            f"component {name!r} hash mismatch:\n  built    {got}\n  expected {expect}\n"
            f"The build data and builder code are out of sync for this component.")


# ASGJ Rev.00. Some flashcart menus include this CRC in the game identity.
JP_HEADER_CRC = 0x77DC
_HEADER_CRC_OFFSET = 0x15E
_COMPENSATION_OFFSET = 0xB0  # two reserved bytes in the original NTR header


def serialize_rom(game: ndspy.rom.NintendoDSRom) -> bytes:
    """Keep the Japanese header CRC after ndspy has finalized the ROM layout."""
    image = game.save()
    if image[12:16] != b"ASGJ":
        raise ValueError("header compensation requires ASGJ")
    header = bytearray(image[:_HEADER_CRC_OFFSET])
    pos = _COMPENSATION_OFFSET

    # Undo the reflected CRC-16 steps for the fixed suffix and two zero bytes.
    # A little-endian input word XORs into the register before its 16 shifts.
    required = JP_HEADER_CRC
    for byte in reversed(bytes(2) + header[pos + 2:]):
        for _ in range(8):
            bit = required >> 15
            required = ((required ^ (0xA001 if bit else 0)) << 1) | bit
        required ^= byte
    struct.pack_into("<H", header, pos, crc16(header[:pos]) ^ required)
    if crc16(header) != JP_HEADER_CRC:
        raise ValueError("ASGJ header CRC compensation failed")
    return bytes(header) + struct.pack("<H", JP_HEADER_CRC) + image[_HEADER_CRC_OFFSET + 2:]


def write_padded(rom_bytes: bytes, out_path: Path) -> None:
    """Write the 32 MiB flash-cart padded variant (0xFF fill)."""
    if len(rom_bytes) > PAD32M_SIZE:
        raise ValueError(f"ROM larger than 32 MiB: {len(rom_bytes)}")
    out_path.write_bytes(rom_bytes + bytes([PAD_BYTE]) * (PAD32M_SIZE - len(rom_bytes)))

"""The hashes and size of the Simplified ROM the documents quote: data/manifest.json is the reference.

build/refresh_manifest.py rewrites them; gate documented_hashes fails on a stale one (README.zh-Hans.md
and docs/BUILD_GUIDE.md kept those of older builds until 2026-12-22)."""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SHA = r"[0-9a-f]{40}"
# (document, text before, value, text after, manifest entry, field)
QUOTES = [
    ("README.md", r"Standard image `", SHA, "`", "output_rom", "sha1"),
    ("README.md", r"32 MiB padded image \(`--pad32m`\) `", SHA, "`", "output_rom_padded", "sha1"),
    ("README.zh-Hans.md", r"标准镜像 `", SHA, "`", "output_rom", "sha1"),
    ("README.zh-Hans.md", r"32 MiB 补齐镜像（`--pad32m`）`", SHA, "`", "output_rom_padded", "sha1"),
    ("docs/BUILD_GUIDE.md", r"Output: `sd-gundam-g-generation-zh\.nds`, ", r"[\d,]+", " B", "output_rom", "size"),
    ("docs/BUILD_GUIDE.md", r"Output: `sd-gundam-g-generation-zh\.nds`, [\d,]+ B, sha1\s+`", SHA, "`", "output_rom", "sha1"),
    ("docs/BUILD_GUIDE.md", r"0xFF-padded\s+image \(sha1 `", SHA, "`", "output_rom_padded", "sha1"),
]


def _want(manifest: dict, entry: str, field: str) -> str:
    v = manifest[entry][field]
    return f"{v:,}" if field == "size" else v


def stale(manifest: dict, root: Path = REPO) -> list[str]:
    """what differs from the manifest; a quote that is gone counts too"""
    bad = []
    for doc, before, value, after, entry, field in QUOTES:
        found = re.findall(f"{before}({value}){after}", (root / doc).read_text(encoding="utf-8"))
        want = _want(manifest, entry, field)
        if len(found) != 1:
            bad.append(f"{doc}: {len(found)} places quote the {entry} {field}")
        elif found[0] != want:
            bad.append(f"{doc}: {entry} {field} {found[0]} != {want}")
    return bad


def refresh(manifest: dict, root: Path = REPO) -> list[str]:
    """write the manifest's values into the documents -> the documents changed"""
    changed = []
    for doc in dict.fromkeys(q[0] for q in QUOTES):
        path = root / doc
        old = text = path.read_text(encoding="utf-8")
        for _doc, before, value, after, entry, field in (q for q in QUOTES if q[0] == doc):
            text = re.sub(f"({before}){value}({after})", lambda m, e=entry, f=field: m[1] + _want(manifest, e, f) + m[2], text)
        if text != old:
            path.write_text(text, encoding="utf-8")
            changed.append(doc)
    return changed

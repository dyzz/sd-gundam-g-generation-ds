"""The sdgundam-recomp translation master (content/locales), as the NDS build sees it.

content/locales/<locale>/ is the one place where the story, name and library text is edited
(docs/TEXT_MASTER.md). It holds no Japanese: every row is keyed by the SHA-256 of the Japanese
text (a stage line: of its raw bytes, plus its offset). This module computes those keys from the
Japanese ROM and data/jp, and turns a master text into the notation the NDS files use.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RECOMP = REPO.parent / "sdgundam-recomp"
LOCALES = ("zh-Hans", "zh-Hant", "en")
QUOTE_GLYPHS = REPO / "data/extraction/recomp_quote_glyphs.json"


# some tables were keyed by a decoder that writes ・ and full-width digits and Latin
WIDE = {c: c + 0xFEE0 for c in (*range(0x30, 0x3A), *range(0x41, 0x5B))}


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def rows(path: Path) -> list[list[str]]:
    """Data rows of one locale file. Plain text: a quotation mark is a character, never quoting."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as src:
        return list(csv.reader(src, delimiter="\t", quoting=csv.QUOTE_NONE))[1:]


class Master:
    """One locale. ``get(domain, ja)`` for text keyed by its Japanese, ``line()`` for stage lines."""

    def __init__(self, locale: str, recomp: Path = RECOMP):
        base = recomp / "content/locales" / locale
        if locale not in LOCALES or not (base / "stages").is_dir():
            raise SystemExit(f"no text master for {locale} in {recomp}")
        self.locale, self.recomp = locale, recomp
        self.text: dict[tuple[str, str], str] = {}
        for name in ("names", "library", "id-commands"):
            self.text.update({(r[0], r[1]): r[2] for r in rows(base / f"{name}.tsv")})
        for name, domain in (("event-text", "event"), ("conditions", "condition"),
                             ("battle-quotes", "quote"), ("terms", "term")):
            self.text.update({(domain, r[0]): r[1] for r in rows(base / f"{name}.tsv")})
        self.stages: dict[tuple[str, int], tuple[str, str]] = {}
        self.lines: dict[str, set[str]] = {}
        for path in sorted((base / "stages").glob("*.tsv")):
            for off, digest, text in rows(path):
                self.stages[path.stem, int(off, 16)] = digest, text
                self.lines.setdefault(digest, set()).add(text)

    def get(self, domain: str, ja: str) -> str | None:
        for form in dict.fromkeys((ja, ja.replace("·", "・"), ja.replace("・", "·"), ja.replace("·", "・").translate(WIDE))):
            if (text := self.text.get((domain, sha(form)))) is not None:
                return text
        return None

    def line(self, stage: str, offset: int, payload: bytes) -> str | None:
        """The text of the stage line whose 0x15 sits at ``offset`` and whose bytes after it are
        ``payload``; else the text of the same Japanese elsewhere, when every copy agrees."""
        digest = sha(payload.rstrip(b"\0"))
        for at in (offset, offset + 1):
            row = self.stages.get((stage, at))
            if row and row[0] == digest:
                return row[1]
        copies = self.lines.get(digest, ())
        return next(iter(copies)) if len(copies) == 1 else None

    def revision(self) -> str:
        """The master's commit, with ``+`` when its locale files carry uncommitted changes."""
        def git(*args):
            return subprocess.run(["git", "-C", str(self.recomp), *args],
                                  capture_output=True, text=True, check=True).stdout.strip()
        return git("rev-parse", "HEAD") + ("+" if git("status", "--porcelain", "content/locales") else "")


# ---- battle quotes: the master keys a page by the recomp decoder's Japanese ----------------------

def quote_decoder(g):
    """bytes -> Japanese as the recomp decodes it (its glyph names where they differ from ours)"""
    from .extract.identities import load_identities
    glyphs = dict(load_identities().atlas_jp)
    glyphs.update({int(k): v for k, v in json.loads(QUOTE_GLYPHS.read_text())["slots"].items()})

    def decode(data: bytes) -> str:
        out, i = [], 0
        while i < len(data):
            code = data[i]
            i += 1
            if code >= 0xE0 and i < len(data):
                code = code << 8 | data[i]
                i += 1
            if code >= 0xF000:
                out.append(decode(g.expand(code - 0xF000) or b""))
            elif code:
                out.append(glyphs.get(code if code < 0xE0 else code - 0xDF20, "?"))
        return "".join(out)

    return decode


def quote_pages(data: bytes, decode) -> list[str]:
    """The pages of one bark text run (docs/TEXT_SYSTEM.md §5), each written as the master's key
    text: rows joined by a literal \\n, {weapon} at a weapon insert"""
    pages, page, run, i = [], "", bytearray(), 0
    while i < len(data):
        code = data[i]
        if code:
            width = 2 if code >= 0xE0 else 1
            run += data[i:i + width]
            i += width
            continue
        op = data[i + 1] if i + 1 < len(data) else 1
        i += 2
        page += decode(bytes(run))
        run.clear()
        if op == 1:
            break
        if op == 2:
            pages.append(page)
            page = ""
        elif op == 3:
            page += "\\n"
        elif op == 4:
            page += "{weapon}"
        elif op in (5, 6):
            i += 2
    pages.append(page + decode(bytes(run)))
    return [p for p in (re.sub(r"(\\n)+$", "", p) for p in pages) if p]


# ---- notation ------------------------------------------------------------------------------------

NDS_MARKS = str.maketrans("，“”‘’—《》　", "、「」『』ー『』 ")


def to_nds(text: str) -> str:
    """A Chinese master text with the marks the NDS files use; \\n stays the row break"""
    return text.translate(NDS_MARKS)


CONTROL = re.compile(r"\{[0-9A-F]{2}\}")
ESCAPE = re.compile(r"\{weapon\}|\{W\}|\{[0-9A-F]{2}\}[。·々]?|\\[np]|//| / |\n")


def rough(text: str) -> str:
    """The wording alone: no row breaks, escapes, spaces or punctuation"""
    text = unicodedata.normalize("NFKC", ESCAPE.sub("", text))
    return "".join(c for c in text if unicodedata.category(c)[0] not in "PZSC" and c not in "ー")


NO_ROW_START = "、。！？…」』）ー"


def fit(text: str, columns: int, height: int) -> str:
    """How an NDS-notation text sits in a box: ``fits`` with its own breaks, ``rewrap`` when other
    breaks make it fit, ``over`` when it has too many characters. An escape is one column."""
    lines = CONTROL.sub("\0", text).split("\\n")
    if len(lines) <= height and all(len(x) <= columns for x in lines):
        return "fits"
    flat, n = "".join(lines), 0
    for _ in range(height):
        rest = len(flat) - n
        if rest <= columns:
            return "rewrap"
        step = columns
        while step > 1 and flat[n + step] in NO_ROW_START:
            step -= 1
        n += step
    return "over"

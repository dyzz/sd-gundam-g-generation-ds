#!/usr/bin/env python3
"""Focused writer checks using an independent native bark grammar.

    python test/test_team_attack_build.py --jp path/to/JP.nds

This is a component test of the compiled bank.  Candidate-ROM pointer,
autoload and live-render proof remain separate gates.
"""
from __future__ import annotations

import argparse
import copy
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "test"))

from special_team_check import _record  # noqa: E402
from utils.extract.gamerom import GameROM  # noqa: E402
from utils.extract.identities import decode_text  # noqa: E402
from utils.team_attack import build_team_bank  # noqa: E402


def reject(label, call):
    try:
        call()
    except ValueError:
        print(f"RED {label}: rejected")
        return
    raise AssertionError(f"invalid TEAM mapping accepted: {label}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jp", type=Path, required=True)
    args = parser.parse_args()
    jp = GameROM(args.jp)
    assert not jp.is_zh, "requires original JP input"
    mapping = json.loads((REPO / "data/zh/team_attack.json").read_text())
    fragments = json.loads((REPO / "data/zh/ev_extra_text.json").read_text())
    result = build_team_bank(jp.arm9, mapping, fragments)
    assert result["ram"] == 0x0211C600
    assert len(result["bytes"]) == 1688
    assert len(result["bytes"]) % 4 == 0
    assert result["records"] == 49 and len(result["edits"]) == 15
    by_offset = {int(e["offset"], 16): e for e in mapping["entries"]}

    # Geometry is read by a parser independent of the writer/extractor.  Only
    # the Unicode transcription uses the translated slot registry; this does
    # not imply that the original source ROM contains the translated font.
    transcription = copy.copy(jp)
    transcription.is_zh = True
    source_seen = set()
    total = content = ellipsis = pages = 0
    for index, edit in enumerate(result["edits"]):
        site = 0x16AC64 + index * 0x1C
        assert edit["site"] == site
        assert edit["old"] == struct.unpack_from("<I", jp.arm9, site)[0]
        original = edit["old"] - 0x02000000
        translated = edit["new"] - result["ram"]
        assert translated >= 0x30 and translated % 4 == 0
        while True:
            source = _record(jp.arm9, original, 0x16AC64)
            actual = _record(result["bytes"], translated, len(result["bytes"]))
            assert actual["header"] == source["header"]
            assert actual["terminator"] == source["terminator"]
            assert len(actual["segments"]) == len(source["segments"])
            entry = by_offset[original]
            if entry.get("passthrough") is True:
                assert actual["body"] == source["body"]
                ellipsis += 1
            else:
                for raw, expected in zip(actual["segments"], entry["lines"]):
                    actual_text = decode_text(transcription, raw, "stage").replace("{01}", " ")
                    assert actual_text == expected.replace("{01}", " "), (original, actual_text, expected)
                content += 1
            source_seen.add(original)
            pages += len(actual["segments"])
            total += 1
            if not source["continues"]:
                break
            original, translated = source["end"], actual["end"]
    assert len(source_seen) == total == 49
    assert (content, ellipsis, pages) == (43, 6, 81)
    for entry in fragments["entries"]:
        off = int(entry["offset"], 16)
        raw = bytes.fromhex(entry["payload_hex"])
        assert result["bytes"][off:off + len(raw)] == raw
    again = build_team_bank(jp.arm9, mapping, fragments)
    assert result == again, "compilation must be byte-deterministic"

    invalid = []
    bad = copy.deepcopy(mapping); bad["entries"].pop(0)
    invalid.append(("missing reachable mapping", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0] = {"offset": mapping["entries"][0]["offset"], "passthrough": True}
    invalid.append(("non-ellipsis passthrough", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0]["lines"][0] = "用" * 21
    invalid.append(("21-cell line", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0]["lines"][0] = "译文{00}"
    invalid.append(("injected native NUL", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0]["lines"][0] = "译文{F0:0}"
    invalid.append(("injected dictionary macro", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0]["lines"].pop()
    invalid.append(("missing page segment", bad))
    bad = copy.deepcopy(mapping); bad["entries"][0]["lines"][0] = "译文\n后文"
    invalid.append(("injected line control", bad))
    bad = copy.deepcopy(mapping); bad["entries"].append(copy.deepcopy(bad["entries"][0]))
    invalid.append(("duplicate source key", bad))
    for label, bad in invalid:
        reject(label, lambda bad=bad: build_team_bank(jp.arm9, bad, fragments))
    bad_fragments = copy.deepcopy(fragments)
    bad_fragments["entries"][1]["offset"] = bad_fragments["entries"][0]["offset"]
    reject("overlapping EV fragments", lambda: build_team_bank(jp.arm9, mapping, bad_fragments))
    bad_fragments = copy.deepcopy(fragments)
    bad_fragments["entries"][0]["payload_hex"] = "0000"
    reject("EV text/payload mismatch", lambda: build_team_bank(jp.arm9, mapping, bad_fragments))
    print(f"TEAM writer: 49 matching native records / 81 segments; {result['chains']} unique chains; {len(result['bytes'])} B; deterministic and all negative checks PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

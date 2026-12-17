"""Both Traditional corpora keep the cannon 砲 (owner's names and the reference tables), and the
cheat-page labels can take a text of another length."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


class ZhHantCorporaTest(unittest.TestCase):
    def test_cannon_is_written_one_way(self):
        for corpus in ("zh-hant", "zh-hant-hk"):
            root = REPO / "data" / corpus
            for path in root.rglob("*.json"):
                if path.relative_to(root).parts[0].startswith("_"):
                    continue                    # tables and fonts name both characters
                for line in path.read_text(encoding="utf-8").splitlines():
                    if '"text"' in line:
                        self.assertNotIn("炮", line.rsplit('"text"', 1)[1], f"{corpus}/{path.name}")

    def test_cheat_label_of_another_length(self):
        spec = importlib.util.spec_from_file_location("zh_hant_build_rom", REPO / "build/zh_hant/build_rom.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cheat_label = module.cheat_label
        from utils import arm9_layout as AL
        from utils import text_codec as T
        cm = T.Charmap(REPO / "data/charmap.json")
        src = REPO / "data/zh/placements/atlas_tail_labels.json"
        entries = json.loads(src.read_text(encoding="utf-8"))["entries"]
        rec = next(e for e in entries if e.get("cheat_page") == "P24")
        # any characters the bank table holds (the edition brings its own table)
        text = "".join(c for c in cm.bank_zh if "一" <= c <= "鿿")[:len(rec["text"])]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "data/patches").mkdir(parents=True)
            patches = work / "data/patches/code_patches.json"
            shutil.copy(REPO / "data/patches/code_patches.json", patches)
            before, old = patches.read_bytes(), rec["offset"]
            cheat_label(work, entries, rec, text[:2], cm)            # shorter: in place
            self.assertEqual((rec["offset"], patches.read_bytes()), (old, before))
            size = len(rec["payload_hex"])
            cheat_label(work, entries, rec, text + text[:2], cm)     # longer: moved, re-aimed
            self.assertGreater(len(rec["payload_hex"]), size)
            cave = next(e for e in json.loads(patches.read_text(encoding="utf-8"))["entries"]
                        if "string_refs" in e)
            home = 0x02000000 + AL.ATLAS_TAIL_LABELS_BAND[0] + int(rec["offset"], 16)
            self.assertEqual(int(cave["string_refs"]["P24"], 16), home)
            self.assertEqual(bytes.fromhex(cave["new_hex"]).count(home.to_bytes(4, "little")), 1)


if __name__ == "__main__":
    unittest.main()

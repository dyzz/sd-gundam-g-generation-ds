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
            cheat_label(work, entries, rec, text[:2])            # shorter: in place
            self.assertEqual((rec["offset"], patches.read_bytes()), (old, before))
            size = len(rec["payload_hex"])
            cheat_label(work, entries, rec, text + text[:2])     # longer: moved, re-aimed
            self.assertGreater(len(rec["payload_hex"]), size)
            cave = next(e for e in json.loads(patches.read_text(encoding="utf-8"))["entries"]
                        if "string_refs" in e)
            home = 0x02000000 + AL.ATLAS_TAIL_LABELS_BAND[0] + int(rec["offset"], 16)
            self.assertEqual(int(cave["string_refs"]["P24"], 16), home)
            self.assertEqual(bytes.fromhex(cave["new_hex"]).count(home.to_bytes(4, "little")), 1)

    def test_alias_tokens_leave_pixels_alone(self):
        """resolve_aliases re-aims text tokens; the same byte pair in a picture is pixels."""
        spec = importlib.util.spec_from_file_location("zh_hant_build_rom", REPO / "build/zh_hant/build_rom.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        from utils import text_codec as T
        old, new = T.encode_slot(2300).hex(), T.encode_slot(2301).hex()
        with tempfile.TemporaryDirectory() as tmp:
            zh = Path(tmp) / "data/zh"
            zh.mkdir(parents=True)
            (zh / "text.json").write_text(json.dumps({"payload_hex": old}), encoding="utf-8")
            (zh / "picture.json").write_text(json.dumps(
                {"format": "graphics", "regions": [{"offset": "0x0", "zh_hex": old}]}), encoding="utf-8")
            self.assertEqual(module.resolve_aliases(Path(tmp), {2300: 2301}), 1)
            read = lambda name: json.loads((zh / name).read_text(encoding="utf-8"))
            self.assertEqual(read("text.json")["payload_hex"], new)
            self.assertEqual(read("picture.json")["regions"][0]["zh_hex"], old)

    def test_drawn_briefing_strings_are_not_corpus_text(self):
        """A pool-B string an event line draws is laid out from event_text: no entry of its own."""
        from utils import text_codec as T
        from utils import zh_hant as Z
        bank = json.loads((REPO / "data/zh/placements/briefing_blobs.json").read_text(encoding="utf-8"))
        drawn = T.drawn_blobs(json.loads((REPO / "data/zh/event_text.json").read_text(encoding="utf-8")), bank)
        self.assertTrue(drawn)
        keys = Z.strings(Path("placements/briefing_blobs.json"))
        self.assertFalse([k for k in keys if any(f"offset={o}]" in k for o in drawn)])


class LayoutTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(REPO / "build"))
        from text_layout import Layout
        from utils import font_atlas
        from utils import text_codec as T
        self.T, self.cm = T, T.Charmap(REPO / "data/charmap.json")
        self.lay = Layout(self.cm, font_atlas.load_effective_atlas(REPO / "data"))

    def test_hanzi_take_two_bytes_and_short_codes_draw_the_same(self):
        text = "上下、中{00}大人！"
        full, short = self.lay.encode(text), self.lay.encode(text, True)
        self.assertLessEqual(len(short), len(full))
        self.assertEqual(len(list(self.T.iter_tokens(short))), len(list(self.T.iter_tokens(full))))

    def test_stage_records_drop_padding_before_they_pass_the_cap(self):
        from text_layout import STG_CAP
        jp = bytes(0x400)
        edit = {"jp_offset": "0x100", "jp_len": 40, "zh_hex": ""}
        line = (edit, b"\x15ab\0\0", b"\x15a\0\0", False)
        doc = {"source_size": STG_CAP - 8, "edits": [edit]}
        self.assertEqual(self.lay.fit_stage("_STGX", jp, doc, [line]), 0)
        self.assertEqual((len(edit["zh_hex"]) // 2, doc["built_size"]), (40, STG_CAP - 8))
        doc["source_size"] = STG_CAP + 30           # over with padding, fits without
        self.assertEqual(self.lay.fit_stage("_STGX", jp, doc, [line]), 0)
        self.assertEqual(len(edit["zh_hex"]) // 2, 5)
        doc["source_size"] = STG_CAP + 99
        self.assertEqual(self.lay.fit_stage("_STGX", jp, doc, [line]), 99 - 36)


class HongKongTest(unittest.TestCase):
    """build/zh_hant/hong_kong.py: names before words before character forms"""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("hong_kong", REPO / "build/zh_hant/hong_kong.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.hk = self.module.HongKong()

    def test_names_take_the_hong_kong_form(self):
        self.assertEqual(self.hk.convert("夏亞、這裡就交給妳了", "シャア、ここは任せた"), "馬沙、這裏就交給你了")
        self.assertEqual(self.hk.convert("吉翁的鋼彈", "ジオンのガンダム"), "自護的高達")
        self.assertEqual(self.hk.convert("是煌嗎", "キラか"), "是基拉嗎")

    def test_a_name_inside_another_stays(self):
        self.assertIn("加傑特", self.hk.convert("加傑特來了", "ガジェットが来た"))

    def test_short_katakana_names_start_a_word(self):
        says, plain = self.module.says, self.module.plain
        self.assertTrue(says(plain("行け、レイン！"), "レイン"))
        self.assertFalse(says(plain("トレイン"), "レイン"))
        self.assertFalse(says(plain("ロンド·ベル"), "ロンド"))


class LikeTest(unittest.TestCase):
    def test_blanks_follow_the_marks(self):
        sys.path.insert(0, str(REPO / "build/zh_hant"))
        from import_corpus import like
        self.assertEqual(like("走{01}！{01}快", "跑！快"), "跑！{01}快")
        self.assertEqual(like("走！{01}快", "跑、快"), "跑、快")


if __name__ == "__main__":
    unittest.main()

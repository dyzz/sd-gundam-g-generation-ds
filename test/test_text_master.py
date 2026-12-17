"""Unit tests for the translation master reader (utils/text_master.py) and the English import."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "build/en"))

import import_recomp  # noqa: E402
from utils import text_master as M  # noqa: E402


class MasterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.recomp = Path(tmp.name)
        base = self.recomp / "content/locales/en"
        (base / "stages").mkdir(parents=True)
        a, b = M.sha(b"\xe1\x02"), M.sha(b"\xe1\x03")
        (base / "stages/STG00.tsv").write_text(
            f'offset\tsource_sha256\ten\n0x10\t{a}\t"This" is "it"\n0x20\t{b}\tone\n')
        (base / "stages/STG01.tsv").write_text(f"offset\tsource_sha256\ten\n0x30\t{b}\ttwo\n")
        (base / "conditions.tsv").write_text(f"source_sha256\ten\n{M.sha('１機・Ａ')}\tfound\n")

    def test_lines_are_plain_text_and_follow_their_japanese(self):
        m = M.Master("en", self.recomp)
        self.assertEqual(m.line("STG00", 0x10, b"\xe1\x02\0\0"), '"This" is "it"')   # quotes are characters
        self.assertEqual(m.line("STG09", 0x99, b"\xe1\x02\0\0"), '"This" is "it"')   # the same line elsewhere
        self.assertIsNone(m.line("STG09", 0x99, b"\xe1\x03\0\0"))                    # its copies disagree
        self.assertIsNone(m.line("STG00", 0x10, b"\xe1\x04\0\0"))                    # another Japanese line

    def test_key_of_the_other_decoder(self):
        self.assertEqual(M.Master("en", self.recomp).get("condition", "1機·A"), "found")


class NotationTest(unittest.TestCase):
    def test_to_nds(self):
        self.assertEqual(M.to_nds("他说：“走吧，《Ｇ》……”"), "他说：「走吧、『Ｇ』……」")

    def test_rough_ignores_layout_only(self):
        self.assertEqual(M.rough("SIDE3、对我们来说、\\n也是{00}。祖国……"), M.rough("SIDE3，对我们来说也是祖国"))
        self.assertNotEqual(M.rough("去吧"), M.rough("上吧"))

    def test_fit(self):
        self.assertEqual(M.fit("一" * 18 + "\\n" + "二" * 18, 18, 2), "fits")
        self.assertEqual(M.fit("一" * 19 + "\\n二", 18, 2), "rewrap")
        self.assertEqual(M.fit("一" * 37, 18, 2), "over")
        self.assertEqual(M.fit("一" * 18 + "。" + "二" * 17, 18, 2), "over")    # 。 may not start a row

    def test_to_nds_quotes_follow_the_japanese(self):
        self.assertEqual(M.to_nds("“特别”——", "『特別』"), "『特别』——")
        self.assertEqual(M.to_nds("“特别”", "「特別」"), "「特别」")

    def test_wrap(self):
        self.assertEqual(M.wrap("一" * 18, 18, 2), ["一" * 18])
        self.assertIsNone(M.wrap("一" * 37, 18, 2))
        self.assertEqual(M.wrap("一" * 12 + "。" + "二" * 12, 18, 2), ["一" * 12 + "。", "二" * 12])
        self.assertEqual(M.wrap("一" * 8 + "SIDE" + "二" * 9, 18, 2)[0][-4:], "SIDE")       # a word stays whole
        self.assertEqual(M.wrap("一" * 9 + "阿姆罗" + "二" * 8, 18, 2, ("阿姆罗",))[0].count("阿"),
                         M.wrap("一" * 9 + "阿姆罗" + "二" * 8, 18, 2, ("阿姆罗",))[0].count("罗"))

    def test_quote_pages(self):
        data = b"a\x00\x03b\x00\x04\x00\x03\x00\x02c\x00\x03\x00\x01junk"
        self.assertEqual(M.quote_pages(data, lambda b: b.decode()), ["a\\nb{weapon}", "c"])


class EnglishImportTest(unittest.TestCase):
    def test_an_edit_the_master_shares_is_a_draft_again(self):
        old = {"entries": [{"key": "a", "jp_sha256": "1", "status": "edited", "origin": "claude", "text": "Go,\\nnow!", "short": "Go"}]}
        new = {"key": "a", "jp_sha256": "1", "status": "draft", "origin": "recomp:content", "text": "Go, now!"}
        out, problems = import_recomp.merge(old, [new])
        self.assertEqual(out, [{**new, "short": "Go"}])
        self.assertEqual(problems, [])

    def test_merge_keeps_hand_edits_and_lost_drafts(self):
        def e(key, status, text, ja="x"):
            return {"key": key, "jp_sha256": ja, "status": status, "origin": "", "text": text}
        old = {"entries": [e("a", "edited", "mine"), e("b", "draft", "old"), e("c", "draft", "kept"), e("d", "edited", "mine", "y")]}
        got, problems = import_recomp.merge(old, [e("a", "draft", "new"), e("b", "draft", "new"), e("c", "todo", ""), e("d", "draft", "new")])
        self.assertEqual([x["text"] for x in got], ["mine", "new", "kept", "mine"])
        self.assertEqual(problems, ["not in the master: c", "d"])

    def test_no_csv_quoting_in_the_corpus(self):
        bad = [f"{p.name} {e['key']}" for p in (REPO / "data/en").rglob("*.json")
               for e in json.loads(p.read_text(encoding="utf-8")).get("entries", [])
               if isinstance(e.get("text"), str) and '""' in e["text"]]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

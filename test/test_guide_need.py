"""The in-game guide's entries with ``need`` (SP mode): what they show while the save is not so (utils/guide.py)."""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from utils import guide as G  # noqa: E402

DOC = json.loads((REPO / "data" / G.SOURCE).read_text(encoding="utf-8"))
UI = {u["id"]: u["text"] for u in DOC["ui"]}
STAGE = {e["id"]: e for s in DOC["stages"] for e in s["entries"]}


def shown(entry: dict, *true: str) -> list[dict]:
    return [m for m in G._modes(UI, entry) if G.holds(m.get("show", ""), set(true))]


class Need(unittest.TestCase):
    def test_every_entry_shows_once(self):
        for e in (e for e in STAGE.values() if "need" in e):
            atoms = sorted({t for k in ("show", "need", "done", "miss") for t in G.terms(e.get(k, "")) if t not in "|&!()"})
            for bits in range(1 << len(atoms)):
                true = {a for i, a in enumerate(atoms) if bits >> i & 1}
                self.assertEqual(len(shown(e, *true)), int(G.holds(e.get("show", ""), true)), (e["id"], true))

    def test_sera(self):
        (normal,), (sp,), (done,) = (shown(STAGE["x6a.01"], *t) for t in ((), ("f14",), ("f3F",)))
        self.assertTrue(normal["lines"][0]["text"].endswith(UI["need_line"]))
        self.assertFalse({"done", "miss", "auto"} & set(normal))
        self.assertEqual((sp["lines"], sp["done"]), (STAGE["x6a.01"]["lines"], "e7|f3F"))
        self.assertEqual(done["lines"], sp["lines"])            # joined, then SP mode off: still 已达成

    def test_nothing_sp_only_is_hidden(self):
        """only a note about someone who is not there yet, and the 普露兹 rows of the other way, ask for it in ``show``"""
        hidden = [e["id"] for e in [*STAGE.values(), *DOC["progress"]]
                  if "f14" in G.terms(e.get("show", "")) and not G.holds(e["show"].replace("f2F&", ""), {"f8F"})]
        self.assertEqual(hidden, ["x3b.02", "14a.03", "p18"])


if __name__ == "__main__":
    unittest.main()

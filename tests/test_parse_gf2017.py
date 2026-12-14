# -*- coding: utf-8 -*-
"""GF-2017-0201 合同语料解析产物测试（读 data/parsed/GF-2017-0201.clauses.jsonl）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JSONL = ROOT / "data" / "parsed" / "GF-2017-0201.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GF-2017-0201.parse_report.json"


class TestParseGF2017(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [json.loads(l) for l in JSONL.read_text(encoding="utf-8").splitlines() if l.strip()]
        cls.by_id = {c["chunk_id"]: c for c in cls.rows}
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_counts(self):
        parts = {}
        for c in self.rows:
            parts[c["part"]] = parts.get(c["part"], 0) + 1
        self.assertEqual(parts.get("合同协议书"), 13)
        self.assertEqual(parts.get("通用合同条款"), 286)
        self.assertEqual(parts.get("专用合同条款"), 115)
        self.assertEqual(parts.get("说明"), 1)
        self.assertEqual(len(self.rows), 415)

    def test_unique_chunk_ids_and_no_dupe_clause_no(self):
        self.assertEqual(len(self.by_id), len(self.rows))
        self.assertEqual(self.report["duplicate_general"], [])
        self.assertEqual(self.report["duplicate_special"], [])

    def test_no_field_artifacts(self):
        for c in self.rows:
            self.assertNotIn("HYPERLINK", c["text"], c["chunk_id"])
            self.assertNotIn("PAGEREF", c["text"], c["chunk_id"])
            self.assertTrue(len(c["text"]) >= 2, c["chunk_id"])

    def test_leaf_only(self):
        for part in ("通用合同条款", "专用合同条款"):
            nos = [c["clause_no"] for c in self.rows if c["part"] == part]
            prefix = set()
            for n in nos:
                bits = n.split(".")
                for k in range(1, len(bits)):
                    prefix.add(".".join(bits[:k]))
            overlap = set(nos) & prefix
            self.assertEqual(overlap, set(), part)

    def test_priority_clause_1_5(self):
        g = self.by_id["GF-2017-0201#通用#1.5"]
        self.assertIn("（4）专用合同条款及其附件", g["text"])
        self.assertIn("（5）通用合同条款", g["text"])
        self.assertLess(g["text"].index("（4）专用合同条款及其附件"),
                        g["text"].index("（5）通用合同条款"))
        self.assertEqual(g["paired_special"], "GF-2017-0201#专用#1.5")

    def test_pairing_consistency(self):
        # 所有专用条款都能找到对应通用条款（叶子或分节）
        for c in self.rows:
            if c["part"] == "专用合同条款":
                self.assertTrue(c.get("paired_general") or c.get("paired_general_section"),
                                c["chunk_id"])
        self.assertEqual(self.report["special_unpaired"], [])
        # 15.2 在通用是分节（有 15.2.1–15.2.4 子条），专用 15.2 挂到该分节
        s = self.by_id["GF-2017-0201#专用#15.2"]
        self.assertEqual(s["paired_general_section"], "GF-2017-0201#通用#15.2")
        self.assertEqual(s["paired_general_children"],
                         ["15.2.1", "15.2.2", "15.2.3", "15.2.4"])

    def test_agreement_13_items(self):
        agr = [c for c in self.rows if c["part"] == "合同协议书"]
        self.assertEqual([c["clause_no"] for c in agr],
                         list("一二三四五六七八九十") + ["十一", "十二", "十三"])

    def test_note_mentions_numbering_rule(self):
        note = self.by_id["GF-2017-0201#说明"]
        self.assertIn("专用合同条款的编号应与相应的通用合同条款的编号一致", note["text"])
        self.assertTrue(note["is_front_matter"])

    def test_general_core_clauses_exist(self):
        for cid in ("GF-2017-0201#通用#1.1.1.1", "GF-2017-0201#通用#6.1.1",
                    "GF-2017-0201#通用#15.2.1", "GF-2017-0201#通用#16.2.2"):
            self.assertIn(cid, self.by_id, cid)

    def test_top_level_1_to_20(self):
        self.assertEqual(self.report["general_top_level"],
                         [str(i) for i in range(1, 21)])
        # 专用条款没有第 19 章（索赔）——示范文本原文如此
        self.assertEqual(self.report["special_missing_top_level"], ["19"])
        self.assertEqual(self.report["special_top_level"],
                         [str(i) for i in range(1, 21) if i != 19])


if __name__ == "__main__":
    unittest.main()

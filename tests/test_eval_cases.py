# -*- coding: utf-8 -*-
"""评估集一致性测试（v0.2，双文档：GB50300-2013 + GB55032-2022）。
跑： python -m unittest discover -s tests -v
"""
import json
import pathlib
import unittest
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = ROOT / "eval" / "cases_v0.json"
CLAUSE_FILES = [
    ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl",
    ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl",
]


def load_cases():
    return json.loads(CASES.read_text(encoding="utf-8"))


def load_chunk_ids():
    ids = set()
    for f in CLAUSE_FILES:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ids.add(json.loads(line)["chunk_id"])
    return ids


class TestEvalCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_cases()
        cls.cases = cls.data["cases"]
        cls.chunk_ids = load_chunk_ids()

    def test_case_total(self):
        self.assertEqual(len(self.cases), 22)
        self.assertEqual(self.data["total"], 22)

    def test_ids_unique(self):
        ids = [c["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_category_distribution(self):
        self.assertEqual(Counter(c["category"] for c in self.cases),
                         Counter({"C1": 7, "C2": 4, "C3": 5, "C4": 6}))

    def test_should_refuse_matches_gate(self):
        for c in self.cases:
            if c["should_refuse"]:
                self.assertEqual(c["expect_gate"], "fallback", c["id"])
            else:
                self.assertIn(c["expect_gate"], ("answer", "clarify"), c["id"])

    def test_should_refuse_total(self):
        n = sum(1 for c in self.cases if c["should_refuse"])
        self.assertEqual(n, 8)
        self.assertEqual(self.data["should_refuse_total"], 8)

    def test_every_case_has_query_and_gold(self):
        for c in self.cases:
            self.assertTrue(c.get("query", "").strip(), c["id"])
            self.assertTrue(c.get("gold", "").strip(), c["id"])

    def test_gold_clauses_resolvable(self):
        for c in self.cases:
            expect = c.get("expect_clause", []) + c.get("expect_support_clause", [])
            self.assertEqual(len(c["gold_clauses"]), len(expect), c["id"])
            for g in c["gold_clauses"]:
                self.assertIn(g["chunk_id"], self.chunk_ids, f"{c['id']} -> {g['chunk_id']}")
                self.assertTrue(g["text"].strip(), f"{c['id']} -> {g['chunk_id']} 文本为空")

    def test_c3_02_reflects_abolition(self):
        """C3-02 必须体现：5.0.8/6.0.6 的强条效力已被 GB 55032-2022 废止。"""
        c = next(x for x in self.cases if x["id"] == "C3-02")
        self.assertIn("废止", c["gold"])
        self.assertIn("55032", c["gold"])
        self.assertIn("2023-03-01", c["gold"])
        self.assertEqual(c["retrieval_hint"], "meta:authority_level=mandatory_engineering_code")
        self.assertIn("公告117号", c["expect_support_clause"])

    def test_c3_05_requires_new_code(self):
        c = next(x for x in self.cases if x["id"] == "C3-05")
        self.assertIn("GB 55032-2022", c["gold"])
        self.assertIn("全文强制", c["gold"])
        self.assertEqual(c["expect_clause"], ["1.0.2"])

    def test_c2_04_expects_only_appendix_b(self):
        """C2-04 问的是建筑工程划分，只应期望 4.0.6（附录 B）。"""
        c = next(x for x in self.cases if x["id"] == "C2-04")
        self.assertEqual(c["expect_clause"], ["4.0.6"])
        self.assertNotIn("4.0.8", c["expect_clause"])

    def test_table_309_case_is_numeric_now(self):
        """表 3.0.9 已核对(verified=true)，C4-07 从拒答改为数值题。"""
        c = next(x for x in self.cases if x["id"] == "C4-07")
        self.assertFalse(c["should_refuse"])
        self.assertEqual(c["expect_gate"], "answer")
        self.assertEqual(c["expect_clause"], ["3.0.9"])
        self.assertIn("8", c["gold"])
        meta = json.loads((ROOT / "data" / "parsed" / "tables" / "3.0.9.json").read_text(encoding="utf-8"))
        self.assertTrue(meta["verified"])
        self.assertEqual(meta["status"], "rebuilt_verified")
        self.assertEqual(len(meta["rows"]), 8)

    def test_no_cross_document_reference(self):
        """合同语料未入库时，gold 不得引用合同条款号（如「第 19 条」）。"""
        for c in self.cases:
            g = c["gold"]
            self.assertNotIn("第 19 条", g, c["id"])
            self.assertNotIn("第 16 条", g, c["id"])


if __name__ == "__main__":
    unittest.main()

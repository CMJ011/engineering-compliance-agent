# -*- coding: utf-8 -*-
"""评估集一致性测试：题面、期望、门控、gold 必须自洽。
跑： python -m unittest discover -s tests -v
"""
import json
import pathlib
import unittest
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = ROOT / "eval" / "cases_v0.json"
CLAUSES = ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl"


def load_cases():
    return json.loads(CASES.read_text(encoding="utf-8"))


def load_clause_nos():
    nos = set()
    for line in CLAUSES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            nos.add(json.loads(line)["clause_no"])
    return nos


class TestEvalCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_cases()
        cls.cases = cls.data["cases"]
        cls.clause_nos = load_clause_nos()

    def test_case_total(self):
        self.assertEqual(len(self.cases), 21)
        self.assertEqual(self.data["total"], 21)

    def test_ids_unique(self):
        ids = [c["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_category_distribution(self):
        self.assertEqual(Counter(c["category"] for c in self.cases),
                         Counter({"C1": 6, "C2": 4, "C3": 4, "C4": 7}))

    def test_should_refuse_matches_gate(self):
        for c in self.cases:
            if c["should_refuse"]:
                self.assertEqual(c["expect_gate"], "fallback", c["id"])
            else:
                self.assertIn(c["expect_gate"], ("answer", "clarify"), c["id"])

    def test_should_refuse_total(self):
        n = sum(1 for c in self.cases if c["should_refuse"])
        self.assertEqual(n, 9)
        self.assertEqual(self.data["should_refuse_total"], 9)

    def test_every_case_has_query_and_gold(self):
        for c in self.cases:
            self.assertTrue(c.get("query", "").strip(), c["id"])
            self.assertTrue(c.get("gold", "").strip(), c["id"])

    def test_expect_clause_exists_in_corpus(self):
        for c in self.cases:
            for no in c.get("expect_clause", []):
                self.assertIn(no, self.clause_nos, f"{c['id']} -> {no}")

    def test_gold_clauses_match_expect(self):
        for c in self.cases:
            expect = c.get("expect_clause", []) + c.get("expect_support_clause", [])
            self.assertEqual([g["clause_no"] for g in c["gold_clauses"]], expect, c["id"])
            for g in c["gold_clauses"]:
                self.assertTrue(g["text"].strip(), f"{c['id']} gold_clause 文本为空")

    def test_mandatory_query_has_meta_route(self):
        """『哪些是强制性条文』必须标元数据路由，否则 BM25 必漏。"""
        c = next(x for x in self.cases if x["id"] == "C3-02")
        self.assertEqual(c.get("retrieval_hint"), "meta:clause_type=mandatory")
        self.assertIn("公告193号", c.get("expect_support_clause", []))

    def test_c2_04_expects_only_appendix_b(self):
        """C2-04 问的是建筑工程划分，只应期望 4.0.6（附录 B）。"""
        c = next(x for x in self.cases if x["id"] == "C2-04")
        self.assertEqual(c["expect_clause"], ["4.0.6"])
        self.assertNotIn("4.0.8", c["expect_clause"])

    def test_table_309_case_exists(self):
        ids = {c["id"] for c in self.cases}
        self.assertIn("C4-07", ids)
        c = next(x for x in self.cases if x["id"] == "C4-07")
        self.assertTrue(c["should_refuse"])
        self.assertEqual(c["expect_gate"], "fallback")

    def test_no_cross_document_reference(self):
        """合同语料未入库时，gold 不得引用合同条款号（如「第 19 条」）。"""
        for c in self.cases:
            g = c["gold"]
            self.assertNotIn("第 19 条", g, c["id"])
            self.assertNotIn("第 16 条", g, c["id"])


if __name__ == "__main__":
    unittest.main()

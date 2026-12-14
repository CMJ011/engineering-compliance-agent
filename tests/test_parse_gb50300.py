# -*- coding: utf-8 -*-
"""解析器的不变量测试：52 条正文、无缺号、强制条文正确、字段完整。

跑： python -m unittest discover -s tests -v
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLAUSES = ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GB50300-2013.parse_report.json"

REQUIRED_FIELDS = {
    "chunk_id", "doc_id", "doc_version", "doc_title", "hierarchy",
    "clause_no", "clause_type", "is_appendix", "is_explanation", "source", "text",
}


def load():
    return [json.loads(l) for l in CLAUSES.read_text(encoding="utf-8").splitlines() if l.strip()]


class TestParseGB50300(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = load()
        cls.body = [c for c in cls.all if not c["is_explanation"] and not c["is_appendix"]]
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_body_clause_count(self):
        self.assertEqual(len(self.body), 52)

    def test_chapter_distribution(self):
        self.assertEqual(self.report["body_by_chapter"], {
            "第1章 总则": 3,
            "第2章 术语": 17,
            "第3章 基本规定": 10,
            "第4章 建筑工程质量验收的划分": 8,
            "第5章 建筑工程质量验收": 8,
            "第6章 建筑工程质量验收的程序和组织": 6,
        })

    def test_no_missing_clause_numbers(self):
        self.assertEqual(self.report["gaps"], {})

    def test_mandatory_clauses(self):
        self.assertEqual(self.report["mandatory"], ["5.0.8", "6.0.6"])
        self.assertEqual({c["clause_no"] for c in self.body if c["clause_type"] == "mandatory"},
                         {"5.0.8", "6.0.6"})

    def test_no_explanation_marked_mandatory(self):
        for c in self.all:
            if c["is_explanation"]:
                self.assertEqual(c["clause_type"], "recommended", c["clause_no"])

    def test_chunk_ids_unique(self):
        ids = [c["chunk_id"] for c in self.all]
        self.assertEqual(len(ids), len(set(ids)))

    def test_required_fields_present(self):
        for c in self.all:
            self.assertTrue(REQUIRED_FIELDS.issubset(c.keys()), c.get("chunk_id"))

    def test_text_non_empty(self):
        for c in self.all:
            self.assertGreaterEqual(len(c["text"]), 10, c["chunk_id"])

    def test_body_text_not_contaminated_by_explanation(self):
        # 条文说明里才有「本条是编制统一标准」这类句式
        for c in self.body:
            self.assertNotIn("本条是", c["text"], c["clause_no"])

    def test_appendix_clauses(self):
        self.assertEqual({c["clause_no"] for c in self.all if c["is_appendix"]},
                         {"D.0.1", "D.0.2", "H.0.1", "H.0.2"})


if __name__ == "__main__":
    unittest.main()

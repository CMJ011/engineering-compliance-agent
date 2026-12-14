# -*- coding: utf-8 -*-
"""GB 55032-2022 解析不变量测试。
跑： python -m unittest discover -s tests -v
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLAUSES = ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GB55032-2022.parse_report.json"


def load():
    return [json.loads(l) for l in CLAUSES.read_text(encoding="utf-8").splitlines() if l.strip()]


class TestParseGB55032(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = load()
        cls.body = [c for c in cls.all if not c.get("is_front_matter")]
        cls.rt = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_body_clause_count(self):
        self.assertEqual(len(self.body), 68)
        self.assertEqual(self.rt["body_clause_total"], 68)

    def test_chapter_distribution(self):
        self.assertEqual(self.rt["body_by_chapter"], {
            "第1章 总则": 3,
            "第2章 基本规定": 11,
            "第3章 施工过程质量控制": 29,
            "第4章 施工质量验收": 17,
            "第5章 质量保修与维护": 5,
            "附录A 建筑工程的分部工程、分项工程划分": 1,
            "附录B 室外工程的划分": 1,
            "附录C 市政工程的单位工程、分部工程、分项工程划分": 1,
        })

    def test_clause_numbers_continuous(self):
        got = {c["clause_no"] for c in self.body}
        expected = set()
        for a, n in [(1, 3), (2, 11), (5, 5)]:
            expected |= {f"{a}.0.{i}" for i in range(1, n + 1)}
        for a, b, n in [(3, 1, 7), (3, 2, 4), (3, 3, 13), (3, 4, 5),
                        (4, 1, 5), (4, 2, 8), (4, 3, 4)]:
            expected |= {f"{a}.{b}.{i}" for i in range(1, n + 1)}
        expected |= {"A.0.1", "B.0.1", "C.0.1"}
        self.assertEqual(got, expected)

    def test_all_clauses_are_mandatory(self):
        """GB 55032 是全文强制性工程建设规范：每条 clause_type == mandatory。"""
        for c in self.body:
            self.assertEqual(c["clause_type"], "mandatory", c["chunk_id"])

    def test_lifecycle_metadata(self):
        for c in self.body:
            self.assertEqual(c["authority_level"], "mandatory_engineering_code", c["chunk_id"])
            self.assertEqual(c["status"], "in_force", c["chunk_id"])
            self.assertEqual(c["effective_from"], "2023-03-01", c["chunk_id"])
            self.assertIsNone(c["effective_to"], c["chunk_id"])

    def test_announcement_117_chunk(self):
        fm = [c for c in self.all if c.get("is_front_matter")]
        self.assertEqual(len(fm), 1)
        t = fm[0]["text"]
        self.assertIn("全部条文必须严格执行", t)
        self.assertIn("GB 50300-2013 第 5.0.8、6.0.6 条", t)
        self.assertIn("2023 年 3 月 1 日", t)
        self.assertEqual(fm[0]["clause_no"], "公告117号")

    def test_expected_clause_texts(self):
        d = {c["clause_no"]: c["text"] for c in self.body}
        self.assertIn("必须执行本规范", d["1.0.2"])
        self.assertIn("分部工程", d["4.1.1"])
        self.assertIn("永久性标牌", d["4.1.3"])

    def test_chunk_ids_unique(self):
        ids = [c["chunk_id"] for c in self.all]
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_explanation_or_guessed_clauses(self):
        for c in self.all:
            self.assertFalse(c.get("is_explanation", False))
            self.assertGreaterEqual(len(c["text"]), 10, c["chunk_id"])


if __name__ == "__main__":
    unittest.main()

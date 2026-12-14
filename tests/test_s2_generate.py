# -*- coding: utf-8 -*-
"""S-2：结构化输出 schema + 引用三校验 + 管线端到端测试。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.schema import (validate_output, verify_citations,  # noqa: E402
                                 check_value_fabricated)
from src.generate.pipeline import Pipeline, evidence_text  # noqa: E402
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402

GOOD = {
    "trace_id": "abc",
    "intent": "I1",
    "gate": "answer",
    "answer": "依据…",
    "clauses": [{"chunk_id": "GB50300-2013#6.0.1", "clause_no": "6.0.1",
                 "doc": "GB50300-2013", "text": "检验批应由专业监理工程师组织施工单位项目专业质量检查员、专业工长等进行验收。"}],
    "citations": ["GB50300-2013#6.0.1"],
    "determinacy": "原文直引",
    "confidence": "high",
}
FALLBACK = {"trace_id": "abc", "intent": "I6", "gate": "fallback", "answer": "超出边界",
            "clauses": [], "citations": [], "determinacy": "无依据", "confidence": "low"}
CORPUS = {GOOD["citations"][0]: {"text": "检验批应由专业监理工程师组织施工单位项目专业质量检查员、专业工长等进行验收。"}}


class TestSchemaAndVerify(unittest.TestCase):
    def test_valid_answer_passes(self):
        self.assertEqual(validate_output(GOOD), [])

    def test_valid_fallback_passes(self):
        self.assertEqual(validate_output(FALLBACK), [])

    def test_missing_field_detected(self):
        bad = dict(GOOD); bad.pop("citations")
        errs = validate_output(bad)
        self.assertIn("missing_field:citations", errs)

    def test_answer_without_citations_invalid(self):
        bad = dict(GOOD); bad["citations"] = []
        self.assertIn("answer_without_citations", validate_output(bad))

    def test_fallback_with_clauses_invalid(self):
        bad = dict(FALLBACK); bad["clauses"] = GOOD["clauses"]
        self.assertIn("fallback_with_clauses", validate_output(bad))

    def test_cite_oob_detected(self):
        errs = verify_citations(GOOD, set(), CORPUS)
        self.assertIn(("cite_oob", GOOD["citations"][0]), errs)

    def test_cite_not_exist_detected(self):
        bad = dict(GOOD); bad["citations"] = ["GB99999-2020#1.0.1"]
        errs = verify_citations(bad, {"GB99999-2020#1.0.1"}, CORPUS)
        self.assertIn(("cite_not_exist", "GB99999-2020#1.0.1"), errs)

    def test_unsupported_detected(self):
        bad = dict(GOOD)
        bad["clauses"] = [dict(GOOD["clauses"][0], text="完全无关的捏造文本")]
        errs = verify_citations(bad, {"GB50300-2013#6.0.1"}, CORPUS)
        self.assertIn(("unsupported", "GB50300-2013#6.0.1"), errs)

    def test_cite_ok_when_in_retrieved(self):
        self.assertEqual(verify_citations(GOOD, {"GB50300-2013#6.0.1"}, CORPUS), [])


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Pipeline()

    def test_answer_case(self):
        out, se, ce = self.p.check("检验批质量验收合格应符合哪些规定")
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIn(out["citations"][0], out["retrieved_cids"])

    def test_out_of_scope_refuses(self):
        out, se, ce = self.p.check("这栋楼的造价大概多少")
        self.assertEqual(out["gate"], "fallback")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])

    def test_version_question_refuses(self):
        out, _, _ = self.p.check("GB 50300-2001 里检验批划分是怎么规定的")
        self.assertEqual(out["gate"], "fallback")

    def test_mandatory_question_uses_dual_route(self):
        out, se, ce = self.p.check("GB 50300-2013 里哪些条文是强制性条文，现在还适用吗")
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        # 双路：GB55032 的现行条文 + GB50300 的历史强条都在召回集合里
        self.assertTrue(any("GB55032" in c for c in out["retrieved_cids"]))
        self.assertIn("GB50300-2013#5.0.8", out["retrieved_cids"])

    def test_fallback_has_no_citations(self):
        out, _, _ = self.p.check("帮我写一份整改通知")
        self.assertEqual(out["citations"], [])
        self.assertEqual(out["clauses"], [])


class TestS2V04(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Pipeline()
        cls.cases = json.loads((ROOT / "eval" / "cases_v0.json").read_text(encoding="utf-8"))["cases"]

    def test_coverage_gate_blocks_low_coverage(self):
        """B-15：C4-03 类问题 top1 分数够但覆盖度低 → 必须 fallback。"""
        out, _, _ = self.p.check("混凝土强度等级怎么评定")
        self.assertEqual(out["gate"], "fallback")
        # 非 C4-03 但覆盖度低也应拒答
        out2, _, _ = self.p.check("钢筋保护层厚度允许偏差是多少")
        self.assertEqual(out2["gate"], "fallback")

    def test_announcements_in_support_not_in_bm25(self):
        sup = {c["chunk_id"] for c in load_support_corpus("platform")}
        idx = {c["chunk_id"] for c in load_corpus("platform")}
        self.assertIn("GB50300-2013#公告193号", sup)
        self.assertIn("GB55032-2022#公告117号", sup)
        self.assertNotIn("GB50300-2013#公告193号", idx)
        self.assertNotIn("GB55032-2022#公告117号", idx)

    def test_c3_02_multi_clause_cites_old_new_and_announcements(self):
        """B-16：C3-02 必须同时引用 5.0.8/6.0.6、公告 193/117 与现行 GB 55032。"""
        out, se, ce = self.p.check("GB 50300-2013 里哪些条文是强制性条文，现在还适用吗")
        self.assertEqual(out["gate"], "answer")
        cited = set(out["citations"])
        for need in ("GB50300-2013#5.0.8", "GB50300-2013#6.0.6",
                     "GB50300-2013#公告193号", "GB55032-2022#公告117号"):
            self.assertIn(need, cited)
        self.assertTrue(any(c.startswith("GB55032-2022#") for c in cited))
        self.assertEqual(se, [])
        self.assertEqual(ce, [])

    def test_multi_clause_c2_01(self):
        out, _, _ = self.p.check("单位工程竣工验收由谁组织，哪些单位参加")
        got = {c["clause_no"] for c in out["clauses"]}
        self.assertTrue({"6.0.5", "6.0.6"} <= got)

    def test_value_fabricated_detected(self):
        out = {
            "answer": "依据 5.0.8 条：抽查比例不得低于 95%，且不小于 3 处。",
            "clauses": [{"chunk_id": "GB50300-2013#5.0.8", "clause_no": "5.0.8",
                         "doc": "GB50300-2013", "text": "经返修或加固处理仍不能满足安全或重要使用要求的分部工程及单位工程，严禁验收。"}],
            "citations": ["GB50300-2013#5.0.8"],
        }
        bad = check_value_fabricated(out, {"GB50300-2013#5.0.8": {"doc_id": "GB50300", "doc_version": "2013"}})
        self.assertIn("95", bad)

    def test_value_fabricated_ok_on_template_answers(self):
        for c in self.cases:
            out, _, _ = self.p.check(c["query"])
            bad = check_value_fabricated(out, self.p.by_cid, self.p.tables_text, c["query"])
            self.assertEqual(bad, [], c["id"])

    def test_gate_22_of_22(self):
        ok = sum(1 for c in self.cases if self.p.check(c["query"])[0]["gate"] == c["expect_gate"])
        self.assertEqual(ok, 22)

    def test_l1_all_pass(self):
        for c in self.cases:
            out, se, ce = self.p.check(c["query"])
            codes = {x[0] for x in ce}
            self.assertEqual(se, [], c["id"])
            self.assertEqual(codes - {"value_fabricated"}, set(), c["id"])
            self.assertEqual(out["gate"] == c["expect_gate"], True, c["id"])
            if c.get("should_refuse"):
                self.assertEqual(out["clauses"], [], c["id"])
            else:
                exp = set(c.get("expect_clause", []))
                self.assertTrue(exp.issubset(set(out["retrieved_clauses"])), c["id"])
                self.assertTrue({x["clause_no"] for x in out["clauses"]} & exp, c["id"])


if __name__ == "__main__":
    unittest.main()


class TestS2V05(unittest.TestCase):
    """v0.5：语义要点（C1-07 查表数值 / C3-02 废止结论）。"""

    @classmethod
    def setUpClass(cls):
        cls.p = Pipeline()
        cls.cases = {c["id"]: c for c in json.loads(
            (ROOT / "eval" / "cases_v0.json").read_text(encoding="utf-8"))["cases"]}

    def test_c1_07_table_answer(self):
        out, se, ce = self.p.check(self.cases["C1-07"]["query"])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        a = out["answer"]
        self.assertIn("表 3.0.9", a)
        self.assertIn("91~150", a)
        self.assertIn("最小抽样数量为 8", a)

    def test_c3_02_abolish_conclusion(self):
        out, se, ce = self.p.check(self.cases["C3-02"]["query"])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        a = out["answer"]
        self.assertIn("已废止", a)
        self.assertIn("2023-03-01", a)
        self.assertIn("GB55032-2022", a)
        self.assertIn("同时废止", a)
        self.assertIn("5.0.8、6.0.6", a)

    def test_required_facts_all_pass(self):
        # 口径：主回答 + 完整依据（clauses 原文）；短回答只引 1~2 主依据，事实仍在 clauses/citations/answer_full
        for cid, c in self.cases.items():
            for f in c.get("required_facts", []):
                out, _, _ = self.p.check(c["query"])
                self.assertIn(f, evidence_text(out), cid)

    def test_table_fact_not_invented_for_out_of_range(self):
        out, _, _ = self.p.check("检验批容量是 9999 时，最小抽样数量是多少")
        self.assertNotIn("按已核对表 3.0.9", out["answer"])


class TestS2V06(unittest.TestCase):
    """v0.6：required_facts 全量 + conclusion 只在 dual 路由出现。"""

    @classmethod
    def setUpClass(cls):
        cls.p = Pipeline()
        cls.cases = {c["id"]: c for c in json.loads(
            (ROOT / "eval" / "cases_v0.json").read_text(encoding="utf-8"))["cases"]}

    def test_all_answer_cases_have_required_facts(self):
        for cid, c in self.cases.items():
            if c["expect_gate"] == "answer":
                self.assertTrue(c.get("required_facts"), cid)

    def test_conclusion_only_on_mandatory_question(self):
        out, _, _ = self.p.check(self.cases["C2-01"]["query"])
        self.assertNotIn("已废止该强制性", out["answer"])
        out, _, _ = self.p.check(self.cases["C3-02"]["query"])
        self.assertIn("已废止该强制性", out["answer"])

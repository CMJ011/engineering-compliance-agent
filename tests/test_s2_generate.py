# -*- coding: utf-8 -*-
"""S-2：结构化输出 schema + 引用三校验 + 管线端到端测试。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.schema import validate_output, verify_citations  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()

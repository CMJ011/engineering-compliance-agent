# -*- coding: utf-8 -*-
"""S-3.1：合同语料进检索（538 索引）+ source_type 域隔离 + C5 规则裁决。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adjudicate.rules import adjudicate, verify_priority_order  # noqa: E402
from src.generate.pipeline import Pipeline, domain  # noqa: E402
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402


class TestContractIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = load_corpus("platform")
        cls.support = load_support_corpus("platform")
        cls.by_cid = {c["chunk_id"]: c for c in cls.support}
        cls.p = Pipeline()
        cls.cases = json.loads(
            (ROOT / "eval" / "cases_v0.json").read_text(encoding="utf-8"))["cases"]

    def test_index_size_538(self):
        self.assertEqual(len(self.docs), 538)
        contract = [d for d in self.docs if d.get("source_type") == "contract_template"]
        self.assertEqual(len(contract), 414)
        # 说明 chunk 不进索引
        self.assertNotIn("GF-2017-0201#说明", {d["chunk_id"] for d in self.docs})
        self.assertIn("GF-2017-0201#说明", self.by_cid)

    def test_contract_metadata(self):
        spec = self.by_cid["GF-2017-0201#专用#15.2"]
        self.assertEqual(spec["binding_status"], "template")
        self.assertIs(spec["not_automatically_binding"], True)
        self.assertIs(spec.get("blank_template"), True)
        gen = self.by_cid["GF-2017-0201#通用#1.5"]
        self.assertEqual(gen["source_type"], "contract_template")
        self.assertEqual(gen["binding_status"], "template")

    def test_domain_routing(self):
        self.assertEqual(domain("通用合同条款 1.5 合同文件的优先顺序是什么"), "contract")
        self.assertEqual(domain("检验批质量验收合格应符合哪些规定"), "standard")

    def test_standard_questions_not_polluted(self):
        for c in self.cases:
            out, _, _ = self.p.check(c["query"])
            bad = [x for x in out["retrieved_cids"] if x.startswith("GF-2017-0201")]
            self.assertEqual(bad, [], c["id"])

    def test_contract_question_answered_from_contract(self):
        out, se, ce = self.p.check("通用合同条款 1.5 合同文件的优先顺序是什么")
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["domain"], "contract")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertTrue(all(x.startswith("GF-2017-0201") for x in out["citations"]))
        self.assertIn("GF-2017-0201#通用#1.5", out["citations"])
        self.assertIn("（4）专用合同条款及其附件", out["answer"])


class TestC5Adjudication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "eval" / "c5_cases.json").read_text(encoding="utf-8"))
        cls.cases = cls.data["cases"]

    def test_priority_order_matches_gf_15(self):
        self.assertTrue(verify_priority_order())

    def test_10_cases(self):
        self.assertEqual(len(self.cases), 10)

    def test_expected_equals_actual(self):
        for c in self.cases:
            r = adjudicate(c)
            exp = c["expected"]
            got_ref = r["winner"]["ref"] if r["winner"] else None
            self.assertEqual(r["status"], exp["status"], c["id"])
            self.assertEqual(got_ref, exp["winner_ref"], c["id"])
            self.assertEqual(r["rule"], exp["rule"], c["id"])

    def test_trace_has_basis_and_citation(self):
        for c in self.cases:
            r = adjudicate(c)
            self.assertTrue(r["trace"], c["id"])
            self.assertEqual(r["trace"][-1]["rule"], "final")
            if r["status"] == "decided":
                self.assertEqual(r["citations"], [r["winner"]["ref"]])
                self.assertTrue(r["winner"]["text"])
                self.assertTrue(r["basis"]["reference"])

    def test_pending_case_has_no_winner(self):
        c = [x for x in self.cases if x["id"] == "C5-10"][0]
        r = adjudicate(c)
        self.assertEqual(r["status"], "pending_v2")
        self.assertIsNone(r["winner"])
        self.assertEqual(r["citations"], [])

    def test_project_docs_marked_synthetic(self):
        for c in self.cases:
            for cand in c["candidates"]:
                if cand["ref"].startswith("SYNTH-"):
                    self.assertIs(cand["synthetic"], True, cand["ref"])
                else:
                    self.assertIs(cand["synthetic"], False, cand["ref"])

    def test_unknown_doc_type_pends(self):
        c = {"id": "X", "candidates": [
            {"ref": "a", "doc_type": "unknown_type", "authority": "contract_document", "text": "x"},
            {"ref": "b", "doc_type": "unknown_type2", "authority": "contract_document", "text": "y"},
        ]}
        r = adjudicate(c)
        self.assertEqual(r["status"], "pending_v2")


if __name__ == "__main__":
    unittest.main()

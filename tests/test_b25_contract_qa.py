# -*- coding: utf-8 -*-
"""S-3.2：B-25 合同问答评估集回归测试（合同域隔离下 gate / hit@8 / L1 / required_facts）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline, evidence_text  # noqa: E402


class TestB25ContractQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Pipeline(use_llm=False)
        cls.cases = json.loads(
            (ROOT / "eval" / "contract_cases_v0.json").read_text(encoding="utf-8"))["cases"]

    def test_10_cases(self):
        self.assertEqual(len(self.cases), 10)

    def test_all_answered_from_contract_domain(self):
        for c in self.cases:
            out, se, ce = self.p.check(c["query"])
            self.assertEqual(out["gate"], c["expect_gate"], c["id"])
            self.assertEqual(out["domain"], "contract", c["id"])
            self.assertEqual(se, [], c["id"])
            self.assertEqual(ce, [], c["id"])
            self.assertTrue(all(x.startswith("GF-2017-0201") for x in out["citations"]), c["id"])

    def test_hit_at_8_and_top1(self):
        hit8 = top1 = 0
        for c in self.cases:
            out, _, _ = self.p.check(c["query"])
            ret = out.get("retrieved_clauses", [])
            exp = set(c["expect_clause"])
            hit8 += 1 if exp.intersection(ret) else 0
            top1 += 1 if ret and ret[0] in exp else 0
        self.assertEqual(hit8, 10)
        self.assertGreaterEqual(top1, 9)

    def test_required_facts(self):
        for c in self.cases:
            out, _, _ = self.p.check(c["query"])
            for f in c["required_facts"]:
                self.assertIn(f, evidence_text(out), c["id"])

    def test_synthetic_marked(self):
        syn = [c for c in self.cases if c.get("synthetic")]
        self.assertEqual(len(syn), 1)
        self.assertEqual(syn[0]["id"], "B25-10")
        self.assertIn("synthetic", syn[0]["synthetic_context"])
        for c in self.cases:
            if not c.get("synthetic"):
                self.assertFalse(c.get("synthetic_context"))

    def test_l1_form(self):
        for c in self.cases:
            out, se, ce = self.p.check(c["query"])
            codes = [x[0] for x in ce]
            self.assertEqual(se, [], c["id"])
            self.assertNotIn("cite_oob", codes)
            self.assertNotIn("value_fabricated", codes)
            self.assertNotIn("cite_not_exist", codes)
            self.assertTrue(all(cid in self.p.by_cid for cid in out["citations"]), c["id"])


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""短回答（主回答收敛）回归：两库 V2 路径 + 平台 V1 路径 + 主/辅依据拆分 + LLM 约束。"""
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

import os

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import MockLLMClient  # noqa: E402
from src.generate.pipeline import Pipeline, evidence_text  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

T = "t-short-a"
Q_ARCHIVE = "哪些文件必须归档？哪些不用归？"
Q_RECORDS = "合同、招投标、图纸会审、设计变更、洽商记录归到哪里？"
Q_MULTI = "检验批质量验收合格应符合哪些规定"
Q_TABLE = "检验批容量是 100 时，最小抽样数量是多少"


class TestShortAnswer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            delete_tenant(T)
        except Exception:  # noqa: BLE001
            pass
        create_tenant(T)          # 空私有库：仅走平台命中，复现 demo-acme 的 V2 合并路径
        clear_cache()

    @classmethod
    def tearDownClass(cls):
        try:
            delete_tenant(T)
        except Exception:  # noqa: BLE001
            pass
        clear_cache()

    def test_archive_question_short_answer_v2(self):
        out, se, ce = Pipeline(tenant_id=T).check(Q_ARCHIVE)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(len(out["citations"]), 8)
        self.assertEqual(out["primary_citations"], ["GB55032-2022#4.1.5"])
        self.assertEqual(len(out["supporting_citations"]), 7)
        self.assertEqual(set(out["primary_citations"]) | set(out["supporting_citations"]),
                         set(out["citations"]))
        self.assertIn("其余依据见依据栏", out["answer"])
        self.assertNotIn("依据以下条文", out["answer"])
        self.assertLess(len(out["answer"]), 300)
        self.assertLess(len(out["answer"]), len(out["answer_full"]))
        self.assertIn("依据以下条文", out["answer_full"])       # 旧完整拼接保留
        prim_clause = [c for c in out["clauses"] if c["chunk_id"] == "GB55032-2022#4.1.5"][0]
        self.assertIn(prim_clause["text"], out["answer"])
        # 完整依据仍在 clauses / answer_full（不丢证据）
        for c in out["clauses"]:
            self.assertIn(c["text"], out["answer_full"])

    def test_records_question_short_answer_v2(self):
        out, se, ce = Pipeline(tenant_id=T).check(Q_RECORDS)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(len(out["citations"]), 8)
        self.assertEqual(out["primary_citations"],
                         ["GF-2017-0201#通用#1.6.1", "GF-2017-0201#通用#10.2"])
        self.assertEqual(len(out["supporting_citations"]), 6)
        self.assertIn("其余依据见依据栏", out["answer"])
        self.assertLess(len(out["answer"]), 500)
        self.assertLess(len(out["answer"]), len(out["answer_full"]))
        for cid in out["primary_citations"]:
            c = [x for x in out["clauses"] if x["chunk_id"] == cid][0]
            self.assertIn(c["text"], out["answer"])
        self.assertTrue(all(x.startswith("GF-2017-0201") for x in out["citations"]))

    def test_platform_fallback_unchanged(self):
        p = Pipeline()
        for q in (Q_ARCHIVE, Q_RECORDS):
            out, se, ce = p.check(q)
            self.assertEqual(out["gate"], "fallback", q)
            self.assertEqual(se, [])
            self.assertEqual(ce, [])
            self.assertEqual(out["citations"], [])
            self.assertEqual(out["clauses"], [])
            self.assertEqual(out["answer"], "未在知识库中检索到足够依据，无法给出结论。")

    def test_v1_multi_clause_primary_and_supporting(self):
        out, se, ce = Pipeline().check(Q_MULTI)
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(len(out["citations"]), 8)
        self.assertEqual(len(out["primary_citations"]), 2)
        self.assertIn("GB50300-2013#5.0.1", out["primary_citations"])
        self.assertEqual(len(out["supporting_citations"]), 6)
        self.assertIn("其余依据见依据栏", out["answer"])
        self.assertLess(len(out["answer"]), len(out["answer_full"]))
        self.assertIn("主控项目的质量经抽样检验均应合格", out["answer"])
        self.assertIn("依据以下条文", out["answer_full"])

    def test_single_table_clause_keeps_template_conclusion(self):
        out, se, ce = Pipeline().check(Q_TABLE)
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["citations"], ["GB50300-2013#3.0.9"])
        self.assertEqual(out["primary_citations"], ["GB50300-2013#3.0.9"])
        self.assertEqual(out["supporting_citations"], [])
        self.assertIn("按已核对表 3.0.9", out["answer"])
        self.assertIn("最小抽样数量为 8", out["answer"])
        self.assertIn("主依据：", out["answer"])
        self.assertNotIn("其余依据见依据栏", out["answer"])

    def test_primary_selection_deterministic(self):
        p = Pipeline(tenant_id=T)
        a, _, _ = p.check(Q_ARCHIVE)
        b, _, _ = p.check(Q_ARCHIVE)
        self.assertEqual(a["primary_citations"], b["primary_citations"])
        self.assertEqual(a["supporting_citations"], b["supporting_citations"])
        self.assertEqual(a["answer"], b["answer"])

    def test_llm_cannot_use_supporting_clause_in_main_answer(self):
        tpl, _, _ = Pipeline().check(Q_MULTI)
        sup = [c for c in tpl["clauses"]
               if c["chunk_id"] in set(tpl["supporting_citations"])
               and not c["clause_no"].startswith("公告")][0]
        reply = "详见第 %s 条。" % sup["clause_no"]
        out, se, ce = Pipeline(llm=MockLLMClient(reply=reply), use_llm=True).check(Q_MULTI)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "clause_ref_invalid")
        self.assertEqual(out["answer"], tpl["answer"])       # 回退模板短回答
        self.assertEqual(out["primary_citations"], tpl["primary_citations"])

    def test_evidence_text_includes_answer_and_all_clauses(self):
        out, _, _ = Pipeline(tenant_id=T).check(Q_ARCHIVE)
        ev = evidence_text(out)
        self.assertIn(out["answer"], ev)
        for c in out["clauses"]:
            self.assertIn(c["text"], ev)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""V2 P2.6：A 规则 requirement_check + domain 过滤下推（标准/合同域漏召回）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.schema import check_value_fabricated, verify_citations  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.v2.requirement_check import check_requirement, parse_requirement  # noqa: E402
from src.v2.search import clear_cache, search_libraries  # noqa: E402

COND = "检验批容量 91~150 的最小抽样数量"
T_TEN = "t-p26-dom"


def _mand(value, *, chunk_id="SYNTH-P26#4.9.1", clause_no="4.9.1", verified=False):
    """合成强制规范基线（synthetic 测试夹具；不写入平台库文件）。"""
    return {
        "chunk_id": chunk_id, "tenant_id": "platform", "source_type": "standard",
        "authority_level": "mandatory_engineering_code", "binding_status": "mandatory",
        "status": "in_force",
        "verification_status": "verified" if verified else "unverified",
        "jurisdiction": "CN", "doc_id": "GB 55099-2099", "doc_title": "合成强制规范（synthetic 测试夹具）",
        "doc_version": "2099", "version": "2099", "clause_no": clause_no,
        "requirement_key": "inspection_batch_min_sample",
        "strictness": {"direction": "min", "value": value, "unit": "件",
                       "condition": COND, "source": "synthetic"},
        "text": "检验批容量 91~150 时，最小抽样数量不应少于 %s 件。" % value,
    }


class TestDomainPushdown(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def tearDown(self):
        clear_cache()

    def test_platform_standard_domain_not_polluted_by_contract(self):
        q = "检验批 缺陷责任期 保修期 合同 抽样数量"
        r = search_libraries("platform", q, top_k=8, domain="standard")
        self.assertEqual(len(r["platform_hits"]), 8)
        for _, d in r["platform_hits"]:
            self.assertNotIn(d["source_type"], ("contract_template", "client_contract"))
            self.assertTrue(d["source_type"].startswith("standard") or d["source_type"] == "standard")
        self.assertEqual(r["domain"], "standard")

    def test_platform_contract_domain_returns_full_top8(self):
        q = "检验批 缺陷责任期 保修期 合同 抽样数量"
        r = search_libraries("platform", q, top_k=8, domain="contract")
        self.assertEqual(len(r["platform_hits"]), 8)
        for _, d in r["platform_hits"]:
            self.assertEqual(d["source_type"], "contract_template")

    def test_standard_domain_recall_keeps_target_clause(self):
        # 混合词查询：不设域时合同条文会挤占 top8；域下推后 3.0.9 仍在标准域 top8
        q = "检验批容量 91~150 最小抽样数量 合同 缺陷责任期 保修"
        r = search_libraries("platform", q, top_k=8, domain="standard")
        refs = [d["chunk_id"] for _, d in r["platform_hits"]]
        self.assertIn("GB50300-2013#3.0.9", refs)
        self.assertTrue(all(d["source_type"] == "standard" for _, d in r["platform_hits"]))

    def test_tenant_domain_filtered_inside_search(self):
        try:
            delete_tenant(T_TEN)
        except Exception:  # noqa: BLE001
            pass
        paths = create_tenant(T_TEN)
        std = {
            "chunk_id": T_TEN + "#Q#4.2", "tenant_id": T_TEN, "source_type": "client_standard",
            "authority_level": "enterprise_standard", "binding_status": "recommended",
            "status": "in_force", "verification_status": "unverified",
            "jurisdiction": "enterprise:" + T_TEN, "doc_id": "Q/ACME 001", "doc_version": "2026",
            "doc_title": "企业标准（synthetic）", "clause_no": "4.2",
            "text": "检验批容量 91~150 最小抽样数量按企业标准 10 件执行。",
        }
        con = {
            "chunk_id": T_TEN + "#C#4.1", "tenant_id": T_TEN, "source_type": "client_contract",
            "authority_level": "client_document", "binding_status": "client_binding",
            "status": "in_force", "verification_status": "verified",
            "jurisdiction": "project:" + T_TEN, "doc_id": "ACME-HT-2026", "doc_version": "2026",
            "doc_title": "施工合同专用条款（synthetic）", "clause_no": "4.1",
            "text": "缺陷责任期 24 个月；检验批最小抽样数量按合同约定执行。",
        }
        (paths["parsed"] / "mix.clauses.jsonl").write_text(
            json.dumps(std, ensure_ascii=False) + "\n" + json.dumps(con, ensure_ascii=False) + "\n",
            encoding="utf-8")
        clear_cache()
        q = "检验批最小抽样数量 缺陷责任期 合同约定"
        rs = search_libraries(T_TEN, q, top_k=8, domain="standard")
        rc = search_libraries(T_TEN, q, top_k=8, domain="contract")
        self.assertEqual([d["chunk_id"] for _, d in rs["tenant_hits"]], [T_TEN + "#Q#4.2"])
        self.assertEqual([d["chunk_id"] for _, d in rc["tenant_hits"]], [T_TEN + "#C#4.1"])
        # 域下推不改变平台域过滤
        self.assertTrue(all(d["source_type"] == "contract_template" for _, d in rc["platform_hits"]))
        self.assertTrue(all(d["source_type"] == "standard" for _, d in rs["platform_hits"]))
        delete_tenant(T_TEN)
        clear_cache()

    def test_invalid_domain_raises(self):
        with self.assertRaises(ValueError):
            search_libraries("platform", "x", domain="bogus")


class TestRequirementCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = load_support_corpus("platform")
        cls.by_cid = {c["chunk_id"]: c for c in cls.corpus}
        cls.with_floor = cls.corpus + [_mand(6)]

    def _check(self, text, corpus=None, **kw):
        return check_requirement(text, corpus=self.with_floor if corpus is None else corpus, **kw)

    def _codes(self, r):
        return [x["code"] for x in r["reminders"]]

    def test_parse_free_text(self):
        p = parse_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件")
        self.assertTrue(p["ok"])
        self.assertEqual(p["requirement_key"], "inspection_batch_min_sample")
        self.assertEqual(p["strictness"]["direction"], "min")
        self.assertEqual(p["strictness"]["value"], 10)
        self.assertEqual(p["strictness"]["unit"], "件")
        self.assertEqual(p["extract_source"], "rule")

    def test_below_mandatory_floor(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 5 件")
        self.assertIs(r["executable"], False)
        self.assertEqual(r["reason"], "below_mandatory_floor")
        self.assertIn("SYNTH-P26#4.9.1", r["citations"])
        self.assertTrue(any(e["ref"] == "SYNTH-P26#4.9.1" and e["relation"] == "b_stricter"
                            for e in r["minimum_standards"]))
        # 真实平台标注 GB50300#3.0.9 也参与比较（推荐性，8 件更严）
        self.assertIn("GB50300-2013#3.0.9", [e["ref"] for e in r["related_standards"]])

    def test_equal_mandatory_floor(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 6 件")
        self.assertIs(r["executable"], True)
        floors = [e for e in r["minimum_standards"] if e["role"] == "mandatory_floor"]
        self.assertEqual(floors[0]["relation"], "equal")
        # 6 < 推荐性 8 → 低于推荐性标准提醒
        self.assertIn("lower_than_recommended", self._codes(r))

    def test_above_floor_below_recommended(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 7 件")
        self.assertIs(r["executable"], True)
        self.assertIn("lower_than_recommended", self._codes(r))
        self.assertIn("GB50300-2013#3.0.9", r["citations"])

    def test_above_recommended(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 10 件")
        self.assertIs(r["executable"], True)
        self.assertIn("stricter_than_recommended", self._codes(r))
        self.assertIn("GB50300-2013#3.0.9", r["citations"])
        self.assertIn("SYNTH-P26#4.9.1", r["citations"])
        by_cid = {c["chunk_id"]: c for c in self.with_floor}
        self.assertEqual(verify_citations(r, set(r["citations"]), by_cid), [])
        self.assertEqual(check_value_fabricated(r, by_cid, "", r["requirement"]), [])

    def test_no_contract_above_floor(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 6 件")
        self.assertIs(r["executable"], True)
        self.assertIn("未提供合同", r["contract_note"])
        self.assertIn("无法确认", r["contract_note"])
        self.assertNotIn("合同未约定", r["contract_note"])
        self.assertIn("书面确认", r["contract_note"])
        self.assertIn("extra_project_requirement", self._codes(r))

    def test_no_mandatory_baseline(self):
        r = self._check("缺陷责任期不超过 18 个月", corpus=self.corpus)
        self.assertIsNone(r["executable"])
        self.assertEqual(r["reason"], "no_mandatory_baseline")
        refs = [e["ref"] for e in r["related_standards"]]
        self.assertIn("GF-2017-0201#通用#15.2.1", refs)
        self.assertIn("GF-2017-0201#通用#15.2.1", r["citations"])
        self.assertIn("合同", r["contract_note"])
        # 18 个月 < 上限 24 个月（max 方向）→ 要求更严
        e = [x for x in r["related_standards"] if x["ref"] == "GF-2017-0201#通用#15.2.1"][0]
        self.assertEqual(e["relation"], "a_stricter")

    def test_cross_system_incomparable(self):
        r = self._check("检验批容量 91~150 的最小抽样数量不低于 8 个")
        self.assertIsNone(r["executable"])
        self.assertEqual(r["reason"], "incomparable_cross_system")
        self.assertEqual(r["minimum_standards"], [])
        self.assertEqual(r["related_standards"], [])
        self.assertIn("uncomparable_baseline", r["warnings"])

    def test_missing_structure(self):
        r = self._check("检验批质量必须严格把关")
        self.assertIsNone(r["executable"])
        self.assertEqual(r["reason"], "unparsed_requirement")
        r_flat = self._check("检验批验收应严格把关")
        self.assertIsNone(r_flat["executable"])
        self.assertEqual(r_flat["reason"], "missing_structure")
        r2 = self._check({"requirement_key": "inspection_batch_min_sample"})
        self.assertIsNone(r2["executable"])
        self.assertEqual(r2["reason"], "missing_structure")
        r3 = self._check("检验批容量 91~150 的最小抽样数量不低于 8 件")
        self.assertTrue(r3["parsed"]["ok"])

    def test_real_mandatory_annotation_below_and_equal(self):
        # 真实平台强制标注 GB55032-2022#4.2.2（ordinal 1，unverified 但仍是底线）
        req_low = {"requirement_key": "inspection_batch_acceptance",
                   "strictness": {"ordinal": 2, "unit": "ordinal",
                                  "condition": "检验批验收严格度（主控项目全部合格为最严基准）"}}
        r = self._check(req_low, corpus=self.corpus)
        self.assertIs(r["executable"], False)
        self.assertEqual(r["reason"], "below_mandatory_floor")
        self.assertEqual(r["citations"], ["GB55032-2022#4.2.2"])
        self.assertIn("mandatory_floor_unverified", r["warnings"])   # unverified 只警告
        req_eq = {"requirement_key": "inspection_batch_acceptance",
                  "strictness": {"ordinal": 1, "unit": "ordinal",
                                 "condition": "检验批验收严格度（主控项目全部合格为最严基准）"}}
        r2 = self._check(req_eq, corpus=self.corpus)
        self.assertIs(r2["executable"], True)
        self.assertEqual(r2["citations"], ["GB55032-2022#4.2.2"])
        self.assertEqual(verify_citations(r2, set(r2["citations"]), self.by_cid), [])

    def test_multiple_mandatory_all_must_satisfy(self):
        c1 = _mand(6, chunk_id="SYNTH-A#4.9.1", clause_no="4.9.1")
        c2 = _mand(9, chunk_id="SYNTH-B#4.9.2", clause_no="4.9.2")
        corpus = self.corpus + [c1, c2]
        r = check_requirement("检验批容量 91~150 的最小抽样数量不低于 8 件", corpus=corpus)
        self.assertIs(r["executable"], False)
        self.assertEqual(len(r["minimum_standards"]), 2)
        self.assertIn("SYNTH-B#4.9.2", r["citations"])
        r2 = check_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件", corpus=corpus)
        self.assertIs(r2["executable"], True)
        self.assertEqual(len(r2["minimum_standards"]), 2)
        self.assertIn("SYNTH-A#4.9.1", r2["citations"])
        self.assertIn("SYNTH-B#4.9.2", r2["citations"])

    def test_llm_extraction_only_extracts_rule_compares(self):
        calls = []

        def extractor(text):
            calls.append(text)
            return {"requirement_key": "inspection_batch_min_sample",
                    "strictness": {"direction": "min", "value": 10, "unit": "件",
                                   "condition": COND}}

        # 规则能解析 → 不调用 extractor
        r0 = self._check("检验批容量 91~150 的最小抽样数量不低于 10 件", extractor=extractor)
        self.assertEqual(calls, [])
        self.assertEqual(r0["parsed"]["extract_source"], "rule")

        # 规则解析失败（缺方向词）→ 调用 extractor；比较仍由规则完成
        text = "本项目检验批容量 91~150 的最小抽样数量按 10 件控制"
        r = self._check(text, extractor=extractor)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r["parsed"]["extract_source"], "llm")
        self.assertIs(r["executable"], True)
        self.assertIn("stricter_than_recommended", self._codes(r))

        def extractor_low(text):
            return {"requirement_key": "inspection_batch_min_sample",
                    "strictness": {"direction": "min", "value": 5, "unit": "件",
                                   "condition": COND}}

        r2 = self._check(text, extractor=extractor_low)
        self.assertIs(r2["executable"], False)          # 规则判定，不采信 LLM 结论
        self.assertEqual(r2["reason"], "below_mandatory_floor")

    def test_baseline_missing_strictness(self):
        c = _mand(6)
        c = dict(c)
        c["strictness"] = None
        r = check_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件",
                              corpus=self.corpus + [c])
        self.assertIsNone(r["executable"])
        self.assertEqual(r["reason"], "no_mandatory_baseline")
        self.assertTrue(any(u["ref"] == "SYNTH-P26#4.9.1"
                            and u["reason"] == "baseline_missing_strictness"
                            for u in r["uncomparable"]))


if __name__ == "__main__":
    unittest.main()

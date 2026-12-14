# -*- coding: utf-8 -*-
"""V2 P2.7：requirement_check 接入主 Pipeline / 租户语料 / 合同口径 / LLM 仅抽取。"""
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.generate.pipeline as pipeline_mod  # noqa: E402
from src.generate.llm_client import LLMError, MockLLMClient  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402
from src.tenancy.registry import PLATFORM, create_tenant, delete_tenant  # noqa: E402
from src.v2.requirement_check import (check_requirement,  # noqa: E402
                                      is_requirement_check_query)
from src.v2.search import clear_cache  # noqa: E402

ORIG_LOAD = pipeline_mod.load_support_corpus
COND = "检验批容量 91~150 的最小抽样数量"
T_A = "t-p27-a"
T_B = "t-p27-b"

FLOOR = {
    "chunk_id": "SYNTH-P27#4.9.1", "tenant_id": "platform", "source_type": "standard",
    "authority_level": "mandatory_engineering_code", "binding_status": "mandatory",
    "status": "in_force", "verification_status": "unverified", "jurisdiction": "CN",
    "doc_id": "GB 55099-2099", "doc_title": "合成强制规范（synthetic 测试夹具）",
    "doc_version": "2099", "version": "2099", "clause_no": "4.9.1",
    "requirement_key": "inspection_batch_min_sample",
    "strictness": {"direction": "min", "value": 6, "unit": "件", "condition": COND,
                   "source": "synthetic"},
    "text": "检验批容量 91~150 时，最小抽样数量不应少于 6 件。",
}


def _patched_load(tid):
    base = ORIG_LOAD(tid)
    if tid == PLATFORM:
        return base + [FLOOR]
    return base


def _clean_tenants():
    clear_cache()
    for t in (T_A, T_B):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _write_tenant(tid, chunks):
    paths = create_tenant(tid)
    (paths["parsed"] / "sample.clauses.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n", encoding="utf-8")


def _contract_chunk(tid, ref, clause_no, key, strictness, text, doc_id="ACME-HT-2026"):
    return {
        "chunk_id": ref, "tenant_id": tid, "source_type": "client_contract",
        "authority_level": "client_document", "binding_status": "client_binding",
        "status": "in_force", "verification_status": "verified",
        "jurisdiction": "project:" + tid, "doc_id": doc_id, "doc_version": "2026",
        "version": "2026", "doc_title": "施工合同专用条款（synthetic）", "clause_no": clause_no,
        "text": text, "requirement_key": key, "strictness": strictness,
        "client_requirement": True, "is_front_matter": False,
    }


def _std_chunk(tid, ref, key, strictness, text):
    return {
        "chunk_id": ref, "tenant_id": tid, "source_type": "client_standard",
        "authority_level": "enterprise_standard", "binding_status": "recommended",
        "status": "in_force", "verification_status": "unverified",
        "jurisdiction": "enterprise:" + tid, "doc_id": "Q/ACME 001", "doc_version": "2026",
        "version": "2026", "doc_title": "企业标准（synthetic）", "clause_no": "4.2",
        "text": text, "requirement_key": key, "strictness": strictness,
        "client_requirement": False, "is_front_matter": False,
    }


class TestRouting(unittest.TestCase):
    def test_is_requirement_check_query(self):
        self.assertTrue(is_requirement_check_query(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？"))
        self.assertTrue(is_requirement_check_query("缺陷责任期不超过 18 个月，可以吗"))
        # P2.8：定性要求（不依赖数值/单位/关键词）也进入 requirement_check
        self.assertTrue(is_requirement_check_query("甲方要求只验收一般项目可以吗"))
        self.assertTrue(is_requirement_check_query("甲方要求取消主控项目验收可以吗"))
        self.assertTrue(is_requirement_check_query("主控项目不得验收可以吗"))
        self.assertTrue(is_requirement_check_query("甲方要求仅验收一般项目，是否允许"))
        # 既有基线与 P2.5 合并路径问句（非要求结构）不得被劫持
        self.assertFalse(is_requirement_check_query("检验批容量是 100 时，最小抽样数量是多少"))
        self.assertFalse(is_requirement_check_query(
            "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行"))
        self.assertFalse(is_requirement_check_query("缺陷责任期最长不能超过多少个月"))

    def test_platform_pipeline_routes_requirement_check(self):
        p = Pipeline()
        out, se, ce = p.check("缺陷责任期不超过 18 个月，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "clarify")
        self.assertEqual(out["gate_hint"], "requirement_check")
        self.assertIsNone(out["executable"])
        self.assertEqual(out["reason"], "no_mandatory_baseline")
        self.assertIn("未提供合同", out["contract_note"])
        self.assertIn("无法确认", out["contract_note"])
        self.assertNotIn("合同未约定", out["contract_note"])
        rs = out["requirement_check"]["related_standards"]
        gf = [e for e in rs if e["ref"] == "GF-2017-0201#通用#15.2.1"]
        self.assertEqual(len(gf), 1)
        self.assertEqual(gf[0]["role"], "contract_template")     # 示范文本仅参考
        self.assertEqual(gf[0]["side"], "platform")

    def test_platform_normal_path_unchanged(self):
        p = Pipeline()
        out, se, ce = p.check("检验批容量是 100 时，最小抽样数量是多少")
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIn("8", out["answer"])
        self.assertNotEqual(out.get("gate_hint"), "requirement_check")


class TestPipelineWithFloor(unittest.TestCase):
    def setUp(self):
        clear_cache()
        self._p = patch("src.generate.pipeline.load_support_corpus", side_effect=_patched_load)
        self._p.start()
        self.addCleanup(self._p.stop)
        self.addCleanup(clear_cache)

    def test_below_mandatory_floor(self):
        out, se, ce = Pipeline().check(
            "检验批容量 91~150 的最小抽样数量不低于 5 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertIs(out["executable"], False)
        self.assertEqual(out["reason"], "below_mandatory_floor")
        self.assertIn("SYNTH-P27#4.9.1", out["citations"])
        self.assertIn("GB50300-2013#3.0.9", out["citations"])

    def test_above_floor_below_recommended(self):
        out, se, ce = Pipeline().check(
            "检验批容量 91~150 的最小抽样数量不低于 7 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertIs(out["executable"], True)
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("lower_than_recommended", codes)      # 推荐性标准更严
        self.assertIn("extra_project_requirement", codes)
        self.assertIn("未提供合同", out["contract_note"])

    def test_above_recommended(self):
        out, se, ce = Pipeline().check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIs(out["executable"], True)
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("stricter_than_recommended", codes)

    def test_cross_system_clarify(self):
        out, se, ce = Pipeline().check(
            "检验批容量 91~150 的最小抽样数量不低于 8 个，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "clarify")
        self.assertIsNone(out["executable"])
        self.assertEqual(out["reason"], "incomparable_cross_system")

    def test_no_mandatory_baseline_gf_is_reference_only(self):
        out, se, ce = Pipeline().check("缺陷责任期不超过 18 个月，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "clarify")
        self.assertIsNone(out["executable"])
        self.assertEqual(out["reason"], "no_mandatory_baseline")
        self.assertIn("未提供合同", out["contract_note"])
        self.assertIn("无法确认", out["contract_note"])
        self.assertNotIn("合同未约定", out["contract_note"])
        rs = out["requirement_check"]["related_standards"]
        self.assertTrue(all(e["role"] != "contract" for e in rs))   # 示范文本不算用户合同


class TestTenantContractAndIsolation(unittest.TestCase):
    def setUp(self):
        _clean_tenants()
        self._p = patch("src.generate.pipeline.load_support_corpus", side_effect=_patched_load)
        self._p.start()
        self.addCleanup(self._p.stop)
        self.addCleanup(_clean_tenants)
        _write_tenant(T_A, [
            _contract_chunk(
                T_A, T_A + "#C#15.2", "15.2", "defect_liability_period",
                {"direction": "max", "value": 24, "unit": "月",
                 "condition": "缺陷责任期上限", "source": "manual"},
                "缺陷责任期最长不超过 24 个月。"),
            _contract_chunk(
                T_A, T_A + "#C#9.1", "9.1", "inspection_batch_min_sample",
                {"direction": "min", "value": 12, "unit": "件", "condition": COND,
                 "source": "manual"},
                "检验批容量 91~150 时，最小抽样数量按 12 件执行。"),
            _std_chunk(
                T_A, T_A + "#Q#4.2", "inspection_batch_min_sample",
                {"direction": "min", "value": 12, "unit": "件", "condition": COND,
                 "source": "manual"},
                "检验批容量 91~150 时，最小抽样数量按企业标准 12 件执行。"),
        ])
        _write_tenant(T_B, [
            _std_chunk(
                T_B, T_B + "#Q#4.2", "inspection_batch_min_sample",
                {"direction": "min", "value": 9, "unit": "件", "condition": COND,
                 "source": "manual"},
                "检验批容量 91~150 时，最小抽样数量按企业标准 9 件执行。"),
        ])
        clear_cache()

    def test_tenant_contract_is_actual_contract(self):
        p = Pipeline(tenant_id=T_A)
        out, se, ce = p.check("缺陷责任期不超过 18 个月，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIn("合同已约定", out["contract_note"])
        self.assertNotIn("未提供合同", out["contract_note"])
        rs = out["requirement_check"]["related_standards"]
        con = [e for e in rs if e["ref"] == T_A + "#C#15.2"]
        self.assertEqual(len(con), 1)
        self.assertEqual(con[0]["role"], "contract")
        self.assertEqual(con[0]["side"], "tenant")
        self.assertIn(T_A + "#C#15.2", out["requirement_check"]["citations"])
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("stricter_than_contract", codes)   # 18 月 < 合同 24 月（max 更严）

    def test_tenant_contract_stricter_than_requirement(self):
        p = Pipeline(tenant_id=T_A)
        out, se, ce = p.check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertIs(out["executable"], True)          # 高于强制底线 6
        self.assertIn("合同已约定且要求更严", out["contract_note"])
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("lower_than_contract", codes)
        self.assertNotIn("未提供合同", out["contract_note"])
        self.assertIn(T_A + "#C#9.1", out["citations"])
        rs = out["requirement_check"]["related_standards"]
        self.assertTrue(any(e["ref"] == T_A + "#Q#4.2" and e["role"] == "tenant_standard"
                            for e in rs))

    def test_tenant_private_not_leaked_to_platform_or_other_tenant(self):
        q = "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？"
        a_out, se, ce = Pipeline(tenant_id=T_A).check(q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIn(T_A + "#Q#4.2", a_out["citations"])
        self.assertTrue(any(e["side"] == "tenant" for e in
                            a_out["requirement_check"]["related_standards"]))
        # 平台-only 看不到任何租户 chunk
        p_out, se2, ce2 = Pipeline().check(q)
        self.assertEqual(se2, [])
        self.assertEqual(ce2, [])
        self.assertFalse(any("t-p27" in cid for cid in p_out["citations"]))
        self.assertFalse(any(e["side"] == "tenant" for e in
                             p_out["requirement_check"]["related_standards"]))
        self.assertIn("未提供合同", p_out["contract_note"])
        self.assertNotIn("合同未约定", p_out["contract_note"])
        # 另一个租户（T_B）看不到 T_A 的 chunk
        b_out, se3, ce3 = Pipeline(tenant_id=T_B).check(q)
        self.assertEqual(se3, [])
        self.assertEqual(ce3, [])
        self.assertFalse(any(cid.startswith(T_A) for cid in b_out["citations"]))
        self.assertTrue(any(cid.startswith(T_B) for cid in b_out["citations"]))
        # B 企业标准 9 件 < 要求 10 件 → 不被标记为更严，反而更宽
        rs_b = b_out["requirement_check"]["related_standards"]
        b_entry = [e for e in rs_b if e["ref"] == T_B + "#Q#4.2"][0]
        self.assertEqual(b_entry["relation"], "a_stricter")

    def test_check_requirement_isolation_guards(self):
        platform = load_support_corpus(PLATFORM)
        with self.assertRaises(ValueError):
            check_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件",
                              corpus=platform, tenant_corpus=[{"chunk_id": "x", "tenant_id": "other"}],
                              tenant_id=T_A)
        bad_platform = platform + [{
            "chunk_id": "BAD#1", "tenant_id": PLATFORM, "source_type": "client_standard",
            "text": "x"}]
        with self.assertRaises(ValueError):
            check_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件",
                              corpus=bad_platform, tenant_id=PLATFORM)
        with self.assertRaises(ValueError):
            check_requirement("检验批容量 91~150 的最小抽样数量不低于 10 件",
                              corpus=platform, tenant_corpus=platform[:1], tenant_id=PLATFORM)


class TestLLMExtraction(unittest.TestCase):
    def setUp(self):
        clear_cache()
        self._p = patch("src.generate.pipeline.load_support_corpus", side_effect=_patched_load)
        self._p.start()
        self.addCleanup(self._p.stop)
        self.addCleanup(clear_cache)
        self.q = "本项目检验批容量 91~150 的最小抽样数量按 10 件控制，能否执行？"

    def test_llm_extraction_enabled_rules_decide(self):
        reply = json.dumps({
            "requirement_key": "inspection_batch_min_sample", "direction": "min",
            "value": 10, "unit": "件", "condition": COND, "executable": True})
        llm = MockLLMClient(reply=reply)
        out, se, ce = Pipeline(llm=llm, use_llm=True).check(self.q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(len(llm.calls), 1)
        self.assertIs(out["executable"], True)
        ex = out["requirement_check"]["extraction"]
        self.assertTrue(ex["llm_used"])
        self.assertEqual(ex["source"], "llm")
        self.assertEqual(out["requirement_check"]["parsed"]["extract_source"], "llm")
        self.assertIn("stricter_than_recommended",
                      [x["code"] for x in out["standard_reminders"]])

    def test_llm_conclusion_not_trusted_rule_wins(self):
        # LLM 声称 executable=true，但抽取值为 5（低于强制底线 6）→ 规则判 False
        reply = json.dumps({
            "requirement_key": "inspection_batch_min_sample", "direction": "min",
            "value": 5, "unit": "件", "condition": COND, "executable": True, "verdict": "ok"})
        out, se, ce = Pipeline(llm=MockLLMClient(reply=reply), use_llm=True).check(self.q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIs(out["executable"], False)
        self.assertEqual(out["reason"], "below_mandatory_floor")
        self.assertEqual(out["gate"], "answer")

    def test_llm_disabled_by_default_no_call(self):
        llm = MockLLMClient(reply='{"requirement_key":"x"}')
        out, se, ce = Pipeline(llm=llm, use_llm=False).check(self.q)
        self.assertEqual(llm.calls, [])
        self.assertIsNone(out["executable"])
        self.assertEqual(out["gate"], "clarify")
        self.assertFalse(out["requirement_check"]["extraction"]["llm_used"])
        self.assertEqual(out["reason"], "missing_structure")

    def test_llm_error_falls_back_to_rule(self):
        out, se, ce = Pipeline(llm=MockLLMClient(error=LLMError("boom")),
                               use_llm=True).check(self.q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIsNone(out["executable"])
        self.assertEqual(out["gate"], "clarify")
        ex = out["requirement_check"]["extraction"]
        self.assertFalse(ex["llm_used"])
        self.assertEqual(ex["fallback"], "llm_error")
        self.assertEqual(out["llm_fallback"], "llm_error")

    def test_llm_not_configured_fallback(self):
        class _Unconfigured:
            configured = False
            model = "unconfigured"

        out, se, ce = Pipeline(llm=_Unconfigured(), use_llm=True).check(self.q)
        self.assertIsNone(out["executable"])
        ex = out["requirement_check"]["extraction"]
        self.assertFalse(ex["llm_used"])
        self.assertEqual(ex["fallback"], "not_configured")

    def test_rule_parse_success_does_not_call_llm(self):
        llm = MockLLMClient(reply='{"requirement_key":"x"}')
        out, se, ce = Pipeline(llm=llm, use_llm=True).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(llm.calls, [])
        self.assertEqual(out["requirement_check"]["parsed"]["extract_source"], "rule")
        self.assertIs(out["executable"], True)


if __name__ == "__main__":
    unittest.main()

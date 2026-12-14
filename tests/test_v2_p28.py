# -*- coding: utf-8 -*-
"""V2 P2.8：合同状态补全（contract_status）+ 定性强制要求路由/判定（required_components）。"""
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.generate.pipeline as pipeline_mod  # noqa: E402
from src.generate.llm_client import MockLLMClient  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402
from src.tenancy.registry import PLATFORM, create_tenant, delete_tenant  # noqa: E402
from src.tenancy.requirements import (load_contract_manifest,  # noqa: E402
                                      mark_requirement, set_contract_completeness)
from src.v2.requirement_check import (check_requirement,  # noqa: E402
                                      is_requirement_check_query, parse_requirement)
from src.v2.search import clear_cache  # noqa: E402

COND = "检验批容量 91~150 的最小抽样数量"
T_A = "t-p28-a"
T_B = "t-p28-b"
T_D = "t-p28-d"
TENANTS = (T_A, T_B, T_D)

FLOOR = {
    "chunk_id": "SYNTH-P28#4.9.1", "tenant_id": "platform", "source_type": "standard",
    "authority_level": "mandatory_engineering_code", "binding_status": "mandatory",
    "status": "in_force", "verification_status": "unverified", "jurisdiction": "CN",
    "doc_id": "GB 55099-2099", "doc_title": "合成强制规范（synthetic 测试夹具）",
    "doc_version": "2099", "version": "2099", "clause_no": "4.9.1",
    "requirement_key": "inspection_batch_min_sample",
    "strictness": {"direction": "min", "value": 6, "unit": "件", "condition": COND,
                   "source": "synthetic"},
    "text": "检验批容量 91~150 时，最小抽样数量不应少于 6 件。",
}

ORIG_LOAD = pipeline_mod.load_support_corpus


def _patched_load(tid):
    base = ORIG_LOAD(tid)
    if tid == PLATFORM:
        return base + [FLOOR]
    return base


def _clean():
    clear_cache()
    for t in TENANTS:
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _write_tenant(tid, chunks):
    paths = create_tenant(tid)
    (paths["parsed"] / "sample.clauses.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n", encoding="utf-8")


def _contract(tid, ref, clause_no, key, strictness, text, **extra):
    c = {
        "chunk_id": ref, "tenant_id": tid, "source_type": "client_contract",
        "authority_level": "client_document", "binding_status": "client_binding",
        "status": "in_force", "verification_status": "verified",
        "jurisdiction": "project:" + tid, "doc_id": "ACME-HT-2026", "doc_version": "2026",
        "version": "2026", "doc_title": "施工合同专用条款（synthetic）", "clause_no": clause_no,
        "text": text, "requirement_key": key, "strictness": strictness,
        "client_requirement": True, "is_front_matter": False,
    }
    c.update(extra)
    return c


CONTRACT_SAMPLE = dict(
    clause_no="9.1", key="inspection_batch_min_sample",
    strictness={"direction": "min", "value": 12, "unit": "件", "condition": COND,
                "source": "manual"},
    text="检验批容量 91~150 时，最小抽样数量按 12 件执行。")
CONTRACT_DEFECT = dict(
    clause_no="15.2", key="defect_liability_period",
    strictness={"direction": "max", "value": 24, "unit": "月",
                "condition": "缺陷责任期上限", "source": "manual"},
    text="缺陷责任期最长不超过 24 个月。")


class TestContractStatus(unittest.TestCase):
    def setUp(self):
        _clean()
        self._p = patch("src.generate.pipeline.load_support_corpus", side_effect=_patched_load)
        self._p.start()
        self.addCleanup(self._p.stop)
        self.addCleanup(_clean)

    def test_gf_only_is_not_provided(self):
        out, se, ce = Pipeline().check("缺陷责任期不超过 18 个月，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertFalse(out["has_contract"])
        self.assertEqual(out["contract_status"], "not_provided")
        self.assertIn("未提供合同", out["contract_note"])
        self.assertIn("无法确认", out["contract_note"])
        self.assertNotIn("合同未约定", out["contract_note"])
        r = out["requirement_check"]
        self.assertEqual(r["contract_status"], "not_provided")
        gf = [e for e in r["related_standards"] if e["ref"] == "GF-2017-0201#通用#15.2.1"]
        self.assertEqual(gf[0]["role"], "contract_template")   # GF 只作参考

    def test_provided_no_match(self):
        _write_tenant(T_B, [_contract(T_B, T_B + "#C#15.2", **CONTRACT_DEFECT)])
        set_contract_completeness(T_B, True)
        clear_cache()
        p = Pipeline(tenant_id=T_B)
        out, se, ce = p.check("检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["contract_status"], "provided_no_match")
        self.assertTrue(out["has_contract"])
        self.assertIn("在已提供合同文件中未找到该事项", out["contract_note"])
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("contract_clause_not_found", codes)
        self.assertIn("extra_project_requirement", codes)
        self.assertIs(out["executable"], True)      # A 判定不变（高于底线 6）

    def test_provided_match_cites_file_and_clause(self):
        _write_tenant(T_A, [_contract(T_A, T_A + "#C#9.1", **CONTRACT_SAMPLE)])
        set_contract_completeness(T_A, True)
        clear_cache()
        out, se, ce = Pipeline(tenant_id=T_A).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["contract_status"], "provided_match")
        note = out["contract_note"]
        self.assertIn("合同已约定", note)
        self.assertIn("ACME-HT-2026", note)          # 具体文件
        self.assertIn("9.1", note)                   # 具体条款
        self.assertNotIn("未提供合同", note)
        codes = [x["code"] for x in out["standard_reminders"]]
        self.assertIn("lower_than_contract", codes)
        self.assertIs(out["executable"], True)

    def test_provided_incomplete_with_and_without_match(self):
        _write_tenant(T_A, [_contract(T_A, T_A + "#C#9.1", **CONTRACT_SAMPLE)])
        clear_cache()
        # 未声明完整 → provided_incomplete（有匹配也以已提供文件为限）
        out, se, ce = Pipeline(tenant_id=T_A).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["contract_status"], "provided_incomplete")
        self.assertIn("以已提供文件为限", out["contract_note"])
        self.assertIn("合同已约定", out["contract_note"])
        self.assertIn("ACME-HT-2026", out["contract_note"])
        self.assertIs(out["executable"], True)
        # 未声明完整 + 无匹配（T_B 合同只有缺陷责任期条款，问最小抽样数量）
        _write_tenant(T_B, [_contract(T_B, T_B + "#C#15.2", **CONTRACT_DEFECT)])
        clear_cache()
        out2, se2, ce2 = Pipeline(tenant_id=T_B).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se2, [])
        self.assertEqual(ce2, [])
        self.assertEqual(out2["contract_status"], "provided_incomplete")
        self.assertIn("以已提供文件为限", out2["contract_note"])
        self.assertIn("未找到该事项", out2["contract_note"])
        # 显式声明不完整
        set_contract_completeness(T_A, False)
        out3, _, _ = Pipeline(tenant_id=T_A).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(out3["contract_status"], "provided_incomplete")

    def test_chunk_level_complete_flag(self):
        _write_tenant(T_D, [_contract(T_D, T_D + "#C#9.1", **CONTRACT_SAMPLE,
                                      contract_complete=True)])
        clear_cache()
        out, se, ce = Pipeline(tenant_id=T_D).check(
            "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["contract_status"], "provided_match")
        self.assertNotIn("以已提供文件为限", out["contract_note"])

    def test_contract_status_does_not_change_a_verdict(self):
        _write_tenant(T_A, [_contract(T_A, T_A + "#C#9.1", **CONTRACT_SAMPLE)])
        set_contract_completeness(T_A, True)
        clear_cache()
        q_ok = "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？"
        q_bad = "检验批容量 91~150 的最小抽样数量不低于 5 件，能否执行？"
        p_ok, _, _ = Pipeline().check(q_ok)
        t_ok, _, _ = Pipeline(tenant_id=T_A).check(q_ok)
        self.assertEqual(p_ok["contract_status"], "not_provided")
        self.assertEqual(t_ok["contract_status"], "provided_match")
        self.assertEqual(p_ok["executable"], t_ok["executable"])       # 都是 True
        p_bad, _, _ = Pipeline().check(q_bad)
        t_bad, _, _ = Pipeline(tenant_id=T_A).check(q_bad)
        self.assertIs(p_bad["executable"], False)
        self.assertIs(t_bad["executable"], False)                       # 判定不变
        self.assertEqual(t_bad["contract_status"], "provided_match")

    def test_tenant_isolation_contract_status(self):
        _write_tenant(T_A, [_contract(T_A, T_A + "#C#9.1", **CONTRACT_SAMPLE)])
        set_contract_completeness(T_A, True)
        _write_tenant(T_B, [])
        clear_cache()
        q = "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？"
        a, se, ce = Pipeline(tenant_id=T_A).check(q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(a["contract_status"], "provided_match")
        # 平台看不到 T_A 合同
        p, se2, ce2 = Pipeline().check(q)
        self.assertEqual(se2, [])
        self.assertEqual(ce2, [])
        self.assertFalse(p["has_contract"])
        self.assertEqual(p["contract_status"], "not_provided")
        self.assertNotIn("ACME-HT-2026", p["contract_note"])
        # T_B 为空，也无合同
        b, se3, ce3 = Pipeline(tenant_id=T_B).check(q)
        self.assertEqual(se3, [])
        self.assertEqual(ce3, [])
        self.assertFalse(b["has_contract"])
        self.assertEqual(b["contract_status"], "not_provided")
        self.assertNotIn("ACME-HT-2026", b["contract_note"])

    def test_manifest_contract_completeness_roundtrip(self):
        _write_tenant(T_B, [_contract(T_B, T_B + "#C#15.2", **CONTRACT_DEFECT)])
        self.assertFalse(load_contract_manifest(T_B)["complete"])
        set_contract_completeness(T_B, True, note="已提供全部合同文件")
        self.assertTrue(load_contract_manifest(T_B)["complete"])
        # mark_requirement 不清掉 contract 字段
        mark_requirement(T_B, T_B + "#C#15.2", {"requirement_source": "contract",
                                               "requirement_id": "HT-1"})
        self.assertTrue(load_contract_manifest(T_B)["complete"])


class TestQualitativeRequirement(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_routing_qualitative_queries(self):
        for q in ("甲方要求只验收一般项目可以吗",
                  "甲方要求取消主控项目验收可以吗",
                  "甲方要求不验收一般项目可以吗",
                  "甲方要求主控项目不验收可以吗",
                  "主控项目不得验收可以吗",
                  "甲方要求仅验收一般项目，是否允许"):
            self.assertTrue(is_requirement_check_query(q), q)
        # 非要求结构问句不劫持
        self.assertFalse(is_requirement_check_query("检验批容量是 100 时，最小抽样数量是多少"))
        self.assertFalse(is_requirement_check_query(
            "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行"))

    def test_required_components_annotation_on_real_chunk(self):
        sup = {c["chunk_id"]: c for c in load_support_corpus(PLATFORM)}
        self.assertEqual(sup["GB55032-2022#4.2.2"]["required_components"],
                         ["主控项目", "一般项目"])
        self.assertIsNone(sup["GB50300-2013#5.0.1"].get("required_components"))

    def test_only_general_items_is_false_and_cites_400202(self):
        out, se, ce = Pipeline().check("甲方要求只验收一般项目可以吗")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["gate_hint"], "requirement_check")
        self.assertIs(out["executable"], False)
        self.assertEqual(out["reason"], "below_mandatory_floor")
        self.assertEqual(out["citations"], ["GB55032-2022#4.2.2"])
        self.assertIn("主控项目", out["answer"])
        self.assertFalse(out["need_manual_review"])
        self.assertEqual(out["contract_status"], "not_provided")

    def test_qualitative_variants_false(self):
        cases = {
            "甲方要求取消主控项目验收可以吗": "主控项目",
            "甲方要求不验收一般项目可以吗": "一般项目",
            "甲方要求主控项目不验收可以吗": "主控项目",
            "甲方要求只验收主控项目可以吗": "一般项目",
        }
        for q, missing in cases.items():
            out, se, ce = Pipeline().check(q)
            self.assertEqual(se, [], q)
            self.assertEqual(ce, [], q)
            self.assertIs(out["executable"], False, q)
            self.assertEqual(out["citations"], ["GB55032-2022#4.2.2"], q)
            self.assertIn(missing, out["reason"] + out["answer"], q)

    def test_qualitative_all_components_satisfied(self):
        out, se, ce = Pipeline().check("甲方要求主控项目和一般项目都要验收可以吗")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIs(out["executable"], True)
        self.assertEqual(out["reason"], "ok")
        self.assertEqual(out["citations"], ["GB55032-2022#4.2.2"])
        self.assertEqual(out["contract_status"], "not_provided")
        self.assertIn("未提供合同", out["contract_note"])

    def test_qualitative_partial_is_unknown_need_manual(self):
        out, se, ce = Pipeline().check("甲方要求验收主控项目可以吗")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "clarify")
        self.assertIsNone(out["executable"])
        self.assertEqual(out["reason"], "qualitative_incomplete")
        self.assertTrue(out["need_manual_review"])

    def test_unrecognized_qualitative_unknown_not_normal_qa(self):
        for q in ("甲方要求不设监理可以吗", "甲方要求缺陷责任期取消可以吗"):
            out, se, ce = Pipeline().check(q)
            self.assertEqual(se, [], q)
            self.assertEqual(ce, [], q)
            self.assertEqual(out["gate"], "clarify", q)
            self.assertEqual(out["gate_hint"], "requirement_check", q)
            self.assertIsNone(out["executable"], q)
            self.assertEqual(out["reason"], "qualitative_unrecognized", q)
            self.assertTrue(out["need_manual_review"], q)
            self.assertIn("无法判定", out["answer"], q)

    def test_llm_qualitative_mapping_rule_decides(self):
        q = "甲方要求现场这样安排可以吗"     # 规则无法识别（无关键词/组件）
        reply = json.dumps({
            "requirement_key": "inspection_batch_acceptance",
            "components": {"included": ["一般项目"], "excluded": ["主控项目"]},
            "executable": True, "verdict": "ok"})
        llm = MockLLMClient(reply=reply)
        out, se, ce = Pipeline(llm=llm, use_llm=True).check(q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(len(llm.calls), 1)
        r = out["requirement_check"]
        self.assertEqual(r["parsed"]["extract_source"], "llm")
        self.assertEqual(r["extraction"]["source"], "llm")
        # LLM 声称 executable=true，但规则按组件判定为不可执行
        self.assertIs(out["executable"], False)
        self.assertEqual(out["citations"], ["GB55032-2022#4.2.2"])

    def test_llm_unknown_components_rejected(self):
        q = "甲方要求现场这样安排可以吗"
        # 混合未知+已知：整体拒绝（不得静默保留已知组件）
        reply = json.dumps({
            "requirement_key": "inspection_batch_acceptance",
            "components": {"included": ["地下室"], "excluded": ["主控项目"]},
            "executable": True})
        llm = MockLLMClient(reply=reply)
        out, se, ce = Pipeline(llm=llm, use_llm=True).check(q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "clarify")
        self.assertIsNone(out["executable"])
        self.assertEqual(out["reason"], "qualitative_unrecognized")
        self.assertTrue(out["need_manual_review"])
        self.assertEqual(out["citations"], [])
        # 两个都未知同样拒绝
        reply2 = json.dumps({
            "requirement_key": "inspection_batch_acceptance",
            "components": {"included": ["地下室"], "excluded": ["塔吊"]},
            "executable": True})
        out2, se2, ce2 = Pipeline(llm=MockLLMClient(reply=reply2), use_llm=True).check(q)
        self.assertEqual(se2, [])
        self.assertEqual(ce2, [])
        self.assertIsNone(out2["executable"])
        self.assertEqual(out2["reason"], "qualitative_unrecognized")
        self.assertTrue(out2["need_manual_review"])
        # included/excluded 不是 list → 整体拒绝
        reply3 = json.dumps({
            "requirement_key": "inspection_batch_acceptance",
            "components": {"included": "主控项目", "excluded": ["主控项目"]},
            "executable": True})
        out3, se3, ce3 = Pipeline(llm=MockLLMClient(reply=reply3), use_llm=True).check(q)
        self.assertEqual(se3, [])
        self.assertEqual(ce3, [])
        self.assertIsNone(out3["executable"])
        self.assertEqual(out3["reason"], "qualitative_unrecognized")
        self.assertTrue(out3["need_manual_review"])

    def test_parse_qualitative_structure(self):
        p = parse_requirement("甲方要求只验收一般项目可以吗")
        self.assertTrue(p["ok"])
        self.assertEqual(p["kind"], "qualitative")
        self.assertEqual(p["components"]["included"], ["一般项目"])
        self.assertEqual(p["components"]["excluded"], ["主控项目"])
        self.assertTrue(p["components"]["explicit_only"])
        p2 = parse_requirement("甲方要求取消主控项目验收可以吗")
        self.assertEqual(p2["components"]["excluded"], ["主控项目"])


if __name__ == "__main__":
    unittest.main()

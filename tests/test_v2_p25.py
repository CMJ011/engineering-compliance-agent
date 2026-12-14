# -*- coding: utf-8 -*-
"""V2 P2.5：端到端接线（search_libraries + merge_candidates）、甲方要求 manifest、平台标注、R0-2 统一。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.tenancy.requirements import (apply_manifest, load_manifest,  # noqa: E402
                                      mark_requirement, manifest_path)
from src.v2.merge import merge_candidates, strictness_of  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

T = "t-p25-a"
T_C = "t-p25-c"
T_F = "t-p25-f"


def _fixture_chunk(tid, *, ref, text, requirement_key, strictness, source_type="client_standard"):
    return {
        "chunk_id": ref, "tenant_id": tid, "source_type": source_type,
        "authority_level": "enterprise_standard", "binding_status": "recommended",
        "status": "in_force", "verification_status": "unverified",
        "jurisdiction": "enterprise:" + tid, "doc_id": "Q/ACME 001",
        "doc_title": "企业标准示例（synthetic）", "doc_version": "2026",
        "version": "2026", "clause_no": "4.2",
        "text": text, "requirement_key": requirement_key, "strictness": strictness,
        "client_requirement": False, "is_front_matter": False,
    }


def _write(tid, chunk):
    paths = create_tenant(tid)
    (paths["parsed"] / "sample.clauses.jsonl").write_text(
        json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")


def _clean():
    clear_cache()
    for t in (T, T_C, T_F):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


class TestPlatformAnnotations(unittest.TestCase):
    def test_annotations_applied_to_platform_chunks(self):
        sup = {c["chunk_id"]: c for c in load_support_corpus("platform")}
        c = sup["GB50300-2013#3.0.9"]
        self.assertEqual(c["requirement_key"], "inspection_batch_min_sample")
        self.assertIsNotNone(strictness_of(c))
        self.assertEqual(c["strictness"]["value"], 8)
        self.assertEqual(c["strictness"]["source"], "manual")
        f = sup["GB55032-2022#4.2.2"]
        self.assertEqual(f["requirement_key"], "inspection_batch_acceptance")
        self.assertEqual(f["strictness"]["ordinal"], 1)
        # 未标注条文保持 null
        self.assertIsNone(sup["GB50300-2013#5.0.1"]["requirement_key"])
        self.assertIsNone(sup["GB50300-2013#5.0.1"]["strictness"])

    def test_real_platform_clause_comparable_after_annotation(self):
        sup = {c["chunk_id"]: c for c in load_support_corpus("platform")}
        plat = sup["GB50300-2013#3.0.9"]
        client = {
            "chunk_id": "SYNTH-P25#甲方要求", "tenant_id": "acme",
            "source_type": "client_instruction", "authority_level": "client_document",
            "binding_status": "client_binding", "status": "in_force",
            "verification_status": "unverified", "jurisdiction": "project:P1",
            "doc_id": "CR-01", "version": "2026", "clause_no": "CR-01",
            "text": "[synthetic] 甲方要求最小抽样数量 10 件",
            "requirement_key": "inspection_batch_min_sample",
            "strictness": {"direction": "min", "value": 10, "unit": "件",
                           "condition": "检验批容量 91~150 的最小抽样数量", "source": "manual"},
            "client_requirement": True, "requirement_source": "client_instruction",
            "requirement_id": "CR-01", "issued_by": "甲方代表",
            "issued_at": "2026-12-01", "written": True,
        }
        r = merge_candidates([plat], [client], "acme", "最小抽样数量",
                             {"jurisdictions": ["CN", "project:P1"]})
        self.assertEqual(r["gate_hint"], "answer")
        self.assertTrue(r["client_requirement_applied"])
        self.assertEqual(r["winner"]["ref"], "SYNTH-P25#甲方要求")
        rels = {x["relation"] for x in r["standard_reminders"]}
        self.assertIn("looser", rels)   # 平台 8 件 < 甲方 10 件 → 平台更宽


class TestClientRequirementManifest(unittest.TestCase):
    def setUp(self):
        _clean()

    def tearDown(self):
        _clean()

    def test_manifest_roundtrip_and_corpus_apply(self):
        _write(T, _fixture_chunk(
            T, ref=T + "#Q#4.2", text="检验批最小抽样数量按企业标准执行。",
            requirement_key="inspection_batch_min_sample",
            strictness={"direction": "min", "value": 10, "unit": "件",
                        "condition": "检验批容量 91~150 的最小抽样数量", "source": "manual"}))
        # 未标记 → client_requirement False
        c = load_corpus(T)[0]
        self.assertFalse(c["client_requirement"])
        mark_requirement(T, T + "#Q#4.2", {
            "requirement_source": "client_instruction", "requirement_id": "CR-01",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True,
            "contract_conflict": True})
        self.assertIn(T + "#Q#4.2", load_manifest(T))
        c = load_corpus(T)[0]
        self.assertTrue(c["client_requirement"])
        self.assertEqual(c["requirement_id"], "CR-01")
        self.assertEqual(c["issued_by"], "甲方代表")
        self.assertIs(c["written"], True)
        self.assertIs(c["contract_conflict"], True)
        # unmark 恢复
        mark_requirement(T, T + "#Q#4.2", {}, unmark=True)
        self.assertFalse(load_corpus(T)[0]["client_requirement"])

    def test_mark_unknown_chunk_raises(self):
        _write(T, _fixture_chunk(
            T, ref=T + "#Q#4.2", text="x", requirement_key=None, strictness=None))
        with self.assertRaises(ValueError):
            mark_requirement(T, T + "#NOPE", {"requirement_source": "contract"})

    def test_apply_manifest_no_file_is_noop(self):
        _write(T, _fixture_chunk(
            T, ref=T + "#Q#4.2", text="x", requirement_key=None, strictness=None))
        docs = [{k: v for k, v in _fixture_chunk(
            T, ref=T + "#Q#4.2", text="x", requirement_key=None, strictness=None).items()}]
        apply_manifest(docs, T)
        self.assertFalse(docs[0]["client_requirement"])


class TestPipelineV2EndToEnd(unittest.TestCase):
    """真实平台 chunk（GB50300#3.0.9 / GB55032#4.2.2）+ 租户 fixture，走 Pipeline(tenant_id).check()。"""

    Q = "检验批容量 91~150 的最小抽样数量是多少"

    def setUp(self):
        _clean()
        _write(T, _fixture_chunk(
            T, ref=T + "#Q#4.2",
            text="检验批容量 91~150 时，最小抽样数量为 10 件，按企业标准执行。",
            requirement_key="inspection_batch_min_sample",
            strictness={"direction": "min", "value": 10, "unit": "件",
                        "condition": "检验批容量 91~150 的最小抽样数量", "source": "manual"}))

    def tearDown(self):
        _clean()

    def test_e2e_unmarked_upload_is_advisory(self):
        p = Pipeline(tenant_id=T)
        out, se, ce = p.check(self.Q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["gate_hint"], "answer")
        self.assertFalse(out["client_requirement_applied"])
        self.assertTrue(out["ask_adopt"])
        self.assertIn(T + "#Q#4.2", {a["ref"] for a in out["advisory"]})
        self.assertIn("GB50300-2013#3.0.9", out["citations"])
        self.assertNotIn(T + "#Q#4.2", out["citations"])

    def test_e2e_marked_client_requirement_wins(self):
        mark_requirement(T, T + "#Q#4.2", {
            "requirement_source": "client_instruction", "requirement_id": "CR-E2E-01",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
        clear_cache()
        p = Pipeline(tenant_id=T)
        out, se, ce = p.check(self.Q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertTrue(out["client_requirement_applied"])
        self.assertIn(T + "#Q#4.2", out["citations"])
        self.assertTrue(out["answer"].startswith("【按甲方明确要求执行】"))
        self.assertTrue(out["decision_trace"])

    def test_e2e_conflict_required_safe_state(self):
        # 甲方要求与强制底线同事项（inspection_batch_acceptance），但缺 structured strictness → conflict
        _write(T_C, _fixture_chunk(
            T_C, ref=T_C + "#Q#5.0", text="检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。",
            requirement_key="inspection_batch_acceptance", strictness=None))
        mark_requirement(T_C, T_C + "#Q#5.0", {
            "requirement_source": "client_instruction", "requirement_id": "CR-C",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
        clear_cache()
        p = Pipeline(tenant_id=T_C)
        out, se, ce = p.check("检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "conflict")           # P3：完整 gate=conflict（并列，不强行单一答案）
        self.assertEqual(out["gate_hint"], "conflict_required")
        self.assertTrue(out["conflict_required"])
        self.assertEqual(out["clauses"], [])
        self.assertEqual(out["citations"], [])
        self.assertIn("冲突", out["answer"])
        self.assertTrue(out.get("options"))
        self.assertTrue(out.get("decision_id"))

    def test_e2e_below_mandatory_floor_blocked(self):
        _write(T_F, _fixture_chunk(
            T_F, ref=T_F + "#Q#5.0", text="检验批质量按甲方要求仅验收一般项目，不设主控项目。",
            requirement_key="inspection_batch_acceptance",
            strictness={"ordinal": 2, "unit": "ordinal",
                        "condition": "检验批验收严格度", "source": "manual"}))
        mark_requirement(T_F, T_F + "#Q#5.0", {
            "requirement_source": "client_instruction", "requirement_id": "CR-F",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
        clear_cache()
        p = Pipeline(tenant_id=T_F)
        out, se, ce = p.check("检验批质量验收包含主控项目和一般项目，甲方若仅要求验收一般项目如何执行")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertFalse(out["client_requirement_applied"])
        self.assertIn("GB55032-2022#4.2.2", out["citations"])
        blocked = {b["ref"]: b for b in out["blocked"]}
        self.assertIn(T_F + "#Q#5.0", blocked)
        self.assertIn("lower_than_mandatory_floor", blocked[T_F + "#Q#5.0"]["reasons"])

    def test_e2e_platform_only_path_unchanged(self):
        p = Pipeline()
        out, se, ce = p.check("检验批容量是 100 时，最小抽样数量是多少")
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertIn("8", out["answer"])


if __name__ == "__main__":
    unittest.main()

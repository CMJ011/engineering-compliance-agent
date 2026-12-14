# -*- coding: utf-8 -*-
"""V2 P2：search_libraries（两库同时检索）+ merge_candidates（R0/R0-8/R5）+ C5-tenant 14 条。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.v2.merge import merge_candidates  # noqa: E402
from src.v2.search import clear_cache, search_libraries  # noqa: E402

CASES = ROOT / "eval" / "c5_tenant_cases.json"
T = "t-p2-a"
T2 = "t-p2-b"


def _sample(tid):
    return {
        "chunk_id": tid + "#Q#4.2", "tenant_id": tid, "source_type": "client_standard",
        "authority_level": "enterprise_standard", "binding_status": "recommended",
        "status": "in_force", "verification_status": "unverified",
        "jurisdiction": "enterprise:" + tid, "doc_id": "Q/" + tid.upper(),
        "version": "2026", "clause_no": "4.2",
        "text": "检验批一般项目合格点率不低于 90%，抽样数量按企业标准执行。",
        "requirement_key": "pass_rate", "strictness": None, "client_requirement": False,
        "doc_title": "企业标准示例（synthetic）",
    }


def _write(tid):
    paths = create_tenant(tid)
    (paths["parsed"] / "sample.clauses.jsonl").write_text(
        json.dumps(_sample(tid), ensure_ascii=False) + "\n", encoding="utf-8")


class TestSearchLibraries(unittest.TestCase):
    def setUp(self):
        clear_cache()
        self._clean()

    def tearDown(self):
        clear_cache()
        self._clean()

    def _clean(self):
        for t in (T, T2):
            try:
                delete_tenant(t)
            except Exception:  # noqa: BLE001
                pass

    def test_platform_only_when_platform(self):
        r = search_libraries("platform", "检验批质量验收合格应符合哪些规定")
        self.assertEqual(len(r["platform_hits"]), 8)
        self.assertEqual(r["tenant_hits"], [])
        self.assertTrue(all(d["tenant_id"] == "platform" for _, d in r["platform_hits"]))
        self.assertTrue(all(not str(d.get("source_type", "")).startswith("client_")
                            for _, d in r["platform_hits"]))
        self.assertTrue(any(s["step"] == "tenant_search" and s.get("skipped") == "platform"
                            for s in r["trace"]))

    def test_two_libraries_both_returned(self):
        _write(T)
        r = search_libraries(T, "合格点率")
        self.assertTrue(r["platform_hits"])
        self.assertGreaterEqual(len(r["tenant_hits"]), 1)
        self.assertTrue(all(d["tenant_id"] == T for _, d in r["tenant_hits"]))
        steps = [s["step"] for s in r["trace"]]
        self.assertIn("platform_search", steps)
        self.assertIn("tenant_search", steps)

    def test_tenant_hits_isolated(self):
        _write(T)
        _write(T2)
        r1 = search_libraries(T, "合格点率")
        r2 = search_libraries(T2, "合格点率")
        self.assertTrue(all(d["tenant_id"] == T for _, d in r1["tenant_hits"]))
        self.assertTrue(all(d["tenant_id"] == T2 for _, d in r2["tenant_hits"]))
        self.assertNotIn(T2, {d["tenant_id"] for _, d in r1["tenant_hits"]})


class TestMergeGuardsAndFallback(unittest.TestCase):
    def test_platform_candidate_must_not_be_client(self):
        bad = {"chunk_id": "X", "tenant_id": "platform", "source_type": "client_standard"}
        with self.assertRaises(ValueError):
            merge_candidates([bad], [], "acme", "q")

    def test_platform_candidate_must_be_platform_tenant(self):
        bad = {"chunk_id": "X", "tenant_id": "acme", "source_type": "standard"}
        with self.assertRaises(ValueError):
            merge_candidates([bad], [], "acme", "q")

    def test_tenant_candidate_must_match_tenant(self):
        bad = {"chunk_id": "X", "tenant_id": "other", "source_type": "client_standard"}
        with self.assertRaises(ValueError):
            merge_candidates([], [bad], "acme", "q")

    def test_both_libraries_empty_fallback(self):
        r = merge_candidates([], [], "acme", "没有依据的问题", {})
        self.assertEqual(r["gate_hint"], "fallback")
        self.assertEqual(r["winners"], [])
        self.assertFalse(r["conflict_required"])

    def test_all_excluded_fallback_no_substitute(self):
        c = {"chunk_id": "PLAT#OLD", "tenant_id": "platform", "source_type": "standard",
             "authority_level": "national_standard", "status": "superseded",
             "verification_status": "verified", "doc_id": "GB-OLD", "version": "2001",
             "requirement_key": None, "strictness": None}
        r = merge_candidates([c], [], "acme", "q", {})
        self.assertEqual(r["gate_hint"], "fallback")
        self.assertEqual(r["winners"], [])
        self.assertTrue(r["excluded"])

    def test_trace_present_in_all_steps(self):
        r = merge_candidates([], [], "acme", "q", {})
        steps = [s["step"] for s in r["trace"]]
        for need in ("isolate", "applicability", "admissibility", "duplicates", "version", "final"):
            self.assertIn(need, steps)


class TestC5TenantCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(CASES.read_text(encoding="utf-8"))
        cls.ctx = data.get("context", {})
        cls.cases = data["cases"]

    def test_14_cases(self):
        self.assertEqual(len(self.cases), 14)

    def test_all_expected(self):
        for c in self.cases:
            r = merge_candidates(c["platform_candidates"], c["tenant_candidates"],
                                 c["tenant_id"], c["query"], self.ctx)
            exp = c["expected"]
            cid = c["id"]
            self.assertEqual(r["gate_hint"], exp["gate_hint"], cid)
            self.assertEqual(r["conflict_required"], exp["conflict_required"], cid)
            self.assertEqual(r["client_requirement_applied"],
                             exp["client_requirement_applied"], cid)
            self.assertEqual({w["ref"] for w in r["winners"]}, set(exp["winner_refs"]), cid)
            self.assertEqual({b["ref"] for b in r["blocked"]}, set(exp["blocked_refs"]), cid)
            self.assertEqual({d["ref"] for d in r["duplicates"]},
                             set(exp["duplicate_refs"]), cid)
            self.assertEqual({a["ref"] for a in r["advisory"]},
                             set(exp["advisory_refs"]), cid)
            self.assertEqual(r["ask_adopt"], exp["ask_adopt"], cid)
            self.assertEqual(sorted({x["relation"] for x in r["standard_reminders"]}),
                             sorted(set(exp["reminder_relations"])), cid)
            for w in exp["warnings_contains"]:
                self.assertIn(w, r["warnings"], cid)
            if "winner_binding_status" in exp:
                self.assertEqual([w.get("binding_status") for w in r["winners"]],
                                 exp["winner_binding_status"], cid)
            self.assertTrue(r["trace"], cid)

    def test_conflict_cases_only_hint_not_full_output(self):
        """P2 只输出 gate_hint=conflict_required；完整 gate=conflict 输出属 P3。"""
        for c in self.cases:
            r = merge_candidates(c["platform_candidates"], c["tenant_candidates"],
                                 c["tenant_id"], c["query"], self.ctx)
            if c["expected"]["conflict_required"]:
                self.assertEqual(r["gate_hint"], "conflict_required", c["id"])
                self.assertNotIn("gate", r)          # 不提前输出完整 gate=conflict
                self.assertNotIn("options", r)


if __name__ == "__main__":
    unittest.main()

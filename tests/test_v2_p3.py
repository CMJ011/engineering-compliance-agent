# -*- coding: utf-8 -*-
"""V2 P3：完整 gate=conflict / options[] / 客户选择 / JSONL 决策日志。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402
from src.generate.schema import validate_output  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.tenancy.requirements import mark_requirement  # noqa: E402
from src.v2.decisions import (build_options, find_previous_choice,  # noqa: E402
                              load_decision, log_conflict, record_choice)
from src.v2.merge import merge_candidates  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

COND = "检验批容量 91~150 的最小抽样数量"
T_C = "t-p3-a"
T_B = "t-p3-b"


def _clean():
    clear_cache()
    for t in (T_C, T_B):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _base(tid=None, **kw):
    c = {
        "chunk_id": "CHUNK#1", "tenant_id": "platform", "source_type": "standard",
        "authority_level": "national_standard", "binding_status": "recommended",
        "status": "in_force", "verification_status": "verified", "jurisdiction": "CN",
        "doc_id": "GB 50300-2013", "doc_title": "建筑工程施工质量验收统一标准",
        "doc_version": "2013", "version": "2013", "clause_no": "3.0.9",
        "issuer": "住房和城乡建设部", "scope": "全国·建筑工程施工质量验收",
        "effective_from": "2014-06-01", "effective_to": None,
        "text": "条文原文。", "source": "official_pdf", "requirement_key": None,
        "strictness": None, "client_requirement": False, "is_front_matter": False,
    }
    c.update(kw)
    return c


FLOOR = _base(
    chunk_id="SYNTH-P3#4.9.1", authority_level="mandatory_engineering_code",
    binding_status="mandatory", doc_id="GB 55099-2099", doc_title="合成强制规范（synthetic）",
    doc_version="2099", version="2099", clause_no="4.9.1", verification_status="unverified",
    requirement_key="inspection_batch_min_sample",
    strictness={"direction": "min", "value": 6, "unit": "件", "condition": COND,
                "source": "manual"},
    text="检验批容量 91~150 时，最小抽样数量不应少于 6 件。")

CLIENT = _base(
    chunk_id="SYNTH-P3#CR", tenant_id="acme", source_type="client_instruction",
    authority_level="client_document", binding_status="client_binding",
    jurisdiction="project:P1", doc_id="CR-01", doc_title="甲方现场要求（synthetic）",
    version="2026", doc_version="2026", clause_no="CR-01",
    requirement_key="inspection_batch_min_sample",
    strictness={"direction": "min", "value": 5, "unit": "件", "condition": COND,
                "source": "manual"},
    client_requirement=True, text="甲方要求最小抽样数量 5 件。")


class TestConflictSchema(unittest.TestCase):
    def _out(self, **kw):
        o = {
            "trace_id": "t1", "intent": "I1", "gate": "conflict",
            "answer": "检测到条款冲突，请选择。", "clauses": [], "citations": [],
            "determinacy": "规则", "confidence": "medium",
            "options": [{"option_id": "OPT-1", "ref": "c1", "doc_id": "GB",
                         "clause_no": "4.2.2", "text": "x", "admissible": True,
                         "admissible_reason": ""}],
        }
        o.update(kw)
        return o

    def test_valid_conflict_output(self):
        self.assertEqual(validate_output(self._out()), [])

    def test_conflict_rules(self):
        self.assertIn("conflict_without_options",
                      validate_output(self._out(options=[])))
        self.assertIn("conflict_with_clauses",
                      validate_output(self._out(clauses=[{"clause_no": "1", "doc": "d",
                                                          "text": "t", "chunk_id": "c1"}])))
        self.assertIn("conflict_with_citations",
                      validate_output(self._out(citations=["c1"])))
        bad_opt = [{"option_id": "OPT-1", "ref": "c1", "doc_id": "GB", "clause_no": "4.2.2",
                    "text": "x", "admissible": False, "admissible_reason": ""}]
        self.assertIn("option_inadmissible_without_reason",
                      validate_output(self._out(options=bad_opt)))
        miss = [{"option_id": "OPT-1", "ref": "c1"}]
        self.assertIn("option_missing:doc_id", validate_output(self._out(options=miss)))


class TestBuildOptions(unittest.TestCase):
    def test_option_fields_and_admissible_flag(self):
        opts = build_options([{
            "requirement_key": "inspection_batch_min_sample", "reason": "strictness_missing",
            "candidates": [FLOOR, CLIENT], "floor": [FLOOR],
        }])
        self.assertEqual(len(opts), 2)
        required = ("option_id", "ref", "chunk_id", "doc_id", "doc_title", "version",
                    "clause_no", "issuer", "scope", "jurisdiction", "effective_from",
                    "effective_to", "authority_level", "binding_status", "source",
                    "verification_status", "text", "admissible", "admissible_reason",
                    "requirement_key", "conflict_reason")
        for o in opts:
            for k in required:
                self.assertIn(k, o)
            self.assertEqual(o["conflict_reason"], "strictness_missing")
        by_ref = {o["ref"]: o for o in opts}
        self.assertTrue(by_ref["SYNTH-P3#4.9.1"]["admissible"])
        self.assertEqual(by_ref["SYNTH-P3#4.9.1"]["admissible_reason"], "")
        # 低于强制底线（5 < 6，min 方向）→ admissible=false，标不可采用
        self.assertFalse(by_ref["SYNTH-P3#CR"]["admissible"])
        self.assertEqual(by_ref["SYNTH-P3#CR"]["admissible_reason"], "lower_than_mandatory_floor")
        self.assertEqual(by_ref["SYNTH-P3#CR"]["jurisdiction"], "project:P1")
        self.assertEqual(by_ref["SYNTH-P3#CR"]["issuer"], "住房和城乡建设部")
        self.assertEqual(by_ref["SYNTH-P3#CR"]["effective_from"], "2014-06-01")

    def test_merge_returns_conflicts(self):
        c1 = _base(chunk_id="C#1", clause_no="15.2.1", doc_id="GF-A",
                   requirement_key="defect_liability_period", strictness=None)
        c2 = _base(chunk_id="C#2", clause_no="15.2.2", doc_id="GF-B",
                   requirement_key="defect_liability_period", strictness=None)
        m = merge_candidates([c1, c2], [], "platform", "缺陷责任期")
        self.assertTrue(m["conflict_required"])
        self.assertEqual(m["gate_hint"], "conflict_required")
        self.assertEqual(len(m["conflicts"]), 1)
        grp = m["conflicts"][0]
        self.assertEqual(grp["reason"], "strictness_missing")
        self.assertEqual({x["chunk_id"] for x in grp["candidates"]}, {"C#1", "C#2"})
        opts = build_options(m["conflicts"])
        self.assertEqual(len(opts), 2)
        self.assertTrue(all(o["admissible"] for o in opts))
        self.assertEqual(validate_output({
            "trace_id": "t", "intent": "I1", "gate": "conflict", "answer": "冲突",
            "clauses": [], "citations": [], "determinacy": "规则", "confidence": "medium",
            "options": opts}), [])


class TestPipelineConflictDecisions(unittest.TestCase):
    QUERY = "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行"

    def setUp(self):
        _clean()
        paths = create_tenant(T_C)
        chunk = {
            "chunk_id": T_C + "#Q#5.0", "tenant_id": T_C, "source_type": "client_instruction",
            "authority_level": "client_document", "binding_status": "client_binding",
            "status": "in_force", "verification_status": "unverified",
            "jurisdiction": "project:" + T_C, "doc_id": "CR-01", "doc_version": "2026",
            "doc_title": "甲方现场要求（synthetic）", "version": "2026", "clause_no": "5.0",
            "text": "检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。",
            "requirement_key": "inspection_batch_acceptance", "strictness": None,
            "client_requirement": False, "is_front_matter": False,
        }
        (paths["parsed"] / "sample.clauses.jsonl").write_text(
            json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")
        mark_requirement(T_C, T_C + "#Q#5.0", {
            "requirement_source": "client_instruction", "requirement_id": "CR-C",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
        clear_cache()
        self.addCleanup(_clean)

    def test_gate_conflict_output(self):
        out, se, ce = Pipeline(tenant_id=T_C).check(self.QUERY)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "conflict")
        self.assertEqual(out["gate_hint"], "conflict_required")
        self.assertTrue(out["conflict_required"])
        self.assertEqual(out["clauses"], [])       # 不输出单一结论
        self.assertEqual(out["citations"], [])
        self.assertIn("冲突", out["answer"])
        opts = out["options"]
        self.assertEqual(len(opts), 2)
        refs = {o["ref"] for o in opts}
        self.assertEqual(refs, {"GB55032-2022#4.2.2", T_C + "#Q#5.0"})
        for o in opts:
            for k in ("option_id", "doc_id", "doc_title", "version", "clause_no", "issuer",
                      "scope", "jurisdiction", "effective_from", "effective_to",
                      "authority_level", "binding_status", "source", "verification_status",
                      "text", "admissible", "admissible_reason"):
                self.assertIn(k, o)
            self.assertTrue(o["text"])
        by_ref = {o["ref"]: o for o in opts}
        floor_opt = by_ref["GB55032-2022#4.2.2"]
        self.assertEqual(floor_opt["authority_level"], "mandatory_engineering_code")
        self.assertTrue(floor_opt["admissible"])
        # P3.1：非 floor 选项无法与强制底线比较（strictness=None）→ 不可选
        t_opt = by_ref[T_C + "#Q#5.0"]
        self.assertFalse(t_opt["admissible"])
        self.assertEqual(t_opt["admissible_reason"], "unverifiable_against_mandatory_floor")
        self.assertTrue(out["decision_id"].startswith("D-"))

    def test_decision_log_and_choice_replay(self):
        out, se, ce = Pipeline(tenant_id=T_C).check(self.QUERY)
        did = out["decision_id"]
        rec = load_decision(T_C, did)
        self.assertIsNotNone(rec)
        for k in ("decision_id", "ts", "tenant_id", "trace_id", "query", "gate",
                  "conflict_options", "chosen_option_id", "chosen_by", "reason",
                  "citations", "latency_ms"):
            self.assertIn(k, rec)
        self.assertEqual(rec["tenant_id"], T_C)
        self.assertEqual(rec["gate"], "conflict")
        self.assertEqual(rec["query"], self.QUERY)
        self.assertIsNone(rec["chosen_option_id"])
        self.assertEqual(len(rec["conflict_options"]), 2)
        # 日志路径 data/runtime/decisions/<tenant>/<date>.jsonl
        ddir = ROOT / "data" / "runtime" / "decisions" / T_C
        files = list(ddir.glob("*.jsonl"))
        self.assertEqual(len(files), 1)
        lines = [json.loads(x) for x in files[0].read_text(encoding="utf-8").splitlines()
                 if x.strip()]
        self.assertTrue(any(x["decision_id"] == did for x in lines))
        # 选择（必须 admissible）
        opt = [o for o in out["options"] if o["ref"] == "GB55032-2022#4.2.2"][0]
        upd = record_choice(T_C, did, opt["option_id"], "张工", reason="按强制规范执行")
        self.assertEqual(upd["chosen_option_id"], opt["option_id"])
        self.assertEqual(upd["chosen_by"], "张工")
        self.assertEqual(upd["reason"], "按强制规范执行")
        replay = load_decision(T_C, did)
        self.assertEqual(replay["chosen_option_id"], opt["option_id"])
        self.assertEqual(replay["chosen_by"], "张工")
        self.assertEqual(len([json.loads(x) for x in files[0].read_text(encoding="utf-8")
                              .splitlines() if x.strip()]), 2)
        # 同一冲突再次出现：带出上次选择（可改选）
        out2, _, _ = Pipeline(tenant_id=T_C).check(self.QUERY)
        self.assertIsNotNone(out2["previous_choice"])
        self.assertEqual(out2["previous_choice"]["chosen_option_id"], opt["option_id"])
        self.assertEqual(out2["previous_choice"]["chosen_by"], "张工")
        marked = [o for o in out2["options"] if o.get("previously_chosen")]
        self.assertEqual([o["option_id"] for o in marked], [opt["option_id"]])
        # P3.1：改选不可选选项被拒（T_C 租户 chunk 无 strictness → unverifiable_against_mandatory_floor）
        other = [o for o in out2["options"] if o["option_id"] != opt["option_id"]][0]
        with self.assertRaises(ValueError) as ctx:
            record_choice(T_C, out2["decision_id"], other["option_id"], "李工", reason="改选")
        self.assertIn("unverifiable_against_mandatory_floor", str(ctx.exception))
        self.assertIsNone(load_decision(T_C, out2["decision_id"])["chosen_option_id"])
        r2 = load_decision(T_C, did)
        self.assertEqual(r2["chosen_option_id"], opt["option_id"])
        self.assertEqual(r2["chosen_by"], "张工")

    def test_record_choice_rejects_bad_inputs(self):
        opts = build_options([{
            "requirement_key": "inspection_batch_min_sample", "reason": "strictness_missing",
            "candidates": [FLOOR, CLIENT], "floor": [FLOOR],
        }])
        rec = log_conflict("acme", "q", "t", opts)
        did = rec["decision_id"]
        bad_opt = [o for o in opts if o["admissible"] is False][0]
        with self.assertRaises(ValueError) as ctx:
            record_choice("acme", did, bad_opt["option_id"], "张工")
        self.assertIn("not admissible", str(ctx.exception))
        self.assertIn("lower_than_mandatory_floor", str(ctx.exception))
        with self.assertRaises(ValueError):
            record_choice("acme", did, "OPT-999", "张工")
        with self.assertRaises(ValueError):
            record_choice("acme", "D-nope", opts[0]["option_id"], "张工")
        with self.assertRaises(ValueError):
            record_choice("acme", did, opts[0]["option_id"], "")
        # 日志写入 data/runtime/decisions/acme，清理
        try:
            delete_tenant("acme")
        except Exception:  # noqa: BLE001
            pass

    def test_decision_tenant_isolation(self):
        out, _, _ = Pipeline(tenant_id=T_C).check(self.QUERY)
        did = out["decision_id"]
        create_tenant(T_B)
        clear_cache()
        self.assertIsNone(load_decision(T_B, did))
        self.assertIsNone(find_previous_choice(T_B, self.QUERY))
        # 删除租户后决策日志一并清除，不可回放
        delete_tenant(T_C)
        self.assertIsNone(load_decision(T_C, did))


if __name__ == "__main__":
    unittest.main()

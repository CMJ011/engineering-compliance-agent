# -*- coding: utf-8 -*-
"""V2 P3.1：未知 strictness/不可比不得默认放行 + 选择后生成最终结论（resolve_decision / apply_choice）。"""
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
                              load_decision, log_conflict, record_choice,
                              resolve_decision)
from src.v2.search import clear_cache  # noqa: E402

COND = "检验批容量 91~150 的最小抽样数量"
OBLIG_COND = "检验批验收严格度（主控项目全部合格为最严基准）"
T_C = "t-p31-a"
T_E = "t-p31-e"


def _clean():
    clear_cache()
    for t in (T_C, T_E):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _chunk(**kw):
    c = {
        "chunk_id": "CHUNK#1", "tenant_id": "platform", "source_type": "standard",
        "authority_level": "national_standard", "binding_status": "recommended",
        "status": "in_force", "verification_status": "verified", "jurisdiction": "CN",
        "doc_id": "GB 50300-2013", "doc_title": "建筑工程施工质量验收统一标准",
        "doc_version": "2013", "version": "2013", "clause_no": "3.0.9",
        "issuer": "住房和城乡建设部", "scope": "全国", "effective_from": "2014-06-01",
        "effective_to": None, "text": "条文原文。", "source": "official_pdf",
        "requirement_key": None, "strictness": None, "client_requirement": False,
        "is_front_matter": False,
    }
    c.update(kw)
    return c


def _st(value, unit="件", condition=COND, direction="min"):
    return {"direction": direction, "value": value, "unit": unit,
            "condition": condition, "source": "manual"}


FLOOR_NUM = _chunk(
    chunk_id="SYNTH#FLOOR", authority_level="mandatory_engineering_code",
    binding_status="mandatory", doc_id="GB 55099-2099", doc_title="合成强制规范（synthetic）",
    doc_version="2099", version="2099", clause_no="4.9.1", verification_status="unverified",
    requirement_key="inspection_batch_min_sample", strictness=_st(6),
    text="检验批容量 91~150 时，最小抽样数量不应少于 6 件。")

FLOOR_OBLIG = _chunk(
    chunk_id="SYNTH#OBLIG", authority_level="mandatory_engineering_code",
    binding_status="mandatory", doc_id="GB 55032-2022", doc_title="合成强制规范（synthetic）",
    doc_version="2022", version="2022", clause_no="4.2.2",
    requirement_key="inspection_batch_acceptance", strictness=None,
    required_components=["主控项目", "一般项目"], text="检验批应包含主控项目和一般项目。")


class TestOptionAdmissibility(unittest.TestCase):
    def _opts(self, candidates, floor):
        return build_options([{
            "requirement_key": "inspection_batch_min_sample", "reason": "strictness_missing",
            "candidates": floor + candidates, "floor": floor,
        }])

    def test_strictness_none_is_inadmissible(self):
        pure_client = _chunk(chunk_id="C#NONE", tenant_id="acme", source_type="client_instruction",
                             authority_level="client_document", binding_status="client_binding",
                             requirement_key="inspection_batch_min_sample", strictness=None,
                             client_requirement=True, text="甲方要求按现场意见执行。")
        opts = self._opts([pure_client], [FLOOR_NUM])
        by_ref = {o["ref"]: o for o in opts}
        self.assertTrue(by_ref["SYNTH#FLOOR"]["admissible"])
        self.assertFalse(by_ref["C#NONE"]["admissible"])
        self.assertEqual(by_ref["C#NONE"]["admissible_reason"],
                         "unverifiable_against_mandatory_floor")

    def test_provable_greater_equal_lower_and_incomparable(self):
        cands = [
            _chunk(chunk_id="C#EQ", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness=_st(6), client_requirement=True),
            _chunk(chunk_id="C#HIGH", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness=_st(10), client_requirement=True),
            _chunk(chunk_id="C#LOW", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness=_st(5), client_requirement=True),
            _chunk(chunk_id="C#UNIT", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness=_st(8, unit="个"), client_requirement=True),
            _chunk(chunk_id="C#COND", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness=_st(8, condition="检验批容量 151~280 的最小抽样数量"),
                   client_requirement=True),
            _chunk(chunk_id="C#NOST", tenant_id="acme", requirement_key="inspection_batch_min_sample",
                   strictness={"direction": "min", "value": 9, "unit": "件",
                               "condition": COND},  # 缺有效 source → strictness_of None
                   client_requirement=True),
        ]
        by_ref = {o["ref"]: o for o in self._opts(cands, [FLOOR_NUM])}
        self.assertTrue(by_ref["SYNTH#FLOOR"]["admissible"])
        self.assertTrue(by_ref["C#EQ"]["admissible"])
        self.assertTrue(by_ref["C#HIGH"]["admissible"])
        self.assertFalse(by_ref["C#LOW"]["admissible"])
        self.assertEqual(by_ref["C#LOW"]["admissible_reason"], "lower_than_mandatory_floor")
        for ref in ("C#UNIT", "C#COND", "C#NOST"):
            self.assertFalse(by_ref[ref]["admissible"], ref)
            self.assertEqual(by_ref[ref]["admissible_reason"],
                             "unverifiable_against_mandatory_floor", ref)

    def test_qualitative_required_components_admissibility(self):
        full = _chunk(chunk_id="Q#FULL", tenant_id="acme", requirement_key="inspection_batch_acceptance",
                      required_components=["主控项目", "一般项目"], client_requirement=True)
        only_gen = _chunk(chunk_id="Q#GEN", tenant_id="acme", requirement_key="inspection_batch_acceptance",
                          required_components=["一般项目"], client_requirement=True)
        none = _chunk(chunk_id="Q#NONE", tenant_id="acme", requirement_key="inspection_batch_acceptance",
                      required_components=None, client_requirement=True)
        numeric = _chunk(chunk_id="Q#NUM", tenant_id="acme", requirement_key="inspection_batch_acceptance",
                         strictness=_st(3, unit="%", condition=OBLIG_COND), required_components=None,
                         client_requirement=True)
        opts = build_options([{
            "requirement_key": "inspection_batch_acceptance", "reason": "strictness_missing",
            "candidates": [FLOOR_OBLIG, full, only_gen, none, numeric],
            "floor": [FLOOR_OBLIG],
        }])
        by_ref = {o["ref"]: o for o in opts}
        self.assertTrue(by_ref["SYNTH#OBLIG"]["admissible"])
        self.assertTrue(by_ref["Q#FULL"]["admissible"])
        self.assertFalse(by_ref["Q#GEN"]["admissible"])
        self.assertEqual(by_ref["Q#GEN"]["admissible_reason"], "lower_than_mandatory_floor")
        for ref in ("Q#NONE", "Q#NUM"):
            self.assertFalse(by_ref[ref]["admissible"], ref)
            self.assertEqual(by_ref[ref]["admissible_reason"],
                             "unverifiable_against_mandatory_floor", ref)

    def test_no_floor_group_remains_admissible(self):
        c1 = _chunk(chunk_id="A#1", requirement_key="defect_liability_period")
        c2 = _chunk(chunk_id="A#2", requirement_key="defect_liability_period")
        opts = build_options([{"requirement_key": "defect_liability_period",
                               "reason": "strictness_missing",
                               "candidates": [c1, c2], "floor": []}])
        self.assertEqual(len(opts), 2)
        self.assertTrue(all(o["admissible"] for o in opts))

    def test_choice_rejected_when_unverifiable(self):
        _clean()
        try:
            c_none = _chunk(chunk_id="C#NONE", tenant_id="acme",
                            requirement_key="inspection_batch_min_sample",
                            strictness=None, client_requirement=True)
            c_high = _chunk(chunk_id="C#HIGH", tenant_id="acme",
                            requirement_key="inspection_batch_min_sample",
                            strictness=_st(10), client_requirement=True)
            opts = self._opts([c_none, c_high], [FLOOR_NUM])
            rec = log_conflict("acme", "q", "t", opts)
            by_ref = {o["ref"]: o for o in opts}
            with self.assertRaises(ValueError) as ctx:
                record_choice("acme", rec["decision_id"], by_ref["C#NONE"]["option_id"], "张工")
            self.assertIn("unverifiable_against_mandatory_floor", str(ctx.exception))
            fixed = record_choice("acme", rec["decision_id"],
                                  by_ref["C#HIGH"]["option_id"], "张工", reason="补充 strictness")
            self.assertEqual(fixed["chosen_option_id"], by_ref["C#HIGH"]["option_id"])
        finally:
            try:
                delete_tenant("acme")
            except Exception:  # noqa: BLE001
                pass


class TestResolveDecision(unittest.TestCase):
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

    def test_apply_choice_rejects_inadmissible(self):
        p = Pipeline(tenant_id=T_C)
        out, se, ce = p.check(self.QUERY)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        bad = [o for o in out["options"] if not o["admissible"]][0]
        with self.assertRaises(ValueError) as ctx:
            p.apply_choice(out["decision_id"], bad["option_id"], "张工", reason="试图选不可选项")
        self.assertIn("not admissible", str(ctx.exception))
        self.assertIn("unverifiable_against_mandatory_floor", str(ctx.exception))

    def test_apply_choice_generates_final_answer(self):
        p = Pipeline(tenant_id=T_C)
        out, se, ce = p.check(self.QUERY)
        floor_opt = [o for o in out["options"] if o["ref"] == "GB55032-2022#4.2.2"][0]
        res = p.apply_choice(out["decision_id"], floor_opt["option_id"], "张工",
                             reason="按强制规范执行")
        self.assertEqual(validate_output(res), [])
        self.assertEqual(res["gate"], "answer")
        self.assertTrue(res["resolved"])
        self.assertEqual(res["decision_id"], out["decision_id"])
        self.assertEqual(res["chosen_option_id"], floor_opt["option_id"])
        self.assertEqual(res["chosen_by"], "张工")
        self.assertIn("客户选择", res["answer"])
        self.assertIn("GB55032-2022", res["answer"] if "GB55032-2022" in res["answer"] else
                      res["clauses"][0]["doc"] + " " + res["clauses"][0]["doc_title"])
        self.assertIn(floor_opt["text"][:12], res["answer"])
        self.assertEqual(res["citations"], ["GB55032-2022#4.2.2"])
        self.assertEqual(res["clauses"][0]["chunk_id"], "GB55032-2022#4.2.2")
        self.assertEqual(res["chosen_option"]["ref"], "GB55032-2022#4.2.2")
        self.assertFalse(res["llm_used"])
        # 保留提醒：含客户选择提醒 + 其他并列选项（不可采用）
        codes = [r.get("code") for r in res["reminders"]]
        self.assertIn("client_choice_applied", codes)
        alts = [r for r in res["reminders"] if r.get("relation") == "alternative"]
        self.assertEqual(len(alts), 1)
        self.assertFalse(alts[0]["admissible"])
        self.assertEqual(alts[0]["admissible_reason"], "unverifiable_against_mandatory_floor")
        # 日志回放（最新记录含 resolved/answer/citations）
        rec = load_decision(T_C, out["decision_id"])
        self.assertTrue(rec["resolved"])
        self.assertEqual(rec["answer"], res["answer"])
        self.assertEqual(rec["citations"], ["GB55032-2022#4.2.2"])
        # 同 query 重跑：显示 previous_choice（含已选结论/引用）
        out2, se2, ce2 = p.check(self.QUERY)
        self.assertEqual(se2, [])
        self.assertEqual(ce2, [])
        prev = out2["previous_choice"]
        self.assertEqual(prev["chosen_option_id"], floor_opt["option_id"])
        self.assertEqual(prev["chosen_by"], "张工")
        self.assertEqual(prev["answer"], res["answer"])
        self.assertEqual(prev["citations"], ["GB55032-2022#4.2.2"])
        self.assertTrue(prev["resolved"])

    def test_resolve_then_change_choice_replay(self):
        # 两个都可采的选项：强制底线（min 6）与推荐性标准（min 6，与底线相等）
        c_rec = _chunk(chunk_id="SYNTH#REC", requirement_key="inspection_batch_min_sample",
                       strictness=_st(6), binding_status="recommended",
                       doc_id="GB 50300-2013", clause_no="3.0.9",
                       text="推荐性标准也要求最小抽样数量 6 件。")
        opts = build_options([{
            "requirement_key": "inspection_batch_min_sample", "reason": "equal_strictness_tie",
            "candidates": [FLOOR_NUM, c_rec], "floor": [FLOOR_NUM],
        }])
        self.assertTrue(all(o["admissible"] for o in opts))
        by_ref = {o["ref"]: o for o in opts}
        create_tenant(T_E)
        q = "检验批最小抽样数量取哪条"
        rec = log_conflict(T_E, q, "trace-e", opts)
        # 首次：resolve 选推荐性标准 → 生成答案并在同 query 记录 previous
        res = resolve_decision(T_E, rec["decision_id"], by_ref["SYNTH#REC"]["option_id"],
                               "张工", reason="按推荐性标准")
        self.assertEqual(validate_output(res), [])
        self.assertEqual(res["citations"], ["SYNTH#REC"])
        self.assertIn("推荐性标准也要求", res["answer"])
        prev = find_previous_choice(T_E, q)
        self.assertEqual(prev["chosen_option_id"], by_ref["SYNTH#REC"]["option_id"])
        self.assertEqual(prev["answer"], res["answer"])
        self.assertEqual(prev["citations"], ["SYNTH#REC"])
        # 同一冲突再次出现（新 decision_id）：带出上次选择，改选强制底线
        rec2 = log_conflict(T_E, q, "trace-e2", opts)
        self.assertIn("previous_choice", rec2)
        self.assertEqual(rec2["previous_choice"]["chosen_option_id"],
                         by_ref["SYNTH#REC"]["option_id"])
        upd = record_choice(T_E, rec2["decision_id"], by_ref["SYNTH#FLOOR"]["option_id"],
                            "李工", reason="改选强制底线")
        self.assertEqual(upd["chosen_option_id"], by_ref["SYNTH#FLOOR"]["option_id"])
        replay = load_decision(T_E, rec2["decision_id"])
        self.assertEqual(replay["chosen_option_id"], by_ref["SYNTH#FLOOR"]["option_id"])
        self.assertEqual(replay["chosen_by"], "李工")
        # 仅 record_choice（未调用 resolve）后，previous 也能给出最终结论/引用（resolved=False）
        prev2 = find_previous_choice(T_E, q)
        self.assertEqual(prev2["chosen_option_id"], by_ref["SYNTH#FLOOR"]["option_id"])
        self.assertIn("客户选择", prev2["answer"])
        self.assertEqual(prev2["citations"], ["SYNTH#FLOOR"])
        self.assertFalse(prev2["resolved"])
        # 再对该 decision 调 resolve 也能生成完整结论
        res2 = resolve_decision(T_E, rec2["decision_id"], by_ref["SYNTH#FLOOR"]["option_id"],
                                "李工", reason="改选强制底线")
        self.assertEqual(res2["citations"], ["SYNTH#FLOOR"])
        self.assertEqual(len([x for x in (ROOT / "data/runtime/decisions" / T_E).glob("*.jsonl")]), 1)


if __name__ == "__main__":
    unittest.main()

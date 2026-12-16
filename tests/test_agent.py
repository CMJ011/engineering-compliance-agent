# -*- coding: utf-8 -*-
"""V3 单 Agent（LLM 主链路）Mock 测试：Planner 选工具、Synthesizer 校验回退、
冲突不选边、无 LLM 回退、P4 隐私默认阻止/本地允许、子问题拆分。"""
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent import Agent, agent_enabled  # noqa: E402
from src.generate.llm_client import LLMClient, LLMError  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.tenancy.requirements import mark_requirement  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

Q_QA = "检验批质量验收合格应符合哪些规定"
Q_QA2 = "单位工程验收合格应符合哪些规定"
Q_REQ = "甲方要求只验收一般项目可以吗"
Q_CONFLICT = "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行"

GOOD_QA = (
    "按《建筑工程施工质量验收统一标准》第 5.0.1 条，检验批质量验收合格应满足："
    "主控项目抽样检验全部合格、一般项目检验合格，并具有完整的施工操作依据和质量验收记录。"
    "其余依据见依据栏。")
GOOD_REQ = (
    "不可执行：只验收一般项目缺少强制规范必需的主控项目（第 4.2.2 条），"
    "低于强制规范底线，不可采用。")

ENV_KEYS = ("AGENT_ENABLED", "ALLOW_EXTERNAL_LLM_FOR_PRIVATE",
            "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "USE_LLM")
T_PRIV = "t-agent-priv"
T_CONFLICT = "t-agent-conf"


class SeqLLM(LLMClient):
    """按阶段（Planner / Synthesizer 系统提示）弹回复；记录全部调用。"""

    def __init__(self, plan=None, synth=None, base_url="mock://local",
                 api_key="x", model="mock-agent"):
        super().__init__(base_url=base_url, api_key=api_key, model=model,
                         dotenv=False)
        self.plan = list(plan or [])
        self.synth = list(synth or [])
        self.calls = []

    @property
    def configured(self):
        return True

    def chat(self, system, user):
        self.calls.append((system, user))
        if "Planner" in system:
            if not self.plan:
                raise LLMError("no plan reply")
            r = self.plan.pop(0)
        else:
            if not self.synth:
                raise LLMError("no synth reply")
            r = self.synth.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def plan_search(q=Q_QA, subs=None):
    return json.dumps({
        "intent": "qa", "action": "search_knowledge", "query": q,
        "sub_queries": subs or [q], "reason": "规范条文问答",
    }, ensure_ascii=False)


def plan_requirement(q=Q_REQ, fields=None):
    return json.dumps({
        "intent": "requirement_check", "action": "check_requirement",
        "query": q, "sub_queries": [q],
        "requirement_fields": fields or {
            "requirement_key": "inspection_batch_acceptance",
            "components": {"included": ["一般项目"], "excluded": ["主控项目"]},
        },
        "reason": "判断甲方要求是否可执行",
    }, ensure_ascii=False)


def plan_conflict(q=Q_CONFLICT):
    return json.dumps({
        "intent": "qa", "action": "get_conflict_options", "query": q,
        "sub_queries": [q], "reason": "检查是否存在需客户选择的冲突",
    }, ensure_ascii=False)


def _clean():
    clear_cache()
    for t in (T_PRIV, T_CONFLICT):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _write_tenant_chunk(tid, chunk, mark=False):
    paths = create_tenant(tid)
    (paths["parsed"] / "sample.clauses.jsonl").write_text(
        json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")
    if mark:
        mark_requirement(tid, chunk["chunk_id"], {
            "requirement_source": "client_instruction", "requirement_id": "CR-C",
            "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
    clear_cache()


def _conflict_chunk(tid):
    return {
        "chunk_id": tid + "#Q#5.0", "tenant_id": tid,
        "source_type": "client_instruction", "authority_level": "client_document",
        "binding_status": "client_binding", "status": "in_force",
        "verification_status": "unverified", "jurisdiction": "project:" + tid,
        "doc_id": "CR-01", "doc_version": "2026",
        "doc_title": "甲方现场要求（synthetic）", "version": "2026", "clause_no": "5.0",
        "text": "检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。",
        "requirement_key": "inspection_batch_acceptance", "strictness": None,
        "client_requirement": False, "is_front_matter": False,
    }


class TestAgentBase(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        # 测试隔离：本地 .env 可显式开启私有外部 LLM，但单元测试默认验证“未授权即阻断”
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "false"
        _clean()

    def tearDown(self):
        _clean()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # ---- Planner 选工具 + Synthesizer 生成带引用回答 ----
    def test_planner_selects_search_tool_and_synthesizer_with_citations(self):
        llm = SeqLLM(plan=[plan_search()], synth=[GOOD_QA])
        out, se, ce = Agent(use_llm=True, llm=llm).check(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertTrue(out["llm_used"])
        self.assertTrue(out["answer_llm_used"])
        self.assertEqual(out["model"], "mock-agent")
        self.assertIsNone(out["fallback"])
        self.assertEqual(out["answer"], GOOD_QA)
        self.assertEqual(out["citations"], Pipeline(use_llm=False).run(Q_QA)["citations"])
        self.assertIn("5.0.1", out["answer"])
        self.assertIn("GB50300-2013#5.0.1", out["primary_citations"])
        self.assertTrue(out["supporting_citations"])
        plan_step = [x for x in out["tool_trace"] if x["step"] == "plan"][0]
        self.assertTrue(plan_step["llm"])
        self.assertEqual(plan_step["action"], "search_knowledge")
        tool_step = [x for x in out["tool_trace"] if x["step"] == "tool"][0]
        self.assertEqual(tool_step["tool"], "search_knowledge")
        self.assertEqual(tool_step["gate"], "answer")
        self.assertEqual(len(out["tool_trace"]), 4)   # plan -> tool -> verify -> synthesizer
        self.assertEqual(len(llm.calls), 2)

    def test_planner_selects_requirement_tool_and_extracts_fields(self):
        llm = SeqLLM(plan=[plan_requirement()], synth=[GOOD_REQ])
        out, se, ce = Agent(use_llm=True, llm=llm).check(Q_REQ)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["requirement_check"]["executable"], False)
        self.assertIn("GB55032-2022#4.2.2", out["citations"])
        self.assertTrue(out["answer_llm_used"])
        self.assertTrue(out["answer"].startswith("不可执行"))
        plan_step = [x for x in out["tool_trace"] if x["step"] == "plan"][0]
        self.assertEqual(plan_step["action"], "check_requirement")
        self.assertEqual(
            plan_step["requirement_fields"]["requirement_key"],
            "inspection_batch_acceptance")
        tool_step = [x for x in out["tool_trace"] if x["step"] == "tool"][0]
        self.assertEqual(tool_step["tool"], "check_requirement")
        self.assertIs(tool_step["requirement_executable"], False)
        self.assertIsNone(out["fallback"])

    def test_planner_partial_fields_do_not_break_rule_parse(self):
        # Planner 只给出不完整字段（condition），规则自由文本解析仍成功 → 规则判定生效
        llm = SeqLLM(plan=[plan_requirement(fields={"condition": "只验收一般项目"})],
                     synth=[GOOD_REQ])
        out, se, ce = Agent(use_llm=True, llm=llm).check(Q_REQ)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["requirement_check"]["executable"], False)
        self.assertIn("GB55032-2022#4.2.2", out["citations"])

    def test_planner_fields_used_when_rule_parse_fails(self):
        # 规则自由文本解析失败时，Planner 抽取字段作为 extractor fallback；
        # 未知组件仍整体拒绝（不静默过滤，LLM 不能绕过目录）。
        q = "甲方要求这个验收范围调整一下可以吗"
        plan = plan_requirement(
            q=q, fields={"requirement_key": "inspection_batch_acceptance",
                         "components": {"included": ["一般项目"],
                                        "excluded": ["主控项目"]}})
        llm = SeqLLM(plan=[plan], synth=[GOOD_REQ])
        out, se, ce = Agent(use_llm=True, llm=llm).check(q)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["requirement_check"]["executable"], False)
        self.assertEqual(out["requirement_check"]["parsed"].get("extract_source"), "llm")
        self.assertIn("GB55032-2022#4.2.2", out["citations"])

        q2 = "甲方要求这个验收范围调整一下可以吗"
        bad_plan = plan_requirement(
            q=q2, fields={"requirement_key": "inspection_batch_acceptance",
                          "components": {"included": ["地下室"],
                                         "excluded": ["主控项目"]}})
        llm2 = SeqLLM(plan=[bad_plan], synth=[GOOD_REQ])
        out2, se2, ce2 = Agent(use_llm=True, llm=llm2).check(q2)
        self.assertEqual(se2, [])
        self.assertEqual(out2["requirement_check"]["executable"], None)
        self.assertIn(out2["gate"], ("clarify",))
        self.assertTrue(out2["fallback"])

    def test_requirement_verdict_contradiction_falls_back(self):
        bad = "可以执行：只验收一般项目符合第 4.2.2 条要求。"
        llm = SeqLLM(plan=[plan_requirement()], synth=[bad, bad])
        out = Agent(use_llm=True, llm=llm).run(Q_REQ)
        self.assertEqual(out["gate"], "answer")
        self.assertEqual(out["requirement_check"]["executable"], False)
        self.assertFalse(out["answer_llm_used"])
        self.assertIn("verdict_contradiction", out["fallback"])
        self.assertTrue(out["answer"].startswith("不可执行"))
        self.assertIn("4.2.2", out["citations"][0])

    def test_planner_sub_queries_split_and_merge(self):
        llm = SeqLLM(plan=[plan_search(subs=[Q_QA, Q_QA2])], synth=[GOOD_QA])
        out, se, ce = Agent(use_llm=True, llm=llm).check(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        tools = [x for x in out["tool_trace"] if x["step"] == "tool"]
        self.assertEqual(len(tools), 2)
        self.assertGreaterEqual(len(out["citations"]), 8)
        self.assertIn("GB50300-2013#5.0.1", out["citations"])
        self.assertIn("GB50300-2013#5.0.4", out["citations"])
        self.assertTrue(out["answer_llm_used"])

    def test_planner_clarify_action(self):
        plan = json.dumps({"intent": "clarify", "action": "clarify",
                           "query": "这个怎么办", "sub_queries": ["这个怎么办"],
                           "reason": "问题过于含糊"}, ensure_ascii=False)
        llm = SeqLLM(plan=[plan], synth=[])
        out, se, _ = Agent(use_llm=True, llm=llm).check("这个怎么办")
        self.assertEqual(out["gate"], "clarify")
        self.assertEqual(se, [])
        self.assertEqual(out["clauses"], [])
        self.assertEqual(len(llm.calls), 1)   # 不调用工具/合成
        self.assertTrue(out["tool_trace"][-1]["skipped"])

    # ---- 校验失败：重试一次 / 回退 ----
    def test_fabricated_number_verifier_retry_then_fallback(self):
        bad1 = "合格点率不低于 88% 即为合格，见第 5.0.1 条。其余依据见依据栏。"
        bad2 = "合格点率不低于 77% 即为合格，见第 5.0.1 条。其余依据见依据栏。"
        llm = SeqLLM(plan=[plan_search()], synth=[bad1, bad2])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        tpl = Pipeline(use_llm=False).run(Q_QA)
        self.assertEqual(out["answer"], tpl["answer"])
        self.assertFalse(out["answer_llm_used"])
        self.assertIn("value_fabricated", out["fallback"])
        self.assertEqual(len(llm.calls), 3)   # planner + 2 synth attempts
        verifies = [x for x in out["tool_trace"] if x["step"] == "verify"]
        self.assertEqual(len(verifies), 2)
        self.assertTrue(all(not v["ok"] for v in verifies))
        self.assertTrue(any("value_fabricated" in e for v in verifies for e in v["errors"]))

    def test_verifier_retry_once_then_success(self):
        bad = "合格点率不低于 88% 即为合格，见第 5.0.1 条。其余依据见依据栏。"
        llm = SeqLLM(plan=[plan_search()], synth=[bad, GOOD_QA])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertEqual(out["answer"], GOOD_QA)
        self.assertTrue(out["answer_llm_used"])
        self.assertIsNone(out["fallback"])
        verifies = [x for x in out["tool_trace"] if x["step"] == "verify"]
        self.assertEqual([v["ok"] for v in verifies], [False, True])
        self.assertEqual(len(llm.calls), 3)

    def test_invalid_clause_ref_falls_back(self):
        bad = ("依据《建筑工程施工质量验收统一标准》第 5.0.1 条及第 9.9.9 条，"
               "检验批质量验收应合格。其余依据见依据栏。")
        llm = SeqLLM(plan=[plan_search()], synth=[bad, bad])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertFalse(out["answer_llm_used"])
        self.assertIn("clause_ref_invalid", out["fallback"])
        self.assertEqual(out["answer"], Pipeline(use_llm=False).run(Q_QA)["answer"])

    def test_fabricated_standard_number_falls_back(self):
        bad = ("依据《建筑工程施工质量验收统一标准》第 5.0.1 条及 GB 55099-2099，"
               "检验批质量验收应合格。其余依据见依据栏。")
        llm = SeqLLM(plan=[plan_search()], synth=[bad, bad])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertFalse(out["answer_llm_used"])
        self.assertIn("standard_ref_invalid", out["fallback"])
        self.assertNotIn("55099", out["answer"])

    def test_supporting_hint_required(self):
        bad = ("按《建筑工程施工质量验收统一标准》第 5.0.1 条，检验批质量验收合格要求"
               "主控项目抽样检验全部合格。")
        llm = SeqLLM(plan=[plan_search()], synth=[bad, bad])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertFalse(out["answer_llm_used"])
        self.assertIn("missing_supporting_hint", out["fallback"])

    # ---- 无 LLM / 未配置 / planner 失败回退 ----
    def test_no_llm_falls_back_deterministic(self):
        out, se, ce = Agent(use_llm=False).check(Q_QA)
        tpl = Pipeline(use_llm=False).run(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertFalse(out["llm_used"])
        self.assertFalse(out["answer_llm_used"])
        self.assertEqual(out["fallback"], "agent_disabled")
        self.assertEqual(out["answer"], tpl["answer"])
        self.assertEqual(out["citations"], tpl["citations"])
        self.assertEqual(out["model"], "")

    def test_unconfigured_llm_falls_back(self):
        c = LLMClient(dotenv=False)
        self.assertFalse(c.configured)
        out = Agent(use_llm=True, llm=c).run(Q_QA)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["fallback"], "not_configured")
        self.assertEqual(out["answer"], Pipeline(use_llm=False).run(Q_QA)["answer"])

    def test_agent_enabled_env_can_disable(self):
        os.environ["AGENT_ENABLED"] = "false"
        self.assertFalse(agent_enabled())
        llm = SeqLLM(plan=[plan_search()], synth=[GOOD_QA])
        out = Agent(llm=llm).run(Q_QA)   # use_llm=None → 读 AGENT_ENABLED
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["fallback"], "agent_disabled")
        self.assertEqual(llm.calls, [])
        os.environ["AGENT_ENABLED"] = "true"
        self.assertTrue(agent_enabled())

    def test_planner_error_falls_back(self):
        llm = SeqLLM(plan=[LLMError("boom")], synth=[GOOD_QA])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["fallback"], "llm_error")
        self.assertEqual(len(llm.calls), 1)
        self.assertEqual(out["answer"], Pipeline(use_llm=False).run(Q_QA)["answer"])

    def test_planner_invalid_json_uses_heuristic_then_synthesizer(self):
        llm = SeqLLM(plan=["not a json {..."], synth=[GOOD_QA])
        out = Agent(use_llm=True, llm=llm).run(Q_QA)
        self.assertEqual(out["fallback"], "planner_invalid_json")
        self.assertTrue(out["answer_llm_used"])
        self.assertTrue(any(x.get("step") == "plan_fallback" for x in out["tool_trace"]))
        self.assertEqual(out["answer"], GOOD_QA)
        self.assertEqual(len(llm.calls), 2)

    # ---- 冲突：LLM 不得选边站 ----
    def test_conflict_llm_cannot_choose_side(self):
        _write_tenant_chunk(T_CONFLICT, _conflict_chunk(T_CONFLICT), mark=True)
        llm = SeqLLM(plan=[plan_conflict()],
                     synth=["应选择 OPT-2，按甲方要求执行。"],
                     base_url="http://127.0.0.1:11434/v1", api_key="",
                     model="local-mock")
        out, se, ce = Agent(tenant_id=T_CONFLICT, use_llm=True, llm=llm).check(Q_CONFLICT)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "conflict")
        self.assertEqual(out["clauses"], [])
        self.assertEqual(out["citations"], [])
        self.assertEqual(len(out["options"]), 2)
        self.assertEqual({o["ref"] for o in out["options"]},
                         {"GB55032-2022#4.2.2", T_CONFLICT + "#Q#5.0"})
        self.assertIn("冲突", out["answer"])
        self.assertNotIn("OPT-2", out["answer"])
        self.assertEqual(out["fallback"], "conflict_requires_client_choice")
        self.assertFalse(out["answer_llm_used"])
        self.assertEqual(len(llm.calls), 1)   # 只调 Planner；Synthesizer 被跳过
        synth_steps = [x for x in out["tool_trace"] if x["step"] == "synthesizer"]
        self.assertTrue(synth_steps and synth_steps[0]["skipped"])

    # ---- P4 隐私：私有租户 + 外部 LLM 默认阻止；本地模型允许 ----
    def _private_tenant(self):
        chunk = {
            "chunk_id": T_PRIV + "#PRIV#1", "tenant_id": T_PRIV,
            "source_type": "client_standard", "authority_level": "enterprise_standard",
            "binding_status": "recommended", "status": "in_force",
            "verification_status": "unverified", "jurisdiction": "enterprise:" + T_PRIV,
            "doc_id": "Q/PRIV 001", "doc_version": "2026",
            "doc_title": "私有企业标准（synthetic）", "version": "2026",
            "clause_no": "1.0", "text": "内部食堂菜谱保密信息 PRIVATE-MARKER-XYZ。",
            "requirement_key": None, "strictness": None,
            "client_requirement": False, "is_front_matter": False,
        }
        _write_tenant_chunk(T_PRIV, chunk)

    def test_private_external_llm_blocked_no_request_body(self):
        self._private_tenant()
        llm = SeqLLM(plan=[plan_search()], synth=[GOOD_QA],
                     base_url="https://api.example.invalid/v1", api_key="sk-test",
                     model="external-model")
        out = Agent(tenant_id=T_PRIV, use_llm=True, llm=llm).run(Q_QA)
        self.assertEqual(out["fallback"], "privacy_blocked_external_llm")
        self.assertFalse(out["llm_used"])
        self.assertEqual(llm.calls, [])   # 外部 LLM 调用 0 次；私有内容不进请求体
        plan_step = [x for x in out["tool_trace"] if x["step"] == "plan"][0]
        self.assertEqual(plan_step["reason"], "privacy_blocked_external_llm")
        self.assertNotIn("PRIVATE-MARKER-XYZ",
                         json.dumps(out["tool_trace"], ensure_ascii=False))

    def test_private_existing_p4_env_flag_restores_external_allow(self):
        self._private_tenant()
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "true"
        llm = SeqLLM(plan=[plan_search()], synth=[GOOD_QA],
                     base_url="https://api.example.invalid/v1", api_key="sk-test",
                     model="external-model")
        out = Agent(tenant_id=T_PRIV, use_llm=True, llm=llm).run(Q_QA)
        self.assertIsNone(out["fallback"])
        self.assertTrue(out["llm_used"])
        self.assertTrue(out["answer_llm_used"])
        self.assertGreaterEqual(len(llm.calls), 2)
        # 最小必要：不相关的私有库内容不进入请求体
        self.assertTrue(all("PRIVATE-MARKER-XYZ" not in user for _, user in llm.calls))

    def test_local_model_allowed_for_private_tenant(self):
        self._private_tenant()
        llm = SeqLLM(plan=[plan_search()], synth=[GOOD_QA],
                     base_url="http://127.0.0.1:11434/v1", api_key="",
                     model="local-qwen2.5")
        out, se, ce = Agent(tenant_id=T_PRIV, use_llm=True, llm=llm).check(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(out["gate"], "answer")
        self.assertTrue(out["llm_used"])
        self.assertTrue(out["answer_llm_used"])
        self.assertIsNone(out["fallback"])
        self.assertEqual(llm.base_url, "http://127.0.0.1:11434/v1")
        self.assertTrue(all("PRIVATE-MARKER-XYZ" not in user for _, user in llm.calls))


if __name__ == "__main__":
    unittest.main()

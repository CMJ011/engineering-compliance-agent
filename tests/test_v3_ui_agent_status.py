# -*- coding: utf-8 -*-
"""V3 UI/API 状态：Agent 字段存在与类型、platform 允许 / demo-acme 隐私阻断、
bootstrap 状态结构、前端静态 JS/HTML 真实字段绑定（非硬编码假标签）。"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import web.server as srv  # noqa: E402
from src.agent import Agent  # noqa: E402
from src.generate.llm_client import LLMClient, LLMError  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402


@contextmanager
def demo_acme_tenant():
    """确保 demo-acme 演示租户存在：干净 clone 中临时创建并在结束后清理；
    已有真实 demo-acme 时绝不删除。"""
    p = ROOT / "tenants" / "demo-acme"
    created = False
    if not p.is_dir():
        create_tenant("demo-acme")
        clear_cache()
        created = True
    try:
        yield
    finally:
        if created:
            try:
                delete_tenant("demo-acme")
            except Exception:  # noqa: BLE001
                pass
            clear_cache()

Q_QA = "检验批容量是 100 时，最小抽样数量是多少"
Q_REQ = "甲方要求只验收一般项目可以吗"
GOOD_QA = "按《建筑工程施工质量验收统一标准》第 3.0.9 条及已核对表 3.0.9，100 落在 91~150 区间，最小抽样数量为 8。"
GOOD_REQ = "不可执行：只验收一般项目缺少强制规范必需的主控项目（第 4.2.2 条），低于强制规范底线，不可采用。"
ENV_KEYS = ("AGENT_ENABLED", "ALLOW_EXTERNAL_LLM_FOR_PRIVATE",
            "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "USE_LLM")


class StageLLM(LLMClient):
    def __init__(self, plan, synth, base_url="mock://local", api_key="x",
                 model="mock-agent"):
        super().__init__(base_url=base_url, api_key=api_key, model=model, dotenv=False)
        self.plan = list(plan)
        self.synth = list(synth)
        self.calls = []

    @property
    def configured(self):
        return True

    def chat(self, system, user):
        self.calls.append((system, user))
        bucket = self.plan if "Planner" in system else self.synth
        if not bucket:
            raise LLMError("no reply")
        r = bucket.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


PLAN_QA = json.dumps({"intent": "qa", "action": "search_knowledge", "query": Q_QA,
                      "sub_queries": [Q_QA], "reason": "规范条文问答"},
                     ensure_ascii=False)
PLAN_REQ = json.dumps({
    "intent": "requirement_check", "action": "check_requirement", "query": Q_REQ,
    "sub_queries": [Q_REQ],
    "requirement_fields": {"requirement_key": "inspection_batch_acceptance",
                           "components": {"included": ["一般项目"], "excluded": ["主控项目"]}},
    "reason": "要求可执行性判断"}, ensure_ascii=False)


def assert_agent_fields(tc, out):
    """标准 Agent 字段存在且类型正确。"""
    for k in ("llm_used", "answer_llm_used"):
        tc.assertIn(k, out)
        tc.assertIsInstance(out[k], bool, k)
    tc.assertIsInstance(out.get("model"), str)
    tc.assertIsInstance(out.get("llm_roles"), list)
    for r in out.get("llm_roles") or []:
        tc.assertIsInstance(r, str)
    tc.assertIsInstance(out.get("tool_trace"), list)
    tc.assertIn("fallback", out)
    tc.assertTrue(out["fallback"] is None or isinstance(out["fallback"], str))
    tc.assertIsInstance(out.get("agent_version"), str)
    tc.assertIsInstance(out.get("answer"), str)
    tc.assertIsInstance(out.get("clauses"), list)
    tc.assertIsInstance(out.get("citations"), list)
    tc.assertIsInstance(out.get("primary_citations"), list)
    tc.assertIsInstance(out.get("supporting_citations"), list)
    tc.assertIn(out.get("gate"), ("answer", "clarify", "fallback", "conflict"))


class TestAgentFieldTypesAndPassages(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        # 测试隔离：本地 .env 可显式开启私有外部 LLM，但单元测试默认验证“未授权即阻断”
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "false"

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_platform_llm_allowed_fields(self):
        llm = StageLLM([PLAN_QA], [GOOD_QA], model="deepseek-flash")
        out, se, ce = Agent(tenant_id="platform", llm=llm, use_llm=True).check(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        assert_agent_fields(self, out)
        self.assertTrue(out["llm_used"])
        self.assertTrue(out["answer_llm_used"])
        self.assertEqual(out["model"], "deepseek-flash")
        self.assertEqual(out["llm_roles"], ["planner", "synthesizer"])
        self.assertIsNone(out["fallback"])
        self.assertTrue(out["tool_trace"])
        self.assertEqual(out["agent_version"], "single-agent-v1")

    def test_demo_acme_privacy_blocked_fields(self):
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "false"
        llm = StageLLM([PLAN_QA], [GOOD_QA],
                       base_url="https://api.example.invalid/v1",
                       api_key="sk-test", model="deepseek-flash")
        with demo_acme_tenant():
            out, se, ce = Agent(tenant_id="demo-acme", llm=llm, use_llm=True).check(Q_QA)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        assert_agent_fields(self, out)
        self.assertFalse(out["llm_used"])
        self.assertFalse(out["answer_llm_used"])
        self.assertEqual(out["fallback"], "privacy_blocked_external_llm")
        self.assertEqual(out["llm_roles"], [])
        self.assertEqual(llm.calls, [])          # 外部 LLM 0 次调用
        self.assertEqual(out["gate"], "answer")
        self.assertTrue(out["citations"])

    def test_agent_disabled_and_not_configured_fallbacks(self):
        out = Agent(tenant_id="platform", use_llm=False).run(Q_QA)
        assert_agent_fields(self, out)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["fallback"], "agent_disabled")

        os.environ.pop("LLM_BASE_URL", None)
        os.environ.pop("LLM_API_KEY", None)
        os.environ.pop("LLM_MODEL", None)
        with patch("src.generate.llm_client.load_env", lambda *a, **k: set()):
            c = LLMClient(dotenv=False)
        out2 = Agent(tenant_id="platform", llm=c, use_llm=True).run(Q_QA)
        assert_agent_fields(self, out2)
        self.assertFalse(out2["llm_used"])
        self.assertEqual(out2["fallback"], "not_configured")
        self.assertEqual(out2["model"], "")


class TestBootstrapAgentStatus(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_bootstrap_agent_block_and_old_privacy_fields(self):
        b = srv._bootstrap()
        app = b["app"]
        self.assertIn("privacy", app)
        for k in ("private_external_allowed", "use_llm", "agent_enabled"):
            self.assertIn(k, app["privacy"])
        self.assertIn("agent", app)
        a = app["agent"]
        self.assertIsInstance(a["enabled"], bool)
        self.assertIsInstance(a["llm_configured"], bool)
        self.assertIsInstance(a["model"], str)
        self.assertIsInstance(a["local_model"], bool)
        self.assertIn(a["provider"], ("", "local", "external"))
        self.assertIsInstance(a["external_allowed_for_private"], bool)
        self.assertIsInstance(a["use_llm_env"], bool)
        # UI 测试数来自验收日志（真实数据）
        v3_log = ROOT / "eval" / "acceptance" / "01_unittest.log"
        self.assertTrue(v3_log.exists(), "eval/acceptance/01_unittest.log 缺失")
        m = re.search(r"Ran\s+(\d+)\s+tests", v3_log.read_text(encoding="utf-8"))
        self.assertIsNotNone(m)
        self.assertEqual(b["stats"]["tests"], int(m.group(1)))
        self.assertEqual(b["app"]["tests"], int(m.group(1)))
        self.assertEqual(srv._tests_count(), int(m.group(1)))
        # 不暴露任何密钥字段
        dumped = json.dumps(b, ensure_ascii=False)
        self.assertNotIn("api_key", dumped)
        self.assertNotIn("sk-", dumped)

    def test_bootstrap_unconfigured_and_agent_off(self):
        for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            os.environ.pop(k, None)
        os.environ["AGENT_ENABLED"] = "false"
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "false"
        os.environ["USE_LLM"] = "false"
        with patch.object(srv, "load_env", lambda *a, **k: set()):
            b = srv._bootstrap()
        a = b["app"]["agent"]
        self.assertFalse(a["enabled"])
        self.assertFalse(b["app"]["privacy"]["agent_enabled"])
        self.assertFalse(a["llm_configured"])
        self.assertEqual(a["model"], "")
        self.assertEqual(a["provider"], "")
        self.assertFalse(a["local_model"])
        self.assertFalse(a["external_allowed_for_private"])
        self.assertFalse(b["app"]["privacy"]["private_external_allowed"])


class TestApiReturnsAgentFields(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        # 测试隔离：本地 .env 可显式开启私有外部 LLM，但单元测试默认验证“未授权即阻断”
        os.environ["ALLOW_EXTERNAL_LLM_FOR_PRIVATE"] = "false"

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_api_ask_and_requirement_agent_field_types(self):
        def make_agent(tenant_id="platform", **kw):
            if tenant_id == "platform":
                # /api/ask 与 /api/requirement 可能先后使用，给足回复池
                llm = StageLLM([PLAN_QA, PLAN_REQ], [GOOD_QA, GOOD_REQ],
                               model="mock-agent")
            else:
                llm = StageLLM([PLAN_QA], [GOOD_QA],
                               base_url="https://api.example.invalid/v1",
                               api_key="sk-test", model="mock-agent")
            return Agent(tenant_id=tenant_id, llm=llm, use_llm=True)

        with patch.object(srv, "Agent", make_agent):
            r1 = srv._api_ask({"tenant_id": "platform", "query": Q_QA})
            self.assertTrue(r1["ok"])
            out1 = r1["result"]
            assert_agent_fields(self, out1)
            self.assertTrue(out1["llm_used"])
            self.assertEqual(r1["schema_errors"], [])
            self.assertEqual(r1["check_errors"], [])

            r2 = srv._api_requirement({"tenant_id": "platform", "text": Q_REQ})
            self.assertTrue(r2["ok"])
            out2 = r2["result"]
            assert_agent_fields(self, out2)
            self.assertTrue(out2["answer_llm_used"])
            self.assertIs(out2.get("executable"), False)
            self.assertEqual(r2["schema_errors"], [])
            self.assertEqual(r2["check_errors"], [])

    def test_api_ask_demo_acme_privacy_blocked(self):
        def make_agent(tenant_id="platform", **kw):
            llm = StageLLM([PLAN_QA], [GOOD_QA],
                           base_url="https://api.example.invalid/v1",
                           api_key="sk-test", model="deepseek-flash")
            return Agent(tenant_id=tenant_id, llm=llm, use_llm=True)

        with demo_acme_tenant():
            with patch.object(srv, "Agent", make_agent):
                r = srv._api_ask({"tenant_id": "demo-acme", "query": Q_QA})
        out = r["result"]
        assert_agent_fields(self, out)
        self.assertFalse(out["llm_used"])
        self.assertFalse(out["answer_llm_used"])
        self.assertEqual(out["fallback"], "privacy_blocked_external_llm")
        self.assertEqual(out["model"], "deepseek-flash")


class TestFrontendStaticAgentStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")
        cls.html = (ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")
        cls.css = (ROOT / "web" / "static" / "app.css").read_text(encoding="utf-8")

    def test_html_has_agent_status_nodes(self):
        # 单工作区纯白问答封面：侧栏私有资料上传/Agent 状态 + 居中封面提问 + 对话区
        for el_id in ("agentStatus", "uploadSection", "uploadBtn",
                      "uploadRole", "fileInput", "coverView", "chatView",
                      "messages", "askForm", "askInput", "askBtn",
                      "suggestions", "newChatBtn", "sessionList",
                      "projectSelect", "newProjectBtn", "projectModal",
                      "documentList", "docModal",
                      "authOverlay", "authForm", "authSkip", "logoutBtn"):
            self.assertIn(f'id="{el_id}"', self.html)
        # 前端不再暴露资料域/租户选择器；不显示隐私/回退提示横幅与文案
        for removed in ("tenantSelect", "tenantList", "资料域", "select-tenant",
                        "privacyBanner", "modelPill", "agentPrivacyLimit",
                        "modeText", "agent-privacy-note"):
            self.assertNotIn(removed, self.html)
        for token in ("探索合规的答案之境", "新会话", "知识范围 · 标准库 + 你提供的文件",
                      "上传私有文件", "composer", "cover-controls", "hero-badge"):
            self.assertIn(token, self.html, token)
        for removed_id in ("sideAgent", "statRow", "sideTests", "view-dashboard",
                           "view-check", "view-decisions", "evidencePanel",
                           "decisionsList", "modalRoot"):
            self.assertNotIn(f'id="{removed_id}"', self.html)
        for removed_text in ("INDEXED CLAUSES", "HUMAN ANNOTATIONS", "TEST SUITE",
                             "平台 576", "576", "283"):
            self.assertNotIn(removed_text, self.html)
        self.assertNotIn("默认不调用外部 LLM", self.html)
        self.assertNotIn("规则判定 · 不调用外部 LLM", self.html)

    def test_js_reads_real_backend_fields_not_hardcoded(self):
        for token in ("result.llm_used", "result.llm_roles", "result.fallback",
                      "result.model", "result.answer_llm_used",
                      "result.tool_trace", "agent.llm_configured",
                      "agent.enabled", "agent.model", "agent.local_model",
                      "agent.external_allowed_for_private", "app.agent",
                      "agentMetaText", "agentStepsBlock",
                      "查看步骤", "规则回退", "LLM · ",
                      "未配置", "result.clauses", "result.options",
                      "/api/ask", "/api/choice", "/api/upload",
                      "/api/sessions", "/api/session",
                      "/api/auth/status", "/api/auth/login",
                      "/api/projects", "/api/documents", "/api/document",
                      "workspace_tenant", "sessionStorage",
                      "source-origin", "你提供的文件", "标准库",
                      "data-agent-meta"):
            self.assertIn(token, self.js, token)
        # 单工作区前端：不展示资料域选择器、数据库统计、隐私提示横幅、决策日志接口
        for removed in ("app.tests || stats.tests", "sideTests", "statRow",
                        "/api/decisions", "INDEXED CLAUSES", "HUMAN ANNOTATIONS",
                        "TEST SUITE", "tenantSelect", "tenantList", "select-tenant",
                        "agentDomain", "privacyBanner", "modelPill",
                        "agentPrivacyLimit", "privacyNotice", "私有内容未外发",
                        "privacy_blocked_external_llm", "agent-privacy-note"):
            self.assertNotIn(removed, self.js, removed)
        for removed in ("INDEXED CLAUSES", "HUMAN ANNOTATIONS", "TEST SUITE", "资料域"):
            self.assertNotIn(removed, self.html, removed)
        # 不得硬编码假模型名或旧的固定文案
        self.assertNotIn("deepseek-flash", self.js)
        self.assertNotIn("RULE ENGINE", self.js)
        self.assertNotIn("deepseek-flash", self.html)
        # 折叠区只渲染 tool_trace 字段中的步骤；plan 成功时不展示 Planner 的自由 reason 文本
        self.assertIn("Array.isArray(result.tool_trace)", self.js)
        step_fn = self.js.split("function agentStepText")[1].split("function agentStepsBlock")[0]
        self.assertIn("step.sub_queries.length", step_fn)
        self.assertIn("step.ok === false && step.reason", step_fn)
        self.assertNotIn("step.sub_queries.join", step_fn)
        self.assertNotIn("requirement_fields", self.js)
        # 白底、封面布局、步骤折叠样式；数据库统计与隐私提示样式不进入前端
        self.assertIn(".agent-status", self.css)
        self.assertIn(".agent-steps", self.css)
        self.assertIn("background: #ffffff", self.css)
        self.assertIn(".cover", self.css)
        self.assertIn(".composer", self.css)
        for removed in ("stats.platform_chunks", "INDEXED CLAUSES", "HUMAN ANNOTATIONS",
                        "TEST SUITE", "/api/decisions"):
            self.assertNotIn(removed, self.js, removed)

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_app_js_syntax_with_node(self):
        r = subprocess.run([shutil.which("node"), "--check",
                            str(ROOT / "web" / "static" / "app.js")],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""web/server.py 后端接线回归：/api/ask、/api/requirement、/api/choice 走 Agent（不改静态前端）。"""
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import web.server as srv  # noqa: E402


class FakeAgent:
    created = []

    def __init__(self, tenant_id="platform", **kw):
        self.tenant_id = tenant_id
        self.kw = kw
        FakeAgent.created.append(self)

    def check(self, query):
        return ({"answer": "agent-ask", "gate": "answer"}, [], [])

    def check_requirement(self, text):
        return ({"answer": "agent-req", "gate": "answer"}, [], [])

    def apply_choice(self, decision_id, option_id, chosen_by, reason=""):
        return {"answer": "agent-choice", "gate": "answer",
                "decision_id": decision_id, "option_id": option_id,
                "chosen_by": chosen_by, "reason": reason}


class TestWebServerAgentWiring(unittest.TestCase):
    def setUp(self):
        FakeAgent.created = []
        self.p = patch.object(srv, "Agent", FakeAgent)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_api_ask_uses_agent(self):
        res = srv._api_ask({"tenant_id": "platform", "query": "检验批质量验收合格应符合哪些规定"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["result"]["answer"], "agent-ask")
        self.assertEqual(FakeAgent.created[-1].tenant_id, "platform")

    def test_api_requirement_uses_agent(self):
        res = srv._api_requirement({"tenant_id": "platform", "text": "甲方要求只验收一般项目"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["result"]["answer"], "agent-req")

    def test_api_choice_uses_agent(self):
        res = srv._api_choice({"tenant_id": "platform", "decision_id": "D-1",
                               "option_id": "OPT-1", "chosen_by": "张工",
                               "reason": "按规范"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["result"]["answer"], "agent-choice")
        self.assertEqual(res["result"]["decision_id"], "D-1")

    def test_static_files_and_agent_wiring(self):
        # 静态目录保持 5 个文件；server.py 不再硬编码 use_llm=False，且经 Agent 入口
        files = sorted(p.name for p in (ROOT / "web" / "static").iterdir())
        self.assertEqual(files, ["app.css", "app.js", "favicon.ico", "favicon.svg", "index.html"])
        src = (ROOT / "web" / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("use_llm=False", src)
        self.assertIn("Agent(tenant_id=tid)", src)


if __name__ == "__main__":
    unittest.main()

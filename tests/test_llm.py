# -*- coding: utf-8 -*-
"""B-17：LLMClient（OpenAI-compatible）+ mock；LLM 只做语言层，失败回退模板。"""
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import LLMClient, LLMError, MockLLMClient  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402

ENV_KEYS = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")
Q = "检验批质量验收合格应符合哪些规定"
GOOD_REPLY = ("按《建筑工程施工质量验收统一标准》第 5.0.1 条，检验批质量验收合格应满足："
              "主控项目抽样检验全部合格，一般项目检验合格，并具有完整的施工操作依据和质量验收记录。")


class TestLLMClient(unittest.TestCase):
    def test_not_configured_without_env(self):
        saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
        try:
            c = LLMClient()
            self.assertFalse(c.configured)
            with self.assertRaises(LLMError):
                c.chat("s", "u")
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v

    def test_configured_from_env(self):
        saved = {k: os.environ.get(k) for k in ENV_KEYS}
        try:
            os.environ["LLM_BASE_URL"] = "https://example.invalid/v1/"
            os.environ["LLM_API_KEY"] = "sk-test"
            os.environ["LLM_MODEL"] = "test-model"
            c = LLMClient()
            self.assertTrue(c.configured)
            self.assertEqual(c.base_url, "https://example.invalid/v1")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_mock_records_calls(self):
        m = MockLLMClient(reply="ok")
        self.assertTrue(m.configured)
        self.assertEqual(m.chat("s", "u"), "ok")
        self.assertEqual(len(m.calls), 1)

    def test_env_example_has_placeholders_only(self):
        t = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("LLM_BASE_URL=", t)
        self.assertIn("replace-with-your-key", t)
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", gi.splitlines())


class TestPipelineLLM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Pipeline()          # 模板基线
        cls.tpl, _, _ = cls.base.check(Q)

    def test_default_is_template_no_llm(self):
        out, _, _ = self.base.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertIsNone(out["llm_fallback"])

    def test_good_reply_used_and_checks_pass(self):
        p = Pipeline(llm=MockLLMClient(reply=GOOD_REPLY), use_llm=True)
        out, se, ce = p.check(Q)
        self.assertTrue(out["llm_used"])
        self.assertIsNone(out["llm_fallback"])
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertTrue(out["answer"].startswith(GOOD_REPLY[:20]))
        # 引用条文不变（LLM 不能改 citations）
        self.assertEqual(out["citations"], self.tpl["citations"])

    def test_fabricated_number_falls_back_to_template(self):
        p = Pipeline(llm=MockLLMClient(reply="合格点率不低于 88% 即为合格，见第 5.0.1 条。"), use_llm=True)
        out, _, _ = p.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "value_fabricated")
        self.assertEqual(out["answer"], self.tpl["answer"])

    def test_invalid_clause_ref_falls_back(self):
        p = Pipeline(llm=MockLLMClient(reply="详见第 9.9.9 条。"), use_llm=True)
        out, _, _ = p.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "clause_ref_invalid")

    def test_llm_error_falls_back(self):
        p = Pipeline(llm=MockLLMClient(error=LLMError("boom")), use_llm=True)
        out, _, _ = p.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "llm_error")
        self.assertEqual(out["answer"], self.tpl["answer"])

    def test_empty_reply_falls_back(self):
        p = Pipeline(llm=MockLLMClient(reply="   "), use_llm=True)
        out, _, _ = p.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "llm_empty")

    def test_unconfigured_llm_falls_back(self):
        saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}
        try:
            p = Pipeline(llm=None, use_llm=True)
            out, _, _ = p.check(Q)
            self.assertFalse(out["llm_used"])
            self.assertEqual(out["llm_fallback"], "not_configured")
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

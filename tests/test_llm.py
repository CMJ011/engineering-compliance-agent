# -*- coding: utf-8 -*-
"""B-17：LLMClient（OpenAI-compatible）+ .env 解析 + USE_LLM 开关 + mock 回退；不联网。"""
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import (LLMClient, LLMError, MockLLMClient,  # noqa: E402
                                     load_env, mask_key, use_llm_env)
from src.generate.pipeline import Pipeline  # noqa: E402

ENV_KEYS = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "USE_LLM")
Q = "检验批质量验收合格应符合哪些规定"
GOOD_REPLY = ("按《建筑工程施工质量验收统一标准》第 5.0.1 条，检验批质量验收合格应满足："
              "主控项目抽样检验全部合格，一般项目检验合格，并具有完整的施工操作依据和质量验收记录。")


def _clear_env():
    return {k: os.environ.pop(k, None) for k in ENV_KEYS}


def _restore(saved):
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


class TestLLMClient(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)

    def tearDown(self):
        _restore(self.saved)

    def test_not_configured_without_env(self):
        c = LLMClient(dotenv=False)
        self.assertFalse(c.configured)
        with self.assertRaises(LLMError):
            c.chat("s", "u")

    def test_configured_from_env(self):
        os.environ["LLM_BASE_URL"] = "https://example.invalid/v1/"
        os.environ["LLM_API_KEY"] = "sk-test"
        os.environ["LLM_MODEL"] = "test-model"
        c = LLMClient(dotenv=False)
        self.assertTrue(c.configured)
        self.assertEqual(c.base_url, "https://example.invalid/v1")

    def test_remote_without_key_not_configured(self):
        c = LLMClient(base_url="https://example.invalid/v1", api_key="", model="m", dotenv=False)
        self.assertFalse(c.configured)

    def test_local_ollama_keyless_allowed(self):
        c = LLMClient(base_url="http://localhost:11434/v1", api_key="", model="qwen2.5:7b",
                      dotenv=False)
        self.assertTrue(c.configured)
        c2 = LLMClient(base_url="http://127.0.0.1:11434/v1", api_key="", model="m", dotenv=False)
        self.assertTrue(c2.configured)

    def test_repr_and_mask_do_not_leak_key(self):
        secret = "sk-supersecret-1234567890"
        c = LLMClient(base_url="https://x.invalid/v1", api_key=secret, model="m", dotenv=False)
        self.assertNotIn(secret, repr(c))
        self.assertNotIn(secret, mask_key(secret))
        self.assertTrue(mask_key(secret).startswith("sk-"))

    def test_use_llm_env_flag_default_false(self):
        self.assertFalse(use_llm_env())
        os.environ["USE_LLM"] = "true"
        self.assertTrue(use_llm_env())
        os.environ["USE_LLM"] = "0"
        self.assertFalse(use_llm_env())

    def test_load_env_parses_and_keeps_existing(self):
        d = tempfile.mkdtemp()
        p = pathlib.Path(d) / ".env"
        p.write_text('# comment\nTEST_LLM_A="hello"\nTEST_LLM_B=world\nBADLINE\n', encoding="utf-8")
        os.environ["TEST_LLM_A"] = "keep-me"
        try:
            keys = load_env(p, override=False)
            self.assertEqual(keys, {"TEST_LLM_A", "TEST_LLM_B"})
            self.assertEqual(os.environ["TEST_LLM_A"], "keep-me")   # 不覆盖已有
            self.assertEqual(os.environ["TEST_LLM_B"], "world")
            load_env(p, override=True)
            self.assertEqual(os.environ["TEST_LLM_A"], "hello")
        finally:
            os.environ.pop("TEST_LLM_A", None)
            os.environ.pop("TEST_LLM_B", None)

    def test_mock_records_calls(self):
        m = MockLLMClient(reply="ok")
        self.assertTrue(m.configured)
        self.assertEqual(m.chat("s", "u"), "ok")
        self.assertEqual(len(m.calls), 1)

    def test_env_example_has_placeholders_only(self):
        t = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("LLM_BASE_URL=https://api.deepseek.com", t)
        self.assertIn("LLM_MODEL=deepseek-flash", t)
        self.assertIn("deepseek-v4-pro", t)
        self.assertIn("replace-with-your-key", t)
        self.assertIn("USE_LLM=false", t)
        self.assertNotIn("api.example.com", t)
        self.assertNotIn("deepseek-chat", t)
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", gi.splitlines())


class TestPipelineLLM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Pipeline(use_llm=False)
        cls.tpl, _, _ = cls.base.check(Q)

    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}

    def tearDown(self):
        _restore(self.saved)

    def test_default_is_template_no_llm(self):
        out, _, _ = self.base.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertIsNone(out["llm_fallback"])

    def test_use_llm_env_enables_switch(self):
        os.environ["USE_LLM"] = "true"
        p = Pipeline(llm=MockLLMClient(reply=GOOD_REPLY))
        self.assertTrue(p.use_llm)
        out, _, _ = p.check(Q)
        self.assertTrue(out["llm_used"])

    def test_explicit_false_overrides_env(self):
        os.environ["USE_LLM"] = "true"
        p = Pipeline(llm=MockLLMClient(reply=GOOD_REPLY), use_llm=False)
        self.assertFalse(p.use_llm)

    def test_good_reply_used_and_checks_pass(self):
        p = Pipeline(llm=MockLLMClient(reply=GOOD_REPLY), use_llm=True)
        out, se, ce = p.check(Q)
        self.assertTrue(out["llm_used"])
        self.assertIsNone(out["llm_fallback"])
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertTrue(out["answer"].startswith(GOOD_REPLY[:20]))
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
        # 置空（而非删除）以防读取本地 .env 后联网
        for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            os.environ[k] = ""
        p = Pipeline(llm=None, use_llm=True)
        out, _, _ = p.check(Q)
        self.assertFalse(out["llm_used"])
        self.assertEqual(out["llm_fallback"], "not_configured")


if __name__ == "__main__":
    unittest.main()

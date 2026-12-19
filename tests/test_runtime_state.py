# -*- coding: utf-8 -*-
"""本地运行时：会话持久化、脱敏使用日志与可选本地账号。"""
import json
import os
import tempfile
import unittest
import pathlib

from src.runtime import auth as auth_store
from src.runtime import sessions as sessions_store
from src.runtime import usage as usage_store


class RuntimeStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("COMPLIANCE_RUNTIME_DIR")
        os.environ["COMPLIANCE_RUNTIME_DIR"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("COMPLIANCE_RUNTIME_DIR", None)
        else:
            os.environ["COMPLIANCE_RUNTIME_DIR"] = self.old
        self.tmp.cleanup()

    def test_sessions_persist_list_load_save_delete(self):
        rec = sessions_store.create_session("tenant-test")
        sid = rec["session_id"]
        self.assertTrue(sid.startswith("s_"))
        sessions_store.append_message("tenant-test", sid, {
            "role": "user", "text": "本项目工期是多少天？", "tenant": "tenant-test"})
        sessions_store.append_message("tenant-test", sid, {
            "role": "assistant", "query": "本项目工期是多少天？",
            "tenant": "tenant-test", "result": {"answer": "120 天"}})
        items = sessions_store.list_sessions("tenant-test")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["message_count"], 2)
        self.assertIn("工期", items[0]["title"])
        loaded = sessions_store.get_session("tenant-test", sid)
        self.assertEqual(len(loaded["messages"]), 2)
        saved = sessions_store.save_messages("tenant-test", sid, [
            {"role": "user", "text": "只保留这一条", "tenant": "tenant-test"}])
        self.assertEqual(saved["title"], "本项目工期是多少天？")
        self.assertEqual(len(sessions_store.get_session("tenant-test", sid)["messages"]), 1)
        self.assertTrue(sessions_store.delete_session("tenant-test", sid))
        self.assertIsNone(sessions_store.get_session("tenant-test", sid))

    def test_session_id_validation_blocks_path_escape(self):
        with self.assertRaises(ValueError):
            sessions_store.create_session("../outside")
        self.assertIsNone(sessions_store.get_session("tenant-test", "../etc"))
        self.assertFalse(sessions_store.delete_session("tenant-test", "../../x"))

    def test_usage_log_is_redacted_and_no_api_key(self):
        rec = usage_store.log_usage(
            "tenant-test",
            "联系 13800138000，邮箱 a@b.com，key sk-1234567890abcdefghijklmnop，api_key=secretvalue123",
            {"gate": "answer", "llm_used": True, "model": "deepseek-flash",
             "llm_roles": ["planner"], "fallback": None, "citations": ["A#1"]},
             latency_ms=12.34, session_id="s_0123456789abcdef")
        path = usage_store.usage_file()
        self.assertTrue(path.exists())
        raw = path.read_text(encoding="utf-8")
        self.assertNotIn("13800138000", raw)
        self.assertNotIn("a@b.com", raw)
        self.assertNotIn("sk-1234567890abcdefghijklmnop", raw)
        self.assertNotIn("secretvalue123", raw)
        self.assertEqual(rec["gate"], "answer")
        self.assertTrue(rec["llm_used"])
        self.assertEqual(rec["citations"], 1)

    def test_auth_register_login_verify_logout_and_password_hash(self):
        self.assertFalse(auth_store.has_users())
        with self.assertRaises(ValueError):
            auth_store.register("a", "123456")
        with self.assertRaises(ValueError):
            auth_store.register("测试账号", "123")
        auth_store.register("资料员小王", "secret123")
        self.assertTrue(auth_store.has_users())
        with self.assertRaises(ValueError):
            auth_store.register("第二个人", "secret123")
        self.assertFalse(auth_store.verify_password("资料员小王", "wrong"))
        self.assertTrue(auth_store.verify_password("资料员小王", "secret123"))
        with self.assertRaises(ValueError):
            auth_store.login("资料员小王", "wrong")
        token = auth_store.login("资料员小王", "secret123")
        self.assertEqual(auth_store.verify_token(token), "资料员小王")
        auth_store.logout(token)
        self.assertIsNone(auth_store.verify_token(token))
        users = json.loads((pathlib.Path(self.tmp.name) / "users.json").read_text(encoding="utf-8"))
        raw = json.dumps(users, ensure_ascii=False)
        self.assertNotIn("secret123", raw)
        self.assertIn("password_hash", raw)


if __name__ == "__main__":
    unittest.main()

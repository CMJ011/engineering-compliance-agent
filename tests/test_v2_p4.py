# -*- coding: utf-8 -*-
"""V2 P4：隐私开关（ALLOW_EXTERNAL_LLM_FOR_PRIVATE 默认 false）+ 日志/输出脱敏（P 组）。"""
import json
import os
import pathlib
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import LLMClient, LLMError, MockLLMClient  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402
from src.generate.privacy import (ALLOW_ENV, BLOCKED,  # noqa: E402
                                  EXPLICIT_ALLOWED, LOCAL_ALLOWED, PLATFORM_ALLOWED,
                                  USE_DISABLED, llm_privacy_decision)
from src.generate.redact import redact_text  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant  # noqa: E402
from src.tenancy.requirements import mark_requirement  # noqa: E402
from src.v2.decisions import (find_previous_choice, load_decision,  # noqa: E402
                              record_choice)
from src.v2.search import clear_cache  # noqa: E402

COND = "检验批容量 91~150 的最小抽样数量"
T = "t-p4-a"
T_C = "t-p4-c"
MARKER = "PRIVATE_MARKER_9F3A"
Q_LLM = "本项目检验批容量 91~150 的最小抽样数量按 10 件控制，能否执行？"
EXTRACT_REPLY = json.dumps({
    "requirement_key": "inspection_batch_min_sample", "direction": "min",
    "value": 10, "unit": "件", "condition": COND, "executable": True})


def _ext_llm(reply=EXTRACT_REPLY):
    llm = MockLLMClient(reply=reply)
    llm.base_url = "https://api.mock.invalid/v1"
    return llm


def _local_llm(reply=EXTRACT_REPLY, url="http://localhost:11434/v1"):
    llm = MockLLMClient(reply=reply)
    llm.base_url = url
    return llm


def _clean():
    clear_cache()
    for t in (T, T_C):
        try:
            delete_tenant(t)
        except Exception:  # noqa: BLE001
            pass


def _write_tenant(tid, chunks):
    paths = create_tenant(tid)
    if chunks:
        (paths["parsed"] / "sample.clauses.jsonl").write_text(
            "\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n",
            encoding="utf-8")


class TestPrivacyDecision(unittest.TestCase):
    def test_decision_matrix(self):
        with patch.dict(os.environ, {ALLOW_ENV: "false"}):
            self.assertEqual(llm_privacy_decision(T, False, "https://api.x/v1"),
                             (False, USE_DISABLED))
            self.assertEqual(llm_privacy_decision(T, True, "https://api.x/v1"),
                             (False, BLOCKED))
            self.assertEqual(llm_privacy_decision(T, True, "http://localhost:11434/v1"),
                             (True, LOCAL_ALLOWED))
            self.assertEqual(llm_privacy_decision(T, True, "http://127.0.0.1:11434/v1"),
                             (True, LOCAL_ALLOWED))
            self.assertEqual(llm_privacy_decision("platform", True, "https://api.x/v1"),
                             (True, PLATFORM_ALLOWED))
        with patch.dict(os.environ, {ALLOW_ENV: "true"}):
            self.assertEqual(llm_privacy_decision(T, True, "https://api.x/v1"),
                             (True, EXPLICIT_ALLOWED))

    def test_env_example_has_flag_default_false(self):
        txt = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false", txt)
        self.assertIn("replace-with-your-key", txt)
        self.assertNotIn("sk-", txt)


class TestPrivacyBlocking(unittest.TestCase):
    def setUp(self):
        _clean()
        _write_tenant(T, [{
            "chunk_id": T + "#Q#4.2", "tenant_id": T, "source_type": "client_standard",
            "authority_level": "enterprise_standard", "binding_status": "recommended",
            "status": "in_force", "verification_status": "unverified",
            "jurisdiction": "enterprise:" + T, "doc_id": "Q/ACME 001", "doc_version": "2026",
            "doc_title": "企业标准（synthetic）", "version": "2026", "clause_no": "4.2",
            "text": "检验批最小抽样数量按企业标准执行。" + MARKER,
            "requirement_key": "inspection_batch_min_sample",
            "strictness": {"direction": "min", "value": 10, "unit": "件",
                           "condition": COND, "source": "manual"},
            "client_requirement": False, "is_front_matter": False,
        }])
        clear_cache()
        self.addCleanup(_clean)

    def test_default_tenant_external_llm_blocked(self):
        with patch.dict(os.environ, {ALLOW_ENV: "false", "USE_LLM": "true"}):
            llm = _ext_llm()
            out, se, ce = Pipeline(tenant_id=T, llm=llm, use_llm=True).check(Q_LLM)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(llm.calls, [])                     # 调用 0 次
        ex = out["requirement_check"]["extraction"]
        self.assertFalse(ex["llm_used"])
        self.assertEqual(ex["fallback"], "privacy_blocked_external_llm")
        self.assertEqual(ex["source"], "rule")
        self.assertEqual(out["requirement_check"]["parsed"].get("reason"), "missing_structure")
        self.assertEqual(out["gate"], "clarify")
        self.assertNotIn(MARKER, json.dumps(llm.calls, ensure_ascii=False))

    def test_cli_tenant_use_llm_not_bypassed(self):
        env = dict(os.environ)
        env.update({
            "LLM_BASE_URL": "https://api.example.invalid/v1",
            "LLM_API_KEY": "sk-p4testkey1234567890",
            "LLM_MODEL": "test-model",
            "USE_LLM": "true",
            ALLOW_ENV: "false",
        })
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools/run_requirement_check.py"),
             "--tenant", T, "--use-llm", "--text", Q_LLM],
            capture_output=True, text=True, cwd=str(ROOT), env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["executable"], None)
        self.assertEqual(d["extraction"]["fallback"], "privacy_blocked_external_llm")
        self.assertFalse(d["extraction"]["llm_used"])
        self.assertEqual(d["validation_errors"], [])
        self.assertNotIn("sk-p4testkey1234567890", r.stdout)
        self.assertNotIn("Authorization", r.stdout)

    def test_flag_true_allows_external_minimal_content(self):
        with patch.dict(os.environ, {ALLOW_ENV: "true"}):
            llm = _ext_llm()
            out, se, ce = Pipeline(tenant_id=T, llm=llm, use_llm=True).check(Q_LLM)
        self.assertEqual(se, [])
        self.assertEqual(ce, [])
        self.assertEqual(len(llm.calls), 1)
        ex = out["requirement_check"]["extraction"]
        self.assertTrue(ex["llm_used"])
        self.assertEqual(ex["source"], "llm")
        self.assertEqual(ex["privacy"], EXPLICIT_ALLOWED)
        self.assertIsNone(ex["fallback"])
        # 最小必要内容：只发用户要求原文，不发私有库条文（marker 不得出现）
        body = llm.calls[0][1]
        self.assertIn("按 10 件控制", body)
        self.assertNotIn(MARKER, body)

    def test_localhost_allowed_without_flag(self):
        with patch.dict(os.environ, {ALLOW_ENV: "false"}):
            for url in ("http://localhost:11434/v1", "http://127.0.0.1:11434/v1"):
                llm = _local_llm(url=url)
                out, se, ce = Pipeline(tenant_id=T, llm=llm, use_llm=True).check(Q_LLM)
                self.assertEqual(se, [], url)
                self.assertEqual(ce, [], url)
                self.assertEqual(len(llm.calls), 1, url)
                ex = out["requirement_check"]["extraction"]
                self.assertTrue(ex["llm_used"], url)
                self.assertEqual(ex["privacy"], LOCAL_ALLOWED, url)

    def test_platform_only_still_uses_llm(self):
        with patch.dict(os.environ, {ALLOW_ENV: "false"}):
            llm = _ext_llm()
            out, se, ce = Pipeline(llm=llm, use_llm=True).check(Q_LLM)
            self.assertEqual(se, [])
            self.assertEqual(ce, [])
            self.assertEqual(len(llm.calls), 1)
            ex = out["requirement_check"]["extraction"]
            self.assertTrue(ex["llm_used"])
            self.assertEqual(ex["privacy"], PLATFORM_ALLOWED)
            # 平台普通问答（_try_llm 语言层改写）仍可用
            llm2 = _ext_llm(reply="依据已核对表格按规范要求执行。")
            out2, se2, ce2 = Pipeline(llm=llm2, use_llm=True).check(
                "检验批容量是 100 时，最小抽样数量是多少")
            self.assertEqual(se2, [])
            self.assertEqual(ce2, [])
            self.assertEqual(out2["gate"], "answer")
            self.assertTrue(out2["llm_used"])
            self.assertEqual(out2.get("llm_privacy"), PLATFORM_ALLOWED)
            self.assertGreaterEqual(len(llm2.calls), 1)

    def test_tenant_non_requirement_path_never_calls_external_llm(self):
        with patch.dict(os.environ, {ALLOW_ENV: "true", "USE_LLM": "true"}):
            llm = _ext_llm()
            p = Pipeline(tenant_id=T, llm=llm, use_llm=True)
            out, se, ce = p.check("检验批容量 91~150 的最小抽样数量是多少")
            self.assertEqual(se, [])
            self.assertEqual(ce, [])
            self.assertEqual(llm.calls, [])          # 租户合并路径不调用 LLM
            self.assertFalse(out["llm_used"])


class TestRedactionAndNoKey(unittest.TestCase):
    def test_redact_text_patterns(self):
        raw = ("联系 13812345678 身份证 110101199001011234 邮箱 zhangsan@example.com "
               "key sk-abcdefgh12345678 Authorization: Bearer abcdefgh123456 api_key=mysecret99")
        s = redact_text(raw)
        for secret in ("13812345678", "110101199001011234", "zhangsan@example.com",
                       "sk-abcdefgh12345678", "abcdefgh123456", "mysecret99"):
            self.assertNotIn(secret, s)
        self.assertIn("138****5678", s)
        self.assertIn("110" + "*" * 11 + "1234", s)
        self.assertIn("z***@example.com", s)
        self.assertIn("sk-***", s)
        self.assertIn("***", s)
        # 普通文本不受影响
        self.assertEqual(redact_text("检验批容量 91~150 的最小抽样数量为 8 件。"),
                         "检验批容量 91~150 的最小抽样数量为 8 件。")

    def test_llm_repr_and_error_have_no_key(self):
        key = "sk-supersecret1234567890"
        llm = LLMClient(base_url="https://api.mock.invalid/v1", api_key=key,
                        model="test-model", dotenv=False)
        self.assertNotIn(key, repr(llm))
        self.assertIn("***", repr(llm))
        with patch("src.generate.llm_client.urllib.request.urlopen",
                   side_effect=Exception("boom Authorization: Bearer " + key)):
            with self.assertRaises(LLMError) as ctx:
                llm.chat("s", "u")
        msg = str(ctx.exception)
        self.assertNotIn(key, msg)
        self.assertNotIn("Bearer " + key, msg)
        self.assertIn("***", msg)

    def test_decision_log_redacts_pii_and_secrets(self):
        _clean()
        try:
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
                "requirement_source": "client_instruction", "requirement_id": "CR-P4",
                "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
            clear_cache()
            pii = (" 联系人 13812345678 身份证 110101199001011234 "
                   "sk-abcdefgh12345678 Authorization: Bearer abcdefgh123456")
            q = "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行" + pii
            out, se, ce = Pipeline(tenant_id=T_C).check(q)
            self.assertEqual(se, [])
            self.assertEqual(ce, [])
            self.assertEqual(out["gate"], "conflict")
            did = out["decision_id"]
            rec = load_decision(T_C, did)
            self.assertIsNotNone(rec)
            blob = json.dumps(rec, ensure_ascii=False)
            for secret in ("13812345678", "110101199001011234",
                           "sk-abcdefgh12345678", "abcdefgh123456"):
                self.assertNotIn(secret, blob)
            self.assertIn("138****5678", blob)
            self.assertIn("110" + "*" * 11 + "1234", blob)
            self.assertIn("sk-***", blob)
            # 日志文件原始内容也不能含密钥/手机号/身份证
            files = list((ROOT / "data" / "runtime" / "decisions" / T_C).glob("*.jsonl"))
            self.assertEqual(len(files), 1)
            file_text = files[0].read_text(encoding="utf-8")
            for secret in ("13812345678", "110101199001011234", "sk-abcdefgh12345678",
                           "abcdefgh123456"):
                self.assertNotIn(secret, file_text)
            # 脱敏后仍可按原始 query 命中 previous_choice
            floor_opt = [o for o in out["options"] if o["admissible"]][0]
            record_choice(T_C, did, floor_opt["option_id"], "张工", reason="选择")
            prev = find_previous_choice(T_C, q)
            self.assertIsNotNone(prev)
            self.assertEqual(prev["chosen_option_id"], floor_opt["option_id"])
        finally:
            _clean()


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client —— 只做语言层改写，不裁决优先级、不改引用/数字。

配置（系统环境变量或仓库根目录 .env；优先级：显式入参 > 系统环境变量 > .env）：
    LLM_BASE_URL   例如 https://api.deepseek.com（本地 Ollama 如 http://localhost:11434/v1）
    LLM_API_KEY    本地 Ollama 可留空
    LLM_MODEL      例如 deepseek-flash（备选 deepseek-v4-pro）/ qwen2.5:7b
    USE_LLM        true/1 开启语言层改写（默认 False：模板基线）
    ALLOW_EXTERNAL_LLM_FOR_PRIVATE  true/1 显式授权租户私有内容发外部 LLM（默认 False；
                   私有内容默认不外发；本地 URL 无需开关；见 src/generate/privacy.py）

安全：不打印、不记录密钥；不得复用 Hermes 自身凭证；.env 不入 Git。
"""
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request

from src.generate.redact import redact_text

ROOT = pathlib.Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "0.0.0.0")


def load_env(path=None, override=False):
    """简单解析 .env（KEY=VALUE），默认不覆盖已有系统环境变量。返回加载的键名集合（不含值）。"""
    p = pathlib.Path(path) if path else ENV_FILE
    if not p.exists():
        return set()
    loaded = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if not k:
            continue
        if override or k not in os.environ:
            os.environ[k] = v
        loaded.add(k)
    return loaded


def use_llm_env():
    """READ USE_LLM 开关（默认 False）。"""
    return os.environ.get("USE_LLM", "").strip().lower() in ("1", "true", "yes", "on")


def is_local_url(url):
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except Exception:  # noqa: BLE001
        return False
    return host in _LOCAL_HOSTS


def mask_key(key):
    """只用于日志/输出脱敏：绝不返回明文 key。"""
    if not key:
        return "(none)"
    if len(key) <= 8:
        return "***"
    return key[:3] + "***" + key[-2:]


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, base_url=None, api_key=None, model=None, timeout=30, dotenv=True):
        if dotenv:
            load_env()
        self.base_url = (base_url if base_url is not None
                         else os.environ.get("LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("LLM_API_KEY", "")
        self.model = model if model is not None else os.environ.get("LLM_MODEL", "")
        self.timeout = timeout

    def __repr__(self):
        return "LLMClient(base_url=%r, model=%r, api_key=%s)" % (
            self.base_url, self.model, mask_key(self.api_key))

    @property
    def configured(self):
        if not (self.base_url and self.model):
            return False
        if self.api_key:
            return True
        # 本地 Ollama 等服务允许无 key
        return is_local_url(self.base_url)

    def chat(self, system, user):
        if not self.configured:
            raise LLMError("LLM not configured: set LLM_BASE_URL / LLM_MODEL "
                           "(+ LLM_API_KEY if remote)")
        url = self.base_url + "/chat/completions"
        payload = {
            "model": self.model,
            "temperature": 0.0,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            raise LLMError("request failed: %s" % redact_text(str(e)))
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:  # noqa: BLE001
            raise LLMError("bad response shape")


class MockLLMClient(LLMClient):
    """离线桩：给定回复或异常；记录调用次数。不读 .env、不联网。"""

    def __init__(self, reply="", error=None):
        super().__init__(base_url="mock://local", api_key="mock", model="mock", dotenv=False)
        self.reply = reply
        self.error = error
        self.calls = []

    @property
    def configured(self):
        return True

    def chat(self, system, user):
        self.calls.append((system, user))
        if self.error is not None:
            raise self.error
        return self.reply

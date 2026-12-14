# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client —— 只做语言层改写，不裁决优先级、不改引用/数字。

配置（环境变量；不复用 Hermes 自身凭证）：
    LLM_BASE_URL   例如 https://api.example.com/v1
    LLM_API_KEY
    LLM_MODEL      例如 deepseek-chat

测试默认用 MockLLMClient：不联网、不需要密钥。
"""
import json
import os
import urllib.request


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, base_url=None, api_key=None, model=None, timeout=30):
        self.base_url = (base_url if base_url is not None
                         else os.environ.get("LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("LLM_API_KEY", "")
        self.model = model if model is not None else os.environ.get("LLM_MODEL", "")
        self.timeout = timeout

    @property
    def configured(self):
        return bool(self.base_url and self.api_key and self.model)

    def chat(self, system, user):
        if not self.configured:
            raise LLMError("LLM not configured: set LLM_BASE_URL / LLM_API_KEY / LLM_MODEL")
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
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            raise LLMError("request failed: %s" % e)
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:  # noqa: BLE001
            raise LLMError("bad response shape")


class MockLLMClient(LLMClient):
    """离线桩：给定回复或异常；记录调用次数。"""

    def __init__(self, reply="", error=None):
        super().__init__(base_url="mock://local", api_key="mock", model="mock")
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

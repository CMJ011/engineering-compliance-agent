# -*- coding: utf-8 -*-
"""P4：隐私开关 —— 私有内容（tenant != platform）默认不外发外部 LLM。

语义（唯一判定入口 `llm_privacy_decision`）：
  · 默认禁止：tenant != platform 且 LLM 为外部（非本机 URL）且
    ALLOW_EXTERNAL_LLM_FOR_PRIVATE 未显式开启 → **不调用外部 LLM**，
    私有内容不进入请求体；即使 USE_LLM=true 也一样。回退规则，fallback 标记
    `privacy_blocked_external_llm`。
  · 显式授权：ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true（true/1/yes/on）且 USE_LLM 开启
    → 允许发送**最小必要**内容（requirement_check 只发用户要求原文；QA 只发 1~2 条主依据原文，不发整个私有库）。
  · 本地模型（localhost / 127.0.0.1 / ::1 / 0.0.0.0）无需开关，始终放行（视为本地）。
  · 平台-only（tenant_id=platform）不受影响，仍按 USE_LLM 控制。
"""
import os

from src.generate.llm_client import is_local_url, load_env

ALLOW_ENV = "ALLOW_EXTERNAL_LLM_FOR_PRIVATE"
LOCAL_ALLOWED = "local_model_allowed"
PLATFORM_ALLOWED = "platform_content_allowed"
EXPLICIT_ALLOWED = "explicit_allow_external_private"
BLOCKED = "privacy_blocked_external_llm"
USE_DISABLED = "use_llm_disabled"

_TRUTHY = ("1", "true", "yes", "on")


def allow_external_llm_for_private():
    v = os.environ.get(ALLOW_ENV)
    if v is None:
        load_env()
        v = os.environ.get(ALLOW_ENV, "")
    return str(v).strip().lower() in _TRUTHY


def llm_privacy_decision(tenant_id, use_llm, base_url):
    """返回 (allowed: bool, reason: str)。所有 LLM 入口都必须调用本函数。"""
    if not use_llm:
        return False, USE_DISABLED
    if is_local_url(base_url):
        return True, LOCAL_ALLOWED
    if tenant_id == "platform":
        return True, PLATFORM_ALLOWED
    if allow_external_llm_for_private():
        return True, EXPLICIT_ALLOWED
    return False, BLOCKED

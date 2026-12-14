# -*- coding: utf-8 -*-
"""P4：日志/输出/异常脱敏（纯函数，无外部依赖）。

- API key / Authorization / Bearer / sk-... / api_key=... 一律打码，不保留原始值
- 手机号（中国大陆 11 位）、身份证号（18 位）、邮箱做部分遮蔽
- 用于决策日志写入、LLMError 文本等；绝不用于篡改答案引用原文
"""
import re

_PHONE = re.compile(r"(?<![0-9A-Za-z])1[3-9]\d{9}(?![0-9A-Za-z])")
_ID18 = re.compile(r"(?<![0-9A-Za-z])[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])"
                   r"(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9A-Za-z])")
_EMAIL = re.compile(r"([A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]*@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
_AUTH_HEADER = re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?[A-Za-z0-9._\-+/=*]{1,}")
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-+/=*]{1,}")
_SK = re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}\b")
_KV_SECRET = re.compile(
    r"(?i)((?:api[_-]?key|llm_api_key|access[_-]?token|secret|password)\s*[:=]\s*)"
    r"[^\s,;'\"&]+")


def _mask_phone(m):
    s = m.group(0)
    return s[:3] + "****" + s[-4:]


def _mask_id18(m):
    s = m.group(0)
    return s[:3] + "*" * 11 + s[-4:]


def _mask_email(m):
    return m.group(1) + "***@" + m.group(2)


def redact_text(text):
    if not isinstance(text, str) or not text:
        return text
    s = _AUTH_HEADER.sub(lambda m: m.group(1) + (m.group(2) or "") + "***", text)
    s = _BEARER.sub(lambda m: m.group(1) + "***", s)
    s = _SK.sub("sk-***", s)
    s = _KV_SECRET.sub(lambda m: m.group(1) + "***", s)
    s = _ID18.sub(_mask_id18, s)
    s = _PHONE.sub(_mask_phone, s)
    s = _EMAIL.sub(_mask_email, s)
    return s


def redact_obj(obj):
    """递归脱敏 dict/list/str（dict 的 key 不变）。"""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(redact_obj(x) for x in obj)
    if isinstance(obj, dict):
        return {k: redact_obj(v) for k, v in obj.items()}
    return obj

# -*- coding: utf-8 -*-
"""本地会话持久化：data/runtime/sessions/<tenant>/<session_id>.json。

仅本地使用；不存 API Key、不存密钥；会话文件不入 Git。
"""
import datetime
import json
import os
import pathlib
import re
import secrets
import threading

from src.tenancy.registry import validate_tenant_id

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME = ROOT / "data" / "runtime"
SESSION_RE = re.compile(r"^s_[a-f0-9]{8,32}$")
MAX_MESSAGES = 200
_LOCK = threading.Lock()


def runtime_root():
    value = os.environ.get("COMPLIANCE_RUNTIME_DIR")
    return pathlib.Path(value) if value else DEFAULT_RUNTIME


def sessions_root():
    return runtime_root() / "sessions"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _validate_session_id(session_id):
    sid = str(session_id or "").strip()
    if not SESSION_RE.fullmatch(sid):
        raise ValueError("session_id 非法")
    return sid


def _session_path(tenant_id, session_id):
    validate_tenant_id(tenant_id, allow_platform=True)
    sid = _validate_session_id(session_id)
    base = (sessions_root() / tenant_id).resolve()
    target = (base / (sid + ".json")).resolve()
    if base not in target.parents:
        raise ValueError("session 路径非法")
    return target


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return data if isinstance(data, dict) else None


def _summary(rec):
    messages = rec.get("messages") or []
    last_user = ""
    for msg in reversed(messages):
        if msg.get("role") == "user" and msg.get("text"):
            last_user = str(msg.get("text"))
            break
    return {
        "session_id": rec.get("session_id", ""),
        "tenant_id": rec.get("tenant_id", ""),
        "title": rec.get("title") or "新会话",
        "created_at": rec.get("created_at", ""),
        "updated_at": rec.get("updated_at", ""),
        "message_count": len(messages),
        "last_question": last_user[:80],
    }


def create_session(tenant_id, title="新会话"):
    validate_tenant_id(tenant_id, allow_platform=True)
    sid = "s_" + secrets.token_hex(8)
    now = _now()
    rec = {
        "session_id": sid,
        "tenant_id": tenant_id,
        "title": str(title or "新会话")[:80],
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    with _LOCK:
        _write_json(_session_path(tenant_id, sid), rec)
    return rec


def list_sessions(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=True)
    base = sessions_root() / tenant_id
    if not base.exists():
        return []
    out = []
    for f in base.glob("s_*.json"):
        rec = _read_json(f)
        if rec:
            out.append(_summary(rec))
    out.sort(key=lambda x: (x.get("updated_at", ""), x.get("created_at", "")),
             reverse=True)
    return out


def get_session(tenant_id, session_id):
    try:
        path = _session_path(tenant_id, session_id)
    except ValueError:
        return None
    rec = _read_json(path)
    if not rec or rec.get("tenant_id") != tenant_id:
        return None
    return rec


def append_message(tenant_id, session_id, message):
    if not isinstance(message, dict):
        raise ValueError("message 必须是对象")
    try:
        path = _session_path(tenant_id, session_id)
    except ValueError:
        return None
    with _LOCK:
        rec = _read_json(path)
        if not rec or rec.get("tenant_id") != tenant_id:
            return None
        messages = rec.get("messages")
        if not isinstance(messages, list):
            messages = []
        messages.append(message)
        if len(messages) > MAX_MESSAGES:
            messages = messages[-MAX_MESSAGES:]
        rec["messages"] = messages
        rec["updated_at"] = _now()
        if (not rec.get("title") or rec.get("title") == "新会话") and message.get("role") == "user":
            text = str(message.get("text") or "").strip()
            if text:
                rec["title"] = text[:40]
        _write_json(path, rec)
        return rec


def save_messages(tenant_id, session_id, messages):
    if not isinstance(messages, list):
        raise ValueError("messages 必须是数组")
    try:
        path = _session_path(tenant_id, session_id)
    except ValueError:
        return None
    cleaned = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        if msg.get("loading"):
            continue
        if msg.get("role") not in ("user", "assistant"):
            continue
        cleaned.append(msg)
    with _LOCK:
        rec = _read_json(path)
        if not rec or rec.get("tenant_id") != tenant_id:
            return None
        rec["messages"] = cleaned[-MAX_MESSAGES:]
        rec["updated_at"] = _now()
        if rec.get("title") in (None, "", "新会话"):
            for msg in rec["messages"]:
                if msg.get("role") == "user" and msg.get("text"):
                    rec["title"] = str(msg["text"]).strip()[:40]
                    break
        _write_json(path, rec)
        return rec


def delete_session(tenant_id, session_id):
    try:
        path = _session_path(tenant_id, session_id)
    except ValueError:
        return False
    with _LOCK:
        if path.exists():
            path.unlink()
            return True
    return False

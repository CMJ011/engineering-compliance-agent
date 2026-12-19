# -*- coding: utf-8 -*-
"""可选本地账号：data/runtime/users.json 与 auth_sessions.json。

- 无用户时系统为本地直接使用模式；
- 首次创建本地账号后，API 需要登录 Cookie（HttpOnly / SameSite=Lax）；
- 密码只保存 PBKDF2-HMAC-SHA256 盐与哈希；令牌只保存 SHA-256 摘要；不记录明文。
"""
import datetime
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME = ROOT / "data" / "runtime"
USER_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fa5]{2,24}$")
PBKDF2_ITERATIONS = 200_000
TOKEN_TTL_SECONDS = 7 * 24 * 3600
COOKIE_NAME = "jzx_auth"
_LOCK = threading.Lock()


def runtime_root():
    value = os.environ.get("COMPLIANCE_RUNTIME_DIR")
    return pathlib.Path(value) if value else DEFAULT_RUNTIME


def _users_file():
    return runtime_root() / "users.json"


def _auth_sessions_file():
    return runtime_root() / "auth_sessions.json"


def _load(path, key):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(data, dict) or not isinstance(data.get(key), dict):
        return {}
    return data


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                               PBKDF2_ITERATIONS).hex()


def has_users():
    with _LOCK:
        return bool(_load(_users_file(), "users").get("users"))


def register(username, password):
    username = str(username or "").strip()
    password = str(password or "")
    if not username:
        raise ValueError("账号不能为空")
    if not USER_RE.fullmatch(username):
        raise ValueError("账号需为 2~24 位中文、字母、数字、下划线或连字符")
    if len(password) < 6:
        raise ValueError("密码至少 6 位")
    with _LOCK:
        path = _users_file()
        data = _load(path, "users")
        users = data.get("users", {})
        if users:
            raise ValueError("本地账号已存在，请直接登录")
        salt = secrets.token_bytes(16)
        users[username] = {
            "username": username,
            "salt": salt.hex(),
            "password_hash": _hash_password(password, salt),
            "created_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        }
        data["users"] = users
        _save(path, data)
    return username


def verify_password(username, password):
    with _LOCK:
        users = _load(_users_file(), "users").get("users", {})
        rec = users.get(str(username or "").strip())
    if not rec:
        return False
    try:
        salt = bytes.fromhex(rec.get("salt", ""))
        expected = rec.get("password_hash", "")
        actual = _hash_password(str(password or ""), salt)
    except Exception:  # noqa: BLE001
        return False
    return hmac.compare_digest(actual, expected)


def login(username, password):
    if not verify_password(username, password):
        raise ValueError("账号或密码错误")
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with _LOCK:
        data = _load(_auth_sessions_file(), "sessions")
        sessions = {k: v for k, v in data.get("sessions", {}).items()
                    if float(v.get("expires_at", 0)) > now}
        sessions[token_hash] = {
            "username": str(username).strip(),
            "expires_at": now + TOKEN_TTL_SECONDS,
        }
        data["sessions"] = sessions
        _save(_auth_sessions_file(), data)
    return token


def verify_token(token):
    if not token:
        return None
    token_hash = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    now = time.time()
    with _LOCK:
        data = _load(_auth_sessions_file(), "sessions")
        rec = data.get("sessions", {}).get(token_hash)
        if not rec or float(rec.get("expires_at", 0)) <= now:
            return None
        return str(rec.get("username") or "")


def logout(token):
    if not token:
        return
    token_hash = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    with _LOCK:
        data = _load(_auth_sessions_file(), "sessions")
        sessions = data.get("sessions", {})
        if token_hash in sessions:
            del sessions[token_hash]
            data["sessions"] = sessions
            _save(_auth_sessions_file(), data)

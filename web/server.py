# -*- coding: utf-8 -*-
"""建咨询 · 工程资料合规问答 — 零依赖本地 Web UI 服务。

只做本机使用的简洁检索问答界面（单页：提问、回答/引用、历史会话）：
  - 经 src.agent.Agent（LLM 主链路单 Agent）调用确定性工具（规则直接复用 Pipeline / V2，不复制规则）；
  - AGENT_ENABLED（默认 true）控制是否启用 LLM 主链路；无 key/模型不可用/隐私阻止自动回退确定性结果；
  - 隐私：私有租户 + 外部 LLM 默认阻止（ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false），本地模型放行；
  - 仅绑定 127.0.0.1；支持可选本地单账号、历史会话持久化与脱敏使用日志；支持本机上传私有文件到当前私有租户（PDF/DOCX/TXT/MD，基础文本解析，不回流平台）；
  - 静态页面在 web/static/（原生 HTML/CSS/JS，前端不展示数据库统计或条文库内容）。

启动：
    python web/server.py --port 8765
"""
import argparse
import base64
import json
import mimetypes
import pathlib
import re
import socket
import sys
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.generate.llm_client import (LLMClient, is_local_url, load_env,  # noqa: E402
                                     use_llm_env)
from src.agent import Agent, agent_enabled  # noqa: E402
from src.generate.privacy import allow_external_llm_for_private  # noqa: E402
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402
from src.tenancy.registry import (PLATFORM, decisions_dir, list_tenants,  # noqa: E402
                                  validate_tenant_id)
from src.tenancy.requirements import (load_contract_manifest,  # noqa: E402
                                      load_manifest)
from src.tenancy.upload import (delete_document, get_document,  # noqa: E402
                                ingest_upload, list_documents,
                                replace_document, update_document)
from src.v2.decisions import load_decision  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402
from src.runtime import auth as auth_store  # noqa: E402
from src.runtime import projects as projects_store  # noqa: E402
from src.runtime import sessions as sessions_store  # noqa: E402
from src.runtime import usage as usage_store  # noqa: E402

STATIC_DIR = (ROOT / "web" / "static").resolve()
MAX_BODY = 1024 * 1024
MAX_UPLOAD_BODY = 16 * 1024 * 1024
MAX_TEXT = 4000

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
}


def _tests_count():
    """从最新验收日志读取测试数（只读展示；不参与规则；不硬编码数字）。"""
    log_dir = ROOT / "eval" / "acceptance"
    candidates = []
    try:
        candidates.extend(sorted(log_dir.glob("*unittest*.log"),
                                 key=lambda p: p.stat().st_mtime, reverse=True))
    except Exception:  # noqa: BLE001
        pass
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"Ran\s+(\d+)\s+tests", text)
            if m:
                return int(m.group(1))
        except Exception:  # noqa: BLE001
            continue
    return None


def _count_json_list(path, key):
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        value = data.get(key, [])
        return len(value) if isinstance(value, list) else 0
    except Exception:  # noqa: BLE001
        return 0


def _platform_chunk_count():
    """解析后的平台 chunk 总数（含 front matter/公告；与索引数区分）。"""
    total = 0
    for name, expected in (("GB50300-2013.clauses.jsonl", 92),
                           ("GB55032-2022.clauses.jsonl", 69),
                           ("GF-2017-0201.clauses.jsonl", 415)):
        p = ROOT / "data" / "parsed" / name
        try:
            total += sum(1 for line in p.read_text(encoding="utf-8").splitlines() if line.strip())
        except Exception:  # noqa: BLE001
            total += expected
    return total


def _tenant_info(tid):
    info = {
        "id": tid,
        "name": "平台基准库" if tid == PLATFORM else tid,
        "is_platform": tid == PLATFORM,
        "docs": 0,
        "support_docs": 0,
        "has_contract": False,
        "contract_complete": None,
        "client_requirements": 0,
    }
    try:
        info["docs"] = len(load_corpus(tid))
        info["support_docs"] = len(load_support_corpus(tid))
    except Exception:  # noqa: BLE001
        pass
    if tid != PLATFORM:
        try:
            support = load_support_corpus(tid)
            info["has_contract"] = any(
                c.get("source_type") == "client_contract"
                or c.get("contract_included") is True for c in support)
        except Exception:  # noqa: BLE001
            pass
        try:
            info["contract_complete"] = bool(
                load_contract_manifest(tid).get("complete"))
            info["client_requirements"] = len(load_manifest(tid))
        except Exception:  # noqa: BLE001
            pass
    return info


def _workspace_tenant(ids):
    """前端隐藏的单一工作区租户：优先 tenant-demo，其次 demo-acme；不暴露选择器。"""
    for cand in ("tenant-demo", "demo-acme"):
        if cand in ids:
            return cand
    priv = [x for x in ids if x != PLATFORM]
    return priv[0] if priv else PLATFORM


def _bootstrap():
    ids = list_tenants()
    if PLATFORM not in ids:
        ids = [PLATFORM] + ids
    # 演示优先；没有演示租户时回到平台基准库
    if "demo-acme" in ids:
        default_tenant = "demo-acme"
    else:
        default_tenant = PLATFORM
    try:
        load_env()
    except Exception:  # noqa: BLE001
        pass
    # Agent / LLM / 隐私状态集中整理（不读取/不返回任何密钥）
    try:
        _llm = LLMClient(dotenv=False)
        _llm_configured = bool(_llm.configured)
        _llm_model = _llm.model or ""
        _llm_local = bool(_llm.base_url and is_local_url(_llm.base_url))
    except Exception:  # noqa: BLE001
        _llm_configured, _llm_model, _llm_local = False, "", False
    _agent_on = bool(agent_enabled())
    _external_allowed = bool(allow_external_llm_for_private())
    platform_support = load_support_corpus(PLATFORM)
    platform_index = load_corpus(PLATFORM)
    annotations = _count_json_list(
        ROOT / "data" / "annotations" / "requirements_v0.json", "annotations")
    obligations = _count_json_list(
        ROOT / "data" / "annotations" / "obligations_v0.json", "obligations")
    return {
        "app": {
            "name": "建咨询",
            "subtitle": "工程资料合规问答",
            "version": "1.0",
            "tests": _tests_count(),
            # 旧字段保留（兼容）；完整 Agent/LLM 状态见 app.agent
            "privacy": {
                "private_external_allowed": _external_allowed,
                "use_llm": use_llm_env(),
                "agent_enabled": _agent_on,
            },
            "agent": {
                "enabled": _agent_on,
                "llm_configured": _llm_configured,
                "model": _llm_model,
                "local_model": _llm_local,
                "provider": "local" if _llm_local else ("external" if _llm_configured else ""),
                "external_allowed_for_private": _external_allowed,
                "use_llm_env": use_llm_env(),
            },
            "boundary": "平台 576 条中仅 5 条已做结构化标注；未标注事项不会硬判。",
        },
        "stats": {
            "platform_chunks": _platform_chunk_count(),
            "index_chunks": len(platform_index),
            "annotations": annotations,
            "obligations": obligations,
            "tests": _tests_count(),
        },
        "tenants": [_tenant_info(t) for t in ids],
        "default_tenant": default_tenant,
        "workspace_tenant": _workspace_tenant(ids),
    }


def _validate_tenant(tid):
    validate_tenant_id(tid, allow_platform=True)
    return tid


def _query_text(value, label="query"):
    text = str(value or "").strip()
    if not text:
        raise ValueError("%s 不能为空" % label)
    if len(text) > MAX_TEXT:
        raise ValueError("%s 太长（上限 %d 字）" % (label, MAX_TEXT))
    return text


def _api_ask(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    query = _query_text(payload.get("query"), "query")
    # search_libraries 有索引缓存；先清掉，避免 manifest / 文件更新后看到旧缓存
    clear_cache()
    requested_sid = str(payload.get("session_id") or "").strip()
    session_id = requested_sid if sessions_store.SESSION_RE.fullmatch(requested_sid) else ""
    # 后端接入 LLM 主链路单 Agent（AGENT_ENABLED 控制；隐私/无 key 自动回退确定性）
    agent = Agent(tenant_id=tid)
    t0 = time.time()
    try:
        out, schema_errors, check_errors = agent.check(query)
    except Exception as exc:  # noqa: BLE001
        usage_store.log_usage(tid, query, {}, (time.time() - t0) * 1000,
                              session_id=session_id or None, error=type(exc).__name__)
        raise
    latency_ms = (time.time() - t0) * 1000
    rec = sessions_store.get_session(tid, session_id) if session_id else None
    if rec is None:
        rec = sessions_store.create_session(tid)
    session_id = rec["session_id"]
    errors = [*schema_errors, *check_errors]
    sessions_store.append_message(tid, session_id, {
        "role": "user", "text": query, "tenant": tid, "ts": time.time(),
    })
    sessions_store.append_message(tid, session_id, {
        "role": "assistant", "query": query, "tenant": tid,
        "result": out, "errors": errors, "ts": time.time(),
    })
    usage_store.log_usage(tid, query, out, latency_ms, session_id=session_id)
    return {
        "ok": True,
        "result": out,
        "schema_errors": schema_errors,
        "check_errors": check_errors,
        "session_id": session_id,
    }


def _api_sessions_list(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    return {"ok": True, "tenant_id": tid,
            "sessions": sessions_store.list_sessions(tid)}


def _api_session_get(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    sid = str((query.get("session_id") or [""])[0]).strip()
    if not sid:
        raise ValueError("session_id 不能为空")
    rec = sessions_store.get_session(tid, sid)
    if rec is None:
        return {"ok": True, "session": None}
    return {"ok": True, "session": rec}


def _api_session_create(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    rec = sessions_store.create_session(tid, title=str(payload.get("title") or "新会话"))
    return {"ok": True, "session": rec}


def _api_session_save(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    sid = str(payload.get("session_id") or "").strip()
    if not sid:
        raise ValueError("session_id 不能为空")
    rec = sessions_store.save_messages(tid, sid, payload.get("messages"))
    if rec is None:
        raise ValueError("会话不存在")
    return {"ok": True, "session": {"session_id": sid, "title": rec.get("title", ""),
                                     "updated_at": rec.get("updated_at", "")}}


def _api_requirement(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    text = _query_text(payload.get("text"), "text")
    clear_cache()
    # 专门入口允许输入没有“能否执行”问句的纯要求；强制走 requirement_check 工具
    agent = Agent(tenant_id=tid)
    out, schema_errors, check_errors = agent.check_requirement(text)
    return {
        "ok": True,
        "result": out,
        "schema_errors": schema_errors,
        "check_errors": check_errors,
    }


def _api_choice(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    decision_id = str(payload.get("decision_id") or "").strip()
    option_id = str(payload.get("option_id") or "").strip()
    chosen_by = str(payload.get("chosen_by") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    if not decision_id or not option_id:
        raise ValueError("decision_id 和 option_id 不能为空")
    if not chosen_by:
        raise ValueError("请填写选择人")
    # 客户选择结论是确定性规则（不调用外部 LLM；经 Agent 入口保留标准字段）
    agent = Agent(tenant_id=tid)
    out = agent.apply_choice(decision_id, option_id, chosen_by, reason=reason)
    return {"ok": True, "result": out}


def _decision_records(tid, limit=30):
    d = decisions_dir(tid)
    if not d.exists():
        return []
    latest = {}
    for f in sorted(d.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if not rec.get("decision_id"):
                continue
            latest[rec["decision_id"]] = rec
    records = sorted(latest.values(), key=lambda r: str(r.get("ts") or ""),
                     reverse=True)
    return records[:max(1, min(int(limit), 200))]


def _api_decisions(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    try:
        limit = int((query.get("limit") or ["30"])[0])
    except (TypeError, ValueError):
        limit = 30
    return {"ok": True, "tenant_id": tid, "records": _decision_records(tid, limit)}


def _api_upload(payload):
    """本机私有资料上传：只允许写入私有项目，不写入平台库、不调用外部 LLM。"""
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    if tid == PLATFORM:
        raise ValueError("不能上传到平台基准库；请选择私有项目")
    filename = str(payload.get("filename") or "").strip()
    content_b64 = payload.get("content_base64")
    if not filename:
        raise ValueError("缺少文件名")
    if not isinstance(content_b64, str) or not content_b64.strip():
        raise ValueError("文件内容为空")
    try:
        data = base64.b64decode(content_b64, validate=True)
    except Exception:  # noqa: BLE001
        raise ValueError("文件内容编码非法")
    mark = bool(payload.get("mark_requirement", False))
    role = payload.get("document_role")
    result = ingest_upload(tid, filename, data, mark_requirement=mark,
                           document_role=role)
    clear_cache()
    return {"ok": True, "result": result}


def _api_projects_list():
    return {"ok": True, "projects": projects_store.list_projects()}


def _api_projects_create(payload):
    rec = projects_store.create_project(payload.get("name"))
    return {"ok": True, "project": rec}


def _api_projects_rename(payload):
    rec = projects_store.rename_project(str(payload.get("project_id") or ""),
                                        payload.get("name"))
    return {"ok": True, "project": rec}


def _api_documents_list(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    if tid == PLATFORM:
        raise ValueError("平台基准库不支持文档管理")
    return {"ok": True, "tenant_id": tid, "documents": list_documents(tid)}


def _api_document_get(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    if tid == PLATFORM:
        raise ValueError("平台基准库不支持文档管理")
    doc_id = str((query.get("doc_id") or [""])[0]).strip()
    if not doc_id:
        raise ValueError("doc_id 不能为空")
    rec = get_document(tid, doc_id)
    if rec is None:
        return {"ok": True, "document": None}
    return {"ok": True, "document": rec}


def _api_document_update(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    if tid == PLATFORM:
        raise ValueError("平台基准库不支持文档管理")
    doc_id = str(payload.get("doc_id") or "").strip()
    if not doc_id:
        raise ValueError("doc_id 不能为空")
    rec = update_document(tid, doc_id,
                          filename=payload.get("filename"),
                          document_role=payload.get("document_role"))
    clear_cache()
    return {"ok": True, "document": rec}


def _api_document_delete(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    if tid == PLATFORM:
        raise ValueError("平台基准库不支持文档管理")
    doc_id = str(payload.get("doc_id") or "").strip()
    if not doc_id:
        raise ValueError("doc_id 不能为空")
    result = delete_document(tid, doc_id)
    clear_cache()
    return {"ok": True, "result": result}


def _api_document_replace(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    if tid == PLATFORM:
        raise ValueError("平台基准库不支持文档管理")
    doc_id = str(payload.get("doc_id") or "").strip()
    filename = str(payload.get("filename") or "").strip()
    content_b64 = payload.get("content_base64")
    if not doc_id or not filename:
        raise ValueError("doc_id 和 filename 不能为空")
    if not isinstance(content_b64, str) or not content_b64.strip():
        raise ValueError("文件内容为空")
    try:
        data = base64.b64decode(content_b64, validate=True)
    except Exception:  # noqa: BLE001
        raise ValueError("文件内容编码非法")
    result = replace_document(tid, doc_id, filename, data,
                              document_role=payload.get("document_role"))
    clear_cache()
    return {"ok": True, "result": result}


def _api_decision(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    decision_id = str((query.get("decision_id") or [""])[0]).strip()
    if not decision_id:
        raise ValueError("decision_id 不能为空")
    rec = load_decision(tid, decision_id)
    if rec is None:
        return {"ok": True, "result": None}
    return {"ok": True, "result": rec}


class SingleBindHTTPServer(ThreadingHTTPServer):
    """同一端口只允许一个 web/server.py：禁止地址复用，Windows 使用独占绑定。"""

    allow_reuse_address = False
    allow_reuse_port = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    server_version = "BaselineUI/1.0"

    def log_message(self, fmt, *args):
        # 不记录请求体，也不打印 query 原文（查询可能含敏感内容）
        print("[ui] %s %s" % (self.command, urlparse(self.path).path))

    def _cookie_token(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            if k.strip() == auth_store.COOKIE_NAME:
                return v.strip()
        return ""

    def _auth_cookie(self, token, clear=False):
        if clear:
            return "%s=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax" % auth_store.COOKIE_NAME
        return "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax" % (
            auth_store.COOKIE_NAME, token, auth_store.TOKEN_TTL_SECONDS)

    def _auth_gate(self, path):
        """本地账号启用后保护所有 /api/*（认证端点除外）。返回错误是否已发送。"""
        public = {"/api/auth/status", "/api/auth/login", "/api/auth/register"}
        if not path.startswith("/api/") or path in public:
            return False
        if not auth_store.has_users():
            return False
        if auth_store.verify_token(self._cookie_token()):
            return False
        self._error(401, "请先登录本地账号")
        return True

    def _json(self, status, payload, cookie=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, message, detail=None):
        payload = {"ok": False, "error": str(message)}
        if detail:
            payload["detail"] = str(detail)
        self._json(status, payload)

    def _read_json(self, max_bytes=MAX_BODY):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise ValueError("Content-Length 非法")
        if length < 0 or length > max_bytes:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            raise ValueError("请求体不是合法 JSON")
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _static(self, rel):
        rel = unquote(rel)
        if not rel or rel.startswith("/") or "\\" in rel:
            return self._error(404, "Not found")
        target = (STATIC_DIR / rel).resolve()
        if not target.is_relative_to(STATIC_DIR) or not target.is_file():
            return self._error(404, "Not found")
        data = target.read_bytes()
        ctype = _MIME.get(target.suffix.lower())
        if not ctype:
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if self._auth_gate(path):
                return
            if path == "/api/auth/status":
                user = auth_store.verify_token(self._cookie_token())
                enabled = auth_store.has_users()
                return self._json(200, {
                    "ok": True, "enabled": enabled,
                    "authenticated": bool(user),
                    "username": user or "",
                    "local_mode": not enabled,
                })
            if path == "/api/projects":
                return self._json(200, _api_projects_list())
            if path == "/api/documents":
                return self._json(200, _api_documents_list(query))
            if path == "/api/document":
                return self._json(200, _api_document_get(query))
            if path == "/api/bootstrap":
                return self._json(200, _bootstrap())
            if path == "/api/sessions":
                return self._json(200, _api_sessions_list(query))
            if path == "/api/session":
                return self._json(200, _api_session_get(query))
            if path == "/api/decisions":
                return self._json(200, _api_decisions(query))
            if path == "/api/decision":
                return self._json(200, _api_decision(query))
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path == "/favicon.svg":
                return self._static("favicon.svg")
            if path == "/favicon.ico":
                return self._static("favicon.ico")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path.startswith("/api/"):
                return self._error(404, "API 不存在")
            return self._error(404, "Not found")
        except ValueError as exc:
            return self._error(400, exc)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._error(500, "服务内部错误", exc)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if self._auth_gate(path):
                return
            max_body = MAX_UPLOAD_BODY if path == "/api/upload" else MAX_BODY
            payload = self._read_json(max_body)
            if path == "/api/auth/register":
                username = str(payload.get("username") or "").strip()
                password = str(payload.get("password") or "")
                auth_store.register(username, password)
                token = auth_store.login(username, password)
                return self._json(200, {"ok": True, "username": username},
                                  cookie=self._auth_cookie(token))
            if path == "/api/auth/login":
                username = str(payload.get("username") or "").strip()
                password = str(payload.get("password") or "")
                token = auth_store.login(username, password)
                return self._json(200, {"ok": True, "username": username},
                                  cookie=self._auth_cookie(token))
            if path == "/api/auth/logout":
                auth_store.logout(self._cookie_token())
                return self._json(200, {"ok": True},
                                  cookie=self._auth_cookie("", clear=True))
            if path == "/api/ask":
                return self._json(200, _api_ask(payload))
            if path == "/api/projects":
                return self._json(200, _api_projects_create(payload))
            if path == "/api/projects/rename":
                return self._json(200, _api_projects_rename(payload))
            if path == "/api/document/update":
                return self._json(200, _api_document_update(payload))
            if path == "/api/document/delete":
                return self._json(200, _api_document_delete(payload))
            if path == "/api/document/replace":
                return self._json(200, _api_document_replace(payload))
            if path == "/api/sessions":
                return self._json(200, _api_session_create(payload))
            if path == "/api/session/save":
                return self._json(200, _api_session_save(payload))
            if path == "/api/requirement":
                return self._json(200, _api_requirement(payload))
            if path == "/api/choice":
                return self._json(200, _api_choice(payload))
            if path == "/api/upload":
                return self._json(200, _api_upload(payload))
            return self._error(404, "API 不存在")
        except ValueError as exc:
            return self._error(400, exc)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return self._error(500, "服务内部错误", exc)


def main():
    ap = argparse.ArgumentParser(description="基线 · 本地 Web UI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="启动后打开默认浏览器")
    args = ap.parse_args()
    if args.port < 1 or args.port > 65535:
        print("[baseline] 启动失败：端口 %s 非法（需 1~65535）。" % args.port,
              file=sys.stderr, flush=True)
        return 2
    load_env()
    try:
        server = SingleBindHTTPServer((args.host, args.port), Handler)
    except (OSError, OverflowError, ValueError) as exc:
        print(
            "[baseline] 启动失败：端口 %d 已被占用或无法监听（%s）。"
            "同一端口只允许一个 web/server.py；请先关闭占用端口的旧服务，"
            "或改用 --port 指定其他端口。本程序不会自动结束其他进程。 (PORT_IN_USE)"
            % (args.port, exc),
            file=sys.stderr, flush=True)
        return 2
    url = "http://%s:%d/" % (args.host, args.port)
    print("[baseline] %s" % url, flush=True)
    if args.open:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[baseline] stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

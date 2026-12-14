# -*- coding: utf-8 -*-
"""基线 · 工程资料合规问答 — 零依赖本地 Web UI 服务。

只做本机演示/验收界面：
  - 复用 src.generate.pipeline.Pipeline 与 V2 规则，不复制规则；
  - 不开放外部 LLM（use_llm=False），私有内容默认不外发；
  - 仅绑定 127.0.0.1，无账号/登录/上传功能；
  - 静态页面在 web/static/。

启动：
    python web/server.py --port 8765
"""
import argparse
import json
import mimetypes
import pathlib
import re
import sys
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.generate.llm_client import load_env, use_llm_env  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402
from src.generate.privacy import allow_external_llm_for_private  # noqa: E402
from src.generate.schema import (check_value_fabricated, validate_output,  # noqa: E402
                                 verify_citations)
from src.retrieval.bm25 import load_corpus, load_support_corpus  # noqa: E402
from src.tenancy.registry import (PLATFORM, decisions_dir, list_tenants,  # noqa: E402
                                  validate_tenant_id)
from src.tenancy.requirements import (load_contract_manifest,  # noqa: E402
                                      load_manifest)
from src.v2.decisions import load_decision  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

STATIC_DIR = (ROOT / "web" / "static").resolve()
MAX_BODY = 1024 * 1024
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
    """从最终验收日志读取测试数（只读展示；不参与规则）。"""
    try:
        text = (ROOT / "eval" / "acceptance_v2" / "01_unittest.log").read_text(
            encoding="utf-8", errors="replace")
        m = re.search(r"Ran\s+(\d+)\s+tests", text)
        return int(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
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
    platform_support = load_support_corpus(PLATFORM)
    platform_index = load_corpus(PLATFORM)
    annotations = _count_json_list(
        ROOT / "data" / "annotations" / "requirements_v0.json", "annotations")
    obligations = _count_json_list(
        ROOT / "data" / "annotations" / "obligations_v0.json", "obligations")
    return {
        "app": {
            "name": "基线",
            "subtitle": "工程资料合规问答",
            "version": "V2",
            "tests": _tests_count(),
            "privacy": {
                "private_external_allowed": allow_external_llm_for_private(),
                "use_llm": use_llm_env(),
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
    pipeline = Pipeline(tenant_id=tid, use_llm=False)
    out, schema_errors, check_errors = pipeline.check(query)
    return {
        "ok": True,
        "result": out,
        "schema_errors": schema_errors,
        "check_errors": check_errors,
    }


def _api_requirement(payload):
    tid = _validate_tenant(str(payload.get("tenant_id") or PLATFORM))
    text = _query_text(payload.get("text"), "text")
    pipeline = Pipeline(tenant_id=tid, use_llm=False)
    # 专门入口允许输入没有“能否执行”问句的纯要求；强制走 requirement_check
    out = pipeline._run_requirement_check(text, "I1")
    schema_errors = validate_output(out)
    check_errors = verify_citations(
        out, set(out.get("retrieved_cids", [])), pipeline.by_cid)
    for bad in check_value_fabricated(
            {"answer": out.get("answer", ""), "clauses": out.get("clauses", [])},
            pipeline.by_cid, "", text):
        check_errors.append(("value_fabricated", bad))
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
    pipeline = Pipeline(tenant_id=tid, use_llm=False)
    out = pipeline.apply_choice(decision_id, option_id, chosen_by, reason=reason)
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


def _api_decision(query):
    tid = _validate_tenant(str((query.get("tenant_id") or [PLATFORM])[0]))
    decision_id = str((query.get("decision_id") or [""])[0]).strip()
    if not decision_id:
        raise ValueError("decision_id 不能为空")
    rec = load_decision(tid, decision_id)
    if rec is None:
        return {"ok": True, "result": None}
    return {"ok": True, "result": rec}


class Handler(BaseHTTPRequestHandler):
    server_version = "BaselineUI/1.0"

    def log_message(self, fmt, *args):
        # 不记录请求体，也不打印 query 原文（查询可能含敏感内容）
        print("[ui] %s %s" % (self.command, urlparse(self.path).path))

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, message, detail=None):
        payload = {"ok": False, "error": str(message)}
        if detail:
            payload["detail"] = str(detail)
        self._json(status, payload)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise ValueError("Content-Length 非法")
        if length < 0 or length > MAX_BODY:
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
            if path == "/api/bootstrap":
                return self._json(200, _bootstrap())
            if path == "/api/decisions":
                return self._json(200, _api_decisions(query))
            if path == "/api/decision":
                return self._json(200, _api_decision(query))
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path == "/favicon.svg":
                return self._static("favicon.svg")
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
            payload = self._read_json()
            if path == "/api/ask":
                return self._json(200, _api_ask(payload))
            if path == "/api/requirement":
                return self._json(200, _api_requirement(payload))
            if path == "/api/choice":
                return self._json(200, _api_choice(payload))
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
    load_env()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = "http://%s:%d/" % (args.host, args.port)
    print("[baseline] %s" % url)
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


if __name__ == "__main__":
    main()

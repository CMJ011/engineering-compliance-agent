# -*- coding: utf-8 -*-
"""脱敏使用日志：data/runtime/logs/usage.jsonl。

只记录排障所需的元数据与脱敏后的 query 摘要；不记录 API Key、不记录完整私有原文。
"""
import datetime
import json
import os
import pathlib
import threading

from src.generate.redact import redact_text

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME = ROOT / "data" / "runtime"
_LOCK = threading.Lock()


def runtime_root():
    value = os.environ.get("COMPLIANCE_RUNTIME_DIR")
    return pathlib.Path(value) if value else DEFAULT_RUNTIME


def usage_file():
    return runtime_root() / "logs" / "usage.jsonl"


def log_usage(tenant_id, query, result, latency_ms=None, session_id=None, error=None):
    result = result if isinstance(result, dict) else {}
    raw_query = str(query or "")
    preview = redact_text(raw_query)[:160]
    rec = {
        "ts": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        "tenant_id": tenant_id,
        "session_id": session_id or "",
        "query_preview": preview,
        "query_length": len(raw_query),
        "gate": result.get("gate", ""),
        "intent": result.get("intent", ""),
        "llm_used": bool(result.get("llm_used", False)),
        "answer_llm_used": bool(result.get("answer_llm_used", False)),
        "model": result.get("model", ""),
        "llm_roles": list(result.get("llm_roles") or []),
        "fallback": result.get("fallback"),
        "citations": len(result.get("citations") or []),
        "primary_citations": len(result.get("primary_citations") or []),
        "latency_ms": round(float(latency_ms), 1) if latency_ms is not None else None,
        "error": str(error)[:200] if error else None,
    }
    path = usage_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(rec, ensure_ascii=False)
        with _LOCK:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except Exception:  # noqa: BLE001
        # 日志失败不影响问答主链路
        pass
    return rec

# -*- coding: utf-8 -*-
"""V2 P3：冲突并列 options 构造 + 客户选择 + JSONL 决策日志。

- options[] 字段：option_id / ref / doc_id / doc_title / version / clause_no / issuer /
  effective_from / effective_to / jurisdiction / authority_level / binding_status /
  source / verification_status / text / admissible / admissible_reason / requirement_key /
  conflict_reason
- 低于强制底线的选项：admissible=false + admissible_reason="lower_than_mandatory_floor"（不可选）
- 决策日志：data/runtime/decisions/<tenant_id>/<YYYY-MM-DD>.jsonl（.gitignore，不进 Git）
  {decision_id, ts, tenant_id, trace_id, query, gate, conflict_options[], chosen_option_id,
   chosen_by, reason, citations[], latency_ms}
- 同一冲突（同租户同 query）再次出现时带出上次选择（previous_choice），可改选（追加新记录）
"""
import datetime
import json
import pathlib
import sys
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.tenancy.registry import PLATFORM, decisions_dir, validate_tenant_id  # noqa: E402
from src.v2.merge import MANDATORY, cmp_strictness, strictness_of  # noqa: E402


def _today():
    return datetime.date.today().isoformat()


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def new_decision_id():
    return "D-" + uuid.uuid4().hex[:12]


def _is_floor(c):
    return c.get("authority_level") == MANDATORY and c.get("tenant_id", PLATFORM) == PLATFORM


def build_options(conflicts):
    """conflicts: [{requirement_key, reason, candidates:[chunk...], floor:[chunk...]}] → options[]"""
    options = []
    n = 0
    for grp in conflicts or []:
        key = grp.get("requirement_key")
        reason = grp.get("reason")
        caps = list(grp.get("candidates") or [])
        floor = list(grp.get("floor") or [c for c in caps if _is_floor(c)])
        caps_sorted = sorted(caps, key=lambda c: str(c.get("chunk_id")))
        for c in caps_sorted:
            n += 1
            admissible, adm_reason = True, ""
            if floor and not _is_floor(c):
                sc, sf = strictness_of(c), strictness_of(floor[0])
                if sc is not None and sf is not None:
                    if cmp_strictness(sc, sf) == "b_stricter":
                        admissible, adm_reason = False, "lower_than_mandatory_floor"
            options.append({
                "option_id": "OPT-%d" % n,
                "requirement_key": key,
                "conflict_reason": reason,
                "ref": c.get("chunk_id"),
                "chunk_id": c.get("chunk_id"),
                "doc_id": c.get("doc_id"),
                "doc_title": c.get("doc_title"),
                "version": c.get("version") or c.get("doc_version"),
                "doc_version": c.get("doc_version"),
                "clause_no": c.get("clause_no"),
                "issuer": c.get("issuer"),
                "scope": c.get("scope"),
                "jurisdiction": c.get("jurisdiction"),
                "effective_from": c.get("effective_from"),
                "effective_to": c.get("effective_to"),
                "status": c.get("status"),
                "authority_level": c.get("authority_level"),
                "binding_status": c.get("binding_status"),
                "source": c.get("source") or c.get("source_type"),
                "source_type": c.get("source_type"),
                "verification_status": c.get("verification_status"),
                "tenant_id": c.get("tenant_id", PLATFORM),
                "client_requirement": bool(c.get("client_requirement")),
                "strictness": strictness_of(c) or c.get("strictness"),
                "text": c.get("text", ""),
                "admissible": admissible,
                "admissible_reason": adm_reason,
            })
    return options


def _log_file(tenant_id, date=None):
    validate_tenant_id(tenant_id, allow_platform=True)
    d = decisions_dir(tenant_id)
    d.mkdir(parents=True, exist_ok=True)
    return d / ("%s.jsonl" % (date or _today()))


def _iter_records(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=True)
    d = decisions_dir(tenant_id)
    if not d.exists():
        return
    for f in sorted(d.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    yield json.loads(line)
                except Exception:  # noqa: BLE001
                    continue


def append_decision(tenant_id, record, date=None):
    p = _log_file(tenant_id, date=date)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return p


def find_previous_choice(tenant_id, query):
    """同一租户同一 query 的最近一次已选择记录。"""
    prev = None
    for rec in _iter_records(tenant_id):
        if rec.get("query") == query and rec.get("chosen_option_id"):
            prev = rec
    if not prev:
        return None
    return {
        "decision_id": prev.get("decision_id"),
        "chosen_option_id": prev.get("chosen_option_id"),
        "chosen_by": prev.get("chosen_by"),
        "reason": prev.get("reason"),
        "chosen_at": prev.get("chosen_at"),
    }


def log_conflict(tenant_id, query, trace_id, options, citations=None, decision_id=None,
                 latency_ms=None):
    """写入决策日志（gate=conflict，未选），返回记录；若同一 query 有历史选择则带 previous_choice。"""
    decision_id = decision_id or new_decision_id()
    previous = find_previous_choice(tenant_id, query)
    record = {
        "decision_id": decision_id,
        "ts": _now(),
        "tenant_id": tenant_id,
        "trace_id": trace_id,
        "query": query,
        "gate": "conflict",
        "conflict_options": options,
        "chosen_option_id": None,
        "chosen_by": None,
        "reason": None,
        "chosen_at": None,
        "citations": list(citations or []),
        "latency_ms": latency_ms,
    }
    if previous:
        record["previous_choice"] = previous
    append_decision(tenant_id, record)
    return record


def _latest_decision(tenant_id, decision_id):
    found = None
    for rec in _iter_records(tenant_id):
        if rec.get("decision_id") == decision_id:
            found = rec
    return found


def load_decision(tenant_id, decision_id):
    """按 decision_id 回放（返回最新一条记录，含 chosen_*）。"""
    return _latest_decision(tenant_id, decision_id)


def record_choice(tenant_id, decision_id, option_id, chosen_by, reason="", date=None):
    """记录客户选择（只允许 admissible 选项；追加新记录保持可回放）。"""
    if not chosen_by or not str(chosen_by).strip():
        raise ValueError("chosen_by is required")
    rec = _latest_decision(tenant_id, decision_id)
    if rec is None:
        raise ValueError("decision not found: %s" % decision_id)
    options = rec.get("conflict_options") or []
    opt = next((o for o in options if o.get("option_id") == option_id), None)
    if opt is None:
        raise ValueError("option not found: %s" % option_id)
    if opt.get("admissible") is False:
        raise ValueError("option not admissible: %s (%s)" % (
            option_id, opt.get("admissible_reason") or "inadmissible"))
    updated = dict(rec)
    updated.update({
        "chosen_option_id": option_id,
        "chosen_by": str(chosen_by).strip(),
        "reason": reason or "",
        "chosen_at": _now(),
        "chosen_option": opt,
    })
    updated.pop("previous_choice", None)
    append_decision(tenant_id, updated, date=date)
    return updated

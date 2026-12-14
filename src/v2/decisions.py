# -*- coding: utf-8 -*-
"""V2 P3：冲突并列 options 构造 + 客户选择 + JSONL 决策日志。

- options[] 字段：option_id / ref / doc_id / doc_title / version / clause_no / issuer /
  effective_from / effective_to / jurisdiction / authority_level / binding_status /
  source / verification_status / text / admissible / admissible_reason / requirement_key /
  conflict_reason
- 选项可采性（P3.1 收紧）：非 floor 选项**只有能证明等于/高于 floor 才 admissible=true**；
  低于强制底线 → admissible=false + reason="lower_than_mandatory_floor"；
  无法比较（strictness 缺失 / 方向单位条件不同 / 定性 required_components 不可比）→
  admissible=false + reason="unverifiable_against_mandatory_floor"（不可选）；floor 本身始终 admissible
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

from src.generate.redact import redact_obj, redact_text  # noqa: E402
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


def _admissible_against_floor(c, floor):
    """P3.1：非 floor 选项必须在能与 floor 比较时**证明**等于/高于 floor 才可采。

    无法比较（strictness 缺失 / 方向单位条件不同 / 定性 required_components 不可比）→
    (False, "unverifiable_against_mandatory_floor")，不可默认放行。
    """
    for f in floor:
        if f.get("required_components"):
            c_req = c.get("required_components")
            if not c_req:
                return False, "unverifiable_against_mandatory_floor"
            missing = [x for x in f["required_components"] if x not in c_req]
            if missing:
                return False, "lower_than_mandatory_floor"
            continue
        sc, sf = strictness_of(c), strictness_of(f)
        if sc is None or sf is None:
            return False, "unverifiable_against_mandatory_floor"
        cmp = cmp_strictness(sc, sf)
        if cmp == "b_stricter":
            return False, "lower_than_mandatory_floor"
        if cmp not in ("a_stricter", "equal"):
            return False, "unverifiable_against_mandatory_floor"
    return True, ""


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
                admissible, adm_reason = _admissible_against_floor(c, floor)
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
    """写入 JSONL 决策日志（P4：写入前对明显密钥/手机号/身份证号/邮箱脱敏，不记原始 key）。"""
    p = _log_file(tenant_id, date=date)
    safe = redact_obj(record)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(safe, ensure_ascii=False) + "\n")
    return p


def compose_choice_answer(option, chosen_by=None, reason=None):
    """确定性模板：由选项生成最终结论（不调用外部 LLM）。"""
    clause_no = option.get("clause_no") or ""
    doc_title = option.get("doc_title") or option.get("doc_id") or ""
    doc = "%s-%s" % (option.get("doc_id"), option.get("doc_version") or option.get("version") or "")
    if str(clause_no).startswith("公告"):
        ref = "《%s》%s" % (doc_title, clause_no)
    else:
        ref = "《%s》第 %s 条" % (doc_title, clause_no)
    ans = "【客户选择 %s】依据%s（%s）：%s" % (
        option.get("option_id"), ref, doc, option.get("text", ""))
    if chosen_by:
        ans += "（选择人：%s" % chosen_by
        if reason:
            ans += "；理由：%s" % reason
        ans += "）"
    return ans


def _clause_from_option(opt):
    return {
        "chunk_id": opt.get("ref") or opt.get("chunk_id"),
        "clause_no": opt.get("clause_no"),
        "doc": "%s-%s" % (opt.get("doc_id"), opt.get("doc_version") or opt.get("version") or ""),
        "doc_title": opt.get("doc_title"),
        "text": opt.get("text", ""),
    }


def find_previous_choice(tenant_id, query):
    """同一租户同一 query 的最近一次已选择记录（含已选结论/引用）。"""
    prev = None
    rq = redact_text(query) if isinstance(query, str) else query
    for rec in _iter_records(tenant_id):
        if rec.get("query") in (query, rq) and rec.get("chosen_option_id"):
            prev = rec
    if not prev:
        return None
    opt = prev.get("chosen_option") or {}
    answer = prev.get("answer") or (compose_choice_answer(
        opt, prev.get("chosen_by"), prev.get("reason")) if opt else None)
    citations = prev.get("citations") if prev.get("resolved") else (
        [opt.get("ref")] if opt.get("ref") else [])
    return {
        "decision_id": prev.get("decision_id"),
        "chosen_option_id": prev.get("chosen_option_id"),
        "chosen_by": prev.get("chosen_by"),
        "reason": prev.get("reason"),
        "chosen_at": prev.get("chosen_at"),
        "chosen_option": opt or None,
        "answer": answer,
        "citations": list(citations or []),
        "resolved": bool(prev.get("resolved")),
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


def resolve_decision(tenant_id, decision_id, option_id, chosen_by, reason=""):
    """P3.1：客户选择 + 生成最终结论（answer + citations + chosen_option/decision_id，保留提醒）。

    - 校验 admissible（record_choice 拒绝不可选/未知选项）
    - 确定性模板，不调用外部 LLM（llm_used=False）
    - 追加 resolved 记录到 JSONL，可按 decision_id 回放
    """
    rec = record_choice(tenant_id, decision_id, option_id, chosen_by, reason=reason)
    opt = rec["chosen_option"]
    clause = _clause_from_option(opt)
    answer = compose_choice_answer(opt, chosen_by, reason)
    reminders = [{"code": "client_choice_applied",
                  "note": "已按客户选择生成最终结论（P3.1 resolve；不调用外部 LLM）"}]
    for other in rec.get("conflict_options") or []:
        if other.get("option_id") == option_id:
            continue
        reminders.append({
            "option_id": other.get("option_id"),
            "ref": other.get("ref"),
            "relation": "alternative",
            "admissible": other.get("admissible"),
            "admissible_reason": other.get("admissible_reason", ""),
            "note": ("其他并列选项（未被选择）" if other.get("admissible")
                     else "其他并列选项（不可采用：%s）" % (other.get("admissible_reason") or "inadmissible")),
        })
    resolved = dict(rec)
    resolved.update({
        "resolved": True,
        "intent": rec.get("intent", "I1"),
        "confidence": "high",
        "gate": "answer",
        "answer": answer,
        "clauses": [clause],
        "citations": [clause["chunk_id"]],
        "reminders": reminders,
        "chosen_option": opt,
        "chosen_option_id": option_id,
        "decision_id": decision_id,
        "tenant_id": tenant_id,
        "determinacy": "客户选择（resolve_decision 模板；不调用外部 LLM）",
        "llm_used": False,
        "llm_fallback": None,
        "resolved_at": _now(),
    })
    append_decision(tenant_id, resolved)
    return resolved

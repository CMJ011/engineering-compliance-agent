# -*- coding: utf-8 -*-
"""V2 P2.6/P2.7：A 规则 requirement_check —— 用户提出要求「可执行性」判定（确定性规则）。

输入：用户自由文本（优先）或结构化 dict：
  {"requirement_key": ..., "strictness": {"direction": min|max|exact, "value", "unit", "condition"}}
提取 requirement_key / 条件 / 值 / 单位 / 方向；无法解析或缺少结构 → unknown。
LLM 只能做抽取（`make_llm_extractor(llm)` 或自定义 `extractor`，只在规则解析失败时调用），
**最终比较全部用规则，且不采信 LLM 给出的任何结论字段**。

语料与隔离（P2.7）：
  · 最低标准（强制底线）**只看** platform 的 mandatory_engineering_code 且 status=in_force；
    unverified 仍保留为底线（只 warning: mandatory_floor_unverified / platform_unverified_text）；
    多个适用强制条款时**全部满足**才算可执行。
  · 相关标准 / 合同提醒：可看平台推荐性国标 + **租户私有库**（client_contract / client_standard 等）。
  · **GF-2017-0201（source_type=contract_template）只作参考，不算用户合同**；
    只有租户 `client_contract` 或 `contract_included=true` 的明确纳入合同才算「合同约定」。
  · 没有用户合同时合同说明必须为「未提供合同：无法确认合同约定…」；不得用示范文本冒充用户合同。
  · 平台语料不得出现 client_*；租户语料 tenant_id 必须等于当前 tenant_id（否则 ValueError）。

判定：
  · 低于强制底线 → False + 引强制标准
  · 等于 / 高于强制底线 → True
  · 低于平台推荐性标准（但满足底线）→ True + 「低于推荐性标准」提醒
  · 高于推荐性标准 → True + 「更严格」提醒
  · 无合同但满足底线 → True + 「未提供合同 / 额外项目要求 / 建议书面确认」
  · 无可比基线 / 跨体系不可比 / 缺结构 → None (unknown)
输出：executable(bool|None), reason, parsed, minimum_standards[], related_standards[],
      differences, contract_note, reminders, warnings, citations, clauses, answer, trace
"""
import json
import re

from src.adjudicate.admissibility import admissibility
from src.retrieval.bm25 import load_support_corpus
from src.tenancy.registry import PLATFORM, validate_tenant_id
from src.v2.merge import MANDATORY, cmp_strictness, strictness_of

# 规范化条件（必须与 data/annotations/requirements_v0.json 及后续标注保持一致）
CANON_COND = {
    "inspection_batch_min_sample": "检验批容量 91~150 的最小抽样数量",
    "sampling_error_probability": "主控项目错判概率α和漏判概率β",
    "defect_liability_period": "缺陷责任期上限",
    "commencement_notice_lead_days": "开工通知提前天数",
    "inspection_batch_acceptance": "检验批验收严格度（主控项目全部合格为最严基准）",
}

# 关键词 → requirement_key（顺序：更具体的在前）
KEYWORDS = [
    ("inspection_batch_min_sample", ("最小抽样数量", "抽样数量")),
    ("sampling_error_probability", ("错判概率", "漏判概率")),
    ("defect_liability_period", ("缺陷责任期",)),
    ("commencement_notice_lead_days", ("开工通知",)),
    ("inspection_batch_acceptance", ("检验批验收",)),
]

# 需求检查问句特征（“能否执行 / 可以吗”类）
RC_PHRASES = ("能否执行", "可否执行", "是否可执行", "是否可行", "能不能执行", "可不可以",
              "可以吗", "能否采用", "可否采用", "是否允许", "是否满足", "能不能",
              "行不行", "是否合规", "合规吗", "能否实施")

DIR_MAP = {
    "不得低于": "min", "不得少于": "min", "不低于": "min", "不少于": "min", "不小于": "min",
    "至少": "min", "≥": "min", ">=": "min", "高于": "min", "大于": "min", "超过": "min", ">": "min",
    "不得高于": "max", "不得大于": "max", "不得超过": "max", "不高于": "max", "不大于": "max",
    "不超过": "max", "不多于": "max", "最多": "max", "至多": "max", "≤": "max", "<=": "max",
    "低于": "max", "小于": "max", "<": "max",
    "等于": "exact", "精确为": "exact", "＝": "exact", "=": "exact",
}
DIR_RE = re.compile("|".join(re.escape(t) for t in sorted(DIR_MAP, key=len, reverse=True)))
UNIT_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(个月|小时|毫米|MPa|mm|米|m|天|日|年|月|%|％|件|个|次|人|层|度|℃)")
_UNIT_NORM = {"％": "%", "个月": "月", "日": "天"}


def _norm_unit(u):
    u = (u or "").strip()
    return _UNIT_NORM.get(u, u)


def _bad(reason, raw=""):
    return {"ok": False, "reason": reason, "raw": raw}


def _num(v):
    try:
        return int(v) if float(v).is_integer() else float(v)
    except (TypeError, ValueError):
        return None


def _from_struct(obj, raw, source):
    rk = obj.get("requirement_key")
    if rk not in CANON_COND:
        return _bad("unparsed_requirement", raw)
    st = obj.get("strictness") if isinstance(obj.get("strictness"), dict) else obj
    cond = st.get("condition") or CANON_COND[rk]
    ordinal = st.get("ordinal")
    if ordinal is not None:
        v = _num(ordinal)
        if v is None:
            return _bad("missing_structure", raw)
        strict = {"ordinal": v, "unit": st.get("unit") or "ordinal",
                  "condition": cond, "source": "rule"}
    else:
        direction = st.get("direction")
        value = _num(st.get("value"))
        unit = _norm_unit(st.get("unit"))
        if direction not in ("min", "max", "exact") or value is None or not unit:
            return _bad("missing_structure", raw)
        strict = {"direction": direction, "value": value, "unit": unit,
                  "condition": cond, "source": "rule"}
    return {"ok": True, "requirement_key": rk, "condition": cond, "strictness": strict,
            "raw": raw, "extract_source": source}


def parse_requirement(text, extractor=None):
    """自由文本优先 → 结构化；解析失败且给了 extractor（LLM 抽取）→ 尝试一次；仍失败 → unknown。"""
    raw = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    if isinstance(text, dict):
        return _from_struct(text, raw, "structured")

    s = str(text or "")
    dm = DIR_RE.search(s)
    um = UNIT_RE.search(s)
    rk = next((k for k, kws in KEYWORDS if any(kw in s for kw in kws)), None)
    cond = None
    if rk == "inspection_batch_min_sample":
        if re.search(r"91\s*[~～\-—至]\s*150", s) or ("91" in s and "150" in s):
            cond = CANON_COND[rk]
    elif rk is not None:
        cond = CANON_COND[rk]

    ok = bool(dm and um and rk and cond)
    if ok:
        direction = DIR_MAP[dm.group(0)]
        value = _num(um.group(1))
        unit = _norm_unit(um.group(2))
        if value is not None and unit:
            strict = {"direction": direction, "value": value, "unit": unit,
                      "condition": cond, "source": "rule"}
            return {"ok": True, "requirement_key": rk, "condition": cond,
                    "strictness": strict, "raw": raw, "extract_source": "rule"}

    if extractor is not None:
        try:
            obj = extractor(s)
        except Exception:  # noqa: BLE001 —— LLM 抽取失败不影响规则判定，直接 unknown
            obj = None
        if isinstance(obj, dict):
            res = _from_struct(obj, raw, "llm")
            if res.get("ok"):
                return res

    if rk is None:
        return _bad("unparsed_requirement", raw)
    if not dm or not um:
        return _bad("missing_structure", raw)
    return _bad("missing_condition", raw)


# ---------------- LLM 抽取（可选入口；仅抽取，不做判定） ----------------

EXTRACT_SYS = (
    "你是工程合规要求的『信息抽取器』。只从用户要求原文中抽取结构化字段，"
    "不得给出可执行性结论、不得引用条文、不得补充原文没有的数字或条件。"
    "只输出一个 JSON 对象（无解释、无代码块）："
    '{"requirement_key": "...", "direction": "min|max|exact", "value": 数字, "unit": "...", "condition": "..."}'
)
EXTRACT_KEYS = sorted(CANON_COND.keys())


def _parse_json_reply(reply):
    if not reply:
        return None
    s = reply.strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    return obj if isinstance(obj, dict) else None


def make_llm_extractor(llm):
    """返回 extractor(text) → dict|None；失败时把原因记录在 extractor.last_error。"""
    def extractor(text):
        extractor.last_error = None
        if llm is None or not getattr(llm, "configured", False):
            extractor.last_error = "not_configured"
            return None
        user = ("要求原文：%s\n\n允许的 requirement_key：%s\n条件规范：%s\n"
                "只输出 JSON：{\"requirement_key\":...,\"direction\":\"min|max|exact\","
                "\"value\":数字,\"unit\":...,\"condition\":...}") % (
                    text, "、".join(EXTRACT_KEYS), json.dumps(CANON_COND, ensure_ascii=False))
        try:
            reply = llm.chat(EXTRACT_SYS, user)
        except Exception:  # noqa: BLE001 —— LLM 失败 → 回退规则
            extractor.last_error = "llm_error"
            return None
        reply = (reply or "").strip()
        if not reply:
            extractor.last_error = "llm_empty"
            return None
        obj = _parse_json_reply(reply)
        if obj is None:
            extractor.last_error = "llm_json_invalid"
            return None
        # 只取抽取字段；LLM 若输出 executable/verdict 等结论字段一律忽略（不采信）
        return {k: obj.get(k) for k in ("requirement_key", "direction", "value", "unit",
                                        "condition", "strictness") if k in obj}

    extractor.last_error = None
    return extractor


# ---------------- 问句识别（主 Pipeline 路由用） ----------------

def has_requirement_features(s):
    """含已知事项关键词 + 数值单位（即使缺方向/条件，也交给规则判 unknown）。"""
    key_hit = any(any(kw in s for kw in kws) for _, kws in KEYWORDS)
    return bool(key_hit and UNIT_RE.search(s))


def is_requirement_check_query(query):
    """识别「某要求能否执行 / 可以吗」类问题。"""
    q = str(query or "")
    if not any(p in q for p in RC_PHRASES):
        return False
    if parse_requirement(q).get("ok"):
        return True
    return has_requirement_features(q)


# ---------------- 语料角色与隔离 ----------------

def _role_for(c, side):
    """角色：mandatory_floor / contract(用户合同) / contract_template(参考) / recommended / tenant_standard / client_requirement / other"""
    if side == "platform":
        if c.get("authority_level") == MANDATORY and c.get("tenant_id", PLATFORM) == PLATFORM:
            return "mandatory_floor"
        if c.get("source_type") == "contract_template":
            if c.get("contract_included") is True:
                return "contract"          # 明确纳入的合同才算合同约定
            return "contract_template"     # GF 示范文本：仅参考
        if c.get("source_type") == "standard" and c.get("binding_status") == "recommended":
            return "recommended"
        if c.get("contract_included") is True:
            return "contract"
        return "other"
    # tenant side
    if c.get("source_type") == "client_contract" or c.get("contract_included") is True:
        return "contract"
    if c.get("client_requirement"):
        return "client_requirement"
    if c.get("source_type", "").startswith("client_"):
        return "tenant_standard"
    return "other"


def _pub_standard(c, role, cmp, side):
    st = strictness_of(c)
    return {
        "ref": c.get("chunk_id"),
        "side": side,
        "doc_id": c.get("doc_id"),
        "doc_title": c.get("doc_title"),
        "clause_no": c.get("clause_no"),
        "version": c.get("version") or c.get("doc_version"),
        "role": role,
        "authority_level": c.get("authority_level"),
        "binding_status": c.get("binding_status"),
        "status": c.get("status"),
        "verification_status": c.get("verification_status"),
        "strictness": st,
        "relation": cmp,      # a_stricter=要求更严；b_stricter=基线更严；equal；unknown
        "text": c.get("text"),
    }


def _clause(c):
    return {
        "chunk_id": c.get("chunk_id"),
        "clause_no": c.get("clause_no"),
        "doc": "%s-%s" % (c.get("doc_id"), c.get("doc_version")),
        "doc_title": c.get("doc_title"),
        "text": c.get("text"),
    }


def _note_for(cmp, role):
    if role == "mandatory_floor" and cmp == "b_stricter":
        return "低于强制规范底线，不可采用"
    if role == "mandatory_floor":
        return "满足强制规范底线"
    if role == "recommended":
        if cmp == "b_stricter":
            return "低于推荐性标准（相关规范更严，请知悉）"
        if cmp == "a_stricter":
            return "高于推荐性标准（更严格）"
        return "与推荐性标准一致"
    if role == "contract":
        if cmp == "b_stricter":
            return "低于合同约定（合同要求更严）"
        if cmp == "a_stricter":
            return "高于合同约定（更严格）"
        return "与合同约定一致"
    if role == "contract_template":
        if cmp == "b_stricter":
            return "合同示范文本参考条文更严（不代表本项目合同约定）"
        if cmp == "a_stricter":
            return "高于合同示范文本参考条文（仅参考）"
        return "与示范文本参考条文一致"
    if role == "tenant_standard":
        if cmp == "b_stricter":
            return "租户私有库规范要求更严"
        if cmp == "a_stricter":
            return "高于租户私有库规范"
        return "与租户私有库规范一致"
    if role == "client_requirement":
        if cmp == "b_stricter":
            return "低于甲方已明确要求（租户私有库）"
        if cmp == "a_stricter":
            return "高于甲方已明确要求"
        return "与甲方已明确要求一致"
    return "相关条文"


def check_requirement(requirement, corpus=None, tenant_corpus=None, tenant_id=PLATFORM,
                      extractor=None, context=None):
    """A 规则：判定用户要求是否可执行（True / False / None）。"""
    context = context or {}
    validate_tenant_id(tenant_id, allow_platform=True)
    if corpus is None:
        corpus = load_support_corpus(PLATFORM)
    # ---- 隔离守卫
    for c in corpus:
        if c.get("tenant_id", PLATFORM) != PLATFORM:
            raise ValueError("platform corpus has foreign tenant_id: %s" % c.get("chunk_id"))
        if str(c.get("source_type", "")).startswith("client_"):
            raise ValueError("platform corpus leaked client_* chunk: %s" % c.get("chunk_id"))
    if tenant_corpus is None:
        tenant_corpus = [] if tenant_id == PLATFORM else load_support_corpus(tenant_id)
    if tenant_id == PLATFORM and tenant_corpus:
        raise ValueError("tenant_corpus provided for platform tenant_id")
    for c in tenant_corpus:
        if c.get("tenant_id") != tenant_id:
            raise ValueError("tenant corpus isolation violated: chunk %s tenant_id=%r expected=%r"
                             % (c.get("chunk_id"), c.get("tenant_id"), tenant_id))
        if c.get("tenant_id") == PLATFORM:
            raise ValueError("tenant corpus must not contain platform chunk: %s" % c.get("chunk_id"))

    raw = requirement if isinstance(requirement, str) else json.dumps(requirement, ensure_ascii=False)
    trace = []
    parsed = parse_requirement(requirement, extractor=extractor)
    warnings, reminders, differences = [], [], []
    minimum, related, uncomparable = [], [], []
    if not parsed.get("ok"):
        trace.append({"step": "parse", "ok": False, "reason": parsed.get("reason")})
        return {
            "executable": None, "reason": parsed.get("reason", "missing_structure"),
            "parsed": parsed, "requirement": raw, "tenant_id": tenant_id,
            "minimum_standards": [], "related_standards": [], "uncomparable": [],
            "differences": [], "contract_note": "", "reminders": [], "warnings": [],
            "citations": [], "clauses": [],
            "answer": "无法判定：未能从要求中提取结构化信息（缺少事项 / 方向 / 数值 / 单位 / 条件）。",
            "trace": trace + [{"step": "final", "executable": None}],
        }
    trace.append({"step": "parse", "ok": True, "requirement_key": parsed["requirement_key"],
                  "strictness": parsed["strictness"], "extract_source": parsed["extract_source"]})

    req_st = parsed["strictness"]
    key = parsed["requirement_key"]
    pool = []
    for c in corpus:
        pool.append((c, "platform"))
    for c in tenant_corpus:
        pool.append((c, "tenant"))

    for c, side in pool:
        if c.get("requirement_key") != key:
            continue
        if c.get("status", "in_force") != "in_force":
            trace.append({"step": "baseline_skip", "ref": c.get("chunk_id"), "why": "not_in_force"})
            continue
        adm = admissibility(c)
        if not adm["admissible"]:
            trace.append({"step": "baseline_skip", "ref": c.get("chunk_id"),
                          "why": ",".join(adm["reasons"])})
            continue
        role = _role_for(c, side)
        if side == "tenant" and role == "mandatory_floor":
            role = "tenant_standard"       # 强制底线只看 platform
        bst = strictness_of(c)
        if bst is None:
            uncomparable.append({"ref": c.get("chunk_id"), "side": side, "role": role,
                                 "reason": "baseline_missing_strictness"})
            continue
        cmp = cmp_strictness(req_st, bst)
        if cmp == "unknown":
            uncomparable.append({"ref": c.get("chunk_id"), "side": side, "role": role,
                                 "reason": "incomparable_cross_system"})
            trace.append({"step": "compare", "ref": c.get("chunk_id"), "relation": "unknown"})
            continue
        entry = _pub_standard(c, role, cmp, side)
        entry["admissibility_warnings"] = adm["warnings"]
        if role == "mandatory_floor":
            minimum.append(entry)
            for w in adm["warnings"]:
                if w not in warnings:
                    warnings.append(w)
            if c.get("verification_status") == "unverified" and "mandatory_floor_unverified" not in warnings:
                warnings.append("mandatory_floor_unverified")
        else:
            related.append(entry)
        differences.append({
            "ref": c.get("chunk_id"), "side": side, "role": role, "relation": cmp,
            "baseline_strictness": bst, "requirement_strictness": req_st,
            "detail": _note_for(cmp, role),
        })
        trace.append({"step": "compare", "ref": c.get("chunk_id"), "side": side,
                      "role": role, "relation": cmp})

    # ---- 判定
    executable, reason = None, None
    contract_cmps = [e for e in related if e["role"] == "contract"]
    template_cmps = [e for e in related if e["role"] == "contract_template"]
    rec_cmps = [e for e in related if e["role"] == "recommended"]
    tenant_cmps = [e for e in related if e["role"] in ("tenant_standard", "client_requirement")]

    if minimum:
        violations = [e for e in minimum if e["relation"] == "b_stricter"]
        if violations:
            executable, reason = False, "below_mandatory_floor"
            reminders.append({"code": "below_mandatory_floor",
                              "note": "该要求低于强制规范底线，不可作为合规结论"})
        else:
            executable, reason = True, "ok"
            if any(e["relation"] == "b_stricter" for e in rec_cmps):
                reminders.append({"code": "lower_than_recommended",
                                  "note": "满足强制底线，但低于平台推荐性标准（相关规范更严，请知悉）"})
            if rec_cmps and all(e["relation"] == "a_stricter" for e in rec_cmps):
                reminders.append({"code": "stricter_than_recommended",
                                  "note": "高于推荐性标准（更严格）"})
            if any(e["relation"] == "equal" for e in rec_cmps) and \
                    not any(e["relation"] in ("a_stricter", "b_stricter") for e in rec_cmps):
                reminders.append({"code": "equal_to_recommended", "note": "与推荐性标准一致"})
            if any(e["role"] == "tenant_standard" and e["relation"] == "b_stricter"
                   for e in tenant_cmps):
                reminders.append({"code": "stricter_tenant_standard",
                                  "note": "租户私有库规范要求更严，请知悉"})
            if any(e["role"] == "client_requirement" and e["relation"] == "b_stricter"
                   for e in tenant_cmps):
                reminders.append({"code": "below_client_requirement",
                                  "note": "低于甲方已明确要求（租户私有库），请核对"})
    else:
        if uncomparable and not related:
            executable, reason = None, "incomparable_cross_system"
        elif related:
            executable, reason = None, "no_mandatory_baseline"
        elif uncomparable:
            executable, reason = None, "baseline_missing_strictness" if all(
                u["reason"] == "baseline_missing_strictness" for u in uncomparable) \
                else "incomparable_cross_system"
        else:
            executable, reason = None, "no_comparable_baseline"

    # ---- 合同说明（contract_note）
    # 只有用户合同（tenant client_contract / contract_included=true）才算「合同约定」
    contract_note = ""
    if executable is not None:
        if contract_cmps:
            if any(e["relation"] == "b_stricter" for e in contract_cmps):
                contract_note = "合同已约定且要求更严：请按合同执行，或由甲方书面变更。"
                reminders.append({"code": "lower_than_contract",
                                  "note": "低于合同约定（合同要求更严），请核对或书面变更"})
            elif any(e["relation"] == "a_stricter" for e in contract_cmps):
                contract_note = "高于合同约定（更严格）：建议书面变更/确认。"
                reminders.append({"code": "stricter_than_contract",
                                  "note": "高于合同约定，建议书面变更/确认"})
            else:
                contract_note = "与合同约定一致。"
        else:
            contract_note = "未提供合同：无法确认合同约定（不能视为合同未约定）"
            if template_cmps:
                contract_note += "；合同示范文本条文仅作参考，不代表本项目合同约定"
            contract_note += "；属额外项目要求，建议书面确认。"
            reminders.append({"code": "extra_project_requirement",
                              "note": "未提供合同；属额外项目要求，建议书面确认"})
    else:
        if contract_cmps:
            contract_note = "合同已约定相关要求，但缺少强制规范基线，暂无法判定可执行性。"
            if any(e["relation"] == "b_stricter" for e in contract_cmps):
                reminders.append({"code": "lower_than_contract",
                                  "note": "低于合同约定（合同要求更严），请核对或书面变更"})
            elif any(e["relation"] == "a_stricter" for e in contract_cmps):
                reminders.append({"code": "stricter_than_contract",
                                  "note": "高于合同约定，建议书面变更/确认"})
        elif template_cmps:
            contract_note = ("未提供合同：无法确认合同约定（不能视为合同未约定）；"
                             "合同示范文本条文仅作参考，且缺少强制规范基线，暂无法判定可执行性。")
        else:
            contract_note = ("未提供合同：无法确认合同约定（不能视为合同未约定）；"
                             "且缺少强制规范基线，暂无法判定可执行性。")

    if uncomparable:
        warnings.append("uncomparable_baseline")

    # ---- 引用（只引用列出的标准）
    cited, seen = [], set()
    for e in minimum + related:
        cid = e["ref"]
        if cid not in seen:
            seen.add(cid)
            cited.append(cid)
    by_cid = {}
    for c, _side in pool:
        if c.get("chunk_id"):
            by_cid[c["chunk_id"]] = c
    clauses = [_clause(by_cid[cid]) for cid in cited if cid in by_cid]

    if executable is True:
        ans = "可执行：满足强制规范底线。"
        if reminders:
            seen_notes = []
            for r in reminders:
                if r["note"] not in seen_notes:
                    seen_notes.append(r["note"])
            ans += " 提醒：" + "；".join(seen_notes) + "。"
    elif executable is False:
        ans = "不可执行：该要求低于强制规范底线，不能作为合规结论依据。"
    else:
        ans_map = {
            "no_mandatory_baseline": "无法判定：缺少适用的平台强制规范基线（推荐性/合同/示范文本条文不构成最低标准）。",
            "incomparable_cross_system": "无法判定：要求与基线跨体系/不可比（单位、方向或条件不一致）。",
            "no_comparable_baseline": "无法判定：没有可比对的基线条文。",
            "baseline_missing_strictness": "无法判定：基线条文缺少结构化严格度数据。",
            "missing_structure": "无法判定：要求缺少结构化信息（事项 / 方向 / 数值 / 单位 / 条件）。",
            "unparsed_requirement": "无法判定：要求无法解析为可比对的事项。",
            "missing_condition": "无法判定：要求缺少适用条件（例如检验批容量区间）。",
        }
        ans = ans_map.get(reason, "无法判定。")
    trace.append({"step": "final", "executable": executable, "reason": reason})

    return {
        "executable": executable,
        "reason": reason,
        "parsed": parsed,
        "requirement": raw,
        "tenant_id": tenant_id,
        "minimum_standards": minimum,
        "related_standards": related,
        "uncomparable": uncomparable,
        "differences": differences,
        "contract_note": contract_note,
        "reminders": reminders,
        "warnings": warnings,
        "citations": cited,
        "clauses": clauses,
        "answer": ans,
        "trace": trace,
    }

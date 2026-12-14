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
from src.tenancy.requirements import load_contract_manifest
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
    ("inspection_batch_acceptance", ("检验批验收", "主控项目", "一般项目")),
]

# 需求检查问句特征（“能否执行 / 可以吗”类；P2.8 起含定性要求结构，不依赖数值/单位/关键词）
RC_PHRASES = ("能否执行", "可否执行", "是否可执行", "是否可行", "能不能执行", "可不可以",
              "可以吗", "能否采用", "可否采用", "是否允许", "是否满足", "能不能",
              "行不行", "是否合规", "合规吗", "能否实施")
# 要求结构短语（“甲方要求 / 取消 / 不验收 / 不得验收 / 只验收 …”）
REQ_STRUCT_PHRASES = ("甲方要求", "甲方明确要求", "取消", "不验收", "免验", "仅验收",
                      "只验收", "只按", "仅按", "只执行", "只采用", "不设主控", "不设一般",
                      "不得验收", "不得取消", "不得免除", "不执行", "不按")
# 定性组件目录（与 data/annotations/obligations_v0.json component_catalog 一致）
COMPONENT_CATALOG = ("主控项目", "一般项目")
# 排除/否定动词（出现在组件名前或后）
EXCLUDE_VERBS = ("取消", "不验收", "不进行验收", "不进行", "不验", "不做", "免验", "免除",
                 "不含", "去掉", "省略", "不设", "无需", "不用", "可以不做", "不得验收",
                 "禁止验收", "不要求")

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
    if isinstance(obj.get("components"), dict):
        return _parse_qualitative_struct(obj, raw, source)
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


def _parse_qualitative(s):
    """定性要求解析（不依赖数值/单位）：识别 事项 + 组件（included/excluded）。

    返回 {"ok": True, "kind": "qualitative", ...} 或 None（不是可识别的定性要求）。
    """
    rk = next((k for k, kws in KEYWORDS if any(kw in s for kw in kws)), None)
    present = [c for c in COMPONENT_CATALOG if c in s]
    included, excluded = [], []
    for comp in COMPONENT_CATALOG:
        for m in re.finditer(re.escape(comp), s):
            before = s[max(0, m.start() - 10):m.start()]
            after = s[m.end():m.end() + 10]
            if any(v in before for v in EXCLUDE_VERBS) or any(
                    v in after for v in ("不验收", "不进行", "不验", "不做", "取消", "免验",
                                         "可以不验", "可以不做", "免于验收", "不设", "取消")):
                excluded.append(comp)
    explicit_only = False
    m_only = re.search(r"(?:只|仅)(?:需|需要|做|按|要求|针对)?(?:验收|做|执行|采用|保留|进行|设)?"
                       r"([^，。？?；]{0,30})", s)
    if m_only:
        seg = m_only.group(1)
        only_comps = [c for c in COMPONENT_CATALOG if c in seg]
        if only_comps:
            explicit_only = True
            included = list(only_comps)
            excluded = list(dict.fromkeys(excluded + [c for c in COMPONENT_CATALOG
                                                      if c not in only_comps]))
    for comp in present:
        if comp not in excluded and comp not in included:
            included.append(comp)
    if not present and not included and not excluded:
        return None
    if rk is None:
        rk = "inspection_batch_acceptance"
    return {"ok": True, "kind": "qualitative", "requirement_key": rk,
            "condition": "qualitative_components", "strictness": None,
            "components": {"included": included, "excluded": excluded,
                           "explicit_only": explicit_only},
            "raw": s, "extract_source": "rule"}


def _parse_qualitative_struct(obj, raw, source):
    rk = obj.get("requirement_key")
    comps = obj.get("components")
    if not isinstance(comps, dict) or rk not in CANON_COND:
        return _bad("qualitative_unrecognized", raw)
    inc_raw = comps.get("included", [])
    exc_raw = comps.get("excluded", [])
    # 两者都必须是 list；任一组件不在目录内 → 整体拒绝（不静默过滤，避免部分未知映射被当作有效抽取）
    if not isinstance(inc_raw, list) or not isinstance(exc_raw, list):
        return _bad("qualitative_unrecognized", raw)
    if any((not isinstance(c, str)) or c not in COMPONENT_CATALOG for c in inc_raw + exc_raw):
        return _bad("qualitative_unrecognized", raw)
    inc = list(dict.fromkeys(inc_raw))
    exc = list(dict.fromkeys(exc_raw))
    if not inc and not exc:
        return _bad("qualitative_unrecognized", raw)
    return {"ok": True, "kind": "qualitative", "requirement_key": rk,
            "condition": "qualitative_components", "strictness": None,
            "components": {"included": inc, "excluded": exc,
                           "explicit_only": bool(comps.get("explicit_only"))},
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

    # 定性要求（不依赖数值/单位）：事项 + 组件
    qres = _parse_qualitative(s)
    if qres is not None:
        return qres

    if extractor is not None:
        try:
            obj = extractor(s)
        except Exception:  # noqa: BLE001 —— LLM 抽取失败不影响规则判定，直接 unknown
            obj = None
        if isinstance(obj, dict):
            res = _from_struct(obj, raw, "llm")
            if res.get("ok"):
                return res

    if is_requirement_check_query(s) and not UNIT_RE.search(s):
        return _bad("qualitative_unrecognized", raw)
    if rk is None:
        return _bad("unparsed_requirement", raw)
    if not dm or not um:
        return _bad("missing_structure", raw)
    return _bad("missing_condition", raw)


# ---------------- LLM 抽取（可选入口；仅抽取，不做判定） ----------------

EXTRACT_SYS = (
    "你是工程合规要求的『信息抽取器』。只从用户要求原文中抽取结构化字段或把定性要求映射到目录，"
    "不得给出可执行性结论、不得引用条文、不得补充原文没有的数字或条件。"
    "只输出一个 JSON 对象（无解释、无代码块）。数值型："
    '{"requirement_key": "...", "direction": "min|max|exact", "value": 数字, "unit": "...", "condition": "..."}；'
    "定性型："
    '{"requirement_key": "...", "components": {"included": [...], "excluded": [...]}}'
    "（components 只能取目录值，不得输出 executable/verdict 等结论字段）"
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
        user = ("要求原文：%s\n\n允许的 requirement_key：%s\n组件目录（定性要求用）：%s\n条件规范：%s\n"
                "只输出 JSON：数值型 {\"requirement_key\":...,\"direction\":\"min|max|exact\","
                "\"value\":数字,\"unit\":...,\"condition\":...}；"
                "定性型 {\"requirement_key\":...,\"components\":{\"included\":[...],\"excluded\":[...]}}") % (
                    text, "、".join(EXTRACT_KEYS), "、".join(COMPONENT_CATALOG),
                    json.dumps(CANON_COND, ensure_ascii=False))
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
                                        "condition", "strictness", "components")
                if k in obj}

    extractor.last_error = None
    return extractor


# ---------------- 问句识别（主 Pipeline 路由用） ----------------

def has_requirement_features(s):
    """含已知事项关键词 + 数值单位（即使缺方向/条件，也交给规则判 unknown）。"""
    key_hit = any(any(kw in s for kw in kws) for _, kws in KEYWORDS)
    return bool(key_hit and UNIT_RE.search(s))


def is_requirement_check_query(query):
    """识别要求检查问题（P2.8 扩展：要求结构短语即可，不依赖数值/单位/已知关键词）。

    含『可以吗/能否执行』类问句、『甲方要求/取消/不验收/只验收/不得验收』等要求结构 → True。
    """
    q = str(query or "")
    if any(p in q for p in RC_PHRASES):
        return True
    if any(p in q for p in REQ_STRUCT_PHRASES):
        return True
    if re.search(r"只[^，。？?]{0,4}(?:验收|执行|采用|按|做|设|包含|使用)", q):
        return True
    if re.search(r"不得(?:验收|取消|免除|采用|执行|按)", q):
        return True
    return False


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


def _fmt_ref(e):
    return "《%s》（%s）第 %s 条" % (e.get("doc_title"), e.get("doc_id"), e.get("clause_no"))


def _contract_relation_phrase(rel):
    if rel == "b_stricter":
        return "合同已约定且要求更严：请按合同执行，或由甲方书面变更"
    if rel == "a_stricter":
        return "合同已约定；高于合同约定（更严格），建议书面变更/确认"
    if rel == "equal":
        return "合同已约定，与合同约定一致"
    return "合同已约定对应条款（无法自动比较严格度，请人工核对）"


def _contract_status_of(has_contract, complete, match):
    if not has_contract:
        return "not_provided"
    if not complete:
        return "provided_incomplete"
    return "provided_match" if match else "provided_no_match"


def _contract_block(status, executable, contract_cmps, template_cmps):
    """按 contract_status 生成 contract_note + 提醒（P2.8）。"""
    reminders = []
    match_refs = "；".join(_fmt_ref(e) for e in contract_cmps)
    rel = None
    if contract_cmps:
        rels = [e.get("relation") for e in contract_cmps]
        if "b_stricter" in rels:
            rel = "b_stricter"
        elif "a_stricter" in rels:
            rel = "a_stricter"
        elif all(r == "equal" for r in rels):
            rel = "equal"
        else:
            rel = "unknown"

    if status == "not_provided":
        note = "未提供合同：无法确认合同约定"
        if template_cmps:
            note += "；合同示范文本条文仅作参考，不代表本项目合同约定"
        if executable is not None:
            note += "；属额外项目要求，建议书面确认。"
            reminders.append({"code": "extra_project_requirement",
                              "note": "未提供合同；属额外项目要求，建议书面确认"})
        else:
            note += "；且缺少强制规范基线，暂无法判定可执行性。"
        return note, reminders

    if status == "provided_match":
        phrase = _contract_relation_phrase(rel)
        if executable is None:
            note = "%s（依据%s），但缺少强制规范基线，暂无法判定可执行性。" % (phrase, match_refs)
        else:
            note = "%s（依据%s）。" % (phrase, match_refs)
        if rel == "b_stricter":
            reminders.append({"code": "lower_than_contract",
                              "note": "低于合同约定（合同要求更严），请核对或书面变更"})
        elif rel == "a_stricter":
            reminders.append({"code": "stricter_than_contract",
                              "note": "高于合同约定，建议书面变更/确认"})
        return note, reminders

    if status == "provided_no_match":
        reminders.append({"code": "contract_clause_not_found",
                          "note": "在已提供合同文件中未找到该事项的对应条款"})
        if executable is not None:
            note = "在已提供合同文件中未找到该事项的对应条款；属额外项目要求，建议书面确认。"
            reminders.append({"code": "extra_project_requirement",
                              "note": "属额外项目要求，建议书面确认"})
        else:
            note = "在已提供合同文件中未找到该事项的对应条款；且缺少强制规范基线，暂无法判定可执行性。"
        return note, reminders

    # provided_incomplete：未声明完整，只能说「以已提供文件为限」
    prefix = "已提供合同文件未声明完整，以下结论以已提供文件为限："
    if contract_cmps:
        phrase = _contract_relation_phrase(rel)
        if executable is None:
            note = prefix + "%s（依据%s），但缺少强制规范基线，暂无法判定可执行性。" % (
                phrase, match_refs)
        else:
            note = prefix + "%s（依据%s）。" % (phrase, match_refs)
        if rel == "b_stricter":
            reminders.append({"code": "lower_than_contract",
                              "note": "低于合同约定（合同要求更严），请核对或书面变更"})
        elif rel == "a_stricter":
            reminders.append({"code": "stricter_than_contract",
                              "note": "高于合同约定，建议书面变更/确认"})
    else:
        reminders.append({"code": "contract_clause_not_found",
                          "note": "在已提供合同文件中未找到该事项的对应条款"})
        if executable is not None:
            note = prefix + "在已提供合同文件中未找到该事项的对应条款；属额外项目要求，建议书面确认。"
            reminders.append({"code": "extra_project_requirement",
                              "note": "属额外项目要求，建议书面确认"})
        else:
            note = prefix + "在已提供合同文件中未找到该事项的对应条款；且缺少强制规范基线，暂无法判定可执行性。"
    return note, reminders


def check_requirement(requirement, corpus=None, tenant_corpus=None, tenant_id=PLATFORM,
                      extractor=None, context=None):
    """A 规则：判定用户要求是否可执行（True / False / None）。

    A 判定不受 P2.8 影响（仍以平台强制规范为最低标准；qualitative 走 required_components 义务）。
    """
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
    warnings, reminders, differences = [], [], []
    minimum, related, uncomparable = [], [], []

    # ---- 合同提供情况（只看租户私有库；GF 示范文本不算）
    has_contract = any(_role_for(c, "tenant") == "contract" for c in tenant_corpus)
    complete = False
    if has_contract:
        if any(c.get("source_type") == "client_contract" and c.get("contract_complete") is True
               for c in tenant_corpus):
            complete = True
        elif tenant_id != PLATFORM:
            complete = bool(load_contract_manifest(tenant_id).get("complete"))

    parsed = parse_requirement(requirement, extractor=extractor)
    if not parsed.get("ok"):
        status = _contract_status_of(has_contract, complete, False)
        cnote, crem = _contract_block(status, None, [], [])
        trace.append({"step": "parse", "ok": False, "reason": parsed.get("reason")})
        reason = parsed.get("reason", "missing_structure")
        return {
            "executable": None, "reason": reason,
            "parsed": parsed, "requirement": raw, "tenant_id": tenant_id,
            "has_contract": has_contract,
            "contract_status": status,
            "contract_note": cnote,
            "need_manual_review": reason in ("qualitative_unrecognized", "qualitative_incomplete"),
            "minimum_standards": [], "related_standards": [], "uncomparable": [],
            "differences": [], "reminders": crem, "warnings": [],
            "citations": [], "clauses": [],
            "answer": "无法判定：未能从要求中提取结构化信息（缺少事项 / 方向 / 数值 / 单位 / 条件）。",
            "trace": trace + [{"step": "final", "executable": None}],
        }
    trace.append({"step": "parse", "ok": True, "requirement_key": parsed["requirement_key"],
                  "kind": parsed.get("kind", "numeric"),
                  "extract_source": parsed["extract_source"]})

    req_st = parsed.get("strictness")
    key = parsed["requirement_key"]
    qualitative = parsed.get("kind") == "qualitative"
    pool = []
    for c in corpus:
        pool.append((c, "platform"))
    for c in tenant_corpus:
        pool.append((c, "tenant"))

    executable, reason = None, None
    contract_cmps, template_cmps, rec_cmps, tenant_cmps = [], [], [], []

    if qualitative:
        # ---- 定性要求：按强制底线条文的 required_components 判定（不依赖数值）
        inc = set(parsed["components"].get("included", []))
        exc = set(parsed["components"].get("excluded", []))
        exp_only = bool(parsed["components"].get("explicit_only"))
        obligations = []
        for c, side in pool:
            if side != "platform":
                continue
            if c.get("requirement_key") != key:
                continue
            if c.get("authority_level") != MANDATORY or not c.get("required_components"):
                continue
            if c.get("status", "in_force") != "in_force":
                trace.append({"step": "baseline_skip", "ref": c.get("chunk_id"), "why": "not_in_force"})
                continue
            adm = admissibility(c)
            if not adm["admissible"]:
                trace.append({"step": "baseline_skip", "ref": c.get("chunk_id"),
                              "why": ",".join(adm["reasons"])})
                continue
            obligations.append((c, adm))
        for c, side in pool:
            if _role_for(c, side) != "contract":
                continue
            if c.get("requirement_key") != key:
                continue
            if c.get("status", "in_force") != "in_force":
                continue
            adm = admissibility(c)
            if not adm["admissible"]:
                continue
            entry = _pub_standard(c, "contract", "unknown", side)
            contract_cmps.append(entry)
            related.append(entry)
            differences.append({"ref": c.get("chunk_id"), "side": side, "role": "contract",
                                "relation": "unknown",
                                "detail": "合同有对应条款（定性要求，请人工核对条款内容）"})
        if not obligations:
            executable, reason = None, "no_qualitative_obligation"
            trace.append({"step": "qualitative", "obligations": 0})
        else:
            any_violation, all_satisfied = False, True
            for c, adm in obligations:
                req_comp = list(c["required_components"])
                missing_exc = [x for x in req_comp if x in exc]
                missing_only = [x for x in req_comp if x not in inc] if exp_only else []
                missing = list(dict.fromkeys(missing_exc + missing_only))
                if missing:
                    rel = "violates_required_component"
                    any_violation, all_satisfied = True, False
                elif all(x in inc for x in req_comp):
                    rel = "satisfies_components"
                else:
                    rel = "uncompared"
                    all_satisfied = False
                entry = _pub_standard(c, "mandatory_floor", rel, "platform")
                entry["required_components"] = req_comp
                entry["missing_components"] = missing
                entry["admissibility_warnings"] = adm["warnings"]
                minimum.append(entry)
                for w in adm["warnings"]:
                    if w not in warnings:
                        warnings.append(w)
                if c.get("verification_status") == "unverified" and \
                        "mandatory_floor_unverified" not in warnings:
                    warnings.append("mandatory_floor_unverified")
                if missing:
                    detail = "缺少强制条文必需组件：" + "、".join(missing)
                elif rel == "satisfies_components":
                    detail = "满足强制组件要求"
                else:
                    detail = "定性要求未完全覆盖必需组件，需人工确认"
                differences.append({"ref": c.get("chunk_id"), "side": "platform",
                                    "role": "mandatory_floor", "relation": rel,
                                    "required_components": req_comp,
                                    "missing_components": missing, "detail": detail})
                trace.append({"step": "qualitative_compare", "ref": c.get("chunk_id"),
                              "relation": rel, "missing_components": missing})
            if any_violation:
                executable, reason = False, "below_mandatory_floor"
                missing_all = []
                for e in minimum:
                    for m in e["missing_components"]:
                        if m not in missing_all:
                            missing_all.append(m)
                reminders.append({"code": "below_mandatory_floor",
                                  "note": "该要求缺少强制规范必需的组件（%s），低于强制规范底线，不可采用"
                                          % "、".join(missing_all)})
            elif all_satisfied:
                executable, reason = True, "ok"
            else:
                executable, reason = None, "qualitative_incomplete"
    else:
        # ---- 数值型要求（原有 A 规则，不改判定）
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
                if role == "contract":
                    entry = _pub_standard(c, role, "unknown", side)
                    contract_cmps.append(entry)
                    related.append(entry)
                    differences.append({"ref": c.get("chunk_id"), "side": side, "role": role,
                                        "relation": "unknown",
                                        "detail": "合同有对应条款（缺少严格度数据，请人工核对）"})
                else:
                    uncomparable.append({"ref": c.get("chunk_id"), "side": side, "role": role,
                                         "reason": "baseline_missing_strictness"})
                continue
            cmp = cmp_strictness(req_st, bst)
            if cmp == "unknown":
                if role == "contract":
                    entry = _pub_standard(c, role, "unknown", side)
                    contract_cmps.append(entry)
                    related.append(entry)
                    differences.append({"ref": c.get("chunk_id"), "side": side, "role": role,
                                        "relation": "unknown",
                                        "detail": "合同有对应条款（要求与合同不可比，请人工核对）"})
                else:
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
                if c.get("verification_status") == "unverified" and \
                        "mandatory_floor_unverified" not in warnings:
                    warnings.append("mandatory_floor_unverified")
            else:
                related.append(entry)
                if role == "contract":
                    contract_cmps.append(entry)
                elif role == "contract_template":
                    template_cmps.append(entry)
                elif role == "recommended":
                    rec_cmps.append(entry)
                elif role in ("tenant_standard", "client_requirement"):
                    tenant_cmps.append(entry)
            differences.append({
                "ref": c.get("chunk_id"), "side": side, "role": role, "relation": cmp,
                "baseline_strictness": bst, "requirement_strictness": req_st,
                "detail": _note_for(cmp, role),
            })
            trace.append({"step": "compare", "ref": c.get("chunk_id"), "side": side,
                          "role": role, "relation": cmp})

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

    # ---- 合同说明（按 contract_status 输出）
    contract_status = _contract_status_of(has_contract, complete, bool(contract_cmps))
    contract_note, crem = _contract_block(contract_status, executable, contract_cmps, template_cmps)
    reminders.extend(crem)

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
        if reminders:
            seen_notes = []
            for r in reminders:
                if r["note"] not in seen_notes:
                    seen_notes.append(r["note"])
            ans += " " + "；".join(seen_notes) + "。"
    else:
        ans_map = {
            "no_mandatory_baseline": "无法判定：缺少适用的平台强制规范基线（推荐性/合同/示范文本条文不构成最低标准）。",
            "incomparable_cross_system": "无法判定：要求与基线跨体系/不可比（单位、方向或条件不一致）。",
            "no_comparable_baseline": "无法判定：没有可比对的基线条文。",
            "baseline_missing_strictness": "无法判定：基线条文缺少结构化严格度数据。",
            "missing_structure": "无法判定：要求缺少结构化信息（事项 / 方向 / 数值 / 单位 / 条件）。",
            "unparsed_requirement": "无法判定：要求无法解析为可比对的事项。",
            "missing_condition": "无法判定：要求缺少适用条件（例如检验批容量区间）。",
            "qualitative_unrecognized": "无法判定（需人工复核）：识别为要求结构，但无法映射到已标注的定性义务或事项。",
            "qualitative_incomplete": "无法判定（需人工确认）：定性要求只提到部分组件，无法确认是否满足强制条文全部必需组件。",
            "no_qualitative_obligation": "无法判定：该事项暂无结构化定性义务（required_components）可供比对。",
        }
        ans = ans_map.get(reason, "无法判定。")
    trace.append({"step": "final", "executable": executable, "reason": reason,
                  "contract_status": contract_status})

    return {
        "executable": executable,
        "reason": reason,
        "parsed": parsed,
        "requirement": raw,
        "tenant_id": tenant_id,
        "has_contract": has_contract,
        "contract_status": contract_status,
        "need_manual_review": reason in ("qualitative_unrecognized", "qualitative_incomplete"),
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

# -*- coding: utf-8 -*-
"""条款冲突裁决（纯规则代码，不调用 LLM）。

依据 GF-2017-0201《建设工程施工合同（示范文本）》通用合同条款 1.5「合同文件的优先顺序」：
    （1）合同协议书
    （2）中标通知书（如果有）
    （3）投标函及其附录（如果有）
    （4）专用合同条款及其附件
    （5）通用合同条款
    （6）技术标准和要求
    （7）图纸
    （8）已标价工程量清单或预算书
    （9）其他合同文件
    同类型文件以最新签署为准；专用合同条款优先于通用合同条款；
    强制性工程建设规范是底线（合同可更严，不能更松）；推荐性标准仅在合同约定采用时才有约束力。

规则无法判定的情形 → pending_v2（不硬答；并列展示 / 客户选择属于 V2）。
"""
from src.retrieval.bm25 import load_support_corpus

DOC15 = "GF-2017-0201#通用#1.5"

PRIORITY_ORDER = [
    (1, "agreement", "合同协议书"),
    (2, "letter_of_acceptance", "中标通知书"),
    (3, "bid_letter", "投标函及其附录"),
    (4, "special_condition", "专用合同条款及其附件"),
    (5, "general_condition", "通用合同条款"),
    (6, "technical_standard", "技术标准和要求"),
    (7, "drawings", "图纸"),
    (8, "priced_boq", "已标价工程量清单或预算书"),
    (9, "other_contract_doc", "其他合同文件"),
]
RANK = {k: r for r, k, _ in PRIORITY_ORDER}
TYPE_LABEL = {k: lbl for _, k, lbl in PRIORITY_ORDER}

REF_15 = "《建设工程施工合同（示范文本）》GF-2017-0201 通用合同条款 1.5（合同文件的优先顺序）"


def _eff(c):
    """补充协议：视为它所补充的文件类型，以自身签署日期参评（1.5 末段「同类文件以最新签署为准」）。"""
    if c.get("doc_type") == "supplementary_agreement":
        base = c.get("supplements") or "other_contract_doc"
        return base, c.get("issued_at", ""), c.get("clause_no", "")
    return c.get("doc_type"), c.get("issued_at", ""), c.get("clause_no", "")


def _step(rule, applied, detail):
    return {"rule": rule, "result": "applied" if applied else "skipped", "detail": detail}


def _out(case, status, winner, rule, trace):
    out = {
        "id": case.get("id"),
        "title": case.get("title", ""),
        "status": status,
        "rule": rule,
        "winner": None,
        "citations": [],
        "basis": {
            "rule": rule,
            "reference": REF_15 if rule.startswith(("R2", "R4")) else "",
        },
        "trace": trace,
    }
    if winner is not None:
        out["winner"] = {
            "ref": winner.get("ref"),
            "doc_type": winner.get("doc_type"),
            "clause_no": winner.get("clause_no"),
            "text": winner.get("text"),
            "synthetic": bool(winner.get("synthetic")),
        }
        out["citations"] = [winner.get("ref")]
        if not out["basis"]["reference"]:
            out["basis"]["reference"] = winner.get("authority") or winner.get("doc_type") or ""
    out["trace"] = trace + [{"rule": "final", "result": status,
                             "detail": ("winner=%s" % winner.get("ref")) if winner else "无胜出方（pending）"}]
    return out


def adjudicate(case):
    """返回裁决结果 + decision trace。确定性、可复跑；不做自然语言推断。"""
    cands = case.get("candidates", [])
    tr = []
    contract = [c for c in cands if c.get("authority", "contract_document") == "contract_document"
                and c.get("doc_type") not in ("mandatory_standard", "recommended_standard")]
    mand = [c for c in cands if c.get("authority") == "mandatory_standard"]
    rec = [c for c in cands if c.get("authority") == "recommended_standard"]

    # ---- R1 强制底线：强制性工程建设规范是底线，合同可更高但不能更低
    if mand:
        lower = [c for c in contract if c.get("strictness") == "lower"]
        stricter = [c for c in contract if c.get("strictness") == "stricter"]
        if lower:
            tr.append(_step("R1-mandatory-floor", True,
                            "合同约定低于强制性工程建设规范底线 → 强制规范胜（不得更松）"))
            return _out(case, "decided", mand[0], "R1-mandatory-floor", tr)
        if contract and len(stricter) == len(contract):
            tr.append(_step("R1-contract-stricter", True,
                            "合同约定严于强制性工程建设规范 → 合同可更高，合同胜"))
            return _out(case, "decided", stricter[0], "R1-contract-stricter", tr)
        tr.append(_step("R1-undetermined", True,
                        "存在强制规范候选，但缺少可比较的高低信息 → pending_v2"))
        return _out(case, "pending_v2", None, "R1-undetermined", tr)
    tr.append(_step("R1-mandatory-floor", False, "无强制性工程建设规范候选"))

    # ---- R3 推荐性标准：未约定采用则合同优先
    if rec:
        if not rec[0].get("adopted_by_contract"):
            tr.append(_step("R3-rec-nonbinding", True,
                            "推荐性条文未被合同约定采用 → 合同优先（非强制）"))
            if contract:
                return _out(case, "decided", contract[0], "R3-rec-nonbinding", tr)
            return _out(case, "pending_v2", None, "R3-rec-nonbinding", tr)
        tr.append(_step("R3-undetermined", True, "推荐标准被合同采用，需更细规则 → pending_v2"))
        return _out(case, "pending_v2", None, "R3-undetermined", tr)
    tr.append(_step("R3-rec-nonbinding", False, "无推荐性标准候选"))

    # ---- R4 同类型（含补充协议）同一事项：最新签署优先；同日 → pending
    groups = {}
    for c in contract:
        t, d, no = _eff(c)
        groups.setdefault((t, no), []).append((d, c))
    for (t, no), grp in groups.items():
        if len(grp) > 1:
            dates = {d for d, _ in grp}
            if len(dates) == 1:
                tr.append(_step("R4-tie", True,
                                "同类型（%s）同编号（%s）同日签署，无法判定先后 → pending_v2" % (t, no or "-")))
                return _out(case, "pending_v2", None, "R4-tie", tr)
            grp.sort(key=lambda x: x[0], reverse=True)
            tr.append(_step("R4-latest-signed", True,
                            "同一类内容的文件以最新签署为准：%s" % grp[0][1].get("ref")))
            return _out(case, "decided", grp[0][1], "R4-latest-signed", tr)
    tr.append(_step("R4-latest-signed", False, "无同类同编号的重复候选"))

    # ---- R2b 同编号：专用合同条款优先于通用合同条款
    if len(contract) == 2:
        a, b = contract
        if a.get("clause_no") and a.get("clause_no") == b.get("clause_no"):
            pair = {a.get("doc_type"), b.get("doc_type")}
            if pair == {"special_condition", "general_condition"}:
                win = a if a.get("doc_type") == "special_condition" else b
                tr.append(_step("R2b-special-over-general", True,
                                "同编号 %s：专用合同条款优先于通用合同条款" % a.get("clause_no")))
                return _out(case, "decided", win, "R2b-special-over-general", tr)
    tr.append(_step("R2b-special-over-general", False, "非同编号的专用/通用对"))

    # ---- R2 1.5 优先顺序
    ranked = []
    for c in contract:
        t, _, _ = _eff(c)
        if t in RANK:
            ranked.append((RANK[t], c))
    if not ranked:
        tr.append(_step("R2-priority-order", True, "无可排序候选 → pending_v2"))
        return _out(case, "pending_v2", None, "R2-undetermined", tr)
    ranked.sort(key=lambda x: x[0])
    if len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
        tr.append(_step("R2-tie", True, "1.5 优先级相同且无法用签署日期区分 → pending_v2"))
        return _out(case, "pending_v2", None, "R2-tie", tr)
    win = ranked[0][1]
    tr.append(_step("R2-priority-order", True,
                    "按 1.5 优先顺序：%s（第 %d 位）优先于其余候选"
                    % (TYPE_LABEL.get(_eff(win)[0], _eff(win)[0]), ranked[0][0])))
    return _out(case, "decided", win, "R2-priority-order", tr)


def verify_priority_order():
    """核对 1.5 条文顺序与 PRIORITY_ORDER 一致（防常量与原文漂移）。"""
    docs = {c["chunk_id"]: c for c in load_support_corpus("platform")}
    t = docs[DOC15]["text"]
    pos = []
    for r, k, lbl in PRIORITY_ORDER:
        idx = t.find("（%d）%s" % (r, lbl.split("及")[0][:2]))
        pos.append(idx)
    return all(p >= 0 for p in pos) and pos == sorted(pos)


__all__ = ["PRIORITY_ORDER", "RANK", "TYPE_LABEL", "adjudicate", "verify_priority_order", "DOC15"]

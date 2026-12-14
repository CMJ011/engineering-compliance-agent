# -*- coding: utf-8 -*-
"""V2 P2：两库候选合并（确定性规则；不调用 LLM）。

顺序（每一步都写入 decision_trace）：
  0. 隔离守卫：平台候选不得来自私有库 / 不得是 client_*；租户候选必须是当前 tenant_id
  1. 适用性：status 非现行排除（甲方明确要求除外，保留并提醒）；jurisdiction 不在适用范围排除
  2. 可采性 R0-4：admissibility()（unverified 仅警告、manual_review 阻断、平台强制底线不被 unverified 排除）
  3. 去重 R0-5：同标准同版本 → 平台已核验文本优先，客户副本标 duplicate
  4. 版本：不同版本 → 甲方指定版本优先（+ 版本状态提醒）；无指定 → 唯一现行版本；否则 conflict
  5. 甲方明确要求 R0-8：优先级 强制底线 > 甲方明确要求 >（无甲方要求时）同等适用取更严
     · 甲方要求低于强制底线 → blocked(lower_than_mandatory_floor)，不可作合规结论
     · 口头要求 → warnings: oral_requirement_prompt_written_confirmation
     · 与合同/招标冲突 → reminders: contract_conflict / tender_conflict + 相应警告
     · 未标记为甲方要求的上传规范 → 仅 advisory + ask_adopt=True（询问是否采纳）
  6. 严格度 R5：仅在有 requirement_key + 结构化 strictness 且来源有效时比较；缺失 → conflict_required
  7. 缺口互补；无候选 → fallback（不用相似规范替代）

P2 只输出 gate_hint（含 conflict_required）与 decision_trace；
完整 gate=conflict 输出 / 客户选择 / 决策日志属 P3。
"""
from src.adjudicate.admissibility import admissibility
from src.tenancy.registry import PLATFORM, validate_tenant_id

MANDATORY = "mandatory_engineering_code"
VALID_SOURCE = ("manual", "synthetic", "rule")


def strictness_of(c):
    """结构化 strictness 必须带有效 source；否则视为缺失（None）。"""
    s = c.get("strictness")
    if not isinstance(s, dict):
        return None
    if s.get("source") not in VALID_SOURCE:
        return None
    if isinstance(s.get("ordinal"), (int, float)):
        return s
    if s.get("direction") in ("min", "max", "exact") and isinstance(s.get("value"), (int, float)):
        return s
    return None


def cmp_strictness(a, b):
    """a 相对 b：'a_stricter' | 'b_stricter' | 'equal' | 'unknown'。"""
    if a is None or b is None:
        return "unknown"
    if "ordinal" in a and "ordinal" in b:
        if a["ordinal"] == b["ordinal"]:
            return "equal"
        return "a_stricter" if a["ordinal"] < b["ordinal"] else "b_stricter"
    if "direction" not in a or "direction" not in b:
        return "unknown"
    if a.get("direction") != b.get("direction"):
        return "unknown"
    if (a.get("unit") or "") != (b.get("unit") or ""):
        return "unknown"
    if (a.get("condition") or "").strip() != (b.get("condition") or "").strip():
        return "unknown"
    av, bv = a["value"], b["value"]
    if av == bv:
        return "equal"
    d = a["direction"]
    if d == "min":
        return "a_stricter" if av > bv else "b_stricter"
    if d == "max":
        return "a_stricter" if av < bv else "b_stricter"
    return "unknown"          # exact 且数值不同 → 无法排序


def _relation(winner, other):
    """'stricter'=other 比 winner 更严；'looser'=other 更宽；冲突标记优先。"""
    if other.get("contract_conflict"):
        return "contract_conflict"
    if other.get("tender_conflict"):
        return "tender_conflict"
    c = cmp_strictness(strictness_of(winner), strictness_of(other))
    if c == "b_stricter":
        return "stricter"
    if c == "a_stricter":
        return "looser"
    if c == "equal":
        return "equal"
    return "related"


def _note(rel):
    return {
        "stricter": "相关规范要求更严，请知悉",
        "looser": "相关规范要求更宽",
        "equal": "与当前结论一致",
        "related": "相关规范条文",
        "contract_conflict": "与合同约定冲突：按甲方要求展示，建议补书面变更/确认",
        "tender_conflict": "与招标文件冲突：按甲方要求展示，建议补书面变更/确认",
        "version_status": "甲方指定版本非现行版本，请知悉其现行/失效状态",
    }.get(rel, "相关规范提醒")


def _pub(c):
    """输出用精简副本（去掉内部 _lib/_warnings）。"""
    return {k: v for k, v in c.items() if not k.startswith("_")}


def merge_candidates(platform_candidates, tenant_candidates, tenant_id, query="", context=None):
    validate_tenant_id(tenant_id, allow_platform=True)
    context = context or {}
    juris = context.get("jurisdictions")
    trace = []
    excluded, blocked, duplicates, reminders, advisory = [], [], [], [], []
    warnings = []
    winners = []
    conflicts = []
    conflict_required = False
    ask_adopt = False

    # ---- 0. 隔离守卫
    for c in platform_candidates:
        if c.get("tenant_id", PLATFORM) != PLATFORM:
            raise ValueError("platform candidate has foreign tenant_id: %s" % c.get("chunk_id"))
        if str(c.get("source_type", "")).startswith("client_"):
            raise ValueError("platform candidate must not be client_*: %s" % c.get("chunk_id"))
    for c in tenant_candidates:
        if c.get("tenant_id") != tenant_id:
            raise ValueError("tenant candidate mismatch: %s (expected tenant %s)"
                             % (c.get("chunk_id"), tenant_id))
    trace.append({"step": "isolate", "platform": len(platform_candidates),
                  "tenant": len(tenant_candidates)})

    allc = []
    for c in platform_candidates:
        cc = dict(c); cc["_lib"] = "platform"; allc.append(cc)
    for c in tenant_candidates:
        cc = dict(c); cc["_lib"] = "tenant"; allc.append(cc)

    # ---- 1. 适用性
    active = []
    for c in allc:
        st = c.get("status", "in_force")
        is_client = bool(c.get("client_requirement"))
        if st != "in_force" and not is_client:
            excluded.append({"ref": c.get("chunk_id"), "reason": "not_in_force:%s" % st})
            continue
        if juris and c.get("jurisdiction") and c.get("jurisdiction") not in juris:
            excluded.append({"ref": c.get("chunk_id"),
                             "reason": "jurisdiction_not_applicable:%s" % c.get("jurisdiction")})
            continue
        active.append(c)
    trace.append({"step": "applicability", "kept": len(active), "excluded": len(excluded)})

    # ---- 2. 可采性（R0-4）
    admitted = []
    for c in active:
        chk = c
        if c.get("client_requirement") and c.get("status", "in_force") != "in_force":
            # 甲方明确指定版本（可能非现行）：状态由版本步骤提醒，不在可采性处阻断
            chk = dict(c)
            chk["status"] = "in_force"
        r = admissibility(chk)
        c["_warnings"] = r["warnings"]
        if not r["admissible"]:
            blocked.append({"ref": c.get("chunk_id"), "reasons": r["reasons"],
                            "warnings": r["warnings"]})
            continue
        admitted.append(c)
    trace.append({"step": "admissibility", "kept": len(admitted), "blocked": len(blocked)})

    # ---- 3. 同标准同版本去重（R0-5：平台已核验文本优先）
    by_docver = {}
    for c in admitted:
        by_docver.setdefault((c.get("doc_id"), str(c.get("version"))), []).append(c)
    dup_ids = set()
    for key, lst in by_docver.items():
        plat = [c for c in lst if c["_lib"] == "platform"]
        ten = [c for c in lst if c["_lib"] != "platform"]
        if plat and ten:
            p = plat[0]
            for t in ten:
                duplicates.append({"ref": t.get("chunk_id"), "duplicate_of": p.get("chunk_id"),
                                   "duplicate_status": "duplicate"})
                dup_ids.add(id(t))
    admitted = [c for c in admitted if id(c) not in dup_ids]
    trace.append({"step": "duplicates", "duplicates": len(duplicates), "kept": len(admitted)})

    # ---- 4. 版本（同 doc_id 多版本）
    by_doc = {}
    for c in admitted:
        by_doc.setdefault(c.get("doc_id"), []).append(c)
    version_conflict_docs = set()
    for doc, lst in by_doc.items():
        if len({str(c.get("version")) for c in lst}) <= 1:
            continue
        clients = [c for c in lst if c.get("client_requirement") and c.get("version")]
        if clients:
            chosen_v = str(clients[0].get("version"))
            keep = [c for c in lst if str(c.get("version")) == chosen_v]
            for c in lst:
                if c not in keep:
                    excluded.append({"ref": c.get("chunk_id"),
                                     "reason": "version_not_requested:%s" % c.get("version")})
            admitted = [c for c in admitted if c not in lst or c in keep]
            for c in keep:
                if c.get("status", "in_force") != "in_force":
                    reminders.append({"ref": c.get("chunk_id"), "relation": "version_status",
                                      "note": _note("version_status") + "（status=%s）"
                                              % c.get("status")})
                    warnings.append("requested_version_not_in_force")
        else:
            in_force = [c for c in lst if c.get("status", "in_force") == "in_force"]
            if len(in_force) == 1:
                keep = in_force[0]
                for c in lst:
                    if c is not keep:
                        excluded.append({"ref": c.get("chunk_id"),
                                         "reason": "non_current_version:%s" % c.get("version")})
                admitted = [c for c in admitted if c not in lst or c is keep]
            else:
                version_conflict_docs.add(doc)
    trace.append({"step": "version", "version_conflict_docs": sorted(version_conflict_docs,
                                                                     key=str)})

    # ---- 5/6. 分组裁决
    groups = {}
    for c in admitted:
        key = c.get("requirement_key") or ("single:" + str(c.get("chunk_id")))
        groups.setdefault(key, []).append(c)

    for key, grp in groups.items():
        if any(c.get("doc_id") in version_conflict_docs for c in grp):
            conflict_required = True
            conflicts.append({
                "requirement_key": key, "reason": "version_conflict",
                "candidates": [_pub(c) for c in grp],
                "floor": [_pub(c) for c in grp
                          if c.get("authority_level") == MANDATORY and c.get("_lib") == "platform"],
            })
            trace.append({"step": "group_conflict", "requirement_key": key,
                          "reason": "version_conflict"})
            continue

        floor = [c for c in grp if c.get("authority_level") == MANDATORY and c["_lib"] == "platform"]
        client = [c for c in grp if c.get("client_requirement")]
        rest = [c for c in grp if c not in floor and c not in client]
        tenant_unmarked = [c for c in rest if c["_lib"] == "tenant"]
        eligible = [c for c in rest if c["_lib"] == "platform"]
        for c in tenant_unmarked:
            advisory.append({"ref": c.get("chunk_id"), "reason": "unmarked_upload_advisory"})
        if tenant_unmarked:
            ask_adopt = True
            warnings.append("unmarked_upload_ask_adopt")
        if floor:
            eligible = floor + eligible

        # 甲方要求 vs 强制底线
        client_ok = []
        for c in client:
            if floor:
                sc, sf = strictness_of(c), strictness_of(floor[0])
                if sc is None or sf is None:
                    conflict_required = True
                    conflicts.append({
                        "requirement_key": key, "reason": "strictness_missing_vs_floor",
                        "candidates": [_pub(c)] + [_pub(f) for f in floor],
                        "floor": [_pub(f) for f in floor],
                    })
                    trace.append({"step": "client_vs_floor", "requirement_key": key,
                                  "ref": c.get("chunk_id"), "result": "strictness_missing"})
                    continue
                cmp = cmp_strictness(sc, sf)
                if cmp == "b_stricter" or cmp == "unknown":
                    blocked.append({"ref": c.get("chunk_id"),
                                    "reasons": ["lower_than_mandatory_floor"]
                                    if cmp == "b_stricter" else ["uncomparable_with_mandatory_floor"],
                                    "warnings": c.get("_warnings", [])})
                    continue
            client_ok.append(c)

        win = None
        if client_ok:
            client_ok.sort(key=lambda x: str(x.get("issued_at") or ""), reverse=True)
            win = client_ok[0]
        elif eligible:
            if len(eligible) == 1:
                win = eligible[0]
            else:
                strict = [strictness_of(c) for c in eligible]
                if any(s is None for s in strict):
                    conflict_required = True
                    conflicts.append({
                        "requirement_key": key, "reason": "strictness_missing",
                        "candidates": [_pub(c) for c in eligible],
                        "floor": [_pub(f) for f in floor],
                    })
                    trace.append({"step": "stricter", "requirement_key": key,
                                  "reason": "strictness_missing"})
                    continue
                best = eligible[0]
                for c in eligible[1:]:
                    if cmp_strictness(strictness_of(c), strictness_of(best)) == "a_stricter":
                        best = c
                # 唯一最严才可判；并列最严 → conflict
                ties = [c for c in eligible
                        if cmp_strictness(strictness_of(c), strictness_of(best)) == "equal"]
                if len(ties) > 1:
                    conflict_required = True
                    conflicts.append({
                        "requirement_key": key, "reason": "equal_strictness_tie",
                        "candidates": [_pub(c) for c in ties],
                        "floor": [_pub(f) for f in floor],
                    })
                    trace.append({"step": "stricter", "requirement_key": key,
                                  "reason": "equal_strictness_tie"})
                    continue
                win = best

        if win is None:
            if not client and not eligible and tenant_unmarked and not conflict_required:
                trace.append({"step": "advisory_only", "requirement_key": key})
            continue

        is_client_win = bool(win.get("client_requirement"))
        if is_client_win and win.get("written") is False:
            warnings.append("oral_requirement_prompt_written_confirmation")
        if is_client_win and win.get("contract_conflict"):
            warnings.append("contract_conflict_prompt_written_change")
            reminders.append({"ref": win.get("chunk_id"), "relation": "contract_conflict",
                              "note": _note("contract_conflict")})
        if is_client_win and win.get("tender_conflict"):
            warnings.append("tender_conflict_prompt_written_change")
            reminders.append({"ref": win.get("chunk_id"), "relation": "tender_conflict",
                              "note": _note("tender_conflict")})

        # 相关规范提醒（所有非胜出、未被阻断的候选）
        blocked_refs = {b["ref"] for b in blocked}
        for c in grp:
            if c is win or c.get("chunk_id") in blocked_refs:
                continue
            rel = _relation(win, c)
            reminders.append({"ref": c.get("chunk_id"), "relation": rel, "note": _note(rel)})

        winners.append({
            "requirement_key": key,
            "ref": win.get("chunk_id"),
            "client_requirement_applied": is_client_win,
            "binding_status": win.get("binding_status"),
            "doc_id": win.get("doc_id"),
            "clause_no": win.get("clause_no"),
            "text": win.get("text"),
            "warnings": win.get("_warnings", []),
        })
        # R0-2 统一：平台推荐性国标默认「参考」参与更严比较，须标记为推荐性
        if not is_client_win and win.get("binding_status") == "recommended":
            warnings.append("recommended_standard_advisory")
        trace.append({"step": "resolve", "requirement_key": key, "winner": win.get("chunk_id"),
                      "client_requirement_applied": is_client_win})

    # ---- 7. 缺口互补记录（两库各自覆盖不同 requirement_key → 合并保留，不互相覆盖）
    if len(winners) > 1:
        trace.append({"step": "gap_complement",
                      "keys": [w["requirement_key"] for w in winners]})

    if conflict_required:
        gate_hint = "conflict_required"
    elif winners:
        gate_hint = "answer"
    elif ask_adopt:
        gate_hint = "clarify"
    else:
        gate_hint = "fallback"

    client_applied = any(w["client_requirement_applied"] for w in winners)
    return {
        "tenant_id": tenant_id,
        "query": query,
        "gate_hint": gate_hint,
        "conflict_required": conflict_required,
        "client_requirement_applied": client_applied,
        "winner": winners[0] if len(winners) == 1 else None,
        "winners": winners,
        "standard_reminders": reminders,
        "advisory": advisory,
        "ask_adopt": ask_adopt,
        "blocked": blocked,
        "duplicates": duplicates,
        "excluded": excluded,
        "conflicts": conflicts,
        "warnings": list(dict.fromkeys(warnings)),
        "trace": trace + [{"step": "final", "gate_hint": gate_hint,
                           "winners": len(winners)}],
    }

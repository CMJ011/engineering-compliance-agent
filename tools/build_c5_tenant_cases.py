# -*- coding: utf-8 -*-
"""生成 eval/c5_tenant_cases.json（P2：C5-tenant 14 条，全部 synthetic）。

覆盖：甲方更宽（高于底线）/ 低于强制底线 / 口头要求 / 与合同冲突 / 与招标冲突 /
未标记上传规范（单独 & 有平台标准）/ 同版本副本 / 不同版本（甲方指定旧版 & 都现行）/
未入合同企业标准（标为甲方要求）/ 无 strictness / 无甲方要求取更严 / 缺口互补。
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "c5_tenant_cases.json"

JUR = ["CN", "CN-GD", "enterprise:acme", "project:P1"]


def cand(ref, *, tenant_id="platform", source_type="standard", authority_level="national_standard",
         binding_status="recommended", status="in_force", verification_status="verified",
         jurisdiction="CN", doc_id=None, version="2023", clause_no="1.0.1", text="",
         requirement_key=None, strictness=None, client_requirement=False, **kw):
    d = {
        "chunk_id": ref, "tenant_id": tenant_id, "source_type": source_type,
        "authority_level": authority_level, "binding_status": binding_status,
        "status": status, "verification_status": verification_status,
        "jurisdiction": jurisdiction, "doc_id": doc_id or ref.split("#")[0],
        "version": version, "clause_no": clause_no, "text": text,
        "requirement_key": requirement_key, "strictness": strictness,
        "client_requirement": client_requirement, "contract_included": False,
        "official_verified": verification_status == "verified",
        "verification_scope": "synthetic_case",
    }
    d.update(kw)
    return d


def client_cand(ref, **kw):
    base = dict(tenant_id="acme", source_type="client_instruction",
                authority_level="client_document", binding_status="client_binding",
                verification_status="unverified", jurisdiction="project:P1",
                requirement_key="pass_rate",
                strictness={"direction": "min", "value": 90, "unit": "%",
                            "condition": "一般项目合格点率", "source": "manual"},
                text="[synthetic] 甲方明确要求", client_requirement=True,
                requirement_source="client_instruction", requirement_id="CR-01",
                issued_by="甲方代表", issued_at="2026-12-01", written=True)
    base.update(kw)
    return cand(ref, **base)


def floor(value=85, ref="PLAT-GB55032#4.2.2", **kw):
    base = dict(doc_id="GB55032", version="2022", clause_no="4.2.2",
                authority_level="mandatory_engineering_code", binding_status="mandatory",
                verification_status="unverified", requirement_key="pass_rate",
                strictness={"direction": "min", "value": value, "unit": "%",
                            "condition": "一般项目合格点率", "source": "rule"},
                text="[platform] 强制底线（GB55032 4.2.2）")
    base.update(kw)
    return cand(ref, **base)


def rec(value=95, ref="PLAT-GB50300#5.0.1", **kw):
    base = dict(doc_id="GB50300", version="2013", clause_no="5.0.1",
                authority_level="national_standard", binding_status="recommended",
                verification_status="verified", requirement_key="pass_rate",
                strictness={"direction": "min", "value": value, "unit": "%",
                            "condition": "一般项目合格点率", "source": "rule"},
                text="[platform] 推荐性国标条文（GB50300 5.0.1）")
    base.update(kw)
    return cand(ref, **base)


def unmarked(ref, value=95, **kw):
    base = dict(tenant_id="acme", source_type="client_standard",
                authority_level="enterprise_standard", binding_status="recommended",
                verification_status="unverified", jurisdiction="enterprise:acme",
                requirement_key="pass_rate",
                strictness={"direction": "min", "value": value, "unit": "%",
                            "condition": "一般项目合格点率", "source": "synthetic"},
                text="[synthetic] 客户上传规范（未标记为甲方要求）", client_requirement=False)
    base.update(kw)
    return cand(ref, **base)


cases = []

# C5T-01 甲方明确要求更宽（高于强制底线，但低于推荐国标）
cases.append({
    "id": "C5T-01", "title": "甲方明确要求更宽（高于强制底线、低于推荐国标）",
    "query": "一般项目合格点率按哪个要求执行？", "tenant_id": "acme",
    "platform_candidates": [floor(85), rec(95)],
    "tenant_candidates": [client_cand("SYNTH-C5T-01#甲方要求")],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True, "winner_refs": ["SYNTH-C5T-01#甲方要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["looser", "stricter"], "warnings_contains": []},
})

# C5T-02 甲方要求低于强制底线
cases.append({
    "id": "C5T-02", "title": "甲方要求低于强制底线 → 不可采用",
    "query": "甲方要求合格点率 80% 是否可以？", "tenant_id": "acme",
    "platform_candidates": [floor(90)],
    "tenant_candidates": [client_cand(
        "SYNTH-C5T-02#甲方要求",
        strictness={"direction": "min", "value": 80, "unit": "%",
                    "condition": "一般项目合格点率", "source": "manual"})],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": False, "winner_refs": ["PLAT-GB55032#4.2.2"],
                 "blocked_refs": ["SYNTH-C5T-02#甲方要求"], "duplicate_refs": [],
                 "advisory_refs": [], "ask_adopt": False, "reminder_relations": [],
                 "warnings_contains": []},
})

# C5T-03 口头要求 → 按甲方执行 + 提示补书面确认
cases.append({
    "id": "C5T-03", "title": "甲方口头要求 → 记录并提示补书面确认",
    "query": "甲方口头要求合格点率 90% 如何执行？", "tenant_id": "acme",
    "platform_candidates": [floor(80)],
    "tenant_candidates": [client_cand("SYNTH-C5T-03#口头要求", written=False,
                                      requirement_source="oral")],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True, "winner_refs": ["SYNTH-C5T-03#口头要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["looser"],
                 "warnings_contains": ["oral_requirement_prompt_written_confirmation"]},
})

# C5T-04 甲方要求与合同冲突
cases.append({
    "id": "C5T-04", "title": "甲方要求与合同约定冲突 → 按甲方展示 + 提示书面变更/确认",
    "query": "甲方要求与合同约定不一致，按哪个执行？", "tenant_id": "acme",
    "platform_candidates": [floor(80)],
    "tenant_candidates": [client_cand("SYNTH-C5T-04#甲方要求", contract_conflict=True)],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True, "winner_refs": ["SYNTH-C5T-04#甲方要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["contract_conflict", "looser"],
                 "warnings_contains": ["contract_conflict_prompt_written_change"]},
})

# C5T-05 甲方要求与招标文件冲突
cases.append({
    "id": "C5T-05", "title": "甲方要求与招标文件冲突 → 按甲方展示 + 提示书面变更/确认",
    "query": "甲方要求与招标文件不一致，按哪个执行？", "tenant_id": "acme",
    "platform_candidates": [floor(80)],
    "tenant_candidates": [client_cand("SYNTH-C5T-05#甲方要求", tender_conflict=True)],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True, "winner_refs": ["SYNTH-C5T-05#甲方要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["looser", "tender_conflict"],
                 "warnings_contains": ["tender_conflict_prompt_written_change"]},
})

# C5T-06 未标记为甲方要求的上传规范（只有该上传）→ advisory + 询问是否采纳
cases.append({
    "id": "C5T-06", "title": "未标记为甲方要求的上传规范（仅此一条）→ 仅参考并询问是否采纳",
    "query": "公司企业标准要求合格点率 90%，是否按此执行？", "tenant_id": "acme",
    "platform_candidates": [],
    "tenant_candidates": [unmarked("SYNTH-C5T-06#企业标准", 90)],
    "expected": {"gate_hint": "clarify", "conflict_required": False,
                 "client_requirement_applied": False, "winner_refs": [],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": ["SYNTH-C5T-06#企业标准"],
                 "ask_adopt": True, "reminder_relations": [],
                 "warnings_contains": ["unmarked_upload_ask_adopt"]},
})

# C5T-07 未标记上传 + 平台推荐标准 → 平台标准胜出，上传仅 advisory + 询问
cases.append({
    "id": "C5T-07", "title": "未标记上传规范 + 平台推荐标准 → 平台胜出，上传仅参考",
    "query": "合格点率按平台标准还是公司上传标准执行？", "tenant_id": "acme",
    "platform_candidates": [rec(90)],
    "tenant_candidates": [unmarked("SYNTH-C5T-07#企业标准", 95)],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": False, "winner_refs": ["PLAT-GB50300#5.0.1"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": ["SYNTH-C5T-07#企业标准"],
                 "ask_adopt": True, "reminder_relations": ["stricter"],
                 "warnings_contains": ["unmarked_upload_ask_adopt"]},
})

# C5T-08 同版本副本 → 平台已核验文本优先，客户副本 duplicate
cases.append({
    "id": "C5T-08", "title": "同标准同版本副本 → 平台已核验文本优先，客户副本标 duplicate",
    "query": "GB50300 5.0.1 按平台文本还是客户上传副本？", "tenant_id": "acme",
    "platform_candidates": [rec(90)],
    "tenant_candidates": [unmarked("SYNTH-C5T-08#GB50300副本", 90,
                                   doc_id="GB50300", version="2013", clause_no="5.0.1",
                                   authority_level="national_standard")],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": False, "winner_refs": ["PLAT-GB50300#5.0.1"],
                 "blocked_refs": [], "duplicate_refs": ["SYNTH-C5T-08#GB50300副本"],
                 "advisory_refs": [], "ask_adopt": False, "reminder_relations": [],
                 "warnings_contains": []},
})

# C5T-09 不同版本 + 甲方指定旧版 → 用甲方版本 + 版本状态提醒
cases.append({
    "id": "C5T-09", "title": "不同版本 + 甲方指定旧版 → 采用甲方版本并提醒非现行",
    "query": "甲方指定按 DBJ15-2019 版执行，现行版本是 2023 版，怎么处理？", "tenant_id": "acme",
    "platform_candidates": [cand(
        "PLAT-DBJ15#2023#4.1", doc_id="DBJ15", version="2023", clause_no="4.1",
        jurisdiction="CN-GD", authority_level="local_standard", binding_status="recommended",
        verification_status="unverified", requirement_key="pass_rate",
        strictness={"direction": "min", "value": 90, "unit": "%",
                    "condition": "一般项目合格点率", "source": "rule"},
        text="[platform] 广东省标准 2023 版 4.1")],
    "tenant_candidates": [client_cand(
        "SYNTH-C5T-09#甲方要求", doc_id="DBJ15", version="2019", clause_no="4.1",
        jurisdiction="CN-GD", status="superseded", source_type="client_contract",
        requirement_source="contract",
        strictness={"direction": "min", "value": 85, "unit": "%",
                    "condition": "一般项目合格点率", "source": "manual"})],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True, "winner_refs": ["SYNTH-C5T-09#甲方要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["version_status"],
                 "warnings_contains": ["requested_version_not_in_force"]},
})

# C5T-10 不同版本无甲方要求且都现行 → conflict_required
cases.append({
    "id": "C5T-10", "title": "不同版本无甲方明确要求且均现行 → conflict_required",
    "query": "DBJ15-2019 与 DBJ15-2023 均为现行，按哪个版本？", "tenant_id": "acme",
    "platform_candidates": [
        cand("PLAT-DBJ15#2019#4.1", doc_id="DBJ15", version="2019", clause_no="4.1",
             jurisdiction="CN-GD", authority_level="local_standard",
             requirement_key="pass_rate",
             strictness={"direction": "min", "value": 85, "unit": "%",
                         "condition": "一般项目合格点率", "source": "rule"},
             text="[platform] 2019 版"),
        cand("PLAT-DBJ15#2023#4.1", doc_id="DBJ15", version="2023", clause_no="4.1",
             jurisdiction="CN-GD", authority_level="local_standard",
             requirement_key="pass_rate",
             strictness={"direction": "min", "value": 90, "unit": "%",
                         "condition": "一般项目合格点率", "source": "rule"},
             text="[platform] 2023 版"),
    ],
    "tenant_candidates": [],
    "expected": {"gate_hint": "conflict_required", "conflict_required": True,
                 "client_requirement_applied": False, "winner_refs": [],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": [], "warnings_contains": []},
})

# C5T-11 未入合同的企业标准（明确为甲方要求）→ 仍作为项目要求
cases.append({
    "id": "C5T-11", "title": "未纳入合同的企业标准（明确为甲方要求）→ 作为项目要求执行",
    "query": "甲方明确要求按企业标准 Q/ACME 001 的 95% 执行，合同未引用该标准，是否有效？",
    "tenant_id": "acme",
    "platform_candidates": [floor(85), rec(90)],
    "tenant_candidates": [client_cand(
        "SYNTH-C5T-11#企业标准要求", doc_id="Q/ACME 001", version="2026", clause_no="4.2",
        source_type="client_standard", authority_level="enterprise_standard",
        contract_included=False, requirement_source="enterprise_standard",
        strictness={"direction": "min", "value": 95, "unit": "%",
                    "condition": "一般项目合格点率", "source": "manual"})],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True,
                 "winner_refs": ["SYNTH-C5T-11#企业标准要求"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["looser"], "warnings_contains": []},
})

# C5T-12 无 strictness → conflict_required（不硬判）
cases.append({
    "id": "C5T-12", "title": "同事项无结构化 strictness → conflict_required（不硬判）",
    "query": "两部标准对合格点率要求不同，按哪个？", "tenant_id": "acme",
    "platform_candidates": [
        rec(90),
        cand("PLAT-GB55032#4.2.1", doc_id="GB55032", version="2022", clause_no="4.2.1",
             authority_level="national_standard", requirement_key="pass_rate",
             strictness=None, text="[platform] 无结构化 strictness 的条文"),
    ],
    "tenant_candidates": [],
    "expected": {"gate_hint": "conflict_required", "conflict_required": True,
                 "client_requirement_applied": False, "winner_refs": [],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": [], "warnings_contains": []},
})

# C5T-13 无甲方要求 → 同等适用取更严
cases.append({
    "id": "C5T-13", "title": "无甲方明确要求 → 同等适用取更严",
    "query": "没有甲方特别要求时，合格点率按 90% 还是 95%？", "tenant_id": "acme",
    "platform_candidates": [
        rec(90),
        cand("PLAT-GB50300#5.0.2", doc_id="GB50300", version="2013", clause_no="5.0.2",
             authority_level="national_standard", requirement_key="pass_rate",
             strictness={"direction": "min", "value": 95, "unit": "%",
                         "condition": "一般项目合格点率", "source": "rule"},
             text="[platform] 更严的条文（95%）"),
    ],
    "tenant_candidates": [],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": False, "winner_refs": ["PLAT-GB50300#5.0.2"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": ["looser"],
         "warnings_contains": ["recommended_standard_advisory"],
         "winner_binding_status": ["recommended"]},
})

# C5T-14 缺口互补：两库覆盖不同条项 → 合并保留
cases.append({
    "id": "C5T-14", "title": "缺口互补：两库各覆盖不同条项 → 合并保留，不互相覆盖",
    "query": "合格点率和缺陷责任期分别有什么要求？", "tenant_id": "acme",
    "platform_candidates": [rec(90)],
    "tenant_candidates": [client_cand(
        "SYNTH-C5T-14#甲方缺陷责任期", requirement_key="defect_liability",
        strictness={"direction": "max", "value": 24, "unit": "月",
                    "condition": "缺陷责任期", "source": "manual"},
        requirement_source="contract", requirement_id="CR-14",
        text="[synthetic] 甲方要求缺陷责任期 24 个月")],
    "expected": {"gate_hint": "answer", "conflict_required": False,
                 "client_requirement_applied": True,
                 "winner_refs": ["PLAT-GB50300#5.0.1", "SYNTH-C5T-14#甲方缺陷责任期"],
                 "blocked_refs": [], "duplicate_refs": [], "advisory_refs": [], "ask_adopt": False,
                 "reminder_relations": [], "warnings_contains": []},
})

doc = {
    "version": "v0.1",
    "note": ("C5-tenant（P2）：客户/甲方要求 vs 平台规范冲突与两库合并，14 条全部 synthetic；"
             "验证 search_libraries + merge_candidates 的 gate_hint / 甲方要求 / R0 可采性 / 版本副本 / 严格度 / 互补。"),
    "context": {"jurisdictions": JUR},
    "cases": cases,
}
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", OUT, len(cases))

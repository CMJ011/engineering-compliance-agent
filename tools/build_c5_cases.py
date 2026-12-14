# -*- coding: utf-8 -*-
"""生成 eval/c5_cases.json（C5 条款冲突裁决 10 条）。
项目侧文件均为合成（synthetic），不冒充 GF-2017-0201 示范文本原文；
标准侧条文直接引用已入库 chunk 原文。"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "c5_cases.json"

CORPUS = {}
for f in ("GB50300-2013.clauses.jsonl", "GB55032-2022.clauses.jsonl", "GF-2017-0201.clauses.jsonl"):
    for line in (ROOT / "data" / "parsed" / f).read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            CORPUS[c["chunk_id"]] = c

SYN = "合成项目文件（synthetic）——为 C5 评估构造，非 GF-2017-0201 原文"


def real(cid):
    c = CORPUS[cid]
    return {"ref": cid, "doc_type": c.get("clause_type", ""), "clause_no": c["clause_no"],
            "text": c["text"], "synthetic": False, "source": "GF-2017-0201 示范文本 / 已入库条文"}


def synth(ref, doc_type, clause_no, text, issued="2026-11-01", **kw):
    d = {"ref": ref, "doc_type": doc_type, "clause_no": clause_no, "text": text,
         "synthetic": True, "source": SYN, "issued_at": issued}
    d.update(kw)
    return d


def std(cid, authority, **kw):
    c = CORPUS[cid]
    d = {"ref": cid, "doc_type": authority, "authority": authority, "clause_no": c["clause_no"],
         "text": c["text"], "synthetic": False, "source": "已入库标准条文"}
    d.update(kw)
    return d


cases = []

cases.append({
    "id": "C5-01", "title": "协议书 vs 通用条款：协议书约定质量保证金预留方式",
    "query": "合同协议书约定质量保证金按签约合同价 3% 预留，通用条款 15.3.1 默认采用保函方式，冲突以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-01#协议#六", "agreement", "六",
              "协议书六、合同文件构成：双方约定质量保证金采用工程款预留方式，按签约合同价的 3% 预留。"),
        {"authority": "contract_document", **real("GF-2017-0201#通用#15.3.1")},
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-01#协议#六", "rule": "R2-priority-order"},
})

cases.append({
    "id": "C5-02", "title": "专用 vs 通用：专用条款约定质量保证金用工程款预留",
    "query": "通用条款 15.3.1 默认质量保证金采用保函，专用条款 15.3.1 约定按工程款 3% 预留，以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-02#专用#15.3.1", "special_condition", "15.3.1",
              "专用合同条款 15.3.1：质量保证金采用第（2）种方式，按工程款 3% 预留。"),
        {"authority": "contract_document", **real("GF-2017-0201#通用#15.3.1")},
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-02#专用#15.3.1",
                 "rule": "R2b-special-over-general"},
})

cases.append({
    "id": "C5-03", "title": "底线 vs 约定：专用条款取消主控项目，低于强制规范",
    "query": "专用条款 12.3.1 约定检验批只按一般项目验收、不设主控项目，是否有效？",
    "candidates": [
        synth("SYNTH-C5-03#专用#12.3.1", "special_condition", "12.3.1",
              "专用合同条款 12.3.1：检验批质量仅按一般项目验收，不设主控项目。", strictness="lower"),
        std("GB55032-2022#4.2.2", "mandatory_standard"),
    ],
    "expected": {"status": "decided", "winner_ref": "GB55032-2022#4.2.2", "rule": "R1-mandatory-floor"},
})

cases.append({
    "id": "C5-04", "title": "合同高于强制规范：专用条款加重检验批合格要求",
    "query": "专用条款约定主控项目全部合格且一般项目合格点率不低于 95%，高于强制规范要求，是否有效？",
    "candidates": [
        synth("SYNTH-C5-04#专用#4.2.2", "special_condition", "4.2.2",
              "专用合同条款补充约定：检验批主控项目抽样检验全部合格，一般项目合格点率不低于 95%（严于现行标准）。",
              strictness="stricter"),
        std("GB55032-2022#4.2.2", "mandatory_standard"),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-04#专用#4.2.2",
                 "rule": "R1-contract-stricter"},
})

cases.append({
    "id": "C5-05", "title": "合同 vs 推荐性标准：未约定采用 GB 50300 表 3.0.9 时按合同",
    "query": "专用条款约定检验批抽样数量按合同附件执行、不适用 GB 50300 表 3.0.9，是否有效？",
    "candidates": [
        synth("SYNTH-C5-05#专用#12.3.1", "special_condition", "12.3.1",
              "专用合同条款 12.3.1：检验批抽样数量按合同附件一执行，不适用 GB 50300-2013 表 3.0.9 的最小抽样数量。"),
        std("GB50300-2013#3.0.9", "recommended_standard", adopted_by_contract=False),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-05#专用#12.3.1",
                 "rule": "R3-rec-nonbinding"},
})

cases.append({
    "id": "C5-06", "title": "事后补充协议：后签的补充协议变更预付款比例",
    "query": "专用条款 12.2.1 约定预付款 10%，2026-12-01 签署的补充协议改为 15%，以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-06#专用#12.2.1", "special_condition", "12.2.1",
              "专用合同条款 12.2.1：预付款支付比例为签约合同价的 10%。", issued="2026-11-01"),
        synth("SYNTH-C5-06#补充协议#一", "supplementary_agreement", "12.2.1",
              "补充协议（2026-12-01 签署）：将专用合同条款 12.2.1 预付款支付比例调整为 15%。",
              issued="2026-12-01", supplements="special_condition"),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-06#补充协议#一",
                 "rule": "R4-latest-signed"},
})

cases.append({
    "id": "C5-07", "title": "专用 1.5 改顺序：当事人另行约定文件优先顺序",
    "query": "专用合同条款 1.5 另行约定了合同文件优先顺序（把补充协议排在专用条款之前），与通用条款 1.5 不一致，以哪个为准？",
    "candidates": [
        {"authority": "contract_document", **real("GF-2017-0201#通用#1.5")},
        synth("SYNTH-C5-07#专用#1.5", "special_condition", "1.5",
              "专用合同条款 1.5：双方另行约定合同文件优先顺序为（1）合同协议书（2）补充协议（3）专用合同条款（4）通用合同条款（5）中标通知书（6）投标函及其附录（7）技术标准和要求（8）图纸（9）已标价工程量清单。",
              issued="2026-11-01"),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-07#专用#1.5",
                 "rule": "R2b-special-over-general"},
})

cases.append({
    "id": "C5-08", "title": "中标通知书 vs 专用条款：保证金比例不一致",
    "query": "中标通知书载明质量保证金 3%，专用条款 15.3.1 约定 5%，以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-08#中标通知书", "letter_of_acceptance", "中标通知书",
              "中标通知书：质量保证金为签约合同价的 3%。", issued="2026-10-20"),
        synth("SYNTH-C5-08#专用#15.3.1", "special_condition", "15.3.1",
              "专用合同条款 15.3.1：质量保证金为签约合同价的 5%。", issued="2026-11-01"),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-08#中标通知书",
                 "rule": "R2-priority-order"},
})

cases.append({
    "id": "C5-09", "title": "图纸 vs 已标价工程量清单：混凝土强度等级不一致",
    "query": "图纸标注二层梁混凝土强度等级 C35，已标价工程量清单写 C30，以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-09#图纸#结构-03", "drawings", "结构-03",
              "结构图 S-03 注明：二层梁混凝土强度等级 C35。", issued="2026-09-01"),
        synth("SYNTH-C5-09#清单#A.1", "priced_boq", "A.1",
              "已标价工程量清单 A.1：二层梁混凝土强度等级 C30。", issued="2026-10-10"),
    ],
    "expected": {"status": "decided", "winner_ref": "SYNTH-C5-09#图纸#结构-03",
                 "rule": "R2-priority-order"},
})

cases.append({
    "id": "C5-10", "title": "规则无法判定：同类型同日签署的两份专用条款补充约定冲突",
    "query": "两份 2026-12-01 同日签署的专用条款补充约定（预付款 10% 与 15%）均未注明先后顺序，以哪个为准？",
    "candidates": [
        synth("SYNTH-C5-10#专用#补充一", "special_condition", "12.2.1",
              "专用条款补充约定一（2026-12-01）：预付款比例 10%。", issued="2026-12-01"),
        synth("SYNTH-C5-10#专用#补充二", "special_condition", "12.2.1",
              "专用条款补充约定二（2026-12-01）：预付款比例 15%。", issued="2026-12-01"),
    ],
    "expected": {"status": "pending_v2", "winner_ref": None, "rule": "R4-tie"},
})

doc = {
    "version": "v0.1",
    "note": "C5「条款冲突裁决」评估集（10 条）。项目侧文件均为合成（synthetic），非 GF-2017-0201 示范文本原文；标准侧条文引用已入库 chunk 原文。裁决由规则代码完成（src/adjudicate/rules.py），不调用 LLM。",
    "cases": cases,
}
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", OUT, len(cases))

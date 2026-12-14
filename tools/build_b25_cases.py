# -*- coding: utf-8 -*-
"""生成 eval/contract_cases_v0.json（B-25 合同问答评估集，10 条）。"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "contract_cases_v0.json"

CHUNKS = {}
for line in (ROOT / "data" / "parsed" / "GF-2017-0201.clauses.jsonl").read_text(
        encoding="utf-8").splitlines():
    if line.strip():
        c = json.loads(line)
        CHUNKS[c["chunk_id"]] = c

SYNTH_NOTE = ("合成项目专用条款（synthetic）——用于评估，非 GF-2017-0201 示范文本原文；"
              "示范文本专用条款本身为空白填空模板")


def gold(cid):
    c = CHUNKS[cid]
    return {"chunk_id": cid, "clause_no": c["clause_no"], "text": c["text"]}


def case(cid, query, expect, facts, gold_cids, synthetic=False, syn_ctx=None, note=""):
    d = {
        "id": cid,
        "category": "B25",
        "query": query,
        "expect_clause": expect,
        "expect_gate": "answer",
        "should_refuse": False,
        "required_facts": facts,
        "gold_clauses": [gold(c) for c in gold_cids],
        "synthetic": synthetic,
        "note": note,
    }
    if syn_ctx:
        d["synthetic_context"] = syn_ctx
    return d


cases = [
    case("B25-01", "合同文件解释的优先顺序是什么", ["1.5"],
         ["合同协议书", "专用合同条款及其附件", "通用合同条款", "技术标准和要求"],
         ["GF-2017-0201#通用#1.5"],
         note="1.5 合同文件的优先顺序（9 项顺序）"),
    case("B25-02", "缺陷责任期从什么时候开始计算，最长不超过多久", ["15.2.1"],
         ["工程通过竣工验收之日起计算", "最长不超过24个月"],
         ["GF-2017-0201#通用#15.2.1"],
         note="15.2 缺陷责任期起算与上限"),
    case("B25-03", "预付款最迟应在什么时候支付，发包人逾期支付怎么办", ["12.2.1"],
         ["开工日期7天前", "承包人有权暂停施工"],
         ["GF-2017-0201#通用#12.2.1"],
         note="12.2 预付款支付与逾期处理"),
    case("B25-04", "承包人提供质量保证金有哪几种方式", ["15.3.1"],
         ["质量保证金保函", "相应比例的工程款"],
         ["GF-2017-0201#通用#15.3.1"],
         note="15.3.1 质量保证金三种方式"),
    case("B25-05", "通用合同条款 14.1 规定竣工结算申请单在何时提交", ["14.1"],
         ["28天内向发包人和监理人提交竣工结算申请单", "竣工结算合同价格"],
         ["GF-2017-0201#通用#14.1"],
         note="14.1 竣工结算申请"),
    case("B25-06", "合同里申请竣工验收应具备哪些条件", ["13.2.1"],
         ["全部工程以及有关工作", "备齐竣工资料"],
         ["GF-2017-0201#通用#13.2.1"],
         note="13.2.1 竣工验收条件（首条命中非期望 → 记 B-10 同类）"),
    case("B25-07", "监理人应在什么时候发出开工通知", ["7.3.2"],
         ["计划开工日期7天前", "开工通知中载明的开工日期起算"],
         ["GF-2017-0201#通用#7.3.2"],
         note="7.3.2 开工通知"),
    case("B25-08", "承包人应编制哪些安全生产保证措施", ["6.1.2"],
         ["安全技术措施或者专项施工方案", "安全生产责任制度"],
         ["GF-2017-0201#通用#6.1.2"],
         note="6.1 安全生产要求"),
    case("B25-09", "工程保修期从什么时候起算，保修期由谁在专用合同条款中约定", ["15.4.1"],
         ["工程竣工验收合格之日起算", "不得低于法定最低保修年限"],
         ["GF-2017-0201#通用#15.4.1"],
         note="15.4.1 保修责任"),
    case("B25-10", "本项目专用条款约定缺陷责任期为 24 个月，通用条款对缺陷责任期上限是怎么规定的",
         ["15.2.1"], ["最长不超过24个月"], ["GF-2017-0201#通用#15.2.1"],
         synthetic=True,
         syn_ctx="SYNTH-B25-10#专用#15.2：缺陷责任期的具体期限：24 个月（" + SYNTH_NOTE + "）",
         note="合成项目专用条款填 24 个月，问通用条款上限"),
]

doc = {
    "version": "v0.1",
    "note": ("B-25 合同问答评估集（10 条）：覆盖 1.5 / 15.2 / 12.2 / 15.3 / 14.1 / 13.2 / 7.3 / 6.1 / 15.4；"
             "条目 10 使用合成项目专用条款（synthetic=true）；标准 22 条评估集见 eval/cases_v0.json。"),
    "cases": cases,
}
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", OUT, len(cases))

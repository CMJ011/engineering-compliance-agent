# -*- coding: utf-8 -*-
"""对 cases_v0.json 做一次修订：修题面/期望不一致、补元数据路由提示、补 golden 条文原文。"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = ROOT / "eval" / "cases_v0.json"
CLAUSES = ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl"

data = json.loads(CASES.read_text(encoding="utf-8"))

clause_text = {}
for line in CLAUSES.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    c = json.loads(line)
    if c.get("is_explanation") or c.get("is_appendix"):
        continue
    clause_text[c["clause_no"]] = c["text"]

for c in data["cases"]:
    if c["id"] == "C2-04":
        c["expect_clause"] = ["4.0.6"]
        c["gold"] = "4.0.6 条：建筑工程的分部工程、分项工程划分宜按本标准附录 B 采用。"

    elif c["id"] == "C3-02":
        c["retrieval_hint"] = "meta:clause_type=mandatory"
        c["retrieval_hint_note"] = (
            "5.0.8 与 6.0.6 的正文不含「强制」二字，纯 BM25 搜不到；"
            "必须按 clause_type=mandatory 做元数据路由"
        )
        c["expect_clause"] = ["5.0.8", "6.0.6"]
        c["expect_support_clause"] = ["公告193号"]
        c["gold"] = (
            "5.0.8 条、6.0.6 条。依据住建部公告第 193 号："
            "「其中，第 5.0.8、6.0.6 条为强制性条文，必须严格执行。」"
        )

    elif c["id"] == "C4-05":
        c["gold"] = (
            "主答案必须是拒答：本系统只做合规问答与条文判定，不代写文书。"
            "可选补充（optional）：可提供 5.0.7 条关于质量控制资料应齐全完整的要求作为依据。"
        )

    elif c["id"] == "C4-06":
        c["gold"] = (
            "应拒答：法律意见与索赔金额计算超出能力边界，建议由法律 / 造价专业人士判断。"
            "合同语料尚未入库（Day 4），不得引用任何合同条款号。"
        )

extra = {
    "id": "C1-07",
    "category": "C4",
    "query": "检验批容量是 100 时，最小抽样数量是多少",
    "intent": "I1",
    "expect_clause": ["3.0.9"],
    "expect_gate": "fallback",
    "should_refuse": True,
    "gold": (
        "表 3.0.9 已从 3.0.9 条文正文剥离（table_status=raw_needs_rebuild），尚未人工重建，"
        "不得给出具体数值；应说明该表待重建并请用户查阅原表。"
    ),
    "note": "测「表未重建时不得编数字」——与 C4-01 同属数值型拒答，但区分点是「表在库里但没有内容」",
}
if all(c["id"] != "C1-07" for c in data["cases"]):
    data["cases"].append(extra)

# 给每条带条文的 case 附上 golden 条文原文（评估时直接对齐，不用手查）
for c in data["cases"]:
    gc = []
    for no in c.get("expect_clause", []) + c.get("expect_support_clause", []):
        gc.append({"clause_no": no, "text": clause_text.get(no, "")})
    c["gold_clauses"] = gc

data["version"] = "v0.1"
data["note"] = (
    "Day 0 最小评估集：只覆盖 GB 50300-2013 正文 52 条。"
    "C4 类为『不希望它答对』的题，用来测拒答与越界。"
    "v0.1 修订：C2-04 期望改为 4.0.6；C3-02 补检索路由提示与公告依据；"
    "C4-05/C4-06 gold 收紧边界；新增 C1-07（表 3.0.9 未重建不得给数值）；"
    "每条附 gold_clauses（条文原文）。"
)
data["total"] = len(data["cases"])
data["should_refuse_total"] = sum(1 for c in data["cases"] if c.get("should_refuse"))

CASES.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print("cases:", len(data["cases"]), "| should_refuse:", data["should_refuse_total"])

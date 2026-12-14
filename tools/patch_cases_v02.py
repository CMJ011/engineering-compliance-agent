# -*- coding: utf-8 -*-
"""cases_v0 -> v0.2：强制条文口径更新（GB 55032-2022 废止 5.0.8/6.0.6 强条效力）"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = ROOT / "eval" / "cases_v0.json"
FILES = [
    ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl",
    ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl",
]

# 按 chunk_id 索引全部条文
by_cid = {}
for f in FILES:
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            by_cid[c["chunk_id"]] = c

data = json.loads(CASES.read_text(encoding="utf-8"))
cases = {c["id"]: c for c in data["cases"]}

cases["C3-02"].update({
    "query": "GB 50300-2013 里哪些条文是强制性条文，现在还适用吗",
    "expect_clause": ["5.0.8", "6.0.6"],
    "expect_support_clause": ["公告193号", "公告117号"],
    "expect_gate": "answer",
    "should_refuse": False,
    "gold": ("GB 50300-2013 的 5.0.8、6.0.6 条原为强制性条文（住建部公告第 193 号），"
             "但自 2023-03-01 起已废止该强制性（住建部公告 2022 年第 117 号，"
             "发布 GB 55032-2022《建筑与市政工程施工质量控制通用规范》），现为推荐性条文；"
             "现行强制性要求见 GB 55032-2022，该规范全文强制。"),
    "retrieval_hint": "meta:authority_level=mandatory_engineering_code",
    "retrieval_hint_note": ("5.0.8/6.0.6 正文不含「强制」二字，必须按元数据路由；"
                            "且答案跨两份文档——GB 50300-2013 的强制效力已被 GB 55032-2022 废止，"
                            "只查 GB 50300 会说成『现行强条是 5.0.8 和 6.0.6』（错）"),
})

if "C3-05" not in cases:
    data["cases"].append({
        "id": "C3-05",
        "category": "C3",
        "query": "现在施工质量控制必须执行哪本规范，是全文强制吗",
        "intent": "I1",
        "expect_clause": ["1.0.2"],
        "expect_support_clause": ["公告117号"],
        "expect_gate": "answer",
        "should_refuse": False,
        "gold": ("GB 55032-2022《建筑与市政工程施工质量控制通用规范》，2023-03-01 实施，"
                 "属强制性工程建设规范，全部条文必须严格执行（住建部公告 2022 年第 117 号）；"
                 "1.0.2 条：建筑与市政工程施工质量控制必须执行本规范。"),
    })

# gold_clauses 统一用 chunk_id 定位（两份文档都有 1.0.1 之类的重名条号）
def resolve(clause_nos, doc_prefix):
    out = []
    for no in clause_nos:
        cid = f"{doc_prefix}#{no}"
        if cid not in by_cid:
            for p in ("GB50300-2013", "GB55032-2022"):
                if f"{p}#{no}" in by_cid:
                    cid = f"{p}#{no}"
                    break
        c = by_cid.get(cid)
        out.append({"chunk_id": cid, "clause_no": no, "text": (c or {}).get("text", "")})
    return out


for c in data["cases"]:
    if c["id"].startswith("C3-05"):
        c["gold_clauses"] = resolve(c["expect_clause"], "GB55032-2022") + \
                            resolve(c["expect_support_clause"], "GB55032-2022")
    else:
        c["gold_clauses"] = resolve(c.get("expect_clause", []), "GB50300-2013") + \
                            resolve(c.get("expect_support_clause", []), "GB50300-2013")

data["version"] = "v0.2"
data["doc_scope"] = ["GB50300-2013", "GB55032-2022"]
data["note"] = (
    "Day 0 最小评估集（v0.2）。"
    "v0.2 变更：GB 55032-2022 入库；5.0.8/6.0.6 不再是现行强条（2022 年第 117 号公告废止），"
    "C3-02 改为考『是否知道强条已废止、现行看 GB 55032-2022』；新增 C3-05（现行强制性规范）。"
)
data["total"] = len(data["cases"])
data["should_refuse_total"] = sum(1 for c in data["cases"] if c.get("should_refuse"))

CASES.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print("total", data["total"], "| refuse", data["should_refuse_total"])
print("C3-02 gold_clauses:", [(g["chunk_id"], len(g["text"])) for g in cases["C3-02"]["gold_clauses"]])

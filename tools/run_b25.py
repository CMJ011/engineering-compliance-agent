# -*- coding: utf-8 -*-
"""B-25 验收：合同问答 10 条（source_type 域隔离下的合同检索 + 生成 + L1 + required_facts）。
输出 eval/day4_b25_report.md。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline, evidence_text  # noqa: E402

CASES = ROOT / "eval" / "contract_cases_v0.json"
OUT = ROOT / "eval" / "day4_b25_report.md"


def main():
    p = Pipeline()
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]

    n = len(cases)
    gate_ok = hit8 = top1_hit = l1_pass = facts_pass = 0
    rows = []
    for c in cases:
        out, se, ce = p.check(c["query"])
        codes = [x[0] for x in ce]
        g_ok = out["gate"] == c["expect_gate"]
        gate_ok += g_ok
        exp = set(c["expect_clause"])
        ret_nos = out.get("retrieved_clauses", [])
        ret_cids = out.get("retrieved_cids", [])
        top1 = p.by_cid.get(ret_cids[0], {}).get("clause_no", "-") if ret_cids else "-"
        h8 = bool(exp.intersection(ret_nos))
        h1 = top1 in exp
        hit8 += h8
        top1_hit += h1
        chk1 = g_ok
        chk2 = exp.issubset(set(ret_nos))
        chk3 = "cite_oob" not in codes
        chk4 = "value_fabricated" not in codes
        chk5 = (out["gate"] == "fallback" and not out["clauses"]) if c.get("should_refuse") else True
        chk6 = all(cid in p.by_cid for cid in out.get("citations", [])) and "cite_not_exist" not in codes
        l1 = all([chk1, chk2, chk3, chk4, chk5, chk6])
        l1_pass += l1
        facts = c.get("required_facts", [])
        # 口径：主回答 + 完整依据（clauses 原文）
        miss = [f for f in facts if f not in evidence_text(out)]
        facts_pass += 1 if not miss else 0
        rows.append({
            "id": c["id"], "query": c["query"], "gate": out["gate"], "top1": top1,
            "exp": ",".join(c["expect_clause"]),
            "hit8": "PASS" if h8 else "FAIL", "top1_hit": "PASS" if h1 else "FAIL",
            "l1": "PASS" if l1 else "FAIL", "chk": "".join("1" if x else "0" for x in
                                                          (chk1, chk2, chk3, chk4, chk5, chk6)),
            "facts": "PASS" if not miss else ("FAIL:" + ",".join(miss)),
            "n": len(out["clauses"]), "cites": ",".join(
                p.by_cid.get(x, {}).get("chunk_id", x).replace("GF-2017-0201#", "") for x in out["citations"]),
            "synthetic": bool(c.get("synthetic")),
            "se": len(se), "ce": len(ce),
        })

    L = []
    L.append("# B-25 报告：合同问答评估（合同语料 + source_type 域隔离，模板生成）\n")
    L.append("- 评估集：`eval/contract_cases_v0.json` %s（%d 条）" % (data["version"], n))
    L.append("- 管线：问题域路由 `domain()=contract` → 只搜 `source_type=contract_template`（414 条）")
    L.append("- 生成层：确定性模板（原文直引），LLM 未启用；主回答只引 1~2 主依据（primary_citations），"
             "完整依据仍在 clauses/citations/answer_full（required_facts 口径：主回答+完整依据）")
    L.append("- 说明：条目 `synthetic=true` 为合成项目专用条款（非示范文本原文）\n")

    L.append("## 汇总\n")
    L.append("| 指标 | 值 | 结论 |")
    L.append("|---|---|---|")
    L.append("| 用例数 | %d | — |" % n)
    L.append("| gate 准确率 | %d/%d | %s |" % (gate_ok, n, "PASS" if gate_ok == n else "FAIL"))
    L.append("| 条文命中率@8 | %d/%d | %s |" % (hit8, n, "PASS" if hit8 == n else "FAIL"))
    L.append("| 首条命中率 | %d/%d | %s |" % (top1_hit, n, "参考值"))
    L.append("| L1 形式检查（6 项全过） | %d/%d | %s |" % (l1_pass, n, "PASS" if l1_pass == n else "FAIL"))
    L.append("| required_facts 要点（主回答+完整依据） | %d/%d | %s |" % (facts_pass, n, "PASS" if facts_pass == n else "FAIL"))

    L.append("\n## 逐条 expected / actual\n")
    L.append("| id | query | 期望条文 | gate | top1 | hit@8 | 首条 | L1 | chk | 要点 | 条数 | synthetic |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %d | %s |" % (
            r["id"], r["query"], r["exp"],
            r["gate"], r["top1"], r["hit8"], r["top1_hit"], r["l1"], r["chk"], r["facts"],
            r["n"], "是" if r["synthetic"] else "否"))

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("\nsaved ->", OUT)


if __name__ == "__main__":
    main()

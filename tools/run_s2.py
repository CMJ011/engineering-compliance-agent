# -*- coding: utf-8 -*-
"""S-2 验收：22 条评估集跑「意图→检索→门控→模板生成→引用三校验」"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402

CASES = ROOT / "eval" / "cases_v0.json"
OUT = ROOT / "eval" / "day2_s2_report.md"


def main():
    p = Pipeline()
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]

    n = len(cases)
    schema_bad = 0
    cite_oob = 0
    cite_missing = 0
    unsupported = 0
    gate_ok = 0
    ans_total = 0
    ans_top1_hit = 0
    rows = []

    for c in cases:
        out, se, ce = p.check(c["query"])
        schema_bad += 1 if se else 0
        for code, detail in ce:
            if code == "cite_oob":
                cite_oob += 1
            elif code == "cite_not_exist":
                cite_missing += 1
            elif code == "unsupported":
                unsupported += 1
        g_ok = (out["gate"] == c["expect_gate"])
        gate_ok += g_ok

        top1 = out["citations"][0] if out["citations"] else ""
        note = []
        if not g_ok:
            note.append("gate 不符(期望 %s)" % c["expect_gate"])
        if out["gate"] == "answer":
            ans_total += 1
            got = out["clauses"][0]["clause_no"] if out["clauses"] else None
            exp = c.get("expect_clause", [])
            if got and got in exp:
                ans_top1_hit += 1
            elif got:
                note.append("top1=%s 非期望 %s" % (got, exp))
        if se:
            note.append("schema:" + ",".join(se))

        rows.append({
            "id": c["id"], "gate_exp": c["expect_gate"], "gate_act": out["gate"],
            "ok": "PASS" if g_ok else "FAIL",
            "clause": out["clauses"][0]["clause_no"] if out["clauses"] else "-",
            "cite": "OK" if not ce else ",".join(x[0] for x in ce),
            "note": "; ".join(note),
        })

    L = []
    L.append("# S-2 报告：引用三校验 + 结构化生成（模板，无 LLM）\n")
    L.append("- 管线：意图(规则) → 检索(BM25/双路) → 门控(阈值 %.1f) → 模板生成 → 引用三校验" % 8.0)
    L.append("- 评估集：%d 条（需回答 %d / 应拒答 %d）\n" % (n, sum(1 for c in cases if not c["should_refuse"]), sum(1 for c in cases if c["should_refuse"])))

    L.append("## 汇总\n")
    L.append("| 指标 | 值 | 门槛 | 结论 |")
    L.append("|---|---|---|---|")
    L.append("| schema 合法率 | %d/%d | ≥ 98%% | %s |" % (n - schema_bad, n, "PASS" if schema_bad == 0 else "FAIL"))
    L.append("| **引用越界率（红线）** | %d | = 0 | %s |" % (cite_oob, "PASS" if cite_oob == 0 else "FAIL"))
    L.append("| 引用不存在 | %d | = 0 | %s |" % (cite_missing, "PASS" if cite_missing == 0 else "FAIL"))
    L.append("| 支持性失败 | %d | = 0 | %s |" % (unsupported, "PASS" if unsupported == 0 else "FAIL"))
    L.append("| 门控准确率 | %d/%d = %.1f%% | — | — |" % (gate_ok, n, gate_ok / n * 100))
    L.append("| 答案 top1 命中期望条文 | %d/%d | — | — |" % (ans_top1_hit, ans_total))
    L.append("")

    L.append("## 逐条\n")
    L.append("| id | 期望 gate | 实际 gate | 一致 | 引用条文 | 引用校验 | 备注 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["gate_exp"], r["gate_act"], r["ok"], r["clause"], r["cite"], r["note"]))

    L.append("")
    L.append("## 已知不足\n")
    L.append("- 生成层是**确定性模板**（原文直引），还没接 LLM 改写措辞；`confidence` / `determinacy` 已按 schema 输出。")
    L.append("- 门控靠「关键词 + top1 分数阈值」，未实现意图模型；失败条目见上表。")
    L.append("- 单条回答只引 top1 条文；多条文汇总（如 C3-02）留待后续。")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("\nsaved ->", OUT)


if __name__ == "__main__":
    main()

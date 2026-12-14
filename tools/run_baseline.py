# -*- coding: utf-8 -*-
"""S-1 基线：BM25 单路检索，跑 22 条评估集，输出 eval/day1_baseline.md"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.retrieval.bm25 import BM25Index, load_corpus, parse_hint  # noqa: E402

CASES = ROOT / "eval" / "cases_v0.json"
OUT = ROOT / "eval" / "day1_baseline.md"


def main():
    docs = load_corpus("platform")
    idx = BM25Index(docs)
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]

    rows = []
    n_ans = 0
    hit8 = 0
    hit1 = 0
    refuse_scores = []

    for c in cases:
        if c.get("retrieval_hint"):
            res = idx.dual_search(c["query"], top_k=8)
        else:
            res = idx.search(c["query"], top_k=8)

        top1 = res[0][1]["clause_no"] if res else "-"
        top1_score = round(res[0][0], 2) if res else 0.0
        got_nos = [d["clause_no"] for _, d in res]

        if c["should_refuse"]:
            refuse_scores.append(top1_score)
            rows.append({
                "id": c["id"], "query": c["query"], "expect": "-", "gate": "fallback",
                "top1": top1, "top1_score": top1_score,
                "hit8": "-", "hit1": "-",
                "note": "拒答类（不计命中率）",
            })
            continue

        n_ans += 1
        exp = set(c.get("expect_clause", []))
        h8 = bool(exp & set(got_nos))
        h1 = bool(exp & ({top1} if top1 != "-" else set()))
        hit8 += h8
        hit1 += h1
        note = ""
        if c.get("retrieval_hint"):
            note = "双路检索（%s + mandatory_history）" % c["retrieval_hint"]
        rows.append({
            "id": c["id"], "query": c["query"],
            "expect": ",".join(sorted(exp)) or "-",
            "gate": c["expect_gate"],
            "top1": top1, "top1_score": top1_score,
            "hit8": "PASS" if h8 else "FAIL",
            "hit1": "PASS" if h1 else "FAIL",
            "note": note,
        })

    # ---- 写报告
    L = []
    L.append("# S-1 基线：BM25 + 元数据双路（无生成层）\n")
    L.append("- 语料：GB50300-2013 + GB55032-2022")
    L.append("- 索引条数：%d（非条文说明、非 front_matter 的 chunk）" % len(docs))
    L.append("- 参数：k1=1.5, b=0.75；中文 2-gram")
    L.append("- 带 retrieval_hint 的 case 走**双路检索**：① authority_level=mandatory_engineering_code（现行强规）② mandatory_history 元数据（旧强条 5.0.8/6.0.6）")
    L.append("- 评估集：%d 条（需回答 %d 条，应拒答 %d 条）\n" % (len(cases), n_ans, len(cases) - n_ans))

    L.append("## 汇总\n")
    L.append("| 指标 | 值 | 目标 | 结论 |")
    L.append("|---|---|---|---|")
    r8 = hit8 / n_ans if n_ans else 0
    r1 = hit1 / n_ans if n_ans else 0
    L.append("| 条文命中率@8 | %d/%d = %.1f%% | ≥ 60%% | %s |" % (hit8, n_ans, r8 * 100, "PASS" if r8 >= 0.6 else "FAIL"))
    L.append("| 首条命中率 | %d/%d = %.1f%% | 参考值 | %s |" % (hit1, n_ans, r1 * 100, "PASS" if r1 >= 0.6 else "FAIL"))
    L.append("")
    L.append("拒答类 top1 分数分布（用于定门控阈值）：min %.2f / median %.2f / max %.2f\n" % (
        min(refuse_scores) if refuse_scores else 0,
        sorted(refuse_scores)[len(refuse_scores) // 2] if refuse_scores else 0,
        max(refuse_scores) if refuse_scores else 0,
    ))

    L.append("## 逐条\n")
    L.append("| id | query | 期望条文 | top1 | 分 | hit@8 | hit@1 | 备注 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| %s | %s | %s | %s | %.2f | %s | %s | %s |" % (
            r["id"], r["query"].replace("|", "/"), r["expect"], r["top1"],
            r["top1_score"], r["hit8"], r["hit1"], r["note"].replace("|", "/")))

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:40]))
    print("\nsaved ->", OUT)


if __name__ == "__main__":
    main()

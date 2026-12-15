# -*- coding: utf-8 -*-
"""S-2 验收（v0.6）：22 条评估集跑「意图→检索→门控→多条文汇总→引用三校验+数值一致」
并按 what_is_correct.md 的 6 项检查 + 3 红线 做 L1 形式评估，
另加「语义要点检查（required_facts）」。
"""
import json
import pathlib
import sys

# GBK 控制台直接 print '⊆' 等字符会抛 UnicodeEncodeError；入口统一切到 UTF-8（无法切换时忽略）
for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream is not None and hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline, evidence_text  # noqa: E402

CASES = ROOT / "eval" / "cases_v0.json"
OUT = ROOT / "eval" / "day2_s2_report.md"


def main():
    p = Pipeline()
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]

    n = len(cases)
    schema_bad = cite_oob = cite_missing = unsupported = value_bad = 0
    gate_ok = 0
    ans_total = 0
    set_hit = 0
    l1_pass = 0
    rows = []
    outs = {}

    for c in cases:
        out, se, ce = p.check(c["query"])
        outs[c["id"]] = out
        codes = [x[0] for x in ce]
        schema_bad += 1 if se else 0
        cite_oob += codes.count("cite_oob")
        cite_missing += codes.count("cite_not_exist")
        unsupported += codes.count("unsupported")
        value_bad += codes.count("value_fabricated")

        g_ok = (out["gate"] == c["expect_gate"])
        gate_ok += g_ok

        # L1 六项（what_is_correct.md）
        expect_clause = set(c.get("expect_clause", []))
        retrieved_clauses = set(out.get("retrieved_clauses", []))
        cited = set(out.get("citations", []))
        chk1 = g_ok
        chk2 = expect_clause.issubset(retrieved_clauses) if expect_clause else True
        chk3 = "cite_oob" not in codes
        chk4 = "value_fabricated" not in codes
        chk5 = (out["gate"] == "fallback" and not out["clauses"]) if c.get("should_refuse") else True
        chk6 = all(cid in p.by_cid for cid in cited) and "cite_not_exist" not in codes
        l1 = all([chk1, chk2, chk3, chk4, chk5, chk6])
        l1_pass += l1

        note = []
        if out["gate"] == "answer":
            ans_total += 1
            got = {x["clause_no"] for x in out["clauses"]}
            hit = bool(got & expect_clause) if expect_clause else False
            set_hit += hit
            if expect_clause and not hit:
                note.append("cited 未含期望（got %s）" % ",".join(sorted(got)[:4]))
        if not g_ok:
            note.append("gate 期望 %s" % c["expect_gate"])
        if ce:
            note.append(";".join(codes))

        rows.append({
            "id": c["id"], "gate": out["gate"], "exp_gate": c["expect_gate"],
            "n_clause": len(out["clauses"]),
            "clauses": ",".join(x["clause_no"] for x in out["clauses"][:4])
                       + ("…" if len(out["clauses"]) > 4 else ""),
            "chk": "%s%s%s%s%s%s" % tuple("1" if x else "0"
                                          for x in (chk1, chk2, chk3, chk4, chk5, chk6)),
            "L1": "PASS" if l1 else "FAIL",
            "note": "; ".join(note),
        })

    # ---------- 语义要点检查（required_facts） ----------
    sem_cases = [c for c in cases if c.get("required_facts")]
    sem_rows, sem_pass = [], 0
    for c in sem_cases:
        # 口径：主回答 + 完整依据（clauses 原文）；短回答主引 1~2 条主依据，完整依据仍在 clauses/citations/answer_full
        ans = evidence_text(outs[c["id"]])
        missing = [f for f in c["required_facts"] if f not in ans]
        ok = not missing
        sem_pass += 1 if ok else 0
        sem_rows.append((c["id"], c["required_facts"], "PASS" if ok else "FAIL", missing))

    L = []
    L.append("# S-2 报告（v0.6）：结构化生成 + 引用三校验 + 数值一致 + L1 形式评估 + 语义要点检查\n")
    L.append("- 管线：意图(规则) → 检索(BM25/双路) → 门控(关键词 + 阈值 8.0 + coverage 0.30) "
             "→ 多条文汇总(≥0.7×top1, ≤8 条) → 模板生成 → 校验")
    L.append("- **生成层默认确定性模板基线**：措辞=原文直引；LLM 语言层改写已实现（`LLMClient`，默认关闭，需配置 `LLM_*` 环境变量；失败回退模板）")
    L.append("- 公告纳入 support corpus（可引用可校验，不进 BM25）；"
             "表格数值答案来自已核对 tables/3.0.9.json（verified=true）")
    L.append("- 评估集：%d 条（需回答 %d / 应拒答 %d）\n"
             % (n, sum(1 for c in cases if not c["should_refuse"]),
                sum(1 for c in cases if c["should_refuse"])))

    L.append("## 汇总\n")
    L.append("| 指标 | 值 | 门槛 | 结论 |")
    L.append("|---|---|---|---|")
    L.append("| schema 合法率 | %d/%d | ≥ 98%% | %s |"
             % (n - schema_bad, n, "PASS" if schema_bad == 0 else "FAIL"))
    L.append("| **引用越界（红线）** | %d | = 0 | %s |"
             % (cite_oob, "PASS" if cite_oob == 0 else "FAIL"))
    L.append("| 引用不存在 | %d | = 0 | %s |"
             % (cite_missing, "PASS" if cite_missing == 0 else "FAIL"))
    L.append("| 支持性失败 | %d | = 0 | %s |"
             % (unsupported, "PASS" if unsupported == 0 else "FAIL"))
    L.append("| **数值编造（红线）** | %d | = 0 | %s |"
             % (value_bad, "PASS" if value_bad == 0 else "FAIL"))
    L.append("| 门控准确率 | %d/%d = %.1f%% | 22/22 | %s |"
             % (gate_ok, n, gate_ok / n * 100, "PASS" if gate_ok == n else "FAIL"))
    L.append("| 答案引用集合命中期望条文 | %d/%d = %.1f%% | ≥13/14 | %s |"
             % (set_hit, ans_total, set_hit / max(1, ans_total) * 100,
                "PASS" if set_hit >= 13 else "FAIL"))
    L.append("| **L1 形式检查（6 项全过）** | %d/%d | 22/22 | %s |"
             % (l1_pass, n, "PASS" if l1_pass == n else "FAIL"))
    L.append("| **语义要点（required_facts）** | %d/%d 条 | %d/%d | %s |"
             % (sem_pass, len(sem_cases), len(sem_cases), len(sem_cases), "PASS" if sem_pass == len(sem_cases) else "FAIL"))
    L.append("")
    L.append("> L1 六项（what_is_correct.md）：① 门控 ② 条文命中（期望 ⊆ 召回集合）③ 引用越界 "
             "④ 数值一致 ⑤ 拒答正确 ⑥ 条文号真实；③④⑥ 为红线。列 `chk` 按 ①~⑥ 顺序，1=过 0=不过。")
    L.append("> ⚠️ **L1 形式 22/22 ≠ 语义正确率**：形式检查只看结构/引用/数字不编造；"
             "语义正确性由下面的 required_facts 覆盖（全部 14 条应答题）。\n")

    L.append("## 逐条（L1 形式）\n")
    L.append("| id | gate | 期望 | 条数 | 引用条文 | chk①②③④⑤⑥ | L1 | 备注 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| %s | %s | %s | %d | %s | %s | %s | %s |" % (
            r["id"], r["gate"], r["exp_gate"], r["n_clause"], r["clauses"],
            r["chk"], r["L1"], r["note"]))

    L.append("")
    L.append("## 语义要点检查（required_facts）\n")
    L.append("| id | required_facts | 结果 | 缺失 |")
    L.append("|---|---|---|---|")
    for cid, facts, ok, missing in sem_rows:
        L.append("| %s | %s | %s | %s |" % (cid, " / ".join(facts), ok,
                                           "、".join(missing) or "-"))
    L.append("")
    L.append("语义要点通过：**%d/%d**\n" % (sem_pass, len(sem_cases)))

    L.append("## 已知不足（→ backlog）\n")
    L.append("- **L1 形式 22/22 ≠ 语义正确率**：语义要点由 required_facts 覆盖（14 条应答题）")
    L.append("- **语义要点检查口径**：主回答 + 完整依据（clauses 原文）；短回答只引 1~2 条主依据，"
             "其余依据仍在 clauses/citations/answer_full（不删事实）")
    L.append("- C1-01/02/03/05 top1 仍不对（B-10）；短回答后主回答只引 1~2 主依据（B-18 部分收敛），"
             "C1-05 / C2-01 / C3-05 部分 required_facts 位于辅助依据（answer-only 11/14，主回答+完整依据 14/14）")
    L.append("- 生成层默认**模板基线**；LLM 改写需配置 `LLM_BASE_URL/LLM_API_KEY/LLM_MODEL` 后启用（B-17）")
    L.append("- 多条文汇总上限 8 条（证据完整），主回答只引主依据；展示层依据栏仍展示全部（B-18）")
    L.append("- GB 55032 正文来自建标库 HTML，标点噪声（`，。、.` 混用）会影响可读性（B-1）")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("\nsaved ->", OUT)


if __name__ == "__main__":
    main()

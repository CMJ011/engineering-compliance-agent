# -*- coding: utf-8 -*-
"""S-3 C5 验收：跑 10 条条款冲突裁决用例，输出 eval/day3_c5_report.md。"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adjudicate.rules import adjudicate, verify_priority_order  # noqa: E402

CASES = ROOT / "eval" / "c5_cases.json"
OUT = ROOT / "eval" / "day3_c5_report.md"


def main():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]
    rows = []
    passed = 0
    for c in cases:
        r = adjudicate(c)
        exp = c["expected"]
        got_ref = r["winner"]["ref"] if r["winner"] else None
        ok = (r["status"] == exp["status"] and got_ref == exp["winner_ref"]
              and r["rule"] == exp["rule"])
        passed += 1 if ok else 0
        rows.append((c, r, exp, ok))

    L = []
    L.append("# S-3 C5 报告：条款冲突裁决（规则代码，未接 LLM）\n")
    L.append("- 评估集：`eval/c5_cases.json`（v%s，%d 条）" % (data["version"], len(cases)))
    L.append("- 裁决器：`src/adjudicate/rules.py`（依据 GF-2017-0201 通用条款 1.5；纯规则，无 LLM）")
    L.append("- 文件优先级核对（常量 vs 1.5 原文顺序）：%s" % verify_priority_order())
    L.append("- 项目侧文件均为**合成（synthetic）**，不冒充示范文本原文\n")

    L.append("## 汇总\n")
    L.append("| 指标 | 值 | 结论 |")
    L.append("|---|---|---|")
    L.append("| C5 用例数 | %d | — |" % len(cases))
    L.append("| expected == actual（status + winner + rule） | **%d/%d** | %s |"
             % (passed, len(cases), "PASS" if passed == len(cases) else "FAIL"))
    n_pending = sum(1 for _, r, _, _ in rows if r["status"] == "pending_v2")
    L.append("| pending_v2（规则无法判定，不硬答） | %d | — |" % n_pending)

    L.append("\n## 逐条 expected / actual\n")
    L.append("| id | 场景 | expected 状态 | expected 胜出 | expected 规则 | actual 状态 | actual 胜出 | actual 规则 | 结果 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for c, r, exp, ok in rows:
        got_ref = r["winner"]["ref"] if r["winner"] else "—"
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            c["id"], c["title"], exp["status"], exp["winner_ref"] or "—", exp["rule"],
            r["status"], got_ref, r["rule"], "PASS" if ok else "FAIL"))

    L.append("\n## Decision Trace（译出依据 + 原文引用）\n")
    for c, r, exp, ok in rows:
        L.append("### %s %s\n" % (c["id"], c["title"]))
        L.append("- 规则：`%s` → 状态 `%s`" % (r["rule"], r["status"]))
        for s in r["trace"]:
            L.append("  - [%s] %s：%s" % (s["result"], s["rule"], s["detail"]))
        if r["winner"]:
            w = r["winner"]
            L.append("- 胜出依据原文（%s%s）：%s" % (
                w["ref"], "，synthetic" if w["synthetic"] else "", w["text"][:200]))
        else:
            L.append("- 胜出依据：无（规则无法判定 → pending_v2，交给 V2 的并列展示 / 客户选择）")
        L.append("")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:30]))
    print("...")
    print("C5 pass %d/%d -> %s" % (passed, len(cases), OUT))


if __name__ == "__main__":
    main()

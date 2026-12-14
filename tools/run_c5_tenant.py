# -*- coding: utf-8 -*-
"""P2 验收：C5-tenant 14 条（merge_candidates：两库合并 / 甲方要求 / R0 / 版本 / 严格度 / 互补）。
输出 eval/day5_c5_tenant_report.md。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.v2.merge import merge_candidates  # noqa: E402

CASES = ROOT / "eval" / "c5_tenant_cases.json"
OUT = ROOT / "eval" / "day5_c5_tenant_report.md"


def evaluate(case, ctx):
    r = merge_candidates(case["platform_candidates"], case["tenant_candidates"],
                         case["tenant_id"], case["query"], ctx)
    exp = case["expected"]
    got_winners = [w["ref"] for w in r["winners"]]
    got_rels = sorted({x["relation"] for x in r["standard_reminders"]})
    checks = {
        "gate_hint": r["gate_hint"] == exp["gate_hint"],
        "conflict_required": r["conflict_required"] == exp["conflict_required"],
        "client_requirement_applied": (r["client_requirement_applied"]
                                       == exp["client_requirement_applied"]),
        "winner_refs": set(got_winners) == set(exp["winner_refs"]),
        "blocked_refs": {b["ref"] for b in r["blocked"]} == set(exp["blocked_refs"]),
        "duplicate_refs": {d["ref"] for d in r["duplicates"]} == set(exp["duplicate_refs"]),
        "advisory_refs": {a["ref"] for a in r["advisory"]} == set(exp["advisory_refs"]),
        "ask_adopt": r["ask_adopt"] == exp["ask_adopt"],
        "reminder_relations": got_rels == sorted(set(exp["reminder_relations"])),
        "warnings": all(w in r["warnings"] for w in exp["warnings_contains"]),
        "winner_binding_status": (set(w.get("binding_status") for w in r["winners"])
                                  == set(exp.get("winner_binding_status",
                                                 [w.get("binding_status") for w in r["winners"]]))),
    }
    return r, checks, got_winners, got_rels


def main():
    data = json.loads(CASES.read_text(encoding="utf-8"))
    ctx = data.get("context", {})
    cases = data["cases"]
    rows, passed = [], 0
    for c in cases:
        r, checks, got_winners, got_rels = evaluate(c, ctx)
        ok = all(checks.values())
        passed += 1 if ok else 0
        rows.append((c, r, checks, got_winners, got_rels, ok))

    L = ["# P2 报告：C5-tenant（两库合并 + 甲方明确要求 + R0 + 版本/严格度）\n",
         "- 评估集：`eval/c5_tenant_cases.json` %s（%d 条，全部 synthetic）" % (data["version"], len(cases)),
         "- 实现：`src/v2/search.py`（search_libraries）+ `src/v2/merge.py`（merge_candidates，纯规则、无 LLM）",
         "- 规则顺序：隔离 → 适用性 → 可采性(R0-4) → 同版本去重(R0-5) → 版本 → 甲方要求(R0-8) → 更严(R5) → 缺口互补/拒答",
         "- P2 只输出 `gate_hint`（含 `conflict_required`）与 `decision_trace`；完整 `gate=conflict` / 客户选择 / 决策日志属 P3\n",
         "## 汇总\n",
         "| 指标 | 值 | 结论 |", "|---|---|---|",
         "| 用例数 | %d | — |" % len(cases),
         "| 全部断言通过 | **%d/%d** | %s |" % (passed, len(cases), "PASS" if passed == len(cases) else "FAIL"),
         "", "## 逐条\n",
         "| id | 场景 | gate_hint | 甲方要求生效 | winners | 结果 | 失败项 |",
         "|---|---|---|---|---|---|---|"]
    for c, r, checks, got_winners, got_rels, ok in rows:
        fails = [k for k, v in checks.items() if not v]
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            c["id"], c["title"], r["gate_hint"], r["client_requirement_applied"],
            ",".join(got_winners) or "-", "PASS" if ok else "FAIL", ",".join(fails) or "-"))

    L.append("\n## Decision Trace 摘要（通过项略；展示每条最后两步）\n")
    for c, r, checks, got_winners, got_rels, ok in rows:
        L.append("### %s %s\n" % (c["id"], c["title"]))
        for st in r["trace"]:
            L.append("  - %s" % json.dumps(st, ensure_ascii=False))
        if r["standard_reminders"]:
            L.append("  - reminders: %s" % ", ".join(
                "%s(%s)" % (x["ref"], x["relation"]) for x in r["standard_reminders"]))
        if r["warnings"]:
            L.append("  - warnings: %s" % ", ".join(r["warnings"]))
        L.append("")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:34]))
    print("...")
    print("C5-tenant pass %d/%d -> %s" % (passed, len(cases), OUT))


if __name__ == "__main__":
    main()

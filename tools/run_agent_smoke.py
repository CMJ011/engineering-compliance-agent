# -*- coding: utf-8 -*-
"""V3 Agent smoke：默认不联网（确定性回退）；--use-llm 才调用真实 LLM（DeepSeek/本地）。

记录：model / llm_used / answer_llm_used / tool_trace（工具步骤）/ fallback / 耗时。
不打印、不记录任何密钥。结果写入 eval/agent_smoke_report.md 与 eval/agent_smoke_results.json。
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent import Agent  # noqa: E402
from src.generate.llm_client import LLMClient, load_env  # noqa: E402
from src.v2.search import clear_cache  # noqa: E402

CASES = [
    {"id": "P1", "kind": "platform_qa_exact",
     "query": "检验批容量是 100 时，最小抽样数量是多少"},
    {"id": "A1", "kind": "platform_qa",
     "query": "检验批质量验收合格应符合哪些规定"},
    {"id": "A2", "kind": "platform_qa",
     "query": "单位工程验收合格应符合哪些规定"},
    {"id": "A3", "kind": "requirement_check",
     "query": "甲方要求只验收一般项目可以吗"},
    {"id": "A4", "kind": "platform_fallback_preserved",
     "query": "哪些文件必须归档？哪些不用归？"},
    {"id": "A5", "kind": "platform_fallback_preserved",
     "query": "合同、招投标、图纸会审、设计变更、洽商记录归到哪里？"},
]

OUT_MD = ROOT / "eval" / "agent_smoke_report.md"
OUT_JSON = ROOT / "eval" / "agent_smoke_results.json"


def main():
    ap = argparse.ArgumentParser(description="V3 单 Agent smoke")
    ap.add_argument("--use-llm", action="store_true", help="调用真实配置的 LLM（默认确定性回退）")
    ap.add_argument("--tenant", default="platform")
    ap.add_argument("--out", default=str(OUT_MD))
    args = ap.parse_args()
    load_env()
    client = None
    configured = False
    if args.use_llm:
        client = LLMClient()
        configured = bool(client.configured)
    agent = Agent(tenant_id=args.tenant, llm=client, use_llm=bool(args.use_llm))
    rows = []
    for c in CASES:
        clear_cache()
        t0 = time.time()
        out, se, ce = agent.check(c["query"])
        ms = round((time.time() - t0) * 1000, 1)
        row = {
            "id": c["id"], "kind": c["kind"], "query": c["query"],
            "gate": out.get("gate"),
            "llm_used": out.get("llm_used"),
            "answer_llm_used": out.get("answer_llm_used"),
            "model": out.get("model"),
            "llm_roles": out.get("llm_roles"),
            "fallback": out.get("fallback"),
            "latency_ms": ms,
            "answer_len": len(out.get("answer") or ""),
            "citations_count": len(out.get("citations") or []),
            "primary_citations": out.get("primary_citations") or [],
            "supporting_citations": out.get("supporting_citations") or [],
            "answer": out.get("answer"),
            "tool_trace": out.get("tool_trace"),
            "schema_errors": se,
            "check_errors": [list(x) for x in ce],
            "requirement_executable": ((out.get("requirement_check") or {}).get("executable")
                                       if out.get("requirement_check") else None),
        }
        rows.append(row)
    model = rows[0]["model"] if rows else ""
    payload = {
        "mode": "live" if args.use_llm else "deterministic",
        "use_llm_requested": bool(args.use_llm),
        "llm_configured": configured,
        "tenant_id": args.tenant,
        "model": model,
        "cases": rows,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    out_json = OUT_JSON if str(pathlib.Path(args.out).resolve()) == str(OUT_MD.resolve()) \
        else pathlib.Path(args.out).with_suffix(".json")
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    L = []
    L.append("# V3 单 Agent smoke 报告\n")
    L.append("- 模式：%s（use_llm 请求=%s；LLM configured=%s）" % (
        payload["mode"], payload["use_llm_requested"], configured))
    L.append("- 模型：%s" % (model or "(未配置)"))
    L.append("- 租户：%s" % args.tenant)
    L.append("- 记录：`%s`（不含任何密钥）\n" % out_json.as_posix())
    L.append("## 汇总\n")
    L.append("| id | 类型 | gate | llm_used | answer_llm | model | fallback | 耗时ms | answer字数 | citations | 主/辅 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %d | %d | %d/%d |" % (
            r["id"], r["kind"], r["gate"], r["llm_used"], r["answer_llm_used"],
            r["model"] or "-", r["fallback"] or "-", r["latency_ms"], r["answer_len"],
            r["citations_count"], len(r["primary_citations"]),
            len(r["supporting_citations"])))
    L.append("\n## 逐条记录\n")
    for r in rows:
        L.append("### %s · %s\n" % (r["id"], r["query"]))
        L.append("- gate=%s；llm_used=%s；answer_llm_used=%s；model=%s；roles=%s；fallback=%s；耗时=%sms" % (
            r["gate"], r["llm_used"], r["answer_llm_used"], r["model"] or "-",
            r["llm_roles"], r["fallback"], r["latency_ms"]))
        if r["requirement_executable"] is not None:
            L.append("- requirement_check.executable=%s" % r["requirement_executable"])
        L.append("- citations=%d；primary=%s；supporting=%d；schema_errors=%s；check_errors=%s" % (
            r["citations_count"], r["primary_citations"],
            len(r["supporting_citations"]), r["schema_errors"], r["check_errors"]))
        L.append("\n回答：\n\n> %s\n" % (r["answer"] or "").replace("\n", "\n> "))
        L.append("tool_trace：\n")
        L.append("```json")
        L.append(json.dumps(r["tool_trace"], ensure_ascii=False, indent=2))
        L.append("```\n")
    pathlib.Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))
    print("... saved ->", args.out)


if __name__ == "__main__":
    main()

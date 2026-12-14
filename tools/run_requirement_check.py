# -*- coding: utf-8 -*-
"""V2 P2.6/P2.7 最小 CLI：A 规则 requirement_check（用户要求可执行性判定）。

用法：
  python tools/run_requirement_check.py --text "检验批容量 91~150 的最小抽样数量不低于 10 件"
  python tools/run_requirement_check.py --tenant acme --text "缺陷责任期不超过 18 个月，能否执行？"
  python tools/run_requirement_check.py --use-llm --text "本项目最小抽样数量按 10 件控制，能否执行？"
  python tools/run_requirement_check.py --json '{"requirement_key":"inspection_batch_acceptance","strictness":{"ordinal":1,"unit":"ordinal"}}'
输出 JSON：executable / reason / minimum_standards / related_standards / differences /
          contract_note / reminders / warnings / citations / extraction / validation_errors
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import LLMClient  # noqa: E402
from src.generate.schema import check_value_fabricated, verify_citations  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402
from src.tenancy.registry import PLATFORM  # noqa: E402
from src.v2.requirement_check import (check_requirement, make_llm_extractor)  # noqa: E402


def validate_result(result, corpus):
    by_cid = {c["chunk_id"]: c for c in corpus}
    cite_errs = verify_citations(result, set(result.get("citations", [])), by_cid)
    bad_nums = check_value_fabricated({"answer": result.get("answer", ""),
                                       "clauses": result.get("clauses", [])},
                                      by_cid, "", result.get("requirement", ""))
    return [list(e) for e in cite_errs] + [["value_fabricated", n] for n in bad_nums]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", dest="text", default=None, help="自由文本要求")
    ap.add_argument("--json", dest="js", default=None, help="结构化要求（JSON）")
    ap.add_argument("--tenant", default=PLATFORM, help="租户 id（默认 platform）")
    ap.add_argument("--use-llm", action="store_true",
                    help="允许 LLM 仅做抽取（失败/未配置回退规则；比较仍由规则）")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    if not a.text and not a.js:
        print("ERROR: need --text or --json")
        return 2
    req = a.js if a.js else a.text
    if a.js:
        req = json.loads(a.js)
    try:
        platform = load_support_corpus(PLATFORM)
        tenant_corpus = [] if a.tenant == PLATFORM else load_support_corpus(a.tenant)
        extractor, extraction = None, {"llm_used": False, "source": "rule", "fallback": None}
        if a.use_llm:
            from src.generate.privacy import llm_privacy_decision
            llm = LLMClient()
            allowed, preason = llm_privacy_decision(a.tenant, True, llm.base_url)
            extraction["privacy"] = preason
            if not llm.configured:
                extraction["fallback"] = "not_configured"
            elif not allowed:
                # P4：--tenant + --use-llm 也不得绕过隐私开关
                extraction["fallback"] = preason
            else:
                extractor = make_llm_extractor(llm)
        r = check_requirement(req, corpus=platform, tenant_corpus=tenant_corpus,
                              tenant_id=a.tenant, extractor=extractor)
        if r.get("parsed", {}).get("extract_source") == "llm":
            extraction["llm_used"] = True
            extraction["source"] = "llm"
        elif extractor is not None and getattr(extractor, "last_error", None):
            extraction["fallback"] = extractor.last_error
        r["extraction"] = extraction
        r["validation_errors"] = validate_result(r, platform + tenant_corpus)
    except ValueError as e:
        print("ERROR:", e)
        return 2
    keys = ("executable", "reason", "tenant_id", "has_contract", "contract_status",
            "need_manual_review", "parsed", "minimum_standards",
            "related_standards", "differences", "contract_note", "reminders", "warnings",
            "citations", "answer", "extraction", "validation_errors")
    payload = r if a.full else {k: r.get(k) for k in keys}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

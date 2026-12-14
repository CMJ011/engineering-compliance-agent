# -*- coding: utf-8 -*-
"""V2 P2.6 最小 CLI：A 规则 requirement_check（用户要求可执行性判定）。

用法：
  python tools/run_requirement_check.py --text "检验批容量 91~150 的最小抽样数量不低于 10 件"
  python tools/run_requirement_check.py --json '{"requirement_key":"inspection_batch_acceptance","strictness":{"ordinal":1,"unit":"ordinal"}}'
输出 JSON：executable / reason / minimum_standards / related_standards / differences /
          contract_note / reminders / warnings / citations / validation_errors
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.schema import check_value_fabricated, verify_citations  # noqa: E402
from src.retrieval.bm25 import load_support_corpus  # noqa: E402
from src.v2.requirement_check import check_requirement  # noqa: E402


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
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    if not a.text and not a.js:
        print("ERROR: need --text or --json")
        return 2
    req = a.js if a.js else a.text
    if a.js:
        req = json.loads(a.js)
    corpus = load_support_corpus("platform")
    r = check_requirement(req, corpus=corpus)
    r["validation_errors"] = validate_result(r, corpus)
    keys = ("executable", "reason", "parsed", "minimum_standards", "related_standards",
            "differences", "contract_note", "reminders", "warnings", "citations", "answer",
            "validation_errors")
    payload = r if a.full else {k: r.get(k) for k in keys}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

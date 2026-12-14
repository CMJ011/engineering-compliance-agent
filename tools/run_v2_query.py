# -*- coding: utf-8 -*-
"""V2 P2.5 最小 CLI：租户问题走 Pipeline(tenant_id)（search_libraries + merge_candidates 接线）。

用法：
  python tools/run_v2_query.py --tenant acme --query "检验批容量 91~150 的最小抽样数量是多少"
输出：JSON（gate / gate_hint / answer / citations / client_requirement_applied / standard_reminders / decision_trace）
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", required=True)
    ap.add_argument("--query", required=True)
    ap.add_argument("--full", action="store_true", help="输出完整 out（含 decision_trace）")
    a = ap.parse_args()
    try:
        p = Pipeline(tenant_id=a.tenant)
    except ValueError as e:
        print("ERROR:", e)
        return 2
    out, se, ce = p.check(a.query)
    keys = ("tenant_id", "gate", "gate_hint", "conflict_required", "answer", "citations",
            "options", "decision_id", "previous_choice",
            "client_requirement_applied", "standard_reminders", "advisory", "ask_adopt",
            "blocked", "duplicates", "merge_warnings", "decision_trace",
            "schema_errors", "check_errors")
    payload = dict(out)
    payload["schema_errors"] = se
    payload["check_errors"] = ce
    if not a.full:
        payload = {k: payload.get(k) for k in keys if k in payload}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""V2 P3 最小 CLI：客户对冲突并列项做出选择（写入 JSONL 决策日志）。

用法：
  # 查看某次决策（按 decision_id 回放）
  python tools/run_v2_choose.py --tenant acme --decision D-xxxx --show
  # 记录客户选择（不可选/低于强制底线/无法验证对底线的选项会被拒绝）
  python tools/run_v2_choose.py --tenant acme --decision D-xxxx --option OPT-1 --by 张工 --reason "按甲方书面确认执行"
  # 选择并生成最终结论（P3.1；确定性模板，不调用外部 LLM）
  python tools/run_v2_choose.py --tenant acme --decision D-xxxx --option OPT-1 --by 张工 --reason "..." --resolve
  # 查看同一 query 的历史选择
  python tools/run_v2_choose.py --tenant acme --query "..." --previous
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.v2.decisions import (find_previous_choice, load_decision,  # noqa: E402
                              record_choice, resolve_decision)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", required=True)
    ap.add_argument("--decision", default=None)
    ap.add_argument("--option", default=None)
    ap.add_argument("--by", default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--resolve", "--answer", dest="resolve", action="store_true",
                    help="选择后生成最终结论（answer + citations，不调用外部 LLM）")
    ap.add_argument("--query", default=None)
    ap.add_argument("--previous", action="store_true")
    a = ap.parse_args()
    try:
        if a.previous:
            if not a.query:
                print("ERROR: --previous requires --query")
                return 2
            print(json.dumps(find_previous_choice(a.tenant, a.query),
                             ensure_ascii=False, indent=2))
            return 0
        if not a.decision:
            print("ERROR: need --decision")
            return 2
        if a.option:
            if not a.by:
                print("ERROR: choosing an option requires --by")
                return 2
            if a.resolve:
                rec = resolve_decision(a.tenant, a.decision, a.option, a.by, reason=a.reason)
            else:
                rec = record_choice(a.tenant, a.decision, a.option, a.by, reason=a.reason)
            print(json.dumps(rec, ensure_ascii=False, indent=2))
            return 0
        rec = load_decision(a.tenant, a.decision)
        if rec is None:
            print("ERROR: decision not found:", a.decision)
            return 2
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return 0
    except ValueError as e:
        print("ERROR:", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())

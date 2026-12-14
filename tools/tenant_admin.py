# -*- coding: utf-8 -*-
"""V2 Phase 1：租户管理 CLI（本地目录模拟租户；无账号体系）。

用法：
    python tools/tenant_admin.py list
    python tools/tenant_admin.py create acme
    python tools/tenant_admin.py paths acme
    python tools/tenant_admin.py delete acme     # 删 raw/parsed/index/logs + 决策日志 → 不可检索
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tenancy.registry import (create_tenant, delete_tenant, list_tenants,  # noqa: E402
                                  tenant_paths)
from src.tenancy.requirements import (mark_requirement,  # noqa: E402
                                      set_contract_completeness)
from src.v2.search import clear_cache  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    c = sub.add_parser("create")
    c.add_argument("tenant_id")
    d = sub.add_parser("delete")
    d.add_argument("tenant_id")
    p = sub.add_parser("paths")
    p.add_argument("tenant_id")
    m = sub.add_parser("mark")
    m.add_argument("tenant_id")
    m.add_argument("--chunk", required=True, help="tenant 私有库 chunk_id")
    m.add_argument("--source", default="client_instruction",
                   choices=("contract", "tender", "design_change", "client_instruction",
                            "enterprise_standard", "oral"))
    m.add_argument("--id", dest="requirement_id", default=None)
    m.add_argument("--by", dest="issued_by", default=None)
    m.add_argument("--at", dest="issued_at", default=None)
    m.add_argument("--written", choices=("true", "false"), default="true")
    m.add_argument("--contract-conflict", action="store_true")
    m.add_argument("--tender-conflict", action="store_true")
    m.add_argument("--unmark", action="store_true")
    c = sub.add_parser("contract")
    c.add_argument("tenant_id")
    c.add_argument("--complete", choices=("true", "false"), required=True,
                   help="是否声明已提供合同完整（未声明时结论只能『以已提供文件为限』）")
    c.add_argument("--note", default=None)
    a = ap.parse_args()
    try:
        if a.cmd == "list":
            ts = list_tenants()
            print("\n".join(ts) if ts else "(no tenants)")
            return 0
        if a.cmd == "create":
            paths = create_tenant(a.tenant_id)
            print("created:", a.tenant_id, "->", paths["base"])
            return 0
        if a.cmd == "paths":
            for k, v in tenant_paths(a.tenant_id).items():
                print("%-10s %s" % (k, v))
            return 0
        if a.cmd == "delete":
            removed = delete_tenant(a.tenant_id)
            print("deleted:", a.tenant_id, "(%d paths)" % len(removed))
            return 0
        if a.cmd == "mark":
            fields = {
                "requirement_source": a.source,
                "requirement_id": a.requirement_id,
                "issued_by": a.issued_by,
                "issued_at": a.issued_at,
                "written": (a.written == "true"),
                "contract_conflict": bool(a.contract_conflict),
                "tender_conflict": bool(a.tender_conflict),
            }
            entry = mark_requirement(a.tenant_id, a.chunk, fields, unmark=a.unmark)
            clear_cache()
            print("marked:" if entry else "unmarked:", a.chunk if entry is None else entry)
            return 0
        if a.cmd == "contract":
            res = set_contract_completeness(a.tenant_id, a.complete == "true", note=a.note)
            clear_cache()
            print("contract:", res)
            return 0
    except ValueError as e:
        print("ERROR:", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

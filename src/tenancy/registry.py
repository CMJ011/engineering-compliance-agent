# -*- coding: utf-8 -*-
"""V2 Phase 1：本地目录模拟租户（无账号体系 / 无上传 UI / 无 SaaS）。

- tenant_id 白名单：^[a-z0-9_-]{1,32}$；私有租户禁止使用保留名 platform
- 所有路径 resolve 后必须落在 tenants/ 或 data/runtime/decisions/ 内（防 ../ 穿越）
- 删除租户：删 raw/parsed/index/logs + 决策日志后不可检索
"""
import pathlib
import re
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
TENANTS_ROOT = ROOT / "tenants"
DECISIONS_ROOT = ROOT / "data" / "runtime" / "decisions"
PLATFORM = "platform"

TENANT_RE = re.compile(r"[a-z0-9_-]{1,32}")
SUBDIRS = ("raw", "parsed", "index", "logs")


def validate_tenant_id(tenant_id, allow_platform=True):
    if not isinstance(tenant_id, str) or not TENANT_RE.fullmatch(tenant_id):
        raise ValueError("invalid tenant_id: %r (allowed: ^[a-z0-9_-]{1,32}$)" % (tenant_id,))
    if tenant_id == PLATFORM and not allow_platform:
        raise ValueError("'platform' is reserved for the platform library")
    return tenant_id


def _safe_child(root, name):
    root_r = root.resolve()
    p = (root / name).resolve()
    if p != root_r and root_r not in p.parents:
        raise ValueError("path escapes root: %r" % (name,))
    return p


def tenant_dir(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=False)
    return _safe_child(TENANTS_ROOT, tenant_id)


def tenant_paths(tenant_id):
    base = tenant_dir(tenant_id)
    paths = {"base": base}
    for k in SUBDIRS:
        paths[k] = _safe_child(base, k)
    paths["decisions"] = decisions_dir(tenant_id)
    return paths


def decisions_dir(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=True)
    return _safe_child(DECISIONS_ROOT, tenant_id)


def create_tenant(tenant_id):
    paths = tenant_paths(tenant_id)
    for k in SUBDIRS + ("decisions",):
        paths[k].mkdir(parents=True, exist_ok=True)
    return paths


def list_tenants():
    if not TENANTS_ROOT.exists():
        return []
    return sorted(p.name for p in TENANTS_ROOT.iterdir()
                  if p.is_dir() and TENANT_RE.fullmatch(p.name))


def delete_tenant(tenant_id):
    """删除 raw/parsed/index/logs + client_requirements.json + 决策日志目录；返回被删除的路径列表。"""
    paths = tenant_paths(tenant_id)
    removed = []
    for k in SUBDIRS + ("decisions",):
        p = paths[k]
        if p.exists():
            shutil.rmtree(p)
            removed.append(str(p))
    base = paths["base"]
    if base.exists():
        # 客户私有数据（含 client_requirements.json 等 manifest）一并删除，避免残留
        shutil.rmtree(base)
        removed.append(str(base))
    return removed

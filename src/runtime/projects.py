# -*- coding: utf-8 -*-
"""本地项目（私有租户）元数据：tenants/<project_id>/project.json。

每个工程项目一个私有租户目录；平台基准库不在此列表。
"""
import datetime
import json
import os
import pathlib
import secrets

from src.tenancy.registry import (create_tenant, list_tenants, tenant_dir,
                                  validate_tenant_id)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_PROJECT_ID = "tenant-demo"
IGNORED_TENANTS = {"demo-acme", "public-tender"}


def _project_file(project_id):
    validate_tenant_id(project_id, allow_platform=False)
    return tenant_dir(project_id) / "project.json"


def _read_project(project_id):
    try:
        path = _project_file(project_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        return {
            "id": project_id,
            "name": str(data.get("name") or project_id)[:60],
            "created_at": str(data.get("created_at") or ""),
        }
    except Exception:  # noqa: BLE001
        return None


def _write_project(project_id, name, created_at=None):
    path = _project_file(project_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "project_id": project_id,
        "name": str(name)[:60],
        "created_at": created_at or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return rec


def ensure_default_project():
    """为旧版本已有的 tenant-demo 补一个默认项目元数据（不覆盖用户改名）。"""
    base = tenant_dir(DEFAULT_PROJECT_ID)
    if base.is_dir() and _read_project(DEFAULT_PROJECT_ID) is None:
        _write_project(DEFAULT_PROJECT_ID, "默认项目")


def list_projects():
    ensure_default_project()
    out = []
    for tid in list_tenants():
        if tid in IGNORED_TENANTS:
            continue
        rec = _read_project(tid)
        if rec is None:
            continue
        out.append(rec)
    out.sort(key=lambda x: x.get("created_at", ""), reverse=False)
    return out


def get_project(project_id):
    return _read_project(project_id)


def create_project(name):
    name = str(name or "").strip()
    if not name:
        raise ValueError("项目名称不能为空")
    if len(name) > 40:
        raise ValueError("项目名称最长 40 字")
    for _ in range(5):
        pid = "proj-" + secrets.token_hex(4)
        if not tenant_dir(pid).exists():
            break
    else:
        raise ValueError("无法生成项目编号，请重试")
    create_tenant(pid)
    _write_project(pid, name)
    return _read_project(pid)


def rename_project(project_id, name):
    name = str(name or "").strip()
    if not name:
        raise ValueError("项目名称不能为空")
    if len(name) > 40:
        raise ValueError("项目名称最长 40 字")
    rec = _read_project(project_id)
    if rec is None:
        raise ValueError("项目不存在")
    _write_project(project_id, name, created_at=rec.get("created_at"))
    return _read_project(project_id)

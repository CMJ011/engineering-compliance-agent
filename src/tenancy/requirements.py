# -*- coding: utf-8 -*-
"""V2 P2.5：客户端甲方要求最小本地 manifest（tenants/<id>/client_requirements.json）。

- 不上传 ≠ 甲方要求：未在 manifest 标记的租户上传规范一律 advisory（不自动胜出）
- 仅显式标记 client_requirement=true 才作为甲方要求
- contract_conflict / tender_conflict 为**人工标记**（MVP 不做自动检测）
- 写入后需调用 src.v2.search.clear_cache() 刷新检索索引
"""
import json
import pathlib

from src.tenancy.registry import tenant_dir, validate_tenant_id

MANIFEST_NAME = "client_requirements.json"
REQ_FIELDS = ("client_requirement", "requirement_source", "requirement_id",
              "issued_by", "issued_at", "written",
              "contract_conflict", "tender_conflict")


def manifest_path(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=False)
    return tenant_dir(tenant_id) / MANIFEST_NAME


def load_manifest(tenant_id):
    """返回 {chunk_id: {req_fields...}}；文件不存在 → {}。"""
    p = manifest_path(tenant_id)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for item in data.get("requirements", []):
        cid = item.get("chunk_id")
        if not cid:
            continue
        out[cid] = {k: item[k] for k in REQ_FIELDS if k in item}
    return out


def apply_manifest(chunks, tenant_id):
    """把 manifest 标记合并进租户 chunk（默认 client_requirement=False）。"""
    m = load_manifest(tenant_id)
    for c in chunks:
        c.setdefault("client_requirement", False)
        cid = c.get("chunk_id")
        if cid in m:
            c.update(m[cid])
            c["client_requirement"] = bool(m[cid].get("client_requirement", True))
    return chunks


def _tenant_chunk_ids(tenant_id):
    ids = set()
    parsed = tenant_dir(tenant_id) / "parsed"
    if parsed.exists():
        for f in parsed.glob("*.clauses.jsonl"):
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    ids.add(json.loads(line).get("chunk_id"))
    return ids


def load_contract_manifest(tenant_id):
    """合同完整性声明（tenants/<id>/client_requirements.json 的 contract 字段）。

    返回 {"complete": bool}（未声明 complete 视为不完整，只能『以已提供文件为限』）。
    """
    p = manifest_path(tenant_id)
    if not p.exists():
        return {"complete": False}
    data = json.loads(p.read_text(encoding="utf-8"))
    c = data.get("contract")
    if not isinstance(c, dict):
        return {"complete": False}
    out = {"complete": bool(c.get("complete", False))}
    if c.get("note"):
        out["note"] = c["note"]
    return out


def set_contract_completeness(tenant_id, complete, note=None):
    """声明该租户已提供合同是否完整（contract.complete）。"""
    validate_tenant_id(tenant_id, allow_platform=False)
    p = manifest_path(tenant_id)
    data = {"tenant_id": tenant_id, "requirements": []}
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        data.setdefault("requirements", [])
    data["contract"] = {"complete": bool(complete)}
    if note:
        data["contract"]["note"] = note
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data["contract"]


def mark_requirement(tenant_id, chunk_id, fields, unmark=False):
    """写入/更新 manifest；chunk 必须存在于该租户私有库。返回更新后的条目或 None（取消标记）。"""
    validate_tenant_id(tenant_id, allow_platform=False)
    if chunk_id not in _tenant_chunk_ids(tenant_id):
        raise ValueError("chunk %r not found in tenant %r library" % (chunk_id, tenant_id))
    p = manifest_path(tenant_id)
    data = {"tenant_id": tenant_id, "requirements": []}
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        data.setdefault("requirements", [])
    data["requirements"] = [r for r in data["requirements"] if r.get("chunk_id") != chunk_id]
    entry = None
    if not unmark:
        entry = {"chunk_id": chunk_id, "client_requirement": True}
        for k in REQ_FIELDS:
            if k in fields and fields[k] is not None:
                entry[k] = fields[k]
        data["requirements"].append(entry)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry

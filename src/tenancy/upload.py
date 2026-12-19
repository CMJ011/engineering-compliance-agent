# -*- coding: utf-8 -*-
"""本机私有资料上传：文本提取 → chunk → 写入当前私有租户 parsed JSONL。

约束：
- 只能写入私有租户（platform 拒绝）；tenant_id 必须合法且租户目录已存在；
- 提取文本写入 tenants/<id>/raw 与 parsed，不回流平台库；
- 默认上传内容为未标注参考资料（client_requirement=false）；只有显式 mark_requirement=True
  才写入 tenant manifest 标为明确要求；
- 不调用 LLM、不访问网络。
"""
import datetime
import hashlib
import io
import json
import os
import pathlib
import re

from src.tenancy.registry import PLATFORM, tenant_dir, validate_tenant_id
from src.tenancy.requirements import (manifest_path, set_contract_completeness)

ALLOWED_EXT = {".pdf", ".docx", ".txt", ".md"}
MAX_FILE_BYTES = 8 * 1024 * 1024
DOCUMENT_ROLES = ("contract", "requirement", "reference")
ROLE_SOURCE_TYPE = {
    "contract": "client_contract",
    "requirement": "client_upload",
    "reference": "client_upload",
}


def _decode_text(data):
    for enc in ("utf-8-sig", "gb18030", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data):
    try:
        import pdfplumber
    except Exception as exc:  # noqa: BLE001
        raise ValueError("当前环境缺少 PDF 解析组件 pdfplumber")
    pages = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                lines = []
                for raw in (page.extract_text() or "").splitlines():
                    line = re.sub(r"[ \t]+", " ", raw).strip()
                    if not line or re.fullmatch(r"\d{1,3}", line):
                        continue
                    lines.append(line)
                pages.append(lines)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("PDF 解析失败：%s" % exc)
    if not pages:
        return ""
    # 1) 去掉目录页（大量点引导线）
    def is_toc(lines):
        if not lines:
            return False
        dots = sum(1 for ln in lines if re.search(r"\.{5,}", ln))
        return dots >= max(2, len(lines) // 2)
    pages = [lines for lines in pages if not is_toc(lines)]
    # 2) 去掉跨页重复的页眉/页脚（项目名、采购编号等）
    freq = {}
    for lines in pages:
        for ln in set(lines):
            freq[ln] = freq.get(ln, 0) + 1
    threshold = max(3, int(len(pages) * 0.3))
    repeated = {ln for ln, n in freq.items() if n >= threshold and len(ln) <= 120}
    cleaned_pages = []
    for lines in pages:
        kept = [ln for ln in lines if ln not in repeated]
        if not kept:
            continue
        # PDF 折行直接拼接，中文更利于 2-gram 检索；英文/数字之间补空格
        buf = ""
        for ln in kept:
            if buf and buf[-1].isascii() and buf[-1].isalnum() and ln[0].isascii() and ln[0].isalnum():
                buf += " "
            buf += ln
        cleaned_pages.append(buf)
    return "\n".join(cleaned_pages)


def _extract_docx(data):
    try:
        from docx import Document
    except Exception:  # noqa: BLE001
        raise ValueError("当前环境缺少 DOCX 解析组件 python-docx")
    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValueError("DOCX 解析失败：%s" % exc)
    parts = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_text(filename, data):
    ext = pathlib.Path(filename).suffix.lower()
    if ext in (".txt", ".md"):
        return _decode_text(data)
    if ext == ".pdf":
        return _extract_pdf(data)
    if ext == ".docx":
        return _extract_docx(data)
    raise ValueError("仅支持 PDF / DOCX / TXT / MD 文件")


def _chunk_lines(lines, max_chars=900):
    buf, size = [], 0
    chunks = []
    for raw in lines:
        line = re.sub(r"[ \t]+", " ", str(raw)).strip()
        if not line:
            continue
        # 超长行按长度切开，避免单条 chunk 过大
        while len(line) > max_chars:
            head, line = line[:max_chars], line[max_chars:]
            if buf and size + len(head) > max_chars:
                chunks.append("\n".join(buf))
                buf, size = [], 0
            buf.append(head)
            chunks.append("\n".join(buf))
            buf, size = [], 0
        if buf and size + len(line) > max_chars:
            chunks.append("\n".join(buf))
            buf, size = [], 0
        buf.append(line)
        size += len(line)
    if buf:
        chunks.append("\n".join(buf))
    return [c.strip() for c in chunks if c.strip()]


def _safe_filename(filename):
    base = pathlib.Path(filename).name
    return re.sub(r"[^0-9A-Za-z._\-\u4e00-\u9fff]+", "_", base)[:120] or "upload"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _docs_path(tenant_id):
    return tenant_dir(tenant_id) / "documents.json"


def _load_docs(tenant_id):
    path = _docs_path(tenant_id)
    data = {"tenant_id": tenant_id, "documents": []}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("documents"), list):
                data = loaded
        except Exception:  # noqa: BLE001
            pass
    if not isinstance(data.get("documents"), list):
        data["documents"] = []
    data["tenant_id"] = tenant_id
    return data


def _save_docs(tenant_id, data):
    path = _docs_path(tenant_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _manifest_requirement_ids(tenant_id):
    mp = manifest_path(tenant_id)
    ids = set()
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        for r in data.get("requirements", []):
            cid = str(r.get("chunk_id") or "")
            if "#" in cid:
                ids.add(cid.split("#", 1)[0])
    except Exception:  # noqa: BLE001
        pass
    return ids


def _sync_registry(tenant_id):
    """把已存在的上传文件（旧版本无 documents.json）补进登记表。"""
    data = _load_docs(tenant_id)
    known = {str(d.get("doc_id")) for d in data["documents"] if d.get("doc_id")}
    base = tenant_dir(tenant_id)
    parsed_dir = base / "parsed"
    req_ids = _manifest_requirement_ids(tenant_id)
    changed = False
    if parsed_dir.exists():
        for f in sorted(parsed_dir.glob("upload-*.clauses.jsonl")):
            try:
                first = json.loads(f.read_text(encoding="utf-8").splitlines()[0])
            except Exception:  # noqa: BLE001
                continue
            doc_id = str(first.get("doc_id") or "")
            if not doc_id or not doc_id.startswith("UPLOAD-") or doc_id in known:
                continue
            role = "contract" if first.get("source_type") == "client_contract" else (
                "requirement" if doc_id in req_ids else "reference")
            chunks = sum(1 for line in f.read_text(encoding="utf-8").splitlines() if line.strip())
            stat = f.stat()
            data["documents"].append({
                "doc_id": doc_id,
                "filename": first.get("doc_title") or first.get("source_filename") or doc_id,
                "role": role,
                "chunks": chunks,
                "sha256": first.get("sha256", ""),
                "created_at": datetime.datetime.fromtimestamp(stat.st_ctime, datetime.timezone.utc).replace(microsecond=0).isoformat(),
                "updated_at": datetime.datetime.fromtimestamp(stat.st_mtime, datetime.timezone.utc).replace(microsecond=0).isoformat(),
            })
            known.add(doc_id)
            changed = True
    if changed:
        _save_docs(tenant_id, data)
    return data


def list_documents(tenant_id):
    validate_tenant_id(tenant_id, allow_platform=False)
    if not tenant_dir(tenant_id).is_dir():
        raise ValueError("项目不存在：%s" % tenant_id)
    data = _sync_registry(tenant_id)
    docs = sorted(data["documents"], key=lambda d: d.get("updated_at", ""), reverse=True)
    return docs


def get_document(tenant_id, doc_id):
    validate_tenant_id(tenant_id, allow_platform=False)
    docs = list_documents(tenant_id)
    rec = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if rec is None:
        return None
    out = dict(rec)
    out["preview"] = ""
    out["clauses"] = []
    f = tenant_dir(tenant_id) / "parsed" / (doc_id.lower() + ".clauses.jsonl")
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                c = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            out["clauses"].append({
                "chunk_id": c.get("chunk_id", ""),
                "clause_no": c.get("clause_no", ""),
                "text": c.get("text", ""),
            })
    if out["clauses"]:
        out["preview"] = str(out["clauses"][0].get("text") or "")[:240]
    return out


def _remove_manifest_requirements(tenant_id, doc_id):
    mp = manifest_path(tenant_id)
    if not mp.exists():
        return
    try:
        manifest = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    if isinstance(manifest.get("requirements"), list):
        manifest["requirements"] = [
            r for r in manifest["requirements"]
            if not str(r.get("chunk_id", "")).startswith(doc_id + "#")
        ]
    manifest["tenant_id"] = tenant_id
    manifest.setdefault("requirements", [])
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def _remove_doc_files(tenant_id, doc_id, remove_files=True):
    base = tenant_dir(tenant_id)
    parsed = base / "parsed" / (doc_id.lower() + ".clauses.jsonl")
    if parsed.exists():
        parsed.unlink()
    removed_raw = 0
    if remove_files:
        for raw in (base / "raw").glob(doc_id + ".*"):
            try:
                raw.unlink()
                removed_raw += 1
            except OSError:
                pass
    _remove_manifest_requirements(tenant_id, doc_id)
    return removed_raw


def _set_registry_entry(tenant_id, entry):
    data = _load_docs(tenant_id)
    data["documents"] = [d for d in data["documents"]
                         if d.get("doc_id") != entry["doc_id"]]
    data["documents"].append(entry)
    _save_docs(tenant_id, data)


def _remove_registry_entry(tenant_id, doc_id):
    data = _load_docs(tenant_id)
    data["documents"] = [d for d in data["documents"] if d.get("doc_id") != doc_id]
    _save_docs(tenant_id, data)
    return data


def delete_document(tenant_id, doc_id):
    validate_tenant_id(tenant_id, allow_platform=False)
    docs = list_documents(tenant_id)
    rec = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if rec is None:
        raise ValueError("文档不存在")
    _remove_doc_files(tenant_id, doc_id)
    data = _remove_registry_entry(tenant_id, doc_id)
    if rec.get("role") == "contract":
        remaining = [d for d in data["documents"] if d.get("role") == "contract"]
        if not remaining:
            try:
                set_contract_completeness(tenant_id, False)
            except Exception:  # noqa: BLE001
                pass
    return {"tenant_id": tenant_id, "doc_id": doc_id, "filename": rec.get("filename", ""),
            "deleted": True}


def delete_tenant_if_platform(*args, **kwargs):  # pragma: no cover - 保留占位避免误用
    raise ValueError("平台基准库禁止修改文档")


def update_document(tenant_id, doc_id, filename=None, document_role=None):
    validate_tenant_id(tenant_id, allow_platform=False)
    docs = list_documents(tenant_id)
    rec = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if rec is None:
        raise ValueError("文档不存在")
    if document_role is not None and document_role not in DOCUMENT_ROLES:
        raise ValueError("文件角色非法")
    new_role = document_role or rec.get("role") or "reference"
    new_name = rec.get("filename") or doc_id
    if filename is not None:
        candidate = pathlib.Path(str(filename).strip()).name
        if not candidate:
            raise ValueError("文件名不能为空")
        ext = pathlib.Path(candidate).suffix.lower()
        if ext not in ALLOWED_EXT:
            raise ValueError("仅支持 PDF / DOCX / TXT / MD 文件")
        new_name = candidate[:120]
    parsed = tenant_dir(tenant_id) / "parsed" / (doc_id.lower() + ".clauses.jsonl")
    records = []
    if parsed.exists():
        for line in parsed.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            r["doc_title"] = new_name
            r["source_filename"] = _safe_filename(new_name)
            r["source_type"] = ROLE_SOURCE_TYPE.get(new_role, "client_upload")
            if new_role == "contract":
                r["authority_level"] = "client_contract"
                r["binding_status"] = "client_binding"
            else:
                r["authority_level"] = "client_document"
                r["binding_status"] = "client_binding"
            records.append(r)
    if records:
        with parsed.open("w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # 明确要求标记跟随角色变化
    if new_role == "requirement":
        mp = manifest_path(tenant_id)
        manifest = {"tenant_id": tenant_id, "requirements": []}
        if mp.exists():
            try:
                manifest = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        manifest["requirements"] = [
            r for r in manifest.get("requirements", [])
            if not str(r.get("chunk_id", "")).startswith(doc_id + "#")
        ]
        today = datetime.date.today().isoformat()
        for r in records:
            manifest["requirements"].append({
                "chunk_id": r["chunk_id"], "client_requirement": True,
                "requirement_source": "upload", "requirement_id": doc_id,
                "issued_by": "%s（租户上传）" % tenant_id, "issued_at": today,
                "written": True, "contract_conflict": False, "tender_conflict": False,
            })
        manifest["tenant_id"] = tenant_id
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        _remove_manifest_requirements(tenant_id, doc_id)
    if new_role != "contract" and rec.get("role") == "contract":
        remaining = [d for d in docs if d.get("doc_id") != doc_id and d.get("role") == "contract"]
        if not remaining:
            try:
                set_contract_completeness(tenant_id, False)
            except Exception:  # noqa: BLE001
                pass
    updated = dict(rec)
    updated.update({"filename": new_name, "role": new_role, "updated_at": _now()})
    _set_registry_entry(tenant_id, updated)
    return updated


def replace_document(tenant_id, doc_id, filename, data, document_role=None):
    docs = list_documents(tenant_id)
    rec = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if rec is None:
        raise ValueError("文档不存在")
    role = document_role or rec.get("role") or "reference"
    result = ingest_upload(tenant_id, filename, data, document_role=role)
    _remove_doc_files(tenant_id, doc_id)
    data_docs = _remove_registry_entry(tenant_id, doc_id)
    if rec.get("role") == "contract" and role != "contract":
        remaining = [d for d in data_docs["documents"] if d.get("role") == "contract"]
        if not remaining:
            try:
                set_contract_completeness(tenant_id, False)
            except Exception:  # noqa: BLE001
                pass
    if rec.get("doc_id") == result.get("doc_id"):
        # 内容相同：上面的清理会删掉同 doc_id 文件；重新写入一次保证文件存在
        result = ingest_upload(tenant_id, filename, data, document_role=role)
    return result


def ingest_upload(tenant_id, filename, data, mark_requirement=False, document_role=None):
    validate_tenant_id(tenant_id, allow_platform=False)
    if tenant_id == PLATFORM:
        raise ValueError("不能上传到平台基准库；请选择私有资料域")
    base = tenant_dir(tenant_id)
    if not base.is_dir():
        raise ValueError("项目不存在：%s" % tenant_id)
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("缺少文件名")
    filename = pathlib.Path(filename).name
    ext = pathlib.Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError("仅支持 PDF / DOCX / TXT / MD 文件")
    if not data:
        raise ValueError("文件为空")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("文件过大（上限 8 MB）")
    if document_role is None:
        document_role = "requirement" if mark_requirement else "reference"
    if document_role not in DOCUMENT_ROLES:
        raise ValueError("文件角色非法")
    mark_requirement = document_role == "requirement"
    text = extract_text(filename, data)
    chunks = _chunk_lines(text.splitlines())
    if not chunks:
        raise ValueError("未能从文件提取到文字（扫描件 PDF 暂不支持 OCR）")

    sha = hashlib.sha256(data).hexdigest()
    doc_id = "UPLOAD-" + sha[:10].upper()
    today = datetime.date.today().isoformat()
    doc_title = filename
    parsed_dir = base / "parsed"
    raw_dir = base / "raw"
    parsed_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 同内容覆盖旧文件/旧 raw（清理不同扩展名残留）
    for raw in raw_dir.glob(doc_id + ".*"):
        try:
            raw.unlink()
        except OSError:
            pass

    source_type = ROLE_SOURCE_TYPE.get(document_role, "client_upload")
    authority = "client_contract" if document_role == "contract" else "client_document"
    chunk_ids = []
    records = []
    for i, chunk in enumerate(chunks, 1):
        cid = "%s#%03d" % (doc_id, i)
        chunk_ids.append(cid)
        records.append({
            "chunk_id": cid,
            "tenant_id": tenant_id,
            "source_type": source_type,
            "authority_level": authority,
            "binding_status": "client_binding",
            "status": "in_force",
            "verification_status": "unverified",
            "official_verified": False,
            "verification_scope": "uploaded_file_text_extracted",
            "jurisdiction": "project:%s" % tenant_id,
            "doc_id": doc_id,
            "doc_version": today,
            "doc_title": doc_title,
            "version": today,
            "clause_no": "P%03d" % i,
            "text": chunk,
            "client_requirement": False,
            "is_front_matter": False,
            "is_explanation": False,
            "requirement_key": None,
            "strictness": None,
            "source_filename": _safe_filename(filename),
            "sha256": sha,
            "contract_included": document_role == "contract",
        })

    # 原文件留存本租户 raw（私有目录；不回流平台）
    (raw_dir / ("%s%s" % (doc_id, ext))).write_bytes(data)
    out = parsed_dir / ("%s.clauses.jsonl" % doc_id.lower())
    with out.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 清理旧 manifest 中属于该文件的条目；显式标记时写入明确要求
    mp = manifest_path(tenant_id)
    manifest = {"tenant_id": tenant_id, "requirements": []}
    if mp.exists():
        try:
            manifest = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            manifest = {"tenant_id": tenant_id, "requirements": []}
    if isinstance(manifest.get("requirements"), list):
        manifest["requirements"] = [
            r for r in manifest["requirements"]
            if not str(r.get("chunk_id", "")).startswith(doc_id + "#")
        ]
    else:
        manifest["requirements"] = []
    if mark_requirement:
        for cid in chunk_ids:
            manifest["requirements"].append({
                "chunk_id": cid,
                "client_requirement": True,
                "requirement_source": "upload",
                "requirement_id": doc_id,
                "issued_by": "%s（租户上传）" % tenant_id,
                "issued_at": today,
                "written": True,
                "contract_conflict": False,
                "tender_conflict": False,
            })
    manifest["tenant_id"] = tenant_id
    manifest.setdefault("requirements", [])
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    now = _now()
    existing = _load_docs(tenant_id)
    old = next((d for d in existing["documents"] if d.get("doc_id") == doc_id), None)
    entry = {
        "doc_id": doc_id,
        "filename": filename,
        "role": document_role,
        "chunks": len(records),
        "sha256": sha,
        "created_at": (old or {}).get("created_at") or now,
        "updated_at": now,
    }
    _set_registry_entry(tenant_id, entry)

    return {
        "tenant_id": tenant_id,
        "filename": filename,
        "doc_id": doc_id,
        "chunks": len(records),
        "marked": bool(mark_requirement),
        "role": document_role,
        "sha256": sha,
    }

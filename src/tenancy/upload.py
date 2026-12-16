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
import pathlib
import re

from src.tenancy.registry import PLATFORM, tenant_dir, validate_tenant_id
from src.tenancy.requirements import manifest_path

ALLOWED_EXT = {".pdf", ".docx", ".txt", ".md"}
MAX_FILE_BYTES = 8 * 1024 * 1024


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


def ingest_upload(tenant_id, filename, data, mark_requirement=False):
    validate_tenant_id(tenant_id, allow_platform=False)
    if tenant_id == PLATFORM:
        raise ValueError("不能上传到平台基准库；请选择私有资料域")
    base = tenant_dir(tenant_id)
    if not base.is_dir():
        raise ValueError("资料域不存在：%s" % tenant_id)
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

    chunk_ids = []
    records = []
    for i, chunk in enumerate(chunks, 1):
        cid = "%s#%03d" % (doc_id, i)
        chunk_ids.append(cid)
        records.append({
            "chunk_id": cid,
            "tenant_id": tenant_id,
            "source_type": "client_upload",
            "authority_level": "client_document",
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
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "tenant_id": tenant_id,
        "filename": filename,
        "doc_id": doc_id,
        "chunks": len(records),
        "marked": bool(mark_requirement),
        "sha256": sha,
    }

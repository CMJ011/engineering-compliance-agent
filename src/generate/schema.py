# -*- coding: utf-8 -*-
"""S-2 结构化输出 schema + 引用三校验（存在性 / 集合内 / 支持性）。

不依赖外部 LLM：生成层先用确定性模板（原文直引），保证可复跑；
LLM 只会在下一步替换 `compose_answer` 的措辞部分。
"""
import hashlib
import json
import re

REQUIRED = ("trace_id", "intent", "gate", "answer", "clauses", "citations",
            "determinacy", "confidence")
GATES = ("answer", "clarify", "fallback", "conflict")


def validate_output(o):
    """schema 校验：返回错误列表（空 = 合法）。"""
    errs = []
    for k in REQUIRED:
        if k not in o:
            errs.append("missing_field:" + k)
    if o.get("gate") not in GATES:
        errs.append("bad_gate:" + str(o.get("gate")))
    if o.get("gate") == "answer":
        if not o.get("clauses"):
            errs.append("answer_without_clauses")
        if not o.get("citations"):
            errs.append("answer_without_citations")
    if o.get("gate") == "fallback":
        if o.get("clauses"):
            errs.append("fallback_with_clauses")
        if o.get("citations"):
            errs.append("fallback_with_citations")
    if o.get("gate") == "conflict":
        # 冲突门控红线：不得输出单一结论（clauses/citations 必须为空），必须列 options[]
        options = o.get("options") or []
        if not options:
            errs.append("conflict_without_options")
        if o.get("clauses"):
            errs.append("conflict_with_clauses")
        if o.get("citations"):
            errs.append("conflict_with_citations")
        for opt in options:
            for k in ("option_id", "ref", "doc_id", "clause_no", "text", "admissible"):
                if k not in opt:
                    errs.append("option_missing:" + k)
            if opt.get("admissible") is False and not opt.get("admissible_reason"):
                errs.append("option_inadmissible_without_reason")
    for c in o.get("clauses", []):
        for k in ("clause_no", "doc", "text", "chunk_id"):
            if k not in c:
                errs.append("clause_missing:" + k)
    return errs


def verify_citations(o, retrieved_cids, corpus):
    """引用三校验。

    1. 存在性：citation 必须存在于语料
    2. 集合内：citation 必须在本轮召回集合里（不是"库里有就行"）
    3. 支持性：clauses[].text 必须是 cited 条文原文（此处为原文直引，做子串校验）

    返回 [(code, detail), ...]
    """
    errs = []
    for cid in o.get("citations", []):
        if cid not in corpus:
            errs.append(("cite_not_exist", cid))
        elif cid not in retrieved_cids:
            errs.append(("cite_oob", cid))
    for c in o.get("clauses", []):
        cid = c.get("chunk_id")
        if cid and cid in corpus:
            src = corpus[cid]["text"]
            cited = c.get("text", "")
            if not cited or (cited not in src and src not in cited):
                errs.append(("unsupported", cid))
    return errs


def trace_id(query, gate):
    return hashlib.md5((query + "|" + gate).encode("utf-8")).hexdigest()[:10]


NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def _nums(s):
    return set(NUM_RE.findall(s or ""))


def check_value_fabricated(out, corpus_by_cid, tables_text="", query=""):
    """数值一致（红线）：答案里的每个数字必须来自引用条文 / 已核对表格 / 元数据标识。

    - 声称的数字若不在引用条文原文（也不是条文号/标准号/版本号）→ 视为编造
    - tables_text：已核对表格的数值串（table_status=rebuilt_verified）
    返回 [编造的数字, ...]
    """
    allowed = set()
    for c in out.get("clauses", []):
        src = corpus_by_cid.get(c.get("chunk_id", ""), {})
        allowed |= _nums(c.get("clause_no"))
        allowed |= _nums(c.get("doc"))
        allowed |= _nums(c.get("text"))
        allowed |= _nums(src.get("doc_id", ""))
        allowed |= _nums(src.get("doc_version", ""))
        allowed |= _nums(c.get("doc_title", ""))
        allowed |= _nums(src.get("effective_from", ""))
        allowed |= _nums(src.get("effective_to", ""))
        allowed |= _nums(json.dumps(src.get("mandatory_history", {}), ensure_ascii=False))
    allowed |= _nums(tables_text)
    allowed |= _nums(query)      # 复述用户输入的数字不算编造

    ans = out.get("answer", "")
    # 去掉标准号 / 版本号 / 条号这类标识后再查数字
    for c in out.get("clauses", []):
        ans = ans.replace(c.get("clause_no", ""), " ")
        ans = ans.replace(c.get("doc", ""), " ")
    ans = re.sub(r"GB\s*/?\s*T?\s*\d+(?:\s*-\s*\d+)?", " ", ans)
    ans = re.sub(r"第\s*[\d.]+\s*条", " ", ans)

    bad = []
    for m in NUM_RE.finditer(ans):
        if m.group(0) not in allowed:
            bad.append(m.group(0))
    return bad


__all__ = ["validate_output", "verify_citations", "check_value_fabricated",
           "trace_id", "REQUIRED", "GATES"]

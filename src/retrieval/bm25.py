# -*- coding: utf-8 -*-
"""字符 2-gram BM25（k1=1.5, b=0.75），支持检索前元数据过滤。

设计要点
- 中文按 2-gram 切（条文文本短、术语精确，2-gram 比整词切分稳）
- 英文/数字按词切
- 只在「非条文说明、非 front_matter」的 chunk 上建索引
- 过滤在打分前做（先筛，再算），不是打分后过滤
"""
import json
import math
import pathlib
import re

from src.tenancy.registry import PLATFORM, tenant_dir, validate_tenant_id
from src.tenancy.requirements import apply_manifest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLAUSE_FILES = [
    ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl",
    ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl",
    ROOT / "data" / "parsed" / "GF-2017-0201.clauses.jsonl",
]

CJK = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text):
    text = text.lower()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text)
    out = []
    for w in text.split():
        if CJK.search(w):
            if len(w) == 1:
                out.append(w)
            else:
                out.extend(w[i:i + 2] for i in range(len(w) - 1))
        else:
            out.append(w)
    return out


def _normalize(c, tenant_id):
    """补 source_type / 强制 tenant_id 校验（V2 Phase 1）。"""
    if "source_type" not in c:
        c["source_type"] = "contract_template" if c.get("doc_id") == "GF2017" else "standard"
    tid = c.get("tenant_id")
    if tid is None:
        c["tenant_id"] = tenant_id
    elif tid != tenant_id:
        raise ValueError("tenant mismatch: chunk %s has tenant_id=%r, expected %r"
                         % (c.get("chunk_id"), tid, tenant_id))
    st = str(c.get("source_type", ""))
    if tenant_id == PLATFORM:
        if st.startswith("client_"):
            raise ValueError("platform chunk must not be client_*: %s" % c.get("chunk_id"))
    else:
        if not st.startswith("client_"):
            raise ValueError("private chunk must be client_*: %s" % c.get("chunk_id"))
    return c


def _read_jsonl(files, tenant_id):
    docs = []
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            docs.append(_normalize(json.loads(line), tenant_id))
    return docs


def _tenant_files(tenant_id):
    base = tenant_dir(tenant_id) / "parsed"
    if not base.exists():
        return []
    return sorted(base.glob("*.clauses.jsonl"))


def load_support_corpus(tenant_id):
    """该租户可见的全部 chunk（含 front_matter 公告），用于「支持性引用」与校验，不进 BM25。

    tenant_id 必填：platform 读平台库；其它读 tenants/<id>/parsed（强制过滤，不存在「全量加载」）。
    """
    validate_tenant_id(tenant_id, allow_platform=True)
    files = list(CLAUSE_FILES) if tenant_id == PLATFORM else _tenant_files(tenant_id)
    docs = _read_jsonl(files, tenant_id)
    if tenant_id != PLATFORM:
        apply_manifest(docs, tenant_id)
    return [c for c in docs if not c.get("is_explanation")]


def load_corpus(tenant_id):
    """该租户可检索的正文 chunk（排除条文说明、front_matter）；tenant_id 必填。"""
    validate_tenant_id(tenant_id, allow_platform=True)
    files = list(CLAUSE_FILES) if tenant_id == PLATFORM else _tenant_files(tenant_id)
    docs = _read_jsonl(files, tenant_id)
    if tenant_id != PLATFORM:
        apply_manifest(docs, tenant_id)
    return [c for c in docs if not (c.get("is_explanation") or c.get("is_front_matter"))]


class BM25Index:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.toks = [tokenize(d["text"]) for d in docs]
        self.dl = [len(t) for t in self.toks]
        self.avgdl = sum(self.dl) / max(1, len(self.dl))
        self.tf = []
        self.df = {}
        for toks in self.toks:
            f = {}
            for t in toks:
                f[t] = f.get(t, 0) + 1
            self.tf.append(f)
            for t in f:
                self.df[t] = self.df.get(t, 0) + 1
        self.N = len(docs)

    def idf(self, t):
        df = self.df.get(t, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def score(self, i, q_toks):
        s = 0.0
        f = self.tf[i]
        dl = self.dl[i]
        for t in q_toks:
            if t not in f:
                continue
            tf = f[t]
            s += self.idf(t) * (tf * (self.k1 + 1)) / (
                tf + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def search(self, query, top_k=8, predicate=None):
        q = tokenize(query)
        scored = []
        for i, d in enumerate(self.docs):
            if predicate is not None and not predicate(d):
                continue
            sc = self.score(i, q)
            if sc > 0:
                scored.append((sc, d))
        scored.sort(key=lambda x: -x[0])
        return scored[:top_k]

    def dual_search(self, query, top_k=8):
        """双路检索：① 现行强制规范（authority_level 过滤）② 目标文档旧强条（mandatory_history 元数据）。

        为什么不用单路：5.0.8/6.0.6 正文不含"强制"二字，单路 BM25 搜不到；
        但只按 authority_level 硬过滤又会把 GB50300 的历史条文过滤掉。
        """
        cur = self.search(
            query, top_k=top_k,
            predicate=lambda d: d.get("authority_level") == "mandatory_engineering_code")
        hist = [(0.0, d) for d in self.docs if d.get("mandatory_history")]
        out, seen = [], set()
        for sc, d in cur[:max(0, top_k - len(hist))] + hist:
            if d["chunk_id"] in seen:
                continue
            seen.add(d["chunk_id"])
            out.append((sc, d))
        return out[:top_k]


def parse_hint(case):
    """retrieval_hint: 'meta:authority_level=mandatory_engineering_code' -> predicate"""
    hint = case.get("retrieval_hint")
    if not hint:
        return None
    if hint.startswith("meta:"):
        kv = hint[len("meta:"):]
        if "=" in kv:
            k, v = kv.split("=", 1)
            return lambda d, k=k, v=v: d.get(k) == v
    return None

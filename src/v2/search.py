# -*- coding: utf-8 -*-
"""V2 P2/P2.6：两库同时检索（平台基准库 + 当前租户私有库）——不设「私有库优先」。

- 平台库：load_corpus("platform")（平台库不得出现 client_*，加载器已强制）
- 私有库：仅当前 tenant_id（load_corpus(tenant_id) 强制过滤）
- P2.6：**domain（standard / contract）过滤下推到检索内部**（BM25 predicate），
  自始至终只对目标域排序取 top_k，避免 top_k 名额被另一域占满导致漏召回。
- 返回 {tenant_id, query, domain, platform_hits, tenant_hits, trace}；hits 为 [(score, doc), ...]
"""
import pathlib
import sys

from functools import lru_cache

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))  # 兼容直接执行

from src.retrieval.bm25 import BM25Index, load_corpus  # noqa: E402
from src.tenancy.registry import PLATFORM, validate_tenant_id  # noqa: E402

CONTRACT_TYPES = ("contract_template", "client_contract")
DOMAINS = (None, "standard", "contract")


def _domain_pred(domain):
    if domain == "contract":
        return lambda d: d.get("source_type") in CONTRACT_TYPES
    if domain == "standard":
        return lambda d: d.get("source_type") not in CONTRACT_TYPES
    return None


@lru_cache(maxsize=16)
def _index_for(tenant_id):
    docs = load_corpus(tenant_id)
    if not docs:
        return None
    return BM25Index(docs)


def clear_cache():
    _index_for.cache_clear()


def _guard(hits, expected_tenant):
    for _, d in hits:
        if d.get("tenant_id") != expected_tenant:
            raise ValueError("library isolation violated: chunk %s tenant_id=%r expected=%r"
                             % (d.get("chunk_id"), d.get("tenant_id"), expected_tenant))
        if expected_tenant == PLATFORM and str(d.get("source_type", "")).startswith("client_"):
            raise ValueError("platform library leaked client_* chunk: %s" % d.get("chunk_id"))


def search_libraries(tenant_id, query, top_k=8, domain=None):
    validate_tenant_id(tenant_id, allow_platform=True)
    if domain not in DOMAINS:
        raise ValueError("invalid domain: %r (allowed: standard|contract|None)" % (domain,))
    pred = _domain_pred(domain)
    trace = []
    p_idx = _index_for(PLATFORM)
    platform_hits = p_idx.search(query, top_k=top_k, predicate=pred) if p_idx else []
    _guard(platform_hits, PLATFORM)
    trace.append({"step": "platform_search", "hits": len(platform_hits), "domain": domain})

    if tenant_id == PLATFORM:
        tenant_hits = []
        trace.append({"step": "tenant_search", "skipped": "platform"})
    else:
        t_idx = _index_for(tenant_id)
        tenant_hits = t_idx.search(query, top_k=top_k, predicate=pred) if t_idx else []
        _guard(tenant_hits, tenant_id)
        trace.append({"step": "tenant_search", "hits": len(tenant_hits), "domain": domain})

    return {
        "tenant_id": tenant_id,
        "query": query,
        "domain": domain,
        "platform_hits": platform_hits,
        "tenant_hits": tenant_hits,
        "trace": trace,
    }

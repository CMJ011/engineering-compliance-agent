# -*- coding: utf-8 -*-
"""V2 P2：两库同时检索（平台基准库 + 当前租户私有库）——不设「私有库优先」。

- 平台库：load_corpus("platform")（平台库不得出现 client_*，加载器已强制）
- 私有库：仅当前 tenant_id（load_corpus(tenant_id) 强制过滤）
- 返回 {tenant_id, query, platform_hits, tenant_hits, trace}；hits 为 [(score, doc), ...]
"""
import pathlib
import sys

from functools import lru_cache

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))  # 兼容直接执行

from src.retrieval.bm25 import BM25Index, load_corpus  # noqa: E402
from src.tenancy.registry import PLATFORM, validate_tenant_id  # noqa: E402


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


def search_libraries(tenant_id, query, top_k=8):
    validate_tenant_id(tenant_id, allow_platform=True)
    trace = []
    p_idx = _index_for(PLATFORM)
    platform_hits = p_idx.search(query, top_k=top_k) if p_idx else []
    _guard(platform_hits, PLATFORM)
    trace.append({"step": "platform_search", "hits": len(platform_hits)})

    if tenant_id == PLATFORM:
        tenant_hits = []
        trace.append({"step": "tenant_search", "skipped": "platform"})
    else:
        t_idx = _index_for(tenant_id)
        tenant_hits = t_idx.search(query, top_k=top_k) if t_idx else []
        _guard(tenant_hits, tenant_id)
        trace.append({"step": "tenant_search", "hits": len(tenant_hits)})

    return {
        "tenant_id": tenant_id,
        "query": query,
        "platform_hits": platform_hits,
        "tenant_hits": tenant_hits,
        "trace": trace,
    }

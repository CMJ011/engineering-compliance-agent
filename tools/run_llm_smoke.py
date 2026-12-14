# -*- coding: utf-8 -*-
"""LLM live 冒烟（B-17）：默认不联网；加 --use-llm 或设置 USE_LLM=true 才真正请求。

用法：
    python tools/run_llm_smoke.py                       # 只看配置状态（不联网）
    python tools/run_llm_smoke.py --use-llm             # 真实调用（读取 .env / 环境变量）
    python tools/run_llm_smoke.py --use-llm --query "..." --timeout 90

配置（系统环境变量或仓库根目录 .env）：
    LLM_BASE_URL / LLM_API_KEY / LLM_MODEL / USE_LLM
本地 Ollama 示例：LLM_BASE_URL=http://localhost:11434/v1  LLM_MODEL=qwen2.5:7b  （可无 key）
密钥只显示 set/unset，不打印明文。
"""
import argparse
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.llm_client import LLMClient, is_local_url  # noqa: E402
from src.generate.pipeline import Pipeline  # noqa: E402

DEFAULT_QUERY = "检验批质量验收合格应符合哪些规定"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--use-llm", action="store_true", help="显式开启（等价于 USE_LLM=true）")
    ap.add_argument("--query", default=DEFAULT_QUERY)
    ap.add_argument("--timeout", type=int, default=60)
    a = ap.parse_args()

    client = LLMClient(timeout=a.timeout)      # 会读取 .env（不覆盖已有环境变量）
    enabled = a.use_llm or os.environ.get("USE_LLM", "").strip().lower() in (
        "1", "true", "yes", "on")
    print("LLM: base_url=%s model=%s api_key=%s local=%s configured=%s enabled=%s" % (
        client.base_url or "(unset)", client.model or "(unset)",
        "set" if client.api_key else "unset",
        is_local_url(client.base_url), client.configured, enabled))
    if not enabled:
        print("未启用（默认模板基线，不联网）：加 --use-llm 或设置 USE_LLM=true")
        return 0
    if not client.configured:
        print("配置不完整：需要 LLM_BASE_URL + LLM_MODEL；远程服务还需 LLM_API_KEY（本地 Ollama 可无 key）")
        return 2

    p = Pipeline(llm=client, use_llm=True)
    out, se, ce = p.check(a.query)
    print("query:", a.query)
    print("gate=%s llm_used=%s fallback=%s schema_errors=%s check_errors=%s model=%s" % (
        out["gate"], out["llm_used"], out["llm_fallback"], se, ce, out.get("llm_model", "-")))
    print("citations:", out["citations"])
    print("answer:", out["answer"][:600])
    return 0 if (out["llm_used"] and not se and not ce) else 1


if __name__ == "__main__":
    sys.exit(main())

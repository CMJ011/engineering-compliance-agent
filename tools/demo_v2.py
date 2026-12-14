# -*- coding: utf-8 -*-
"""V2 冻结后的演示脚本（只做演示准备；不改动任何规则/优先级/引用校验逻辑）。

演示租户：demo-acme（全 synthetic，数据在 tenants/demo-acme，.gitignore 不入 Git）
覆盖：两库检索 / 甲方要求优先 / 只验收一般项目拒绝 / 合同状态四态 /
      冲突并列 + 客户选择 --resolve（JSONL 决策日志）/ 隐私默认阻止外部 LLM。

用法：
  python tools/demo_v2.py                # 重建 demo-acme 并跑完整演示
  python tools/demo_v2.py --keep         # 同上（默认保留 demo-acme 供后续演示）
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generate.pipeline import Pipeline  # noqa: E402
from src.generate.redact import redact_text  # noqa: E402
from src.tenancy.registry import create_tenant, delete_tenant, tenant_paths  # noqa: E402
from src.tenancy.requirements import (mark_requirement,  # noqa: E402
                                      set_contract_completeness)
from src.v2.search import clear_cache, search_libraries  # noqa: E402

T = "demo-acme"
COND = "检验批容量 91~150 的最小抽样数量"
OBL_COND = "检验批验收严格度（主控项目全部合格为最严基准）"


def _base(tid, source_type, authority, binding, doc_id, doc_title, clause_no, text,
          jurisdiction):
    return {
        "chunk_id": doc_id + "#" + clause_no, "tenant_id": tid, "source_type": source_type,
        "authority_level": authority, "binding_status": binding, "status": "in_force",
        "verification_status": "verified", "jurisdiction": jurisdiction,
        "doc_id": doc_id, "doc_version": "2026", "doc_title": doc_title, "version": "2026",
        "clause_no": clause_no, "text": text, "client_requirement": False,
        "is_front_matter": False,
    }


def chunks():
    q42 = _base(T, "client_standard", "enterprise_standard", "recommended",
                "Q/ACME-001", "企业标准（synthetic）", "4.2",
                "检验批容量 91~150 时，最小抽样数量按企业标准 10 件执行。",
                "enterprise:" + T)
    q42.update({
        "requirement_key": "inspection_batch_min_sample",
        "strictness": {"direction": "min", "value": 10, "unit": "件",
                       "condition": COND, "source": "manual"},
    })
    cr50 = _base(T, "client_instruction", "client_document", "client_binding",
                 "CR-DEMO-02", "甲方现场指示（synthetic）", "5.0",
                 "检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。",
                 "project:" + T)
    cr50.update({"requirement_key": "inspection_batch_acceptance", "strictness": None})
    c152 = _base(T, "client_contract", "client_document", "client_binding",
                 "DEMO-HT-2026", "施工合同专用条款（synthetic）", "15.2",
                 "缺陷责任期最长不超过 24 个月。", "project:" + T)
    c152.update({
        "requirement_key": "defect_liability_period",
        "strictness": {"direction": "max", "value": 24, "unit": "月",
                       "condition": "缺陷责任期上限", "source": "manual"},
    })
    c91 = _base(T, "client_contract", "client_document", "client_binding",
                "DEMO-HT-2026", "施工合同专用条款（synthetic）", "9.1",
                "检验批容量 91~150 时，最小抽样数量按 12 件执行。", "project:" + T)
    c91.update({
        "requirement_key": "inspection_batch_min_sample",
        "strictness": {"direction": "min", "value": 12, "unit": "件",
                       "condition": COND, "source": "manual"},
    })
    return {"q42": q42, "cr50": cr50, "c152": c152, "c91": c91}


def _write(paths, items):
    (paths["parsed"] / "demo.clauses.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n", encoding="utf-8")
    clear_cache()


def _run(argv, env=None):
    print("$ " + " ".join(argv))
    r = subprocess.run(argv, capture_output=True, text=True, cwd=str(ROOT), env=env)
    if r.returncode != 0:
        print("STDERR:", r.stderr)
        raise SystemExit("command failed: %s" % argv)
    return r.stdout


def _rc_cli(*args, env=None):
    out = _run([sys.executable, str(ROOT / "tools/run_requirement_check.py"), *args], env=env)
    return json.loads(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", default=True)
    ap.parse_args()
    try:
        delete_tenant(T)
    except Exception:  # noqa: BLE001
        pass
    paths = create_tenant(T)
    C = chunks()

    print("=" * 78)
    print("STEP 1  两库检索（search_libraries：平台库 + demo-acme 私有库同时检索）")
    _write(paths, [C["q42"], C["cr50"]])
    r = search_libraries(T, "检验批容量 91~150 的最小抽样数量", top_k=5, domain="standard")
    print("platform_hits:", [(round(s, 1), d["chunk_id"]) for s, d in r["platform_hits"]])
    print("tenant_hits  :", [(round(s, 1), d["chunk_id"]) for s, d in r["tenant_hits"]])
    assert r["platform_hits"] and r["tenant_hits"]

    print("\n" + "=" * 78)
    print("STEP 2  合同状态 not_provided（未上传合同；GF 示范文本仅参考，不算用户合同）")
    d = _rc_cli("--tenant", T, "--text", "缺陷责任期不超过 18 个月，能否执行？")
    print("executable:", d["executable"], "| reason:", d["reason"])
    print("has_contract:", d["has_contract"], "| contract_status:", d["contract_status"])
    print("contract_note:", d["contract_note"])
    print("related roles:", [(e["ref"], e["role"]) for e in d["related_standards"]])
    assert d["contract_status"] == "not_provided"
    assert "未提供合同" in d["contract_note"] and "合同未约定" not in d["contract_note"]

    print("\n" + "=" * 78)
    print("STEP 3  合同状态 provided_incomplete（上传合同但未声明完整 → 以已提供文件为限）")
    _write(paths, [C["q42"], C["cr50"], C["c152"]])
    d = _rc_cli("--tenant", T, "--text", "缺陷责任期不超过 18 个月，能否执行？")
    print("contract_status:", d["contract_status"])
    print("contract_note:", redact_text(d["contract_note"]))
    print("reminders:", [(x.get("code") or x.get("relation")) for x in d["reminders"]])
    assert d["contract_status"] == "provided_incomplete"
    assert "以已提供文件为限" in d["contract_note"]

    print("\n" + "=" * 78)
    print("STEP 4  合同状态 provided_no_match（已声明完整；合同中没有该事项条款）")
    set_contract_completeness(T, True, note="演示：已提供全部合同文件")
    clear_cache()
    d = _rc_cli("--tenant", T, "--text",
                "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
    print("executable:", d["executable"], "| reason:", d["reason"])
    print("contract_status:", d["contract_status"])
    print("contract_note:", d["contract_note"])
    assert d["contract_status"] == "provided_no_match"
    assert "在已提供合同文件中未找到该事项" in d["contract_note"]

    print("\n" + "=" * 78)
    print("STEP 5  合同状态 provided_match（合同有对应条款 → 引具体文件/条款）")
    _write(paths, [C["q42"], C["cr50"], C["c152"], C["c91"]])
    d = _rc_cli("--tenant", T, "--text",
                "检验批容量 91~150 的最小抽样数量不低于 10 件，能否执行？")
    print("contract_status:", d["contract_status"])
    print("contract_note:", d["contract_note"])
    print("reminders:", [(x.get("code") or x.get("relation")) for x in d["reminders"]])
    assert d["contract_status"] == "provided_match"
    assert "DEMO-HT-2026" in d["contract_note"] and "9.1" in d["contract_note"]

    print("\n" + "=" * 78)
    print("STEP 6  甲方明确要求优先（manifest 标记 client_requirement；未标记仍 advisory）")
    mark_requirement(T, "Q/ACME-001#4.2", {
        "requirement_source": "client_instruction", "requirement_id": "CR-DEMO-01",
        "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
    clear_cache()
    out = json.loads(_run([sys.executable, str(ROOT / "tools/run_v2_query.py"),
                           "--tenant", T, "--query",
                           "检验批容量 91~150 的最小抽样数量按哪个要求执行"]))
    print("gate:", out["gate"], "| client_requirement_applied:",
          out["client_requirement_applied"])
    print("citations:", out["citations"])
    print("answer:", out["answer"][:220])
    print("standard_reminders:", [(x["ref"], x["relation"]) for x in out["standard_reminders"]])
    assert out["gate"] == "answer" and out["client_requirement_applied"]
    assert "Q/ACME-001#4.2" in out["citations"]

    print("\n" + "=" * 78)
    print("STEP 7  定性强制要求：只验收一般项目 → 不可执行（引 GB55032 4.2.2）")
    d = _rc_cli("--tenant", T, "--text", "甲方要求只验收一般项目可以吗")
    print("executable:", d["executable"], "| reason:", d["reason"])
    print("citations:", d["citations"], "| contract_status:", d["contract_status"])
    print("contract_note:", d["contract_note"])
    print("answer:", d["answer"][:200])
    assert d["executable"] is False and d["reason"] == "below_mandatory_floor"
    assert d["citations"] == ["GB55032-2022#4.2.2"]

    print("\n" + "=" * 78)
    print("STEP 8  冲突并列 gate=conflict + options + 客户选择 --resolve（JSONL 决策日志）")
    mark_requirement(T, "CR-DEMO-02#5.0", {
        "requirement_source": "client_instruction", "requirement_id": "CR-DEMO-02",
        "issued_by": "甲方代表", "issued_at": "2026-12-01", "written": True})
    clear_cache()
    conflict_q = "检验批质量应按主控项目和一般项目验收，甲方另有要求怎么执行"
    out = json.loads(_run([sys.executable, str(ROOT / "tools/run_v2_query.py"),
                           "--tenant", T, "--query", conflict_q]))
    print("gate:", out["gate"], "| gate_hint:", out["gate_hint"],
          "| decision_id:", out["decision_id"])
    print("options:", [(o["option_id"], o["ref"], o["admissible"], o["admissible_reason"])
                       for o in out["options"]])
    print("clauses/citations:", out.get("clauses", []), out["citations"])
    print("answer:", out["answer"])
    assert out["gate"] == "conflict" and out.get("clauses", []) == [] and out["citations"] == []
    assert any(not o["admissible"] and o["admissible_reason"] ==
               "unverifiable_against_mandatory_floor" for o in out["options"])
    did = out["decision_id"]
    good = [o for o in out["options"] if o["admissible"]][0]
    resolved = json.loads(_run([sys.executable, str(ROOT / "tools/run_v2_choose.py"),
                                "--tenant", T, "--decision", did, "--option",
                                good["option_id"], "--by", "张工", "--reason",
                                "按强制规范执行", "--resolve"]))
    print("resolved gate:", resolved["gate"], "| chosen:", resolved["chosen_option_id"],
          "| citations:", resolved["citations"], "| llm_used:", resolved["llm_used"])
    print("resolved answer:", resolved["answer"][:200])
    assert resolved["gate"] == "answer" and resolved["llm_used"] is False
    assert resolved["citations"] == [good["ref"]]
    again = json.loads(_run([sys.executable, str(ROOT / "tools/run_v2_query.py"),
                             "--tenant", T, "--query", conflict_q]))
    print("previous_choice:", {k: again["previous_choice"][k] for k in
                               ("decision_id", "chosen_option_id", "chosen_by", "resolved")})
    print("previous answer?", bool(again["previous_choice"].get("answer")))
    files = list((ROOT / "data" / "runtime" / "decisions" / T).glob("*.jsonl"))
    print("decision log:", files[0].relative_to(ROOT) if files else None,
          "| lines:", len(files[0].read_text(encoding="utf-8").splitlines()) if files else 0)

    print("\n" + "=" * 78)
    print("STEP 9  隐私默认阻止（--tenant + --use-llm + 外部假 URL，开关未开）")
    env = dict(os.environ)
    env.update({
        "LLM_BASE_URL": "https://api.example.invalid/v1",
        "LLM_API_KEY": "sk-demo-synthetic-000000",
        "LLM_MODEL": "demo-model",
        "USE_LLM": "true",
        "ALLOW_EXTERNAL_LLM_FOR_PRIVATE": "false",
    })
    raw = _run([sys.executable, str(ROOT / "tools/run_requirement_check.py"),
                "--tenant", T, "--use-llm", "--text",
                "本项目检验批容量 91~150 的最小抽样数量按 10 件控制，能否执行？"], env=env)
    d = json.loads(raw)
    print("executable:", d["executable"], "| reason:", d["reason"])
    print("extraction:", d["extraction"])
    print("validation_errors:", d["validation_errors"])
    assert d["extraction"]["llm_used"] is False
    assert d["extraction"]["fallback"] == "privacy_blocked_external_llm"
    assert "sk-demo-synthetic-000000" not in raw and "Authorization" not in raw
    print("\nDEMO OK — 演示租户保留：tenants/%s（.gitignore，不进 Git）" % T)


if __name__ == "__main__":
    main()

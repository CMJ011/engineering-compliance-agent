# -*- coding: utf-8 -*-
"""V2 Phase 1：为平台语料回填 schema v2 字段（幂等）。

新增/补齐：tenant_id, version, mandatory, contract_included, verification_status,
binding_status, issuer, scope, jurisdiction, requirement_key, strictness,
duplicate_of, duplicate_status。
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARSED = ROOT / "data" / "parsed"
FILES = ["GB50300-2013.clauses.jsonl", "GB55032-2022.clauses.jsonl", "GF-2017-0201.clauses.jsonl"]

# B-24：已用 SAMR 官方 DOCX 核对通过的条款（13 条）
SAMR_VERIFIED = {
    "GF-2017-0201#通用#1.5", "GF-2017-0201#通用#15.2.1", "GF-2017-0201#通用#15.2.2",
    "GF-2017-0201#通用#15.3.1", "GF-2017-0201#通用#1.1.1.1",
    "GF-2017-0201#专用#1.5", "GF-2017-0201#专用#15.2",
    "GF-2017-0201#通用#12.2.1", "GF-2017-0201#通用#14.1", "GF-2017-0201#通用#13.2.1",
    "GF-2017-0201#通用#7.3.2", "GF-2017-0201#通用#6.1.2", "GF-2017-0201#通用#15.4.1",
}

DOC_DEFAULTS = {
    "GB50300": {"issuer": "住房和城乡建设部", "scope": "全国·建筑工程施工质量验收",
                "binding_status": "recommended", "verification_status": "verified"},
    "GB55032": {"issuer": "住房和城乡建设部", "scope": "全国·建筑与市政工程施工质量控制",
                "binding_status": "mandatory", "verification_status": "unverified"},
    "GF2017": {"issuer": "住房和城乡建设部、国家工商行政管理总局",
               "scope": "全国·房屋建筑工程、土木工程、线路管道和设备安装工程、装修工程",
               "binding_status": "template", "verification_status": "unverified"},
}

# 人工标注（P2.5）：requirement_key + 结构化 strictness；未标注保持 null（→ conflict）
ANN_FILE = ROOT / "data" / "annotations" / "requirements_v0.json"
ANNOTATIONS = {}
if ANN_FILE.exists():
    for _item in json.loads(ANN_FILE.read_text(encoding="utf-8")).get("annotations", []):
        ANNOTATIONS[_item["chunk_id"]] = _item

# 结构化定性义务（P2.8）：required_components（不依赖数值的强制组件要求）
OBS_FILE = ROOT / "data" / "annotations" / "obligations_v0.json"
OBLIGATIONS = {}
if OBS_FILE.exists():
    for _item in json.loads(OBS_FILE.read_text(encoding="utf-8")).get("obligations", []):
        OBLIGATIONS[_item["chunk_id"]] = _item


def backfill(c):
    cid = c["chunk_id"]
    doc = c.get("doc_id", "")
    d = DOC_DEFAULTS.get(doc, {})
    c.setdefault("tenant_id", "platform")
    # 2) source_type 持久化：GB 标准 = standard；GF 示范文本 = contract_template
    c.setdefault("source_type", "contract_template" if doc == "GF2017" else "standard")
    c.setdefault("version", c.get("doc_version"))
    c.setdefault("jurisdiction", "CN")
    c.setdefault("issuer", d.get("issuer", ""))
    c.setdefault("scope", d.get("scope", ""))
    c.setdefault("binding_status", d.get("binding_status", "recommended"))
    # mandatory：GB 55032 的 mandatory 条文为 True；历史强条（已废止）现在为 False
    c.setdefault("mandatory", bool(c.get("clause_type") == "mandatory"))
    c.setdefault("contract_included", False)
    ver = d.get("verification_status", "unverified")
    if doc == "GF2017" and cid in SAMR_VERIFIED:
        ver = "verified"
    c.setdefault("verification_status", ver)
    # 文本核验语义（2026-12-14 修订）：verification_status 只表示文本核验工作流状态，
    # 与“来源权威性 / 可采性”分离；official_verified 表示是否与官方发布版比对过。
    if doc == "GB50300":
        c.setdefault("official_verified", False)          # 未逐条对照官方发布版面
        c.setdefault("verification_scope", "official_pdf_ocr_fixed_self_check")
    elif doc == "GB55032":
        c.setdefault("official_verified", False)
        c.setdefault("verification_scope", "third_party_html_jianbiaoku")
    elif doc == "GF2017":
        if cid in SAMR_VERIFIED:
            c.setdefault("official_verified", True)
            c.setdefault("verification_scope", "samr_official_sample_check")
        else:
            c.setdefault("official_verified", False)
            c.setdefault("verification_scope", "none")
    else:
        c.setdefault("official_verified", False)
        c.setdefault("verification_scope", "none")
    # V2 Phase 1 新增字段（回填默认值；未标注 → None，不做更严比较）
    ann = ANNOTATIONS.get(cid)
    if ann:
        c["requirement_key"] = ann["requirement_key"]
        c["strictness"] = ann["strictness"]
    else:
        c.setdefault("requirement_key", None)
        c.setdefault("strictness", None)
    obs = OBLIGATIONS.get(cid)
    c["required_components"] = list(obs["required_components"]) if obs else None
    c.setdefault("duplicate_of", None)
    c.setdefault("duplicate_status", "original")
    # 甲方明确要求字段（V2 Phase 0 补充；平台基准库无甲方要求 → 默认 False/None）
    c.setdefault("client_requirement", False)
    c.setdefault("requirement_source", None)
    c.setdefault("requirement_id", None)
    c.setdefault("issued_by", None)
    c.setdefault("issued_at", None)
    c.setdefault("written", None)
    return c


def main():
    total = 0
    for name in FILES:
        f = PARSED / name
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [backfill(r) for r in rows]
        with f.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        total += len(rows)
        from collections import Counter
        print(name, len(rows), dict(Counter(r["binding_status"] for r in rows)),
              dict(Counter(r["verification_status"] for r in rows)),
              "mandatory:", sum(1 for r in rows if r["mandatory"]))
    print("backfilled total", total)


if __name__ == "__main__":
    main()

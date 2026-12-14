# -*- coding: utf-8 -*-
"""R0-4 可采性判定（V2 Phase 1 修订版）——纯函数，尚未接入检索/生成链路（P2 接线）。

设计要点（2026-12-14 修订，含强制底线护栏）：
- **来源权威性 / 可采性** 与 **文本核验状态** 分离：
  * `verification_status` / `official_verified` / `verification_scope` 只描述“文本核验到哪一步”
  * 平台权威来源（`tenant_id == "platform"`，如 GB 50300 / GB 55032 / GF 示范文本）
    不得仅因 `unverified` 被排除
  * **护栏**：强制规范底线（`authority_level == "mandatory_engineering_code"` 且 `tenant_id=platform`）
    **永不被 `unverified` 排除** —— `unverified` 只是质量警告（`platform_unverified_text`）；
    只有 `manual_review` 才阻断
- `status != "in_force"` → 不可采（过期/被替代）
- 客户上传 `unverified` → 可作参考 / 甲方要求，但必须带警告
"""

PLATFORM = "platform"
MANDATORY_AUTH = "mandatory_engineering_code"


def admissibility(chunk):
    """返回 {admissible: bool, reasons: [...], warnings: [...]}。"""
    reasons, warnings = [], []
    tenant = chunk.get("tenant_id", PLATFORM)
    vs = chunk.get("verification_status")

    # 1. manual_review 阻断（唯一由核验状态直接阻断的情形）
    if vs == "manual_review":
        return {"admissible": False, "reasons": ["manual_review"], "warnings": warnings}

    # 2. 非现行 → 不可采
    status = chunk.get("status", "in_force")
    if status != "in_force":
        reasons.append("not_in_force:%s" % status)

    # 3. 强制底线护栏：平台强制性工程建设规范条文永不被 unverified 排除（只警告）
    is_mandatory_floor = (chunk.get("authority_level") == MANDATORY_AUTH
                          and tenant == PLATFORM)
    if is_mandatory_floor:
        if vs == "unverified":
            warnings.append("platform_unverified_text")
        elif vs is None:
            warnings.append("mandatory_floor_unverified")
        return {"admissible": not reasons, "reasons": reasons, "warnings": warnings}

    # 4. 其它来源：核验状态只产生警告，不排除
    if vs == "unverified":
        if tenant == PLATFORM:
            warnings.append("platform_unverified_text")
        else:
            warnings.append("client_unverified_source")
    if chunk.get("client_requirement") and tenant != PLATFORM and vs != "verified":
        warnings.append("client_requirement_unverified")

    return {"admissible": not reasons, "reasons": reasons, "warnings": warnings}

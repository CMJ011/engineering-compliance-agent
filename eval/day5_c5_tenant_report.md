# P2 报告：C5-tenant（两库合并 + 甲方明确要求 + R0 + 版本/严格度）

- 评估集：`eval/c5_tenant_cases.json` v0.1（14 条，全部 synthetic）
- 实现：`src/v2/search.py`（search_libraries）+ `src/v2/merge.py`（merge_candidates，纯规则、无 LLM）
- 规则顺序：隔离 → 适用性 → 可采性(R0-4) → 同版本去重(R0-5) → 版本 → 甲方要求(R0-8) → 更严(R5) → 缺口互补/拒答
- P2 只输出 `gate_hint`（含 `conflict_required`）与 `decision_trace`；完整 `gate=conflict` / 客户选择 / 决策日志属 P3

## 汇总

| 指标 | 值 | 结论 |
|---|---|---|
| 用例数 | 14 | — |
| 全部断言通过 | **14/14** | PASS |

## 逐条

| id | 场景 | gate_hint | 甲方要求生效 | winners | 结果 | 失败项 |
|---|---|---|---|---|---|---|
| C5T-01 | 甲方明确要求更宽（高于强制底线、低于推荐国标） | answer | True | SYNTH-C5T-01#甲方要求 | PASS | - |
| C5T-02 | 甲方要求低于强制底线 → 不可采用 | answer | False | PLAT-GB55032#4.2.2 | PASS | - |
| C5T-03 | 甲方口头要求 → 记录并提示补书面确认 | answer | True | SYNTH-C5T-03#口头要求 | PASS | - |
| C5T-04 | 甲方要求与合同约定冲突 → 按甲方展示 + 提示书面变更/确认 | answer | True | SYNTH-C5T-04#甲方要求 | PASS | - |
| C5T-05 | 甲方要求与招标文件冲突 → 按甲方展示 + 提示书面变更/确认 | answer | True | SYNTH-C5T-05#甲方要求 | PASS | - |
| C5T-06 | 未标记为甲方要求的上传规范（仅此一条）→ 仅参考并询问是否采纳 | clarify | False | - | PASS | - |
| C5T-07 | 未标记上传规范 + 平台推荐标准 → 平台胜出，上传仅参考 | answer | False | PLAT-GB50300#5.0.1 | PASS | - |
| C5T-08 | 同标准同版本副本 → 平台已核验文本优先，客户副本标 duplicate | answer | False | PLAT-GB50300#5.0.1 | PASS | - |
| C5T-09 | 不同版本 + 甲方指定旧版 → 采用甲方版本并提醒非现行 | answer | True | SYNTH-C5T-09#甲方要求 | PASS | - |
| C5T-10 | 不同版本无甲方明确要求且均现行 → conflict_required | conflict_required | False | - | PASS | - |
| C5T-11 | 未纳入合同的企业标准（明确为甲方要求）→ 作为项目要求执行 | answer | True | SYNTH-C5T-11#企业标准要求 | PASS | - |
| C5T-12 | 同事项无结构化 strictness → conflict_required（不硬判） | conflict_required | False | - | PASS | - |
| C5T-13 | 无甲方明确要求 → 同等适用取更严 | answer | False | PLAT-GB50300#5.0.2 | PASS | - |
| C5T-14 | 缺口互补：两库各覆盖不同条项 → 合并保留，不互相覆盖 | answer | True | PLAT-GB50300#5.0.1,SYNTH-C5T-14#甲方缺陷责任期 | PASS | - |

## Decision Trace 摘要（通过项略；展示每条最后两步）

### C5T-01 甲方明确要求更宽（高于强制底线、低于推荐国标）

  - {"step": "isolate", "platform": 2, "tenant": 1}
  - {"step": "applicability", "kept": 3, "excluded": 0}
  - {"step": "admissibility", "kept": 3, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 3}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-01#甲方要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: PLAT-GB55032#4.2.2(looser), PLAT-GB50300#5.0.1(stricter)

### C5T-02 甲方要求低于强制底线 → 不可采用

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "PLAT-GB55032#4.2.2", "client_requirement_applied": false}
  - {"step": "final", "gate_hint": "answer", "winners": 1}

### C5T-03 甲方口头要求 → 记录并提示补书面确认

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-03#口头要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: PLAT-GB55032#4.2.2(looser)
  - warnings: oral_requirement_prompt_written_confirmation

### C5T-04 甲方要求与合同约定冲突 → 按甲方展示 + 提示书面变更/确认

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-04#甲方要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: SYNTH-C5T-04#甲方要求(contract_conflict), PLAT-GB55032#4.2.2(looser)
  - warnings: contract_conflict_prompt_written_change

### C5T-05 甲方要求与招标文件冲突 → 按甲方展示 + 提示书面变更/确认

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-05#甲方要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: SYNTH-C5T-05#甲方要求(tender_conflict), PLAT-GB55032#4.2.2(looser)
  - warnings: tender_conflict_prompt_written_change

### C5T-06 未标记为甲方要求的上传规范（仅此一条）→ 仅参考并询问是否采纳

  - {"step": "isolate", "platform": 0, "tenant": 1}
  - {"step": "applicability", "kept": 1, "excluded": 0}
  - {"step": "admissibility", "kept": 1, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 1}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "advisory_only", "requirement_key": "pass_rate"}
  - {"step": "final", "gate_hint": "clarify", "winners": 0}
  - warnings: unmarked_upload_ask_adopt

### C5T-07 未标记上传规范 + 平台推荐标准 → 平台胜出，上传仅参考

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "PLAT-GB50300#5.0.1", "client_requirement_applied": false}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: SYNTH-C5T-07#企业标准(stricter)
  - warnings: unmarked_upload_ask_adopt, recommended_standard_advisory

### C5T-08 同标准同版本副本 → 平台已核验文本优先，客户副本标 duplicate

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 1, "kept": 1}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "PLAT-GB50300#5.0.1", "client_requirement_applied": false}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - warnings: recommended_standard_advisory

### C5T-09 不同版本 + 甲方指定旧版 → 采用甲方版本并提醒非现行

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-09#甲方要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: SYNTH-C5T-09#甲方要求(version_status)
  - warnings: requested_version_not_in_force

### C5T-10 不同版本无甲方明确要求且均现行 → conflict_required

  - {"step": "isolate", "platform": 2, "tenant": 0}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": ["DBJ15"]}
  - {"step": "group_conflict", "requirement_key": "pass_rate", "reason": "version_conflict"}
  - {"step": "final", "gate_hint": "conflict_required", "winners": 0}

### C5T-11 未纳入合同的企业标准（明确为甲方要求）→ 作为项目要求执行

  - {"step": "isolate", "platform": 2, "tenant": 1}
  - {"step": "applicability", "kept": 3, "excluded": 0}
  - {"step": "admissibility", "kept": 3, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 3}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "SYNTH-C5T-11#企业标准要求", "client_requirement_applied": true}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: PLAT-GB55032#4.2.2(looser), PLAT-GB50300#5.0.1(looser)

### C5T-12 同事项无结构化 strictness → conflict_required（不硬判）

  - {"step": "isolate", "platform": 2, "tenant": 0}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "stricter", "requirement_key": "pass_rate", "reason": "strictness_missing"}
  - {"step": "final", "gate_hint": "conflict_required", "winners": 0}

### C5T-13 无甲方明确要求 → 同等适用取更严

  - {"step": "isolate", "platform": 2, "tenant": 0}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "PLAT-GB50300#5.0.2", "client_requirement_applied": false}
  - {"step": "final", "gate_hint": "answer", "winners": 1}
  - reminders: PLAT-GB50300#5.0.1(looser)
  - warnings: recommended_standard_advisory

### C5T-14 缺口互补：两库各覆盖不同条项 → 合并保留，不互相覆盖

  - {"step": "isolate", "platform": 1, "tenant": 1}
  - {"step": "applicability", "kept": 2, "excluded": 0}
  - {"step": "admissibility", "kept": 2, "blocked": 0}
  - {"step": "duplicates", "duplicates": 0, "kept": 2}
  - {"step": "version", "version_conflict_docs": []}
  - {"step": "resolve", "requirement_key": "pass_rate", "winner": "PLAT-GB50300#5.0.1", "client_requirement_applied": false}
  - {"step": "resolve", "requirement_key": "defect_liability", "winner": "SYNTH-C5T-14#甲方缺陷责任期", "client_requirement_applied": true}
  - {"step": "gap_complement", "keys": ["pass_rate", "defect_liability"]}
  - {"step": "final", "gate_hint": "answer", "winners": 2}
  - warnings: recommended_standard_advisory


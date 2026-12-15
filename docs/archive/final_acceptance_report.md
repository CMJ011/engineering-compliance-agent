# 工程资料合规问答 Agent — V2 最终验收报告（P1~P4）

> ⚠️ **本文为 V2 最终验收报告（历史，2026-12-14，236 tests，架构：确定性规则 + 可选 LLM 仅做语言层/抽取层）**。
> 它**不是当前 V3/V3.1 的最终结论**；当前单 Agent LLM 主链路（283 tests）请看 **`docs/v3_final_acceptance.md`**。请勿将本文与 V3 报告混作一个“当前最终验收结论”。

> 日期：2026-12-14　｜　仓库：`F:\engineering-compliance-agent`　｜　架构：**单 Agent**（确定性规则 + 可选 LLM 仅做语言层/抽取层）
> 结论：**V2 P1~P4 全部完成**；全量 **236 tests OK**；C5 10/10；C5-tenant 14/14；既有 42 条基线无退化。
> 本报告为「P4 收尾」交付物；未完成项与已知缺口全部列在 §6 / `docs/backlog.md`，不对外宣称「语义正确率 100%」。

---

## 1. 交付范围（V2 最终能力）

| 能力 | 实现位置 | 状态 |
|---|---|---|
| 两库模型 + 租户硬隔离（平台基准库 / 客户私有库） | `src/tenancy/registry.py`、`src/retrieval/bm25.py` | 完成（P1） |
| 两库同时检索（不设私有优先）+ 域过滤下推（标准/合同） | `src/v2/search.py` | 完成（P2 / P2.6） |
| 规则合并：适用性 → R0-4 可采性 → R0-5 去重 → 版本 → R0-8 甲方明确要求 → R5 严格度 → 缺口互补 → 拒答 | `src/v2/merge.py` | 完成（P2） |
| 平台人工标注 5 条（requirement_key + 结构化 strictness） | `data/annotations/requirements_v0.json`、`tools/backfill_schema_v2.py` | 完成（P2.5） |
| 甲方要求 manifest / CLI（未标记上传仍 advisory） | `src/tenancy/requirements.py`、`tools/tenant_admin.py mark` | 完成（P2.5） |
| A 规则 `requirement_check`（用户要求可执行性判定） | `src/v2/requirement_check.py`、`tools/run_requirement_check.py` | 完成（P2.6/P2.7） |
| 主 Pipeline 统一入口（要求问句路由；平台-only 普通路径不变） | `src/generate/pipeline.py::_run_requirement_check` | 完成（P2.7） |
| 合同状态四态（not_provided / provided_no_match / provided_match / provided_incomplete） | `requirement_check.py::_contract_block`、`tenant_admin.py contract` | 完成（P2.8） |
| 定性强制要求（`required_components`，GB55032#4.2.2） | `data/annotations/obligations_v0.json`、`requirement_check.py::_parse_qualitative*` | 完成（P2.8） |
| 完整冲突门控 `gate=conflict` + `options[]` 全字段 + 客户选择 + JSONL 决策日志 | `src/generate/schema.py`、`src/v2/decisions.py`、`tools/run_v2_choose.py` | 完成（P3） |
| 选项可采性收紧（不可验证对底线 → 不可选）+ 选择后最终结论 `resolve_decision` / `Pipeline.apply_choice` | `decisions.py::_admissible_against_floor`、`resolve_decision` | 完成（P3.1） |
| 隐私开关 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE`（默认 false）+ 统一判定 + 脱敏 | `src/generate/privacy.py`、`src/generate/redact.py` | 完成（P4） |
| 评估：标准 22 条 / B-25 10 条 / C5 10 条 / C5-tenant 14 条（全 synthetic）/ T 组 11 条 / P 组 11 条 | `eval/`、`tests/` | 完成 |

---

## 2. 最终验证命令与实际输出（2026-12-14）

```
$ python -m unittest discover -s tests
Ran 236 tests in 7.306s
OK

$ python tools/run_baseline.py
- 索引条数：538（非条文说明、非 front_matter 的 chunk）
| 条文命中率@8 | 14/14 = 100.0% | ≥ 60% | PASS |

$ python tools/run_s2.py
| schema 合法率 | 22/22 | ≥ 98% | PASS |
| 答案引用集合命中期望条文 | 14/14 = 100.0% | ≥13/14 | PASS |
| **L1 形式检查（6 项全过）** | 22/22 | 22/22 | PASS |
| **语义要点（required_facts）** | 14/14 条 | 14/14 | PASS |

$ python tools/run_b25.py
| gate 准确率 | 10/10 | PASS |
| 条文命中率@8 | 10/10 | PASS |
| required_facts 要点 | 10/10 | PASS |

$ python tools/run_c5.py
C5 pass 10/10

$ python tools/run_c5_tenant.py
| 全部断言通过 | **14/14** | PASS |

$ python tools/verify_gf2017_samr.py
13 条与官方发布版抽样一致；其余约 402 条通用/专用/协议书条款尚未逐条比对

$ python tools/run_requirement_check.py --text "甲方要求只验收一般项目可以吗"
RC: False below_mandatory_floor ['GB55032-2022#4.2.2'] not_provided
```

> 口径提醒：`L1 形式 22/22` 只表示 6 项形式检查通过；语义由 `required_facts`（14 条应答题）覆盖，不是「语义正确率 100%」。

---

## 3. 红线验收清单

| 红线 | 验证方式 | 结果 |
|---|---|---|
| 引用三校验（存在/集合内/支持性） | `verify_citations` 接入 check；各测试断言 `check_errors=[]` | 通过 |
| 数值不编造 | `check_value_fabricated`（生成答案 + requirement_check/resolve 模板） | 通过 |
| **unverified 不排除平台强制底线**（仅警告） | 68 条 GB55032 强制底线可采 0 被排除；`mandatory_floor_unverified` 警告 | 通过（P1/C-33） |
| 私有库不回流平台 / 跨租户不可见 | `load_corpus(tenant_id)` 强制过滤 + 隔离守卫 `ValueError` + T 组 11 条 + P4 隔离测试 | 通过 |
| **私有内容默认不发外部 LLM**（即使 `USE_LLM=true`） | P 组：默认 tenant + 外部 client → 调用 0 次、`fallback=privacy_blocked_external_llm`、私有 marker 不在请求体；独立 CLI 同样不绕过 | 通过（P4） |
| 显式授权（`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true`）才外发且仅最小必要内容 | P 组：只发用户要求原文，不发送私有库条文 | 通过（P4） |
| 本地模型（localhost/127.0.0.1）无需开关；平台-only 不受影响 | P 组 2 条测试 | 通过（P4） |
| `gate=conflict` 不输出单一结论 | `schema`：conflict 时 `clauses/citations` 必须为空；pipeline 不输出单一答案 | 通过（P3） |
| 低于强制底线不可采用 | `admissible=false` + `lower_than_mandatory_floor`，`record_choice/resolve` 拒绝；**无法验证对底线 → `unverifiable_against_mandatory_floor` 也不可选**（P3.1） | 通过 |
| 无用户合同不得说「合同未约定」 | 无合同 `contract_note=未提供合同：无法确认合同约定…`；测试 `assertNotIn("合同未约定")` | 通过（P2.7/P2.8） |
| GF 示范文本不算用户合同 | `contract_template` 仅参考；仅 `client_contract` / `contract_included=true` 算合同 | 通过（P2.8） |
| 识别不了的定性要求不退回普通问答 | 路由进入 requirement_check → `qualitative_unrecognized` / `need_manual_review=true` | 通过（P2.8） |
| 未知/混合未知组件不被当作有效抽取 | `_parse_qualitative_struct` 整拒绝（不静默过滤） | 通过（P2.8 补丁） |
| 密钥不进日志/输出/异常 | `mask_key` + `redact_text`（Authorization/Bearer/sk-/api_key=…）；`LLMError` 脱敏；测试断言 repr/异常/CLI stdout 无 key | 通过（P4） |
| 决策日志 PII 脱敏 | 写入前 `redact_obj`：手机号/身份证号/邮箱/sk-/Bearer/api_key 打码；原始 query 脱敏后仍可命中 `previous_choice` | 通过（P4） |
| 单 Agent | 无多 Agent / 无额外框架；节点分层在模块内 | 通过 |

---

## 4. 隐私开关语义（P4，唯一判定入口 `src/generate/privacy.py::llm_privacy_decision`）

| 场景 | 判定 | 行为 |
|---|---|---|
| `tenant != platform` + LLM 为外部 URL + 开关未开（默认） | 禁止（`privacy_blocked_external_llm`） | **不调用**；私有内容不进请求体；规则回退；`extraction.fallback="privacy_blocked_external_llm"`；**即使 `USE_LLM=true`** |
| 同上 + `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` + `USE_LLM` 开启 | 允许（`explicit_allow_external_private`） | 仅发送**最小必要**内容（requirement_check 只发用户要求原文；不发私有库条文） |
| 租户 + LLM 为本地 URL（localhost / 127.0.0.1 / ::1 / 0.0.0.0） | 允许（`local_model_allowed`） | 无需开关（本地模型，可不配 key） |
| `tenant == platform` | 允许（`platform_content_allowed`） | 按 `USE_LLM` / `--use-llm` 控制，不受影响 |
| `USE_LLM` 未开 | 不启用（`use_llm_disabled`） | 模板/规则基线 |

接入点（全部调用同一 helper，不可绕过）：
- `Pipeline._try_llm`（平台-only 语言层改写）
- `Pipeline._run_requirement_check`（租户/平台要求抽取）
- `tools/run_requirement_check.py --tenant <id> --use-llm`（独立 CLI 同样受控，P 组用外部假 URL 验证不绕过）
- 租户普通/合并/冲突/选择路径本身**不调用任何 LLM**（`llm_used=False`）

---

## 5. 关键契约（对外接口速查）

| 入口 | 命令/签名 |
|---|---|
| 平台问答 / 统一入口 | `Pipeline().check(query)` → `gate ∈ answer/clarify/fallback/conflict` |
| 租户问答（两库合并） | `Pipeline(tenant_id=...).check(query)`；`tools/run_v2_query.py --tenant <id> --query "..."` |
| 要求可执行性 | `check_requirement(text|dict, tenant_id=...)`；`tools/run_requirement_check.py --text/--json [--tenant] [--use-llm]` |
| 甲方要求标记 | `tools/tenant_admin.py mark <id> --chunk <cid> --source ... --id ... --by ... --at ... --written true` |
| 合同完整性 | `tools/tenant_admin.py contract <id> --complete true|false` |
| 客户选择 / 最终结论 | `tools/run_v2_choose.py --tenant <id> --decision <D> --option OPT-x --by 张工 --reason "..." [--resolve]`；`Pipeline.apply_choice(...)`；`resolve_decision(...)` |
| 决策日志 | `data/runtime/decisions/<tenant>/<YYYY-MM-DD>.jsonl`（`.gitignore`，不入 Git） |

---

## 6. 已知缺口 / 未做项（均已入 backlog，不影响本轮验收）

| 项 | 说明 |
|---|---|
| V2-22 平台数值型强制基线缺失 | GB55032 68 条强制条文仅 `4.2.2` 做 ordinal=1 标注；纯数值要求常判 `no_mandatory_baseline`（不编造数值，需逐条核对原文补标注） |
| V2-19 contract/tender 冲突自动检测 | MVP 由人工 manifest 标记（`--contract-conflict/--tender-conflict`），未做自动语义检测 |
| V2-20 平台标注覆盖 | 仅 5 条人工标注（GB50300 3.0.9 / 3.0.10、GF 通用 15.2.1 / 7.3.2、GB55032 4.2.2）；其余 571 条 `requirement_key/strictness=null`（按设计进 conflict / 不硬判） |
| B-1 GB55032 文本 | 来自建标库 HTML，68 条正文仍未官方核验；标点噪声 |
| B-24 GF 文本 | 13/415 条经 SAMR 官方抽样核对；约 402 条未逐条比对 |
| B-10 / B-18 | 部分标准题 top1 仍非期望；多条文答案偏长（上限 8 条） |
| P4 未重跑 LLM live | 本轮隐私开关与脱敏为离线/mock 验证；B-17 live 通过记录仍为 2026-12-14（deepseek-flash），未在本轮重新请求 |
| 未做完整合同审查/法律意见/造价结论/图纸 OCR | 明确边界（见 README「边界」） |

---

## 7. 结论

- **V2 P1~P4 全部完成**，全部验收命令可通过（236 tests / C5 10/10 / C5-tenant 14/14 / 标准 22 条与 B-25 无退化）。
- 隐私默认安全：租户私有内容在默认配置下**不会**外发外部 LLM（含独立 CLI），日志/异常/决策日志已脱敏。
- 诚实口径：本系统是「特定领域、可追溯、可复现」的合规问答 Agent，不宣称超越通用模型，也不宣称「语义正确率 100%」；缺口见 §6 与 `docs/backlog.md`。

---

## 8. 最终验收留档（V2 冻结轮，2026-12-14）

- 最终验收输出（原始日志）：`eval/acceptance_v2/`
  - `01_unittest.log`（236 tests OK）
  - `02_run_baseline.log`（索引 538；hit@8 14/14）
  - `03_run_s2.log`（schema 22/22；引用集合 14/14；L1 形式 22/22；required_facts 14/14）
  - `04_run_b25.log`（gate 10/10；hit@8 10/10；首条 9/10；required_facts 10/10）
  - `05_run_c5.log`（C5 pass 10/10 —— 独立规则层，不代表「新冲突 UI 已覆盖 C5」）
  - `06_run_c5_tenant.log`（C5-tenant 14/14）
  - `exit_codes.txt`（全部 exit=0）
- 演示脚本与完整输出：`tools/demo_v2.py` → `eval/demo_v2_transcript.txt`（synthetic 租户 `demo-acme`，覆盖：两库检索 / 甲方要求优先 / 只验收一般项目拒绝 / 合同四态 / 冲突选择 `--resolve` + JSONL 决策日志 / 隐私默认阻止）
- 数据缺口单独记录：`docs/known_data_gaps.md`（V2-22 数值型强制基线、B-1 GB55032 未逐条官方核验、B-24 GF 402 条未核、V2-19 人工标记、P4 未重跑 LLM live、5 条平台标注、576 平台 chunk）
- 本轮冻结约束：不加新功能、不开始 P5、不改强制底线/甲方要求判定与引用校验逻辑。

# Backlog（未完成事项 · 不悄悄改状态）

> 规则：任何已知缺口都写在这里；状态不许在文档里"悄悄变好"。
> 最新更新：2026-12-14（v0.3 收尾）

## P1 · 正式演示前必须完成

| ID | 事项 | 当前状态 | 验收标准 |
|---|---|---|---|
| **B-1** | **GB 55032-2022 68 条正文逐条官方核对** | 正文来自建标库第三方章节 HTML，**未官方核验**（官方 PDF 为图片版，每页只有"浏览专用"水印）。已核对：公告 117 号（mohurd 公告页逐字一致）、评估集用到的 1.0.2（与官方 PDF OCR 片段一致） | 68 条逐条对照纸质版/官方 PDF 校对并签字；`data/parsed/GB55032-2022.parse_report.json` 增加 `official_verified: true` |
| **B-2** | 附录 B（分部/分项工程划分表）、C、E、F、G 的表格 chunk | GB 50300 附录 B/C/E/F/G 是纯表格，未产出条文 chunk，`4.0.6` 引用的附录 B 内容检索不到 | 至少附录 B 能按"分部→子分部→分项"查到，评估集加 2 条 |
| **B-3** | GB 55032 附录 A/B/C 的表体 | 只切出 A.0.1/B.0.1/C.0.1 条文；表 A.0.1 的划分表体不在 HTML 文本中 | 同 B-1 方式补齐（或标为已知不覆盖） |

## P2 · 功能缺口

| ID | 事项 | 当前状态 | 验收标准 |
|---|---|---|---|
| B-4 | 合同语料 GF-2017-0201 入库 | **已完成（C-18）**：415 条解析 + 414 条进索引 + 配对元数据 | 冲突用例 10 条见 B-22（已完成 C-19） |
| B-5 | 施工组织设计脱敏样例 | 未入库 | 5 页样例 + 引用抽取（引用关系图） |
| B-6 | 合同用语 ↔ 通用术语归一表 | 未做 | 50 条问法归一后 BM25 命中率 +15pp |
| B-7 | 条款优先级裁决层 | **规则部分已完成（C-19）**：C5 10/10 通过，1 条 pending_v2；V2 冲突门控/并列选择仍待 V2 | — |
| B-18 | 多条文汇总上限 8 条，答案偏长；展示层需要折叠/排序 | 当前整段输出 | 前端折叠；或答案只展示前 3 条 |
| B-17 | 生成层 LLM 语言层改写 | **已完成（C-20 / C-22 / C-26）**：`LLMClient` + `.env` + `USE_LLM` 开关 + 冒烟工具；语言层改写后再过数值/条号校验，失败回退模板；**live 通过（2026-12-14，model=deepseek-flash）** | 已关闭 |
| B-9 | 规则表里 `clause_type=mandatory` 的判定口径 | 已加 `stale_authority` 失败码（文档），未实现代码 | 单测覆盖：说"5.0.8 是现行强条" → 判错 |
| B-10 | C1-01/02/03/05 的首条命中（hit@1 64.3% 仍低） | 当前只有单路 BM25（2-gram 分词），无向量/混合 | 向量或同义映射后 hit@1 ≥ 80% |

## 已知缺口（承认，不修）

| ID | 事项 | 说明 |
|---|---|---|
| B-11 | 地方标准 / 企业标准 | **平台基准库不收录**（数据不可得、版本不稳定）；**客户可在私有库自行上传**（V2-1，见 gap_analysis §1） |
| B-12 | 法律意见 / 造价结论 | 无资质，明确不做 |
| B-13 | 图纸识别 / BIM | 与问答链路无关，明确不做 |
| B-14 | 真实施工组织设计网络抓取 | 涉密与版权，明确不做 |

## V2 · 设计定稿 + P1/P2/P2.5/P2.6/P2.7/P2.8/P3/P3.1/P4 已完成（2026-12-14；V2 全部完成）

> 详见 `docs/gap_analysis.md`（一页设计 / 两库 / 检索规则 / 冲突处理 / schema / 评估 / 分阶段计划 / 风险验收）。
> 状态：**Phase 0 设计定稿；P1 租户骨架（C-30/C-32/C-33）+ P2 两库检索合并（C-34）+ P2.5 端到端接线（C-35）+ P2.6 requirement_check 与域过滤下推（C-36）+ P2.7 接入主 Pipeline/租户语料/合同口径/LLM抽取（C-37）+ P2.8 合同状态与定性强制要求（C-38）+ P3 冲突并列/客户选择/决策日志（C-39）+ P3.1 可采性收紧与选择后最终结论（C-40）+ P4 隐私开关与脱敏（C-41）已完成；**V2 P1~P4 全部完成**（最终验收报告 `docs/final_acceptance_report.md`）**；保持单 Agent。

| ID | 事项 | 状态 |
|---|---|---|
| V2-1 | 客户私有库（多租户 / 上传自己的合同施组） | 设计定稿（P1~P4）；本地目录模拟租户 |
| V2-1a | 两库同时检索（平台基准库 + 客户私有库；**不是私有优先**） | 设计定稿（P2） |
| V2-1b | **强制底线**：GB 55032 等强制性工程规范条文是底线，不得更低 | 设计定稿（P2/P3） |
| V2-1c | **更严优先**：同等适用下取更严（无元数据 → 进 conflict 不硬判） | 设计定稿（P2） |
| V2-1d | **缺口互补**：两库覆盖条项不同则合并成完整清单，不互相覆盖 | 设计定稿（P2） |
| V2-1e | 两边都无 → 拒答（fallback），**不用相似规范替代** | 设计定稿（P2） |
| V2-1f | **客户规范只进私有库、不并入平台公共库、不跨客户可见**（红线） | 设计定稿（P1） |
| V2-2 | 冲突门控（判不了 → `gate=conflict`，不输出单一结论） | **已完成（C-39，2026-12-14）**：`schema.GATES` 增 `conflict`；pipeline `_run_v2` 输出 `gate=conflict` |
| V2-3 | **冲突并列 + 出处**（标准号/版本/条款/发布机关/生效日期/适用范围/效力层级/来源） | **已完成（C-39/C-40）**：`build_options()` 全字段 + `admissible/admissible_reason`；非 floor 选项只有可证明等于/高于 floor 才 admissible，无法比较 → `unverifiable_against_mandatory_floor` 不可选（定性用 `required_components`） |
| V2-4 | **客户选择，决策留痕**（chosen_option_id / chosen_by / reason） | **已完成（C-39/C-40）**：`record_choice()`（不可选选项 `ValueError`）；`resolve_decision()` / `Pipeline.apply_choice()` 生成最终结论（不调用外部 LLM）；`tools/run_v2_choose.py --resolve` |
| V2-5 | 决策日志（JSONL，按 decision_id 回放） | **已完成（C-39）**：`data/runtime/decisions/<tenant>/<date>.jsonl`；`load_decision()` / `find_previous_choice()`（同 query 带上次选择，可改选） |
| V2-6 | 租户隔离：`tenant_id` 硬过滤 + 本地 `tenants/<id>/` 目录；无写平台接口 | 设计定稿（P1） |
| V2-7 | chunk schema v2 字段：`tenant_id/source_type/authority_level/jurisdiction/version/effective_from|to/status/mandatory/contract_included/verification_status/binding_status` | 设计定稿（P1） |
| V2-8 | 隐私：私有资料**默认不发外部 LLM**；显式开关或本地模型 | **已完成（C-41，2026-12-14）**：`ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 默认 false；`llm_privacy_decision` 统一判定；本地 URL 放行；平台-only 不受影响；`extraction.fallback=privacy_blocked_external_llm`；`redact.py` 脱敏 |
| V2-9 | 评估扩展 **C5-tenant**（客户规范 vs 平台规范 8~10 条）+ **T 组**（租户隔离 ≥5）+ **P 组**（隐私 ≥4） | **全部完成**：C5-tenant 14 条（C-34）；T 组 11 条（P1）；P 组 11 条（C-41，`tests/test_v2_p4.py`） |
| V2-10 | 最小实现边界：本地目录租户；不做账号体系 / 上传 UI / 多租户 SaaS | 设计定稿 |
| V2-11 | schema v2 增字段：`requirement_key`、结构化 `strictness`（direction/value/unit/condition 或 ordinal + source manual/synthetic/rule；缺失 → conflict，不硬判）、`issuer`、`scope`、`duplicate_of`/`duplicate_status` | 设计定稿；**P1 平台库已回填**（strictness/requirement_key 回填为 null） |
| V2-12 | **R0 可采性规则**：R0-1 强制底线；R0-2（P2.5 统一）：平台推荐性国标默认参考、可参与同等适用下更严比较并标「推荐性」（`recommended_standard_advisory`）；客户未标记上传规范仅 advisory；甲方明确要求优先于推荐性标准；低于强制底线不可采用；推荐/地方/企业标准须被合同/设计/主管部门明确采用或依规适用才作约束；R0-3 企业标准未纳入合同 → advisory/进 conflict；R0-4 可采性（2026-12-14 修订）：**unverified 不排除**（平台权威来源 / 强制底线永不被 unverified 过滤）、**manual_review 阻断**、**非现行（status != in_force）排除**（甲方明确指定版本除外并提醒）、不适用 jurisdiction 排除；R0-5 同标准同版本平台优先、客户副本标 duplicate；R0-6 版本冲突 → conflict；R0-7 strictness 缺失 → conflict | 设计定稿（P2 实现） |
| V2-13 | 租户安全与生命周期：`tenant_id` 白名单 `[a-z0-9_-]{1,32}`、禁止私有租户用 `platform`、路径穿越防护、`tenants/` 与 `data/runtime/decisions/` 进 `.gitignore`、删除租户命令 | **P1 已实现（C-30）** |
| V2-14 | MVP 输入范围：文本层 PDF/docx/txt/JSONL；扫描件 OCR 不做，失败进 manual_review | 设计定稿 |
| V2-15 | 评估扩展用例：C5-tenant 12~14；T 组 ≥7；P 组 ≥5 | **全部完成**：C5-tenant 14 条（C-34）；T 组 11 条（P1）；P 组 11 条（C-41） |
| V2-16 | **甲方明确要求**（非强制范围内按甲方明确要求执行；**优先级：强制规范底线 > 甲方明确要求 > 无甲方要求时同等适用取更严**）：schema `client_requirement` / `requirement_source`(contract/tender/design_change/client_instruction/enterprise_standard/oral) / `requirement_id` / `issued_by` / `issued_at` / `written`；输出必含 `client_requirement_applied` + `standard_reminders[]`（更严/更宽/合同冲突/招标冲突）；低于强制底线 → `admissible=false` 不能作合规结论；口头要求 → 记录并提示补书面确认；与合同/招标冲突 → 按甲方展示并提示书面变更/确认；未标记为甲方要求的上传规范 → 仅参考（advisory）并询问是否采纳 | 设计定稿；P1 平台库已回填 6 字段默认值；**P2.5 已实现 manifest 入口 `src/tenancy/requirements.py` + `tenant_admin.py mark`（`tenants/<id>/client_requirements.json`）** |
| V2-17 | **同标准版本规则**：同版本 → 平台已核验文本优先（仅解决底本，客户副本标 duplicate）；不同版本 + 甲方明确版本 → 按甲方版本 + 提醒现行/失效；不同版本无明确要求 → 按现行 `status=in_force`，判不了 → `conflict` | 设计定稿（P2） |
| V2-18 | C5-tenant 扩至 **12~14 条**：甲方更宽（仍高于底线）/ 低于强制底线 / 口头要求 / 与合同·招标冲突 / 未标记规范 / 同版本副本 / 不同版本 / 未入合同企业标准 / 无 strictness / 版本冲突 | **已建并通过（C-34，14 条全 synthetic，14/14）**；C5T-13 在 P2.5 补 R0-2「推荐性」断言 |
| V2-19 | **contract_conflict / tender_conflict 自动检测**（基于 `requirement_key` 或条款语义比对） | **未做（MVP 用人工 manifest 标记，不伪装自动检测）** |
| V2-20 | **平台标注覆盖扩展**（当前仅 5 条人工标注：GB50300 3.0.9 / 3.0.10、GF2017 通用 15.2.1 / 7.3.2、GB55032 4.2.2；其余 571 条 `requirement_key/strictness` 仍为 null → 不硬判） | 设计内：未标注进 conflict；扩展标注待后续 |
| V2-21 | **A 规则 requirement_check（P2.6）**：用户要求自由文本/结构化 → 抽取 requirement_key/方向/值/单位/条件（LLM 仅可选抽取）→ 规则判定 executable(true/false/null) + minimum_standards/related_standards/differences/contract_note/reminders/citations；最低标准 = platform 强制规范 `status=in_force`（unverified 仅警告仍为底线、多个强制全部满足）；引用过 verify_citations/check_value_fabricated | **已完成（C-36，2026-12-14；P2.7 已接入主 Pipeline，见 V2-24）**：`src/v2/requirement_check.py` + `tools/run_requirement_check.py` + `tests/test_v2_p26.py` |
| V2-22 | **平台数值型强制底线基线缺失**：GB55032 68 条强制条文目前仅 `4.2.2` 做了 ordinal=1 标注，无数值型（min/max）强制基线 → 纯数值要求（如最小抽样数量）判 `no_mandatory_baseline` | 待补标注（不编造数值，需逐条核对原文） |
| V2-23 | **域过滤下推**：`search_libraries(..., domain=standard|contract)` 在 BM25 predicate 内过滤后再取 top_k（避免先 top8 再过滤导致另一域占满漏召回）；`domain=None` 保持旧行为 | **已完成（C-36，2026-12-14）**；`tests/test_v2_p26.py` 标准/合同域漏召回测试 |
| V2-24 | **requirement_check 接入主 Pipeline（P2.7）**：`is_requirement_check_query` 路由（『能否执行/可以吗』类，不劫持既有问句）；平台-only 普通问答路径不变；`check_requirement` 支持 `tenant_id/tenant_corpus`（最低标准仍只看平台强制规范；隔离守卫 ValueError）；合同口径（GF `contract_template` 仅参考；仅 `client_contract`/`contract_included=true` 算合同；无合同输出『未提供合同：无法确认合同约定』）；`make_llm_extractor` 可选抽取（默认规则、失败回退、不采信 LLM 结论）；CLI `--tenant/--use-llm` | **已完成（C-37，2026-12-14）**：`tests/test_v2_p27.py` 18 条 → **191 tests**；未做 P3 |
| V2-25 | **合同状态补全（P2.8）**：`has_contract` 从租户语料判断（`client_contract` / `contract_included=true`）；`contract_status` = not_provided / provided_no_match / provided_match / provided_incomplete；完整性由租户 manifest `contract.complete`（`tenant_admin.py contract <id> --complete true|false`）或 chunk `contract_complete=true` 声明，未声明只能说『以已提供文件为限』；`contract_note` 按状态输出（引具体文件/条款；GF 示范文本仍只作参考）；不改变 A 判定 | **已完成（C-38，2026-12-14）**：`src/v2/requirement_check.py` + `src/tenancy/requirements.py` + `tools/tenant_admin.py contract` + `tests/test_v2_p28.py` |
| V2-26 | **定性强制要求路由/判定（P2.8）**：`is_requirement_check_query` 支持『甲方要求/取消/不验收/只验收/不得验收/可以吗/能否执行』等要求结构（不依赖数值/单位/关键词）；`data/annotations/obligations_v0.json` 为 `GB55032-2022#4.2.2` 标注 `required_components=[主控项目,一般项目]`（回填进 chunk）；只验收一般项目/取消主控项目 → `executable=false` + 引 `GB55032-2022#4.2.2`；全组件验收 → true；部分/识别不了 → null + `need_manual_review`（不退回普通问答）；LLM 只抽取/映射到组件目录，不决定结论 | **已完成（C-38，2026-12-14）**：`tests/test_v2_p28.py`；既有 `eval/cases_v0.json`/`C5`/`C5-tenant` 不退化 |

### V2 实施阶段（P1、P2、P2.5、P2.6、P2.7、P2.8、P3、P3.1、P4 已完成）

| 阶段 | 内容 | 验收 |
|---|---|---|
| P1 | 租户骨架 + schema v2 回填 + 隔离测试骨架 | 既有 42 条不退化；T 组：跨租户/平台误收 = 0 |
| P2 | 两库检索合并（同时检索→适用性→R0-4→去重/版本→R0-8 甲方要求→R5 更严→互补/拒答） | **已完成（C-34，2026-12-14）**：`src/v2/search.py` + `src/v2/merge.py`；C5-tenant **14/14**；无相似替代 fallback 测试通过；145 tests |
| P2.5 | 端到端接线（Pipeline 租户路径 + manifest 入口 + 平台标注 + R0-2 统一） | **已完成（C-35，2026-12-14）**：`pipeline._run_v2`（平台-only 不变，conflict_required → 安全状态 fallback）；`src/tenancy/requirements.py` + `tenant_admin.py mark`；`data/annotations/requirements_v0.json` 5 条；`tests/test_v2_p25.py` 10 条 → **155 tests**；C5-tenant 14/14；42 条基线无退化 |
| P2.6 | A 规则 requirement_check + 域过滤下推 | **已完成（C-36，2026-12-14）**：`src/v2/requirement_check.py`（executable true/false/null；强制底线/推荐性/合同/unknown；LLM 仅抽取）；`search_libraries(..., domain=)` BM25 predicate 下推；`tools/run_requirement_check.py`；`tests/test_v2_p26.py` 18 条 → **173 tests**；C5-tenant 14/14；42 条基线无退化 |
| P2.7 | requirement_check 接入主 Pipeline + 租户语料 + 合同口径 + LLM 抽取 | **已完成（C-37，2026-12-14）**：`Pipeline._run_requirement_check` 统一入口；`check_requirement` 租户支持与隔离守卫；GF 示范文本仅参考（`contract_template`），仅 `client_contract`/`contract_included=true` 算合同，无合同『未提供合同/无法确认』；`make_llm_extractor`（默认规则/失败回退/不采信结论）；CLI `--tenant/--use-llm`；`tests/test_v2_p27.py` 18 条 → **191 tests**；C5-tenant 14/14；42 条基线无退化 |
| P2.8 | 合同状态补全 + 定性强制要求路由/判定 | **已完成（C-38，2026-12-14）**：`contract_status`（not_provided / provided_no_match / provided_match / provided_incomplete）+ `contract_note` 按状态 + 合同 manifest 完整性（`tenant_admin.py contract`）；`required_components`（GB55032#4.2.2 主控项目/一般项目）+ 定性判定（false/true/null + 需人工）；`tests/test_v2_p28.py` 18 条 → **209 tests**；C5-tenant 14/14；C5 10/10；42 条基线无退化 |
| P3 | 冲突并列 + 客户选择 + 决策日志 | **已完成（C-39，2026-12-14）**：`src/v2/decisions.py` + `schema` conflict 校验 + `pipeline._run_v2` gate=conflict + `tools/run_v2_choose.py`；`tests/test_v2_p3.py` 8 条 → **217 tests**；冲突无单一结论、底线以下选项不可选、决策日志 JSONL 可回放；C5 10/10；C5-tenant 14/14；42 条基线无退化 |
| P3.1 | 选项可采性收紧 + 选择后最终结论 | **已完成（C-40，2026-12-14）**：`build_options` 非 floor 选项须可证明等于/高于 floor（否则 `unverifiable_against_mandatory_floor`，floor 本身可采，定性按 `required_components`）；`resolve_decision` / `Pipeline.apply_choice` 生成 answer/citations/chosen_option/decision_id/reminders（不调用外部 LLM）；`run_v2_choose.py --resolve/--answer`；`tests/test_v2_p31.py` 8 条 → **225 tests**；C5 10/10；C5-tenant 14/14；42 条基线无退化 |
| P4 | 隐私开关 + 收尾文档 | **已完成（C-41，2026-12-14）**：`src/generate/privacy.py`（`ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 默认 false；统一 `llm_privacy_decision`；租户+外部+开关 false → 不调用/不外发/fallback `privacy_blocked_external_llm`；本地 URL 放行；平台-only 不受影响）；Pipeline `_try_llm`/`_run_requirement_check`/CLI 全接入；`src/generate/redact.py` 脱敏（决策日志/query/异常/输出无 key；手机号/身份证/邮箱/sk-/Bearer/api_key 打码）；`.env.example`/README/gap/backlog/final report；`tests/test_v2_p4.py` 11 条 → **236 tests**；C5 10/10；C5-tenant 14/14；42 条基线无退化 |

> 约束：V2 也**保持单 Agent**（不引入多 Agent）。节点/模块分层替代多 Agent。
> 既有 C5-01~10（合同文件间冲突）**已建**（C-19）；本表 `C5` 行已过时，由 V2-9（C5-tenant）承接扩展。

## 本轮已关闭（2026-12-14）

| ID | 事项 | 结果 |
|---|---|---|
| C-1 | 表 3.0.9 核对 | 已用 `pdfplumber` 对照 PDF 第 12 页核对 8 行一致 → `verified=true`，C1-07 改数值题 |
| C-2 | C3-02 双路检索 | `dual_search`（authority_level 过滤 + mandatory_history 元数据）→ hit@8 PASS |
| C-3 | 强条口径更正 | GB 50300 5.0.8/6.0.6 标为 historical_mandatory（abolished）；GB 55032-2022 入库 |
| C-4 | OCR 错字 | 20 组（含 D.0.1/D.0.2 表号）；测试断言 13 个错串不出现 |
| C-5 | README / 计数一致性 | 22 条（C1 7/C2 4/C3 5/C4 6），8 条应拒答；测试守住 |
| C-6 | **S-2 生成层 + 引用三校验**（原 B-8） | schema 22/22、cite_oob 0 |
| C-7 | **B-15 门控 coverage** | 加 coverage 0.30 门槛 → gate **22/22** |
| C-8 | **B-16 多条文汇总** | score≥0.7×top1（≤8 条）+ dual 路由带公告 → 引用集合命中 14/14；C3-02 现引 5.0.8/6.0.6/公告193/117 + GB55032 |
| C-9 | **数值一致（value_fabricated）红线** | 已实现并接入；22 条全过 |
| C-10 | 公告纳入 support corpus | `load_support_corpus`（含公告，不进 BM25）；测试覆盖 |
| C-11 | L1 答案级评估 | 6 项检查 + 3 红线 → 22/22 |

| C-12 | **C1-07 查表数值答案**（B-15 同批语义） | 基于 `tables/3.0.9.json` 生成「100 落在 91~150 区间，最小抽样数量为 8」；测试断言 91~150 / 8 |
| C-13 | **C3-02 废止结论** | 公告 117 不再截断掉废止段 + 由 `mandatory_history` 生成结论（已废止 / 2023-03-01 / GB 55032-2022）；测试断言 |
| C-14 | **语义要点检查 required_facts** | `eval/cases_v0.json` v0.5 加 required_facts；`run_s2.py` 出「语义要点 2/2」；L1 改称「L1 形式」 |
| C-15 | README 检索口径纠错 | 「BM25 + 字符 n-gram 混合检索」→「单路 BM25（2-gram 分词）+ 元数据双路」 |

## 语义阶段新增 backlog（2026-12-14 晚）

| ID | 事项 | 现状 | 下一步 |
|---|---|---|---|
| B-19 | required_facts 覆盖 | **已关闭（C-16）**：v0.6 扩到 14/14 | — |
| B-20 | 多条文答案含 GB 55032 标点噪声（`，。、.` 混用） | 建标库 HTML 来源（B-1） | 与官方文本核对后清洗 |

| C-16 | **B-19 required_facts 全量** | `eval/cases_v0.json` v0.6：14 条应答题全部带 required_facts；语义要点 14/14；conclusion 仅在 dual 路由出现（C2-01/C2-03 不再误带「已废止」结论） |
| C-17 | day0_report / README 口径同步 | day0_report 顶部 v0.5；README 标题改为「边界（平台不收录；客户可私有上传）」 |

## S-3 合同语料 backlog（2026-12-14 起）

| ID | 事项 | 现状 | 下一步 |
|---|---|---|---|
| B-21 | 合同语料进检索 | **已关闭（C-18）**：414 条进索引（总 538）+ source_type 域隔离；合同检索评估集仍待 B-25 | — |
| B-22 | C5「条款冲突裁决」评估集 | **已关闭（C-19）**：`eval/c5_cases.json` 10 条（synthetic 标注）| — |
| B-23 | 条款优先级裁决层 | **规则层已完成（C-19）**：`src/adjudicate/rules.py`；V2 冲突门控/并列客户选择未做 | 留给 V2 |
| B-17 | LLM 接入 | **LLMClient + Mock 已接（C-20）**；**live 通过（C-26，2026-12-14，model=deepseek-flash）** | 已关闭 |
| B-24 | 合同语料官方性核对 | **部分完成（C-21 → C-24）**：SAMR 官方 DOCX 已核对 **13 条**一致（通用 1.5/15.2.1/15.2.2/15.3.1/1.1.1.1/12.2.1/14.1/13.2.1/7.3.2/6.1.2/15.4.1、专用 1.5/15.2）；**415 条中剩 402 条未逐条核对**（口径统一：13 已核 + 402 未核 = 415；旧口径 7/408 已作废） | 需全量核对时再做 |

## S-3.1 已关闭（2026-12-14）

| ID | 事项 | 结果 |
|---|---|---|
| C-18 | **B-21 合同进检索** | 414 条合同 chunk 进索引（124+414=538）；`source_type` + 域路由；标准题污染 10→0；既有 22 条基线无退化；合同元数据补 `binding_status=template` / `not_automatically_binding` / 专用 `blank_template` |
| C-19 | **B-22 / B-23 C5 + 规则裁决** | `eval/c5_cases.json` 10 条（synthetic），`src/adjudicate/rules.py` 裁决 10/10；1 条 pending_v2（不硬答）；每案 decision trace + 原文引用 |
| C-20 | **B-17 LLMClient + Mock** | `src/generate/llm_client.py`（OpenAI-compatible，env 配置）；`MockLLMClient` 测试不联网；语言层改写后仍过 value_fabricated / 条文号校验，失败回退模板；`.env.example` 占位符 |
| C-21 | **B-24 官方抽样核对** | SAMR 合同示范文本库 DOCX 核对 7 条一致（后被 C-24 扩至 13 条；未核 402） |

## S-3.1 之后仍开放

| ID | 事项 | 现状 | 下一步 |
|---|---|---|---|
| B-25 | 合同问答评估集 | **已关闭（C-23）**：`eval/contract_cases_v0.json` 10 条；gate 10/10、hit@8 10/10、首条 9/10、L1 10/10、required_facts 10/10 | — |
| B-26 | C5 与 pipeline 联动（冲突门控） | **范围锁定（2026-12-14）：属 V2，不接入 pipeline、不实现完整冲突门控/并列客户选择**；C5 只出独立裁决报告 `eval/day3_c5_report.md` | 留 V2 规划 |
| B-17 | LLM live 验证 | **已关闭（C-26）**：2026-12-14 live 通过，model=deepseek-flash；`llm_used=True`、`fallback=None`、`schema_errors=[]`、`check_errors=[]`（未记录密钥） | — |

## S-3.2 已关闭（2026-12-14）

| ID | 事项 | 结果 |
|---|---|---|
| C-22 | **B-17 LLM live 入口** | `LLMClient` 读 `.env`（不覆盖已有 env）+ 显式开关 `USE_LLM=true` / `--use-llm`（默认 False）+ 本地 Ollama 允许无 key + `repr`/输出不泄密钥 + `tools/run_llm_smoke.py` 冒烟命令；mock 测试 16 条 |
| C-23 | **B-25 合同问答评估集** | `eval/contract_cases_v0.json` 10 条（含 1 条 synthetic 专用条款）：gate 10/10、hit@8 10/10、首条命中 9/10、L1 形式 10/10、required_facts 10/10；`eval/day4_b25_report.md` |
| C-24 | **B-24 核对扩展** | SAMR 官方 DOCX 核对 **13 条**（C5 + B-25 使用的全部条款）一致；**其余 402 条**标未核验（13/415 已核，402/415 未核）→ `docs/corpus_verification.md` |
| C-25 | 口径清理 | 删除重复 B-17 条目与“未接 LLM”旧描述；B-26 明确为 V2 范围锁定（不接入 pipeline） |
| C-26 | **B-17 LLM live 验证通过** | 2026-12-14，model=`deepseek-flash`（用户本机 `.env`）；结果 `configured=True`、`llm_used=True`、`fallback=None`、`schema_errors=[]`、`check_errors=[]`；密钥未记录/未入库 |

> 范围锁定：C5 规则层保持独立裁决报告，**不接入 pipeline**；完整冲突门控 / 并列展示 / 客户选择属 V2，本轮未做。标准 22 条基线无退化（hit@8 14/14、gate 22/22、L1 形式 22/22、required_facts 14/14）。

## V2 Phase 0（2026-12-14）设计定稿

| ID | 事项 | 结果 |
|---|---|---|
| C-27 | **V2 Phase 0 设计** | `docs/gap_analysis.md` 重写为 V2 最小可演示方案：两库模型 / 检索规则 / 冲突处理 / schema v2 字段 / 评估扩展（C5-tenant、T 组、P 组）/ 最小实现边界 / 接口变更 / P1~P4 计划 / 风险与红线；**只设计不改代码，等确认** |
| C-28 | 文档清理 | README 删除「合同语料尚未建检索评估集」（B-25 已建 10 条）；backlog B-24 口径统一为 **13/402**（废除 7/408）；V2 表替换为 Phase 0 定稿表 |

## V2 Phase 1 已关闭（2026-12-14）

| ID | 事项 | 结果 |
|---|---|---|
| C-29 | **Phase 0 设计补充** | `docs/gap_analysis.md` 增：schema v2 `requirement_key/strictness(结构化)/issuer/scope/duplicate_of/duplicate_status`；**R0 可采性规则**（R0-1~R0-7）；租户安全与生命周期；**MVP 输入范围写死**（文本层 PDF/docx/txt/JSONL，OCR 不做）；C5-tenant/T/P 用例扩展 |
| C-33 | **强制底线护栏（R0-4 强化）** | `admissibility()` 对平台强制底线（`mandatory_engineering_code` + `tenant_id=platform`）走护栏分支：`unverified`/缺失仅告警（`platform_unverified_text` / `mandatory_floor_unverified`），**永不因 unverified 排除**；`manual_review` 仍阻断；非 `in_force` 仍排除。新增 2 条测试（13 条可采性测试）；`gap_analysis` 红线新增⑧「平台强制底线因 unverified 被排除 = 0」 |
| C-32 | **P1 修订：R0-4 语义 + 元数据持久化** | 区分「来源权威性/可采性」与「文本核验状态」：`unverified` 不排除（GB55032 强制底线/GF 合同不受影响），**`manual_review` 才阻断**，客户 unverified 可采但带警告；新增 `official_verified` + `verification_scope`（明确 GB50300 verified 语义 = OCR 修正自检，非逐条对版面）；`source_type` 持久化进 3 份 JSONL；新增 `src/adjudicate/admissibility.py` 纯函数（未接线）；`tests/test_v2_admissibility.py` 13 条 → **133 tests OK**（含 C-33 护栏 2 条；当前总计 145） |
| C-31 | **Phase 0 甲方要求补充** | `docs/gap_analysis.md`：R0-8 甲方明确要求（优先级 **强制底线 > 甲方明确要求 > 更严**）、§2.2 版本/副本规则、schema 6 字段（client_requirement/requirement_source/requirement_id/issued_by/issued_at/written）、输出 `client_requirement_applied` + `standard_reminders[]`、C5-tenant 扩至 12~14 条；`backfill_schema_v2.py` 回填 6 字段默认值（平台 576 条），T 组断言补齐 |
| C-30 | **V2 P1 租户骨架** | 新增 `src/tenancy/registry.py`（tenant_id 白名单 `[a-z0-9_-]{1,32}`、禁私有 `platform`、路径穿越防护、create/list/delete）；`load_corpus(tenant_id)`/`load_support_corpus(tenant_id)` 必填强制过滤；平台库禁止 `client_*` / 私有库必须 `client_*` / 跨租户 chunk 报错；`tools/backfill_schema_v2.py` 回填 576 条平台 chunk；`tools/tenant_admin.py` CLI；`.gitignore` 加 `tenants/` 与 `data/runtime/`；`tests/test_v2_tenancy.py` 11 条（跨租户/平台误收/非法 id/穿越/删租户后不可检索/字段枚举）；122 tests 全绿 |

> P1（133）、P2（145）、P2.5（155）、P2.6（173）、P2.7（191）、P2.8（209）、P3（217）、P3.1（225）与 P4 已通过（236 tests）：`pipeline._run_v2` + manifest + 平台标注 5 条 + R0-2 统一 + requirement_check 规则 + 域过滤下推 + requirement_check 主路由/租户/合同口径/LLM 抽取 + contract_status/定性强制要求 + 完整 gate=conflict/options/客户选择/JSONL 决策日志 + 选项可采性收紧 + 选择后最终结论 + 隐私开关与脱敏；**V2 P1~P4 全部完成**；最终验收报告见 `docs/final_acceptance_report.md`。

## V2 Phase 2 已关闭（2026-12-14）

| ID | 事项 | 结果 |
|---|---|---|
| C-34 | **V2 P2 两库检索合并 + R0-8/R5 + C5-tenant** | `src/v2/search.py::search_libraries(tenant_id, query)`：平台库 + 当前租户库同时检索（不设私有优先；平台库无 `client_*`；隔离守卫抛错）；`src/v2/merge.py::merge_candidates()`：适用性 → R0-4 可采性（unverified 不排除、manual_review 阻断、甲方指定旧版放行+提醒）→ 同版本去重（平台优先/duplicate）→ 版本（甲方指定版本/现行/冲突）→ R0-8 甲方明确要求（强制底线 > 甲方要求 > 无甲方要求取更严；`client_requirement_applied` + `standard_reminders[]` 含 stricter/looser/contract_conflict/tender_conflict/version_status；口头要求 warning；口头/书面冲突提示；未标记上传 advisory + `ask_adopt`）→ R5 严格度（仅 `requirement_key` + 结构化 `strictness`+有效 source；缺失 → conflict_required）→ 缺口互补 → 两边都无 fallback；输出 `gate_hint`（含 `conflict_required`）+ `decision_trace`；**P3 完整 gate=conflict/客户选择/决策日志未做**；`eval/c5_tenant_cases.json` 14 条全部 synthetic，C5-tenant **14/14**；`tests/test_v2_p2.py` 14 条 + 既有全部 → **145 tests** |
| C-35 | **V2 P2.5 端到端接线 + manifest + 平台标注** | Pipeline 租户路径 `_run_v2`：`search_libraries` + `merge_candidates`（平台-only 路径不变；保留标准/合同 `domain()` 路由；`conflict_required` → 安全状态 `gate=fallback`，不强行单一答案）；`src/tenancy/requirements.py`（`tenants/<id>/client_requirements.json` 读写 + `apply_manifest` 接入 `load_corpus/load_support_corpus`；未标记仍 advisory）；`tenant_admin.py mark`（`--source/--id/--by/--at/--written/--contract-conflict/--tender-conflict/--unmark`）；`data/annotations/requirements_v0.json` 人工 5 条平台标注（GB50300 3.0.9 / 3.0.10、GF2017 通用 15.2.1 / 7.3.2、GB55032 4.2.2；`backfill_schema_v2.py` 应用）；R0-2 统一（推荐性国标参考 + `recommended_standard_advisory` + `binding_status`；C5T-13 同步）；`delete_tenant` 一并删除 manifest；`tools/run_v2_query.py`；`tests/test_v2_p25.py` 10 条 → **155 tests OK**；C5-tenant 14/14；`run_baseline/s2/b25/c5` 无退化 |
| C-36 | **V2 P2.6 requirement_check + 域过滤下推** | `src/v2/requirement_check.py::check_requirement()`：自由文本/结构化解析（`DIR_MAP` / `UNIT_RE` / `KEYWORDS` / `CANON_COND`；`extractor` 仅规则失败时调用且不参与比较）；最低标准 = platform `mandatory_engineering_code` 且 `status=in_force`（unverified → warning `mandatory_floor_unverified` / `platform_unverified_text`，仍为底线；多个适用强制全部满足）；判定 below_mandatory_floor(False) / 满足底线(True) + lower_than_recommended / stricter_than_recommended / extra_project_requirement（未提供合同→建议书面确认；禁止说「合同未约定」）；other → null（no_mandatory_baseline / incomparable_cross_system / no_comparable_baseline / baseline_missing_strictness）；输出 minimum_standards/related_standards/differences/contract_note/reminders/warnings/citations/clauses/answer/trace；`search_libraries(..., domain=standard|contract)` 域过滤下推 BM25 predicate（`domain=None` 兼容）；pipeline `_run_v2` 直接传 `domain=dom`；`tools/run_requirement_check.py`（含 validation_errors）；`tests/test_v2_p26.py` 18 条 → **173 tests OK**；C5-tenant 14/14；C5 10/10；标准/B-25 基线无退化 |
| C-37 | **V2 P2.7 requirement_check 接入主 Pipeline + 租户语料 + 合同口径 + LLM 抽取** | `src/v2/requirement_check.py`：`RC_PHRASES` + `is_requirement_check_query`（问句含『能否执行/可以吗』且可解析或含关键词+数值单位；不劫持既有问句）；`check_requirement(requirement, corpus, tenant_corpus, tenant_id, extractor)` 隔离守卫（平台语料不得含 client_* / 异租户；tenant_corpus tenant_id 必须匹配且不含 platform；platform 禁传 tenant_corpus）；最低标准仅 platform 强制（tenant 侧忽略 mandatory）；`_role_for` 区分 `contract`（租户 client_contract / contract_included=true）与 `contract_template`（GF 示范文本仅参考）；无用户合同时 `contract_note`『未提供合同：无法确认合同约定…』（禁止说『合同未约定』）+ `extra_project_requirement`；租户私有规范 role `tenant_standard`/`client_requirement` 及提醒 `stricter_tenant_standard`/`below_client_requirement`；未知但存在合同条文时也给出合同关系提醒；`make_llm_extractor(llm)`（仅规则解析失败调用；只发要求原文；失败回退 `llm_error`/`llm_empty`/`llm_json_invalid`/`not_configured`；忽略 LLM 结论字段）；`Pipeline._run_requirement_check`（`gate`: true/false→answer，null→clarify；输出 `requirement_check{...}` 含 `extraction`；`llm_used=False` 模板答案）；CLI `tools/run_requirement_check.py --tenant/--use-llm`；`tests/test_v2_p27.py` 18 条 → **191 tests OK**；C5-tenant 14/14；S-2/B-25 基线无退化 |
| C-38 | **V2 P2.8 合同状态补全 + 定性强制要求** | `requirement_check.py`：`has_contract`（租户 `client_contract`/`contract_included=true`）；`contract_status`（`not_provided`/`provided_no_match`/`provided_match`/`provided_incomplete`，完整性由 manifest `contract.complete` 或 chunk `contract_complete=true` 判定）；`_contract_block` 按状态输出 `contract_note`（未提供合同『未提供合同：无法确认合同约定』；无匹配『在已提供合同文件中未找到该事项』+ `contract_clause_not_found`；匹配引具体文件/条款；未声明完整『以已提供文件为限』）；GF 示范文本仍 `contract_template` 仅参考；A 判定不变；`_parse_qualitative`/`_parse_qualitative_struct`（组件 included/excluded/explicit_only）；定性判定走 platform `mandatory_engineering_code` 的 `required_components`（`data/annotations/obligations_v0.json`，GB55032-2022#4.2.2 = 主控项目、一般项目；`backfill_schema_v2.py` 回填）；`is_requirement_check_query` 扩展要求结构短语（不依赖数值/单位/关键词）；`below_mandatory_floor`/`ok`/`qualitative_incomplete`/`qualitative_unrecognized`/`no_qualitative_obligation`；`need_manual_review`；LLM 抽取支持 components 映射；**未知组件（含未知+已知混合）或非 list 的 included/excluded 整体拒绝（qualitative_unrecognized），不静默过滤**；结论不采信；`src/tenancy/requirements.py` 增 `load_contract_manifest`/`set_contract_completeness`；`tenant_admin.py contract`；pipeline/CLI 输出 `has_contract`/`contract_status`/`need_manual_review`；`tests/test_v2_p28.py` 18 条 → **209 tests OK**；C5-tenant 14/14；C5 10/10；更新 `tests/test_v2_p25.py`/`test_v2_p27.py` 定性路由断言 |
| C-39 | **V2 P3 完整冲突并列 + 客户选择 + 决策日志** | `src/generate/schema.py`：`GATES` 增 `conflict`；conflict 校验（`conflict_without_options` / `conflict_with_clauses` / `conflict_with_citations` / `option_missing:*` / `option_inadmissible_without_reason`）；`src/v2/merge.py`：冲突组收集 `conflicts[]`（version_conflict / strictness_missing / strictness_missing_vs_floor / equal_strictness_tie，含 candidates 与 floor）；`src/v2/decisions.py`：`build_options()`（全字段 + 低于强制底线标 `admissible=false`/`lower_than_mandatory_floor`）、`new_decision_id()`、`log_conflict()`（写 `data/runtime/decisions/<tenant>/<YYYY-MM-DD>.jsonl`，字段 decision_id/ts/tenant_id/trace_id/query/gate/conflict_options/chosen_option_id/chosen_by/reason/citations/latency_ms + previous_choice）、`record_choice()`（admissible 校验，拒绝低于底线选项；追加新记录可改选）、`load_decision()`（按 decision_id 回放最新记录）、`find_previous_choice()`；`Pipeline._run_v2`：conflict_required → `gate="conflict"`、`options`/`conflict_options`/`decision_id`/`previous_choice`、clauses/citations 为空、不输出单一结论；`tools/run_v2_query.py` 输出键补 options/decision_id/previous_choice；新增 `tools/run_v2_choose.py`（--show / --option --by --reason / --query --previous）；`tests/test_v2_p3.py` 8 条 + 更新 `tests/test_v2_p25.py` 冲突断言 → **217 tests OK**；C5 10/10；C5-tenant 14/14；既有 42 条基线无退化 |
| C-40 | **V2 P3.1 可采性收紧 + 选择后最终结论** | `decisions.py`：`_admissible_against_floor()`（非 floor 选项须证明等于/高于 floor；`lower_than_mandatory_floor` / `unverifiable_against_mandatory_floor`：strictness 缺失、方向/单位/条件不同、定性 required_components 不可比；floor 始终 admissible）；`build_options()` 使用该判定；`record_choice()` 继续拒绝 `admissible=false`；新增 `resolve_decision()`（record_choice → `compose_choice_answer` 确定性模板 + clauses/citations/chosen_option/decision_id/reminders（`client_choice_applied` + alternative 项含 admissible/reason）；不调用外部 LLM，`llm_used=False`；追加 resolved 记录）；`find_previous_choice()` 返回 `chosen_option/answer/citations/resolved`；`Pipeline.apply_choice()`；`tools/run_v2_choose.py --resolve/--answer`；`tests/test_v2_p3.py` 更新（strictness=None 不可选、改选不可选被拒）；`tests/test_v2_p31.py` 8 条 → **225 tests OK**；C5 10/10；C5-tenant 14/14；42 条基线无退化 |
| C-41 | **V2 P4 隐私开关 + 脱敏** | `src/generate/privacy.py`：`ALLOW_EXTERNAL_LLM_FOR_PRIVATE`（默认 false）；`llm_privacy_decision(tenant_id, use_llm, base_url)`（本地 URL → local_model_allowed；platform → platform_content_allowed；flag true → explicit_allow_external_private；否则 privacy_blocked_external_llm）；Pipeline `_try_llm` 与 `_run_requirement_check`、`tools/run_requirement_check.py --tenant --use-llm` 统一调用；`src/generate/redact.py`（`redact_text`/`redact_obj`：Authorization/Bearer/sk-/api_key/手机号/身份证号/邮箱，幂等）；`decisions.append_decision` 写入前脱敏、`find_previous_choice` 用脱敏 query 比对；`llm_client` 异常信息经 `redact_text`；`.env.example` 增 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false`；`tests/test_v2_p4.py` 11 条 → **236 tests OK**；C5 10/10；C5-tenant 14/14；42 条基线无退化 |
| C-42 | **后端短回答（回答层收敛；前端冻结不改）** | `pipeline.py`：新增 `select_primary_indices()` 确定性主依据选择（锚点：查表条文 / 废止公告 / V2 甲方明确要求胜出项；其余 coverage→score；第二条须 score≥0.7×最高分，沿用 MULTI_RATIO；LLM 不参与）；`answer` 改为「1~2 主依据 + 其余依据见依据栏」（有模板结论时沿用：`结论：… 主依据：…` / 查表 / 废止结论；无结论时用最高相关主依据条文作答）；新增 `primary_citations` / `supporting_citations` / `answer_full`（旧完整拼接供评估审计）；`clauses`/`citations` 完整保留；不改 `MULTI_RATIO`/`MULTI_CAP`/门控阈值；`_try_llm` 仅允许引用主依据条文且数值校验限定主依据（防 LLM 塞入辅助条文）；`requirement_check`/`gate=conflict`/`fallback` 语义不变；required_facts 口径明确为「主回答+完整依据」（`evidence_text`），未删事实：S-2 answer-only 11/14（C1-05/C2-01/C3-05 事实位于辅助依据）→ 主回答+完整依据 14/14；B-25 answer-only 10/10；`tests/test_short_answer.py` 8 条（两问题回归 Q1 919→159 字/Q2 1085→390 字、primary/supporting、平台 fallback 不变、LLM 不得引辅助条文）→ **244 tests OK** |
| C-43 | **V3 单 Agent（LLM 主链路）** | 新增 `src/agent/agent.py` + `src/agent/__init__.py`（`Agent.run/check/run_requirement/check_requirement/apply_choice`、`agent_enabled()`；`AGENT_ENABLED` 默认 true）；链路 LLM Planner（严格 JSON action 协议，非 function calling）→ 确定性工具（复用 `Pipeline.run(allow_requirement_route=False)` / `requirement_check`（规则自由文本优先，Planner `requirement_fields` 仅规则解析失败作 extractor fallback） / V2 merge 冲突 options）→ LLM Synthesizer（只读主依据观测；短回答；不新增数字/条文号/标准号/日期）→ Verifier（schema、引用三校验、数值一致、条文号/标准号/日期白名单、主依据与依据栏提示、requirement 结论一致、工具字段未被修改；失败重试 1 次→确定性回退）；`gate=conflict` 跳过 Synthesizer（LLM 不得选边）；`gate=fallback/clarify` 确定性回退不放宽门控；输出标准字段 `answer/clauses/citations/primary_citations/supporting_citations/llm_used/answer_llm_used/llm_roles/model/tool_trace/fallback/gate`；未改强制底线/甲方要求优先级/R0/R5/阈值/coverage/域路由/引用校验/数字校验；隐私每次 LLM 调用走 `llm_privacy_decision`（私有租户+外部默认 `privacy_blocked_external_llm`；本地放行；`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 显式允许最小必要内容）；`web/server.py` 三个 API 接入 Agent（仅后端，`web/static` 未改）；`tools/run_agent_smoke.py`（默认离线；`--use-llm` live）；live smoke：`deepseek-flash` A1/A2 145/152 字 8 citations 0 回退、A3 `executable=false` 引 `GB55032#4.2.2`、A4/A5 仍 `gate=fallback` 保持门控；新增 `tests/test_agent.py` 21 条 + `tests/test_agent_web.py` 4 条 → **269 tests OK**；42 基线/C5/C5-tenant 不退化 |
| C-44 | **V3.1 前端 Agent 状态显示 + 端口独占** | 前端（不重做样式，保持白底黑字高对比）：`web/static/app.js` 按真实字段 `result.llm_used / model / llm_roles / answer_llm_used / fallback / tool_trace` 动态显示 assistant 消息 meta（LLM · model · planner + synthesizer 或 规则回退 · fallback）；新增侧栏 Agent 状态块（Agent ON/OFF、LLM 配置/模型（无 key → 未配置）、资料域、隐私限制）；assistant/要求判断结果增加“查看 Agent 步骤”折叠区（只展示 tool_trace 步骤/状态，不展示隐藏推理）；`privacy_blocked_external_llm` 显示“私有内容未外发，已回退规则”；去掉静态 RULE ENGINE / 不调用外部 LLM 文案；`/api/bootstrap` 增 `app.agent`（enabled/llm_configured/model/local_model/provider/external_allowed_for_private，兼容保留 app.privacy 旧字段）；不改 P4 隐私与 demo-acme 默认租户；`web/server.py` 加 `SingleBindHTTPServer`（allow_reuse_address=False + SO_EXCLUSIVEADDRUSE），同端口第二次启动报 `PORT_IN_USE` 退出码 2，不杀进程；`web/start_ui.bat` errorlevel 提示 + 可选端口；新增 `tests/test_v3_ui_agent_status.py` 10 条 + `tests/test_web_server_port.py` 4 条；live smoke 增 exact P1 与 demo-acme 隐私阻断报告；浏览器 Edge headless 实测留档 `eval/ui_agent_browser_check.json`；→ **283 tests OK**；未改强制底线/甲方优先级/R0/R5/检索门控/引用与数字校验/隐私策略 |
| C-45 | **V3.1 收尾：代码/测试/数据/文档口径统一** | UI 测试数：`web/server.py::_tests_count()` 改读最新 `eval/acceptance_v3/*unittest*.log`（当前 283，非硬编码；Edge 刷新页面验证 `#sideTests=283`，留档 `eval/ui_tests_count_browser_check.json`）；新增 `docs/v3_final_acceptance.md`（Agent 链路、live smoke、前端真实字段、端口互斥、required_facts 新口径、42 基线/C5/C5-tenant、数据缺口）；`docs/final_acceptance_report.md` 顶部标注为 V2 历史报告；`docs/known_data_gaps.md` 更新为 V3.1 283 口径并保留 V2-22/B-1/B-24/V2-19/V2-20；README 更正技术栈（标准库 HTTP，非 FastAPI）、LLM 主链路与 `AGENT_ENABLED`/`USE_LLM` 关系、V3.1 前端状态、S-3.1/2026-12-14 进度标历史、增加 UTF-8/PowerShell 验收命令；`web/README.md` 同步；`tests/test_v3_ui_agent_status.py` 两条 demo-acme 测试改为干净环境临时创建/清理、已有 demo 不删除（干净环境 283 pass / 0 skip）；`tools/run_s2.py` 入口 stdout/stderr reconfigure UTF-8（GBK 控制台不因 ⊆ 抛错；其余验收脚本 GBK 实测通过）；→ **283 tests OK**；未改规则/门控/引用与数字校验/隐私策略 |

# V2 Gap Analysis 与最小可演示方案（Phase 0：只设计，不实现）

> 状态：**V2 Phase 0 设计定稿 + P1 租户骨架 + P2 两库检索合并 + P2.5 端到端接线 + P2.6 requirement_check 规则与域过滤下推 + P2.7 接入主 Pipeline / 租户语料 / 合同口径 / LLM 仅抽取 + P2.8 合同状态补全与定性强制要求判定 + P3 完整 gate=conflict / options[] / 客户选择 / JSONL 决策日志 + P3.1 选项可采性收紧与选择后最终结论 + P4 隐私开关与脱敏已完成（2026-12-14，236 tests）**；**V2 P1~P4 全部完成**（最终验收报告见 `docs/final_acceptance_report.md`）。
> 约束：V2 仍**保持单 Agent**（节点 / 模块分层，不引入多 Agent，理由见 §9）。
> 基线：v0.8（S-3.2 收尾）—— 索引 538（规范 124 + 合同 414）；标准 22 条无退化（hit@8 14/14、gate 22/22、L1 形式 22/22、required_facts 14/14）；
> C5 规则裁决 10/10（独立报告，未接入 pipeline）；B-25 合同问答 10/10；B-17 LLM live 通过（deepseek-flash）；SAMR 核对 13/402。

---

## 0. 一页设计（最小可演示方案）

**一句话**：把「一个全局语料库」升级为「**平台基准库 + 客户私有库** 的两库模型」，两库同时检索、按强制底线/更严/互补合并，
规则判不了的冲突**并列展示、客户选择、写入决策日志**；先用本地目录模拟租户，不做账号体系、上传 UI 与多租户 SaaS。

| 维度 | V2 Phase 0 设计（最小可演示） | 明确不做（本轮 & V2 Phase 0） |
|---|---|---|
| 租户 | `tenant_id` 字段 + 本地 `tenants/<tenant_id>/` 目录模拟；代码硬过滤 | 账号体系 / 登录 / 权限后台 / 上传 UI / 多租户 SaaS |
| 两库 | 平台基准库（platform，公共）+ 客户私有库（tenant）；**客户规范只进私有库** | 私有内容并入平台公共库；跨客户可见；客户间共享 |
| 检索 | **两库同时检索** → 适用性 / 强制底线过滤 → 同等适用取更严 → 缺口互补 → 两边都无则拒答 | 「私有库优先」策略；用相似规范替代缺失依据 |
| 冲突 | 规则能判自动判（复用 C5 rules）；判不了 → `gate=conflict` 并列展示 → 客户选择 → 决策日志 | LLM 判优先级；低底线选项「仅供参考」放行 |
| 披露 | 每条候选带 标准号/版本/条款/发布机关/生效日期/适用范围/效力层级/来源 | — |
| 隐私 | 客户私有内容**默认不发给外部 LLM**；需显式开启或用本地模型 | 默认把私有资料外发；复用 Hermes 自身模型凭证 |
| 输入 | 文本层 PDF / docx / txt / JSONL；扫描件 OCR 不做，失败进 `manual_review` | 扫描件 OCR、图片 / 图纸识别 |
| 安全 | `tenant_id` 白名单 `[a-z0-9_-]`、禁止私有租户用 `platform`、路径穿越防护；删除租户即不可检索 | 账号体系 / 权限后台 / 多租户 SaaS |
| 评估 | C5 扩展到「客户规范 vs 平台规范」冲突；租户隔离与隐私测试为红线 | 完整合同审查 / 法律意见 / 造价结论 |

---

## 1. 两库模型（platform 基准库 + tenant 私有库，租户隔离）

| 项 | 内容 |
|---|---|
| **现状** | 只有一份全局语料（规范 124 + 合同示范文本 414 进索引；公告/说明在 support corpus），**没有 tenant 概念**；`source_type` 只有 `standard` / `contract_template` |
| **V2 目标** | 每个 chunk 必带 `tenant_id`：平台基准库 `tenant_id="platform"`，客户私有库 `tenant_id="<tenant>"`。客户可上传：地方标准（DBJ 等）、企业标准（Q/ 等）、客户合同（含专用条款）、施工组织设计、验收记录等 |
| **隔离红线** | ① 检索/读取**必须带 tenant_id 过滤**（代码硬约束，不是提示词）；② **客户规范只进私有库**，默认不并入平台公共库、不跨客户可见；③ 写平台库的接口在 V2 不存在（从接口层关闭回流） |
| **租户安全与生命周期** | ① `tenant_id` 仅允许 `^[a-z0-9_-]{1,32}$`；② **私有租户禁止使用 `platform`**（保留给平台基准库）；③ 路径必须落在 `tenants/<id>/` 内（`resolve()` 后校验前缀，防 `../` 穿越）；④ `tenants/` 与 `data/runtime/decisions/` 加入 `.gitignore`；⑤ 提供**删除租户命令**：删 `raw/parsed/index/logs`（含决策日志）后该租户**不可检索**；⑥ 平台库加载器遇到 `tenant_id != platform` 直接报错；私有库加载器遇到非本租户 chunk 直接报错 |
| **MVP 输入范围（写死）** | 仅文本层 `PDF` / `docx` / `txt` / `JSONL`；**扫描件 OCR 不做**；解析失败进 `manual_review` 并给错误码（不静默丢弃） |
| **最小实现** | 本地目录 `tenants/<tenant_id>/raw/` 放文件 → 按文档类型选解析器（标准条文 / 合同条款 / 施组）→ 产物写 `tenants/<tenant_id>/parsed/*.clauses.jsonl`（不进平台 `data/parsed/`）；失败进 `manual_review` 列表并给出错误码 |
| **数据布局** | `data/parsed/*.jsonl`（平台）与 `tenants/<id>/parsed/*.jsonl`（私有）分开存放；加载器只接受 `tenant_id` 参数，不存在「全量加载」入口 |
| **验收（红线）** | 跨租户读取/检索命中 = **0**；私有内容出现在平台库 = **0 条**；删除租户后其 chunk 与日志全部不可检索 = 0 残留 |
| **风险** | 客户文档 OCR 质量不可控 → 沿用 `ocr_fixed` / `manual_review`；涉密文档不得出内网 → LLM 调用默认禁用 / 本地模型（见 §6） |

## 2. 检索规则（两库同时检索 → 底线/更严/互补 → 拒答）

固定顺序（**每一步都可复跑，规则确定性**）：

1. **两库同时检索**：平台基准库 + 当前 `tenant_id` 的私有库各跑一次（不设「私有优先」）；结果各带 `tenant_id` 与来源。
2. **适用性过滤**：按 `jurisdiction` / 专业 / 部位（可从 query + 元数据）滤掉不适用的条文；`status!=in_force`（已废止/被替代）不进候选。
3. **强制底线过滤**：`authority_level=mandatory_engineering_code`（GB 55032 等强制性工程建设规范）是底线；任何库的条文都**不得低于底线**（低于底线者标 `admissible=false`，见 §3）。
4. **同等适用下取更严**：同一事项（可对齐的 `clause_no` / 主题）两库都覆盖时，取更严的一方；更严的判定由**显式元数据/规则**给出，不由 LLM 推断（无元数据 → 进入 §3 冲突并列，不硬判）。
5. **缺口互补**：两库覆盖的条项不同 → 合并成完整清单（各条保留出处），不互相覆盖。
6. **两边都无 → 拒答（fallback）**：**不得用相似规范替代**（例如缺 DBJ 条文时，不能拿国标相似条文冒充地方标准结论）。

### 2.1 R0 可采性规则（任何候选在合并/更严之前先过；规则确定性）

| 规则 | 内容 |
|---|---|
| **R0-1 强制底线** | `authority_level=mandatory_engineering_code`（GB 55032 等强制性工程建设规范）始终有效；任何库、任何约定都不得低于底线 |
| **R0-2 约束力来源（P2.5 统一口径）** | **平台推荐性国标默认「参考」**：可参与同等适用下的更严比较，但胜出时必须标「推荐性」（`binding_status=recommended` + warning `recommended_standard_advisory`）；**客户未标记上传规范** → 仅 `advisory`（不自动胜出）；**甲方明确要求优先于推荐性标准**（但不得低于强制底线）；**低于强制底线不可采用**（`admissible=false`）。推荐性国标 / 地方标准 / 企业标准须被合同、设计文件或主管部门明确采用（`contract_included=true` 或 `adopted_by`）或依规适用才作约束性依据 |
| **R0-3 企业标准未纳入合同** | 客户企业标准未纳入合同 → `advisory`，不能自动压过平台标准/合同约定；要胜出必须走 `conflict` 并列 + 客户选择 |
| **R0-4 可采性（2026-12-14 修订）** | **来源权威性 / 可采性 与 文本核验状态 分离**：<br>· `status != in_force`（过期/被替代）、`jurisdiction` 不适用 → 排除；<br>· **`manual_review` 才阻断**（人工待复核 → 不可采）；<br>· **`unverified` 不排除**：平台权威来源（`tenant_id=platform`，含 GB 55032 强制底线、GF 合同）**不得仅因 unverified 被排除**；**`unverified` 只是质量警告，任何规则不得据此排除平台强制底线**（强制规范底线**永不被核验字段过滤**）；<br>· 客户上传 `unverified` → 可作参考 / 甲方要求，但必须带警告；<br>· 若用户明确追问被排除条，进 `conflict` 并标原因，不静默采用 |
| **R0-5 同标准同版本重复** | 同一标准号 + 同一版本同时存在于平台库与私有库 → **平台优先**（平台为权威文本）；客户副本标 `duplicate_of=<平台 chunk_id>`、`duplicate_status=duplicate`，不进入并列候选 |
| **R0-6 版本冲突** | 同标准号不同版本、无法按 `effective_from`/`status` 判定现行有效版本 → `conflict`（两版并列 + 日期），不硬判 |
| **R0-7 strictness 缺失** | 两库同事项需要比较「更严」但任一方无结构化 `strictness` → **不硬判，进 `conflict`** |
| **R0-8 甲方明确要求（优先级）** | 非强制范围内按**甲方明确要求**执行（即使来自未纳入合同的企业标准，也作为项目要求）；**优先级：强制规范底线 > 甲方明确要求 >（无甲方明确要求时）同等适用取更严**。<br>· 低于强制底线 → `admissible=false`，不能作合规结论；<br>· 与合同/招标文件冲突 → 按甲方展示 + `standard_reminders[]` 提示需书面变更/确认；<br>· 口头要求（`written=false`）→ 记录并提示补书面确认；<br>· 上传规范未标记为甲方要求 → 仅参考（advisory）并**询问是否采纳为甲方要求** |

### 2.1.1 A 规则 requirement_check（P2.6；用户要求可执行性判定）

| 项 | 规则 |
|---|---|
| **输入与抽取** | 用户要求**自由文本优先**（或结构化 dict）；规则正则抽取 `requirement_key` / 方向（min 越大越严 / max 越小越严 / exact）/ 数值 / 单位 / 条件；无法解析 → `unparsed_requirement`，缺方向/数值/单位/条件 → `missing_structure`；可选 `extractor`（LLM）**只做抽取**，且仅在规则解析失败时调用；**最终比较全部用规则** |
| **最低标准（强制底线）** | 仅 `platform` 的 `authority_level=mandatory_engineering_code` 且 `status=in_force`；**`unverified` 仍保留为底线**，只产生 warning（`mandatory_floor_unverified` / `platform_unverified_text`）；**多个适用强制条款时全部满足** |
| **判定** | 低于强制底线 → `executable=false` + `reason=below_mandatory_floor`（引强制标准）；等于/高于底线 → `true`；低于平台推荐性标准（但满足底线）→ `true` + reminder `lower_than_recommended`（低于推荐性标准）；高于推荐性标准 → `true` + `stricter_than_recommended`（更严格）；**未提供合同**但满足底线 → `true` + `contract_note` + `extra_project_requirement`（额外项目要求 / 建议书面确认）；**没有用户合同时只能说「未提供合同：无法确认合同约定」，不得说「合同未约定」**；无可比基线 / 跨体系 → `executable=null`（`no_mandatory_baseline` / `incomparable_cross_system` / `no_comparable_baseline` / `baseline_missing_strictness`） |
| **输出** | `executable`(true/false/null) · `reason` · `minimum_standards[]` · `related_standards[]` · `differences` · `contract_note` · `reminders` · `warnings` · `citations` · `clauses` · `answer` · `trace` |
| **引用校验** | `clauses/citations` 继续过 `verify_citations`（存在性/集合内/支持性）与 `check_value_fabricated`；CLI `tools/run_requirement_check.py` 输出 `validation_errors` |
| **边界（未做）** | 平台数值型强制基线目前为 0（GB55032 仅 `4.2.2` ordinal 1 标注）→ 纯数值要求常判 `no_mandatory_baseline`（backlog V2-22）；P2.7 已接入 Pipeline 主路由与租户语料（见下） |

> **域过滤下推（P2.6）**：`search_libraries(tenant_id, query, top_k, domain=None)` 将 standard/contract 域过滤下推到 BM25 `predicate`（只对目标域排序取 top_k），避免 P2.5 在 pipeline 内先检索 top8 再过滤导致「top8 被另一域占满」的漏召回；`domain=None` 保持旧行为（backward compat）。

**P2.7 接入主 Pipeline 与合同口径 / P2.8 合同状态与定性要求**：

| 项 | 规则 |
|---|---|
| **路由** | `is_requirement_check_query(q)`：问句含『能否执行 / 可以吗 / 可不可以 / 是否可行 …』类短语 且（规则可解析 或 含已知事项关键词+数值单位）→ `Pipeline._run_requirement_check()`（统一入口，平台-only 与租户 Pipeline 都走）；**平台-only 普通问答路径不变**；`executable=true/false` → `gate=answer`（过 `validate_output` + `verify_citations` + `check_value_fabricated`），`executable=null` → `gate=clarify` |
| **语料与隔离** | 最低标准**只看 platform 强制规范**（tenant 语料中即使 `authority_level=mandatory` 也不作底线）；相关/合同提醒可看平台推荐性 + **租户私有库**；平台语料出现 `client_*` 或非 platform `tenant_id` → `ValueError`；租户语料 `tenant_id` 不符或混入 platform chunk → `ValueError`；跨租户不可见（测试：平台/其他租户输出无本租户 chunk） |
| **合同口径（P2.8 contract_status）** | `source_type=contract_template`（GF-2017-0201 示范文本）→ `role=contract_template`，**只作参考，不算用户合同**；只有租户 `client_contract` 或 `contract_included=true` 的明确纳入合同 → `role=contract`（算合同约定）。`has_contract` 只看租户私有库；`contract_status` 枚举：`not_provided`（没提供合同 → `contract_note`『未提供合同：无法确认合同约定…』，**不得说「合同未约定」**）；`provided_no_match`（提供且声明完整但未找到 →『在已提供合同文件中未找到该事项…』+ `contract_clause_not_found`）；`provided_match`（有匹配 → 引用具体文件/条款，如《doc_title》（doc_id）第 clause_no 条）；`provided_incomplete`（提供了但未声明完整（manifest `contract.complete` / chunk `contract_complete=true` 均未声明）→ 只能说『已提供合同文件未声明完整，以下结论以已提供文件为限：…』）。完整性声明：`tenant_admin.py contract <id> --complete true|false`（存 `tenants/<id>/client_requirements.json` 的 `contract` 字段）。**不改变 A 判定** |
| **定性强制要求（P2.8）** | `is_requirement_check_query` 扩展：含『可以吗/能否执行』或『甲方要求/取消/不验收/免验/只验收/只按/不得验收…』要求结构短语即进入 requirement_check（**不依赖数值、单位或已知关键词**）；`data/annotations/obligations_v0.json` 给 `GB55032-2022#4.2.2` 标注 `required_components=["主控项目","一般项目"]`（回填进平台 chunk）；`只验收一般项目 / 取消主控项目 / 不验收主控项目 / 只验收主控项目` → `executable=false` + `reason=below_mandatory_floor` + 引 `GB55032-2022#4.2.2`；主控+一般均验收 → `true`；只提部分组件（无只/取消语义）→ `null`（`qualitative_incomplete`，需人工，`need_manual_review=true`）；识别不了的定性要求 → `null`（`qualitative_unrecognized`，需人工，**不退回普通问答**）；LLM 只能抽取/映射到组件目录：**任一组件不在目录内（含未知+已知混合）或 included/excluded 不是 list → 整体拒绝**（`qualitative_unrecognized`，不静默丢弃），**不决定结论** |
| **LLM 抽取（可选）** | `make_llm_extractor(llm)` 仅在规则解析失败时调用一次（`Pipeline(use_llm=True)` / CLI `--use-llm`；默认 False 走规则）；只发**用户要求原文**（不发私有库条文）；LLM 失败/空/坏 JSON/未配置 → 回退规则（`llm_fallback`=`llm_error`/`llm_empty`/`llm_json_invalid`/`not_configured`）；**LLM 返回的 `executable`/`verdict` 等结论字段一律忽略**，比较判定全部规则 |
| **输出** | 顶层 `gate/answer/clauses/citations/executable/reason/contract_note/standard_reminders/decision_trace` + `requirement_check{executable, reason, parsed, minimum_standards, related_standards, uncomparable, differences, contract_note, reminders, warnings, citations, extraction{llm_used,source,fallback}}`；CLI `tools/run_requirement_check.py --text ... [--tenant id] [--use-llm] [--json '{...}'] [--full]` 带 `validation_errors` |

### 2.2 同标准多版本 / 重复副本

| 情形 | 处理 |
|---|---|
| 同标准**同版本**（平台 + 私有各一份） | **平台已核验文本优先**（仅解决底本选择，不改变适用性）；客户副本标 `duplicate_of=<平台 chunk_id>`、`duplicate_status=duplicate`，不进入并列候选 |
| 同标准**不同版本**，甲方明确要求某版本 | 采用甲方要求的版本，并在 `standard_reminders[]` 提醒该版本的现行 / 失效状态（已被替代 / 废止 / 部分废止） |
| 同标准**不同版本**，无甲方明确要求 | 按 `status=in_force` 的现行版本；无法判定哪版现行（或均现行/均有效）→ `conflict`（两版并列 + 生效日期） |

| 项 | 内容 |
|---|---|
| **现状** | `domain()` 只做标准/合同二域隔离；无 tenant、无适用性、无底线合并、无缺口互补 |
| **最小实现** | 新增 `search_libraries(tenant_id, query)` 返回 `{platform_hits, tenant_hits}`；`merge_candidates()` 按 1–6 执行并输出 `decision_trace`（每步命中/过滤/保留 + 理由）；合并结果进现有 `format/generate` |
| **平台边界** | **平台基准库不主动收录地方/企业标准**（B-11 口径不变）；客户可私有上传 |
| **验收** | 构造评估集：两库命中合并/取更严/互补/拒答各 ≥3 条；「两边都无 → fallback」红线 = 100%（不得给相似替代）；旧 22 条 + B25 10 条不退化 |

## 3. 冲突处理（规则自动判 → 判不了并列展示 → 客户选择 → 决策日志）

```
候选 → [规则裁决] ── 可判 ──→ gate=answer（胜出依据 + 原文引用 + trace）
                 └─ 判不了 ─→ gate=conflict（并列展示，不输出单一结论）
                                  └→ 客户选择 → 写决策日志 → 才可生成结论
```

- **能判的自动判**：复用 `src/adjudicate/rules.py`（R1 强制底线 / R2 1.5 优先顺序 / R2b 专用>通用 / R3 推荐性未约定不约束 / R4 同类最新签署）；
  新增 V2 规则：R5 两库同事项取更严（需显式 `strictness` 元数据）；R6 平台强制规范 vs 客户规范 = 底线规则（客户可更严，不可更低）。
- **判不了的**（规则无元数据 / 同日同类型 / 两库同等适用但无法比较严宽）→ `gate=conflict`，输出 `options[]`，**每条必须带**：
  标准号 / 版本 / 条款号 / 发布机关 / 生效日期（含失效日）/ 适用范围（jurisdiction）/ 效力层级（authority_level + binding_status）/ 来源（source + verification_status）/ 原文 text。
- **低于强制底线的选项**：`admissible=false` + `admissible_reason="lower_than_mandatory_floor"`，**标不可采用**，不能被选为结论依据。
- **客户选择**：写出 `chosen_option_id` + `chosen_by` + `reason` 到决策日志（V2-4）；同一冲突再次出现时先展示上次选择（可改选）。
- **不硬答红线**：`gate=conflict` 时**不得输出单一结论**（答案体只列并列项与差异点）。
- **输出必含字段**（应用了甲方要求时）：
  - `client_requirement_applied: bool` —— 本次结论是否按甲方明确要求得出；
  - `standard_reminders[]` —— 相关规范提醒：`{ref, doc_id, clause_no, relation: "stricter"|"looser"|"contract_conflict"|"tender_conflict", note}`（更严 / 更宽 / 合同冲突 / 招标冲突，供甲方知晓风险）；
  - **合同/招标冲突识别口径（MVP，P2.5）**：`contract_conflict` / `tender_conflict` 由**人工 manifest 标记**（`tenants/<id>/client_requirements.json`，`tenant_admin.py mark --contract-conflict / --tender-conflict`，或后续基于 `requirement_key` 的检测）；**MVP 不伪装成自动检测**（backlog V2-19）；
  - `client_requirement: {requirement_id, requirement_source, issued_by, issued_at, written}` —— 留痕（口头要求 `written=false` 时附「请补书面确认」提示）。
- **未标记为甲方要求的上传规范**：仅 `advisory`（参考），输出 `ask_adopt: true` 询问「是否采纳为甲方要求？」；未确认前不按甲方要求执行、不自动胜出。
- **评估**：C5 已建 10 条（C5-01~10，合同文件间冲突，`eval/c5_cases.json`）；V2 扩展 **C5-tenant**（客户规范 vs 平台规范，见 §5）。

## 4. 数据字段（chunk schema v2；全部可选字段向后兼容）

| 字段 | 类型 | 取值 / 枚举 | 说明 |
|---|---|---|---|
| `tenant_id` | string | `"platform"` / `"<tenant>"` | **必填**；平台基准库为 `platform` |
| `source_type` | enum | `standard` / `contract_template` / `client_standard` / `client_contract` / `client_design` / `client_other` | 兼容现有值；`client_*` 只能出现在私有库 |
| `authority_level` | enum | `mandatory_engineering_code` / `national_standard` / `industry_standard` / `local_standard` / `enterprise_standard` / `model_contract` / `client_document` | 强制规范是底线 |
| `jurisdiction` | string | `CN` / `CN-<省缩写>` / `enterprise:<id>` / `project:<id>` | 适用性过滤依据 |
| `version` | string | 如 `2013` / `2022` / `2017` / `DBJ/T 15-xxx-2023` | V2 起与现有 `doc_version` 并存（`version` 为 v2 必填，回填自 `doc_version`） |
| `effective_from` / `effective_to` | date / null | `YYYY-MM-DD` | 已在用；继续作为检索前过滤条件 |
| `status` | enum | `in_force` / `partially_superseded` / `abolished` / `draft` | 非 `in_force` 不进候选 |
| `mandatory` | bool | `true/false` | 该条是否强制性条文（与 `authority_level` 配合） |
| `contract_included` | bool | `true/false` | 合同是否约定采用该标准/条文（推荐性标准只有被约定采用才约束合同） |
| `verification_status` | enum | `verified` / `unverified` / `manual_review` | **文本核验工作流状态**：`verified`=已完成来源级核验/修正自检并登记（**不宣称逐条等于发布版面**）；`unverified`=未做；`manual_review`=待人工复核（**唯一阻断项**） |
| `official_verified` | bool | `true/false` | 是否与**官方发布版**比对过（GB 50300 全部为 false：来自官方 PDF 文字层+OCR 修正自检，未逐条对照版面；GB 55032 全部 false；GF 仅 13 条抽样 true） |
| `verification_scope` | enum/string | 见下 | 核验方式说明：`official_pdf_ocr_fixed_self_check`（GB50300）/ `third_party_html_jianbiaoku`（GB55032）/ `samr_official_sample_check`（GF 13 条）/ `none` |
| `binding_status` | enum | `mandatory` / `recommended` / `template` / `client_binding` | 强制 / 推荐 / 示范文本模板 / 客户合同约定 |
| `requirement_key` | string / null | 如 `concrete_strength_grade`、`defect_liability_period` | 跨库同事项对齐键；`null` = 未标注 → **不做更严比较，进 conflict** |
| `strictness` | object / null | `{direction: "min"|"max"|"exact", value: number, unit: string, condition: string, source: "manual"|"synthetic"|"rule"}` **或** `{ordinal: int, source: ...}` | **结构化严格度**；无 `strictness` → conflict 不硬判；`source` 记录来源（人工/合成/规则） |
| `issuer` | string | 如 `住房和城乡建设部` / `广东省住房和城乡建设厅` / `<企业名>` | 发布机关（并列展示必填） |
| `scope` | string | 如 `全国·建筑工程` / `广东省·房屋建筑` / `项目专用` | 适用范围描述（与 `jurisdiction` 配合，并列展示必填） |
| `duplicate_of` | string / null | 权威副本的 chunk_id | R0-5：同标准同版本时指向平台 chunk |
| `duplicate_status` | enum | `original` / `duplicate` / `unknown` | R0-5 去重状态 |
| `client_requirement` | bool | `true/false` | 该条/该要求是否**甲方明确要求**（项目要求） |
| `requirement_source` | enum / null | `contract` / `tender` / `design_change` / `client_instruction` / `enterprise_standard` / `oral` | 甲方要求的来源 |
| `requirement_id` | string / null | 如 `CR-2026-001` | 甲方要求编号（留痕，可引用） |
| `issued_by` | string / null | 如 `甲方代表` / `<单位>` | 甲方要求的提出人/单位 |
| `issued_at` | date / null | `YYYY-MM-DD` | 甲方要求提出日期 |
| `written` | bool / null | `true`=书面；`false`=口头（**需提示补书面确认**） | 是否书面确认 |

`strictness` 方向语义在实现中固定：`direction="min"` 表示数值越大越严（如 合格点率 ≥ 95%）；`direction="max"` 表示数值越小越严（如 缺陷责任期 ≤ 24 个月）；`ordinal` 越小越严且必须带 `source`。
**现有字段保留**：`chunk_id, doc_id, doc_version, doc_title, part, hierarchy, clause_no, title, clause_type, text, is_front_matter, source, binding_note, paired_*`。
约定：`tenant_id != "platform"` 的 chunk 的 `source_type` 必须为 `client_*`；`tenant_id == "platform"` 的 chunk 不得出现 `client_*`（测试断言）。

## 5. 评估扩展与必备测试

| 评估 | 内容 | 数量 | 验收 |
|---|---|---|---|
| 既有回归 | 标准 22 条（cases_v0）+ B-25 合同 10 条 + C5 10 条 | 42 | 无退化（hit@8 14/14、gate 22/22、L1 22/22、required_facts 14/14；B25 10/10；C5 10/10） |
| **C5-tenant** | 12~14 条：客户地方标准 vs 平台国标（同等适用取更严 / 互补 / 拒答）；**甲方明确要求更宽（仍高于底线）→ 按甲方 + reminders 标「更宽」**；**甲方要求低于强制底线 → `admissible=false` 不可作合规结论**；**口头要求（`written=false`）→ 记录 + 提示补书面确认**；**甲方要求与合同/招标冲突 → 按甲方展示 + 提醒书面变更/确认**；**未标记为甲方要求的上传规范 → advisory + 询问是否采纳**；**同版本副本 → 平台核验优先 + duplicate**；**不同版本（甲方指定旧版 → 提醒失效；无指定 → 现行或 conflict）**；**未纳入合同的更严企业标准（未标甲方要求）→ advisory/conflict**；**无 strictness → conflict**；版本冲突 → conflict | 12~14 | 规则能判的 100% 口径正确；判不了的 100% 进 `conflict`（不得硬答）；低于底线 100% 标 `admissible=false`；应用甲方要求时 100% 带 `client_requirement_applied` + `standard_reminders[]`；重复副本 0 进入并列 |
| **T（租户隔离）** | 跨租户读取/检索、平台库误收私有 chunk、**非法 tenant_id（大写 / `platform` / 空格 / 超长）**、**路径穿越 `../`**、**删除租户后不可检索**、私有 chunk 是否可被平台题召回 | ≥7 | 全部 = 0 命中 / 0 残留；非法 id 与穿越 100% 拒绝（红线） |
| **P（隐私）** | 默认不调用外部 LLM（mock 断言调用 0 次）；显式开关才调用；**私有库内容不进入外部 LLM 请求体**；日志中密钥/PII 脱敏 | ≥5（已建 `tests/test_v2_p4.py` 11 条并通过：默认阻止 + fallback、CLI 不绕过、开关 true 允许且最小必要、localhost 放行、平台-only 正常、租户合并路径不调用、脱敏与无 key） | 默认外发次数 = 0（红线） |

评估位置：`eval/c5_tenant_cases.json`、`tests/test_v2_tenancy.py`、`tests/test_v2_privacy.py`（Phase 1~3 落地时建；Phase 0 只设计）。

## 6. 最小实现边界（Phase 0 明确不做）

- **本地目录模拟租户**：`tenants/<tenant_id>/raw|parsed`；不做账号体系 / 登录 / 权限后台 / 上传 UI / 多租户 SaaS。
- **MVP 输入范围（写死）**：文本层 `PDF` / `docx` / `txt` / `JSONL`；**扫描件 OCR 不做**；解析失败进 `manual_review` 并给错误码（不静默丢弃）。
- 上传入口先用 CLI / 本地目录投放；解析失败进 `manual_review` 并可定位错误码。
- **隐私（P4 已实现）**：客户私有内容（`tenant != platform`）**默认不发外部 LLM**；唯一判定入口 `src/generate/privacy.py::llm_privacy_decision(tenant_id, use_llm, base_url)`，Pipeline `_try_llm` / `_run_requirement_check` 与 `tools/run_requirement_check.py`（`--tenant + --use-llm` 同样）统一调用，不得绕过。语义：**默认禁止**（即使 `USE_LLM=true` 且外部 LLM → 不调用、0 次请求、私有库内容不进请求体；回退规则，`extraction.fallback="privacy_blocked_external_llm"`）；`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 显式授权后才允许发送**最小必要**内容（如 requirement_check 只发用户要求原文，不发私有库条文）；**本地模型**（localhost/127.0.0.1/::1/0.0.0.0）无需开关；**平台-only 不受影响**。脱敏：`src/generate/redact.py`（日志/输出/异常不出现 API key / Authorization，保留 `mask_key`；决策日志写入前对明显 key / Bearer / 手机号 / 身份证号 / 邮箱脱敏，不记录原始 key）。
- 密钥仍只由用户本机 `.env` 配置，不记录、不入库、复用 Hermes 凭证继续禁止。
- 复杂冲突门控 / 并列展示 / 客户选择**只做最小闭环**（本地 JSONL 决策日志 + CLI），不做审批流与通知。
- 不做：多 Agent 编排、法律意见 / 造价结论、图纸 BIM、合同全文审查、合同变更管理。

## 7. 接口 / schema 变更（设计草案，未实现）

| 接口 / 结构 | 变更 |
|---|---|
| `load_corpus(tenant_id)` | 现有 `load_corpus()` 增加**必填** `tenant_id`（`"platform"` 或租户 id）；不再提供「全量加载」无参入口；私有库文件不在平台目录下 |
| `search_libraries(tenant_id, query)` | 新增：同时返回 `{platform_hits, tenant_hits, trace}` |
| `merge_candidates(platform_hits, tenant_hits, query)` | 新增：按 §2 顺序输出 `{candidates, excluded:[{ref,reason}], gate_hint}` |
| `adjudicate(case)` | 现有 C5 规则器复用；新增输入 `tenant_id` 与 `strictness` 元数据；输出新增 `status: "conflict"`（等价 pending 的展示态） |
| 输出 `gate` | `answer` / `clarify` / `fallback` 之外新增 **`conflict`**；`conflict` 时 `answer` 只列并列项，`conflict.options[]` 必填（见下） |
| `conflict.options[]` | `{option_id, ref, tenant_id, text, clause_no, doc:{doc_id,title,number,version,issuer,effective_from,effective_to,jurisdiction}, authority_level, binding_status, verification_status, source, admissible, admissible_reason}` |
| `alternatives[]` | 并列/备选项（非冲突时也可用），字段同上（精简） |
| `decision_log` | `data/runtime/decisions/<tenant_id>/<YYYY-MM-DD>.jsonl`（`.gitignore`）：`{decision_id, ts, tenant_id, trace_id, query, gate, conflict_options[], chosen_option_id, chosen_by, reason, citations[], latency_ms}` |
| CLI（最小） | `python tools/run_v2_query.py --tenant <id> --query "..."`（P2.5 已实现；P3 输出含 `options/decision_id/previous_choice`）；`python tools/run_v2_choose.py --tenant <id> --decision <id> --option OPT-1 --by 张工 --reason "..." [--resolve]`（P3/P3.1 已实现；`--resolve/--answer` 生成最终结论，`--show` 回放 / `--query ... --previous` 查历史选择与已选结论）；`python tools/tenant_admin.py mark <id> --chunk <cid> --source client_instruction --id CR-01 --by 甲方代表 --at 2026-12-01 --written true [--contract-conflict] [--tender-conflict]`（P2.5）；`python tools/run_v2_choose.py --decision <id> --option <OPT-1> --by <who> --reason "..."` |
| HTTP（可选，后续） | `POST /v2/query`（Header `X-Tenant-Id`）/ `POST /v2/decisions/{id}/choose` |

## 8. 分阶段实施计划（P1、P2、P2.5、P2.6、P2.7、P2.8、P3、P3.1、P4 已完成；每阶段独立验收）

| 阶段 | 内容 | 验收 |
|---|---|---|
| **P1 租户骨架（已完成）** | chunk schema v2 回填（`tenant_id="platform"` + `source_type` 持久化 + `version/mandatory/contract_included/verification_status/official_verified/verification_scope/binding_status/issuer/scope/requirement_key/strictness/duplicate_of/duplicate_status/client_requirement/requirement_source/requirement_id/issued_by/issued_at/written`）；`tenants/<id>/` 目录 + 租户管理；`load_corpus(tenant_id)`、`load_support_corpus(tenant_id)` **强制过滤**；`tenants/` 与 `data/runtime/` 进 `.gitignore`；R0-4 `admissibility()` 纯函数（**P2 已接入 `merge_candidates`**）；T 组测试 + 可采性测试 | **已通过**：133 tests（含 C-33 护栏；当前总计 155）；既有 42 条评估无退化；T 组 11 条 + 可采性/元数据 13 条：GB55032 强制底线不因 unverified 排除、manual_review 阻断、客户 unverified 可采带警告、平台 chunk 均有 source_type |
| **P2 两库检索合并（已完成）** | `src/v2/search.py::search_libraries` + `src/v2/merge.py::merge_candidates`（隔离守卫 → 适用性 → R0-4 可采性 → 同版本去重/版本 → R0-8 甲方明确要求 → R5 更严 → 互补/拒答）；输出 `gate_hint` + `decision_trace`；平台不收录地方/企业标准 | **已通过**：C5-tenant **14/14**（`eval/c5_tenant_cases.json`，全部 synthetic）；「两边都无 → fallback，不用相似替代」通过；旧 42 条不退化；**145 tests（P2 时点）** |
| **P2.5 端到端接线（已完成）** | Pipeline 租户路径 `_run_v2`：`search_libraries` + `merge_candidates` 接线（**平台-only 路径不变**；保留标准/合同 `domain()` 路由）；`gate_hint=conflict_required` → 安全状态 `gate=fallback`（**不强行输出单一答案**，完整冲突输出留 P3）；甲方要求入口 `src/tenancy/requirements.py` + `tenant_admin.py mark`（`tenants/<id>/client_requirements.json`；**未标记上传仍 advisory，不自动假设上传即甲方要求**）；平台标注 `data/annotations/requirements_v0.json`（人工 5 条核心事项：GB50300 3.0.9 / 3.0.10、GF2017 通用 15.2.1 / 7.3.2、GB55032 4.2.2；其余保持 null → conflict；C5T synthetic 不进标注）；租户路径**不调用外部 LLM**（私有内容默认不外发）；`tools/run_v2_query.py` 最小 CLI | **已通过**：`tests/test_v2_p25.py` 10 条（真实平台 chunk + 租户 fixture 端到端：未标记 advisory / 标记后甲方要求胜出 / conflict_required 安全状态 / 低于强制底线 blocked / 平台-only 路径不变；manifest 往返；真实平台条文标注后可比较）；**155 tests**；C5T-13 增 `recommended_standard_advisory` + `winner_binding_status` 断言；既有 42 条基线无退化 |
| **P2.6 requirement_check + 域过滤下推（已完成）** | `src/v2/requirement_check.py::check_requirement()`（A 规则可执行性判定：强制底线 / 推荐性 / 合同 / unknown；LLM 仅可选抽取、规则比较；引用过校验）；`search_libraries(..., domain=...)` 域过滤下推到 BM25 predicate（避免 top8 被另一域占满）；`tools/run_requirement_check.py`；**不实现 P3 冲突 UI/客户选择/决策日志** | **已通过**：`tests/test_v2_p26.py` 18 条（低于/等于强制底线、高于强制但低于推荐性、高于推荐性、未提供合同但高于底线、无适用强制基线、跨体系不可比、缺结构化数据、多个强制条款全部满足、真实平台标注 `GB55032#4.2.2` 与 `GB50300#3.0.9`、LLM 仅抽取且规则判定、引用校验；标准/合同域下推与租户混合域漏召回）；**173 tests**；C5-tenant 14/14；既有 42 条基线无退化 |
| **P2.7 requirement_check 接入主 Pipeline + 租户语料 + 合同口径 + LLM 抽取（已完成）** | `Pipeline._run_requirement_check`（`is_requirement_check_query` 路由；平台-only 普通路径不变）；`check_requirement(tenant_id, tenant_corpus)` 支持租户私有库（最低标准仍只看平台强制；隔离守卫）；合同口径（GF 示范文本仅参考；仅 `client_contract`/`contract_included=true` 算合同；无合同输出『未提供合同/无法确认』）；`make_llm_extractor`（默认规则；失败回退；LLM 结论不采信）；CLI `--tenant/--use-llm` | **已通过**：`tests/test_v2_p27.py` 18 条（主 pipeline 路由与既有问句不劫持；无合同『未提供合同/无法确认』+示范文本仅参考；有合同『合同已约定』与合同更严提醒；低于/高于强制底线、低于推荐性、高于推荐性；无强制基线；跨体系 clarify；租户私有不泄漏（平台/其他租户）；隔离守卫 ValueError；LLM 开启仅抽取/结论不采信/默认不调用/报错回退/未配置回退/规则成功不调用）；**191 tests**；C5-tenant 14/14；42 条既有基线无退化；**本轮未做 P3** |
| **P2.8 合同状态补全 + 定性强制要求（已完成）** | `check_requirement`：`has_contract` / `contract_status`（not_provided / provided_no_match / provided_match / provided_incomplete）与按状态输出的 `contract_note`（无合同『未提供合同/无法确认』；有合同无匹配『在已提供合同文件中未找到该事项』；匹配引具体文件/条款；未声明完整『以已提供文件为限』）；租户合同 manifest：`src/tenancy/requirements.py` `load_contract_manifest` / `set_contract_completeness` + `tenant_admin.py contract --complete true|false`；`data/annotations/obligations_v0.json` + `required_components` 回填（GB55032#4.2.2 = 主控项目、一般项目）；定性要求路由与判定（`_parse_qualitative` / `required_components` / `need_manual_review` / 不退回普通问答）；LLM 抽取支持 components 映射；A 判定不变 | **已通过**：`tests/test_v2_p28.py` 18 条（GF-only not_provided；有合同无匹配 provided_no_match + contract_clause_not_found；有合同匹配 provided_match 引文件/条款；部分合同 provided_incomplete『以已提供文件为限』含匹配/无匹配；chunk 级 contract_complete；contract_status 不改变 A 判定；租户合同隔离；manifest 往返且 mark_requirement 不丢 contract 字段；定性路由变体；GB55032#4.2.2 required_components 真实标注；只验收一般项目/取消主控项目等判 false 引 4.2.2；全组件验收 true；部分组件 unknown 需人工；识别不了的定性要求返回 unknown 需人工且不退回普通问答；LLM 映射结论不采信、未知组件（含混合未知+已知）整体拒绝不静默丢弃）；**209 tests**；C5-tenant 14/14；C5 10/10；既有 42 条基线无退化；P3 见下 |
| **P3 冲突并列 + 客户选择 + 决策日志（已完成）** | `schema.GATES` 增 `conflict`：必须列 `options[]`、`clauses/citations` 必须为空（不输出单一结论红线）、`admissible=false` 必带 `admissible_reason`；`merge_candidates` 收集 `conflicts[]`（version_conflict / strictness_missing / strictness_missing_vs_floor / equal_strictness_tie）；`src/v2/decisions.py`：`build_options()`（标准号/版本/条款/发布机关/生效日期、失效日/适用范围/效力层级/来源+核验状态/原文/admissible+admissible_reason；P3.1：非 floor 选项**只有能证明等于/高于 floor 才 admissible=true**，`lower_than_mandatory_floor` / `unverifiable_against_mandatory_floor`（strictness 缺失、方向/单位/条件不同、定性 required_components 不可比）均不可选，floor 本身始终 admissible）、`log_conflict()` / `record_choice()` / `load_decision()` / `find_previous_choice()`（JSONL `data/runtime/decisions/<tenant>/<date>.jsonl`，低于底线选项不可选 `ValueError`，同 query 重复出现带 `previous_choice`，可改选追加新记录）；`Pipeline._run_v2` 输出 `gate=conflict` + `options` + `decision_id` + `previous_choice`；`tools/run_v2_query.py` / `tools/run_v2_choose.py`；C5 原 10 条在 V2 模式下继续通过（`tools/run_c5.py` 10/10） | **已通过**：`tests/test_v2_p3.py` 8 条（schema conflict 四红线校验；build_options 全字段与 `admissible=false/lower_than_mandatory_floor`；merge conflicts 返回；pipeline 端到端 gate=conflict（无单一结论、options 含 `GB55032-2022#4.2.2` 与租户甲方要求）；决策日志 JSONL 字段与路径；选择/回放/previous_choice；不可选/未知选项/未知决策/空 chosen_by 被拒；租户决策日志隔离与删租户清日志）；**217 tests**；C5 10/10；C5-tenant 14/14；既有 42 条基线无退化 |
| **P3.1 可采性收紧 + 选择后最终结论（已完成）** | `build_options()`：非 floor 选项必须能证明等于/高于 floor 才 admissible；无法比较 → `admissible=false` + `unverifiable_against_mandatory_floor`（strictness 缺失/方向单位条件不同/定性 `required_components` 不可比）；定性用 `required_components` 比较（缺组件 `lower_than_mandatory_floor`，缺结构 `unverifiable_against_mandatory_floor`）；floor 本身始终 admissible；`record_choice()` 继续拒绝 `admissible=false`；新增 `resolve_decision()` + `Pipeline.apply_choice(decision_id, option_id, chosen_by, reason)` → `gate=answer` 最终结论（answer + clauses + citations + chosen_option + decision_id + reminders；确定性模板，不调用外部 LLM；追加 resolved 记录可回放）；`find_previous_choice()` 带出已选结论/引用；CLI `run_v2_choose.py --resolve/--answer` | **已通过**：`tests/test_v2_p31.py` 8 条（strictness=None 不可选 `unverifiable_against_mandatory_floor`；等于/高于可采、低于 `lower_than_mandatory_floor`、单位/条件/缺 source 不可比；定性 required_components 全组件可采/缺组件不可采/无结构不可比；无 floor 组仍可采；不可选选择失败、补 strictness 后可比较可选；`apply_choice` 拒绝不可选并生成最终答案（answer/citations/chosen_option/decision_id/reminders、`validate_output` 通过、`llm_used=False`）；`resolve_decision` 回放 resolved 记录；同 query 重跑 `previous_choice` 含已选结论/引用；改选（record_choice 与再次 resolve）回放最新选择）；**225 tests**；C5 10/10；C5-tenant 14/14；既有 42 条基线无退化 |
| **P4 隐私开关 + 收尾（已完成）** | `src/generate/privacy.py::llm_privacy_decision` 唯一判定入口（默认禁止；`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 显式授权才允许最小必要内容；本地模型无需开关；平台-only 不受影响）；Pipeline `_try_llm` / `_run_requirement_check` / `tools/run_requirement_check.py --tenant --use-llm` 全部接入；`src/generate/redact.py`（日志/输出/异常无 API key/Authorization；决策日志脱敏手机号/身份证号/邮箱/sk-/Bearer/api_key）；`.env.example` / README / gap / backlog 同步；`docs/final_acceptance_report.md` | **已通过**：`tests/test_v2_p4.py` 11 条（隐私判定矩阵；默认 tenant+USE_LLM=true+外部 LLM → 调用 0 次、fallback `privacy_blocked_external_llm`、私有 marker 不在调用体；独立 CLI 不绕过且 stdout 无 key；开关 true → 允许且仅发用户要求原文（不发私有库条文）；localhost/127.0.0.1 无需开关可调用；平台-only requirement_check 与 `_try_llm` 仍正常；租户普通/合并路径不调用外部 LLM；`redact_text` 手机号/身份证/邮箱/sk-/Authorization/api_key 脱敏且幂等；`LLMClient.__repr__`/`LLMError` 无 key；决策日志文件与回放均无原始手机号/身份证/密钥且 previous_choice 仍可命中；`.env.example` 含 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 且仅占位符）；**236 tests**；C5 10/10；C5-tenant 14/14；既有 42 条基线无退化 |

## 9. 为什么 V2 保持单 Agent（不引入多 Agent）

| 论点 | 说明 |
|---|---|
| 链路是**确定性管线** | 每一步（过滤/底线/更严/冲突/并列）都有明确规则；拆多 Agent 只增加通信成本与不可复现性 |
| 可审计性优先 | 单 Agent 链路可完整 Trace；多 Agent 对话让「为什么这么答」难复现 |
| 成本与延迟 | 合规场景要「快且准」，不是「像人一样讨论」 |
| 拆分点 | 真要拆，拆成**节点**（route / retrieve / merge / judge / conflict / verify / generate），不是 Agent |
| 何时考虑多 Agent | 只有出现「并行独立子任务」（如同时审 10 份合同并汇总）才考虑 worker 模式；当前单轮问答不需要 |

---

## 10. 风险与验收标准（整体）

| 风险 | 缓解 |
|---|---|
| 跨租户越权 / 私有内容回流平台库 | tenant_id 代码硬过滤 + 无写平台接口 + `T` 组红线测试 |
| 客户文档 OCR / 格式不可控 | 沿用 `ocr_fixed` / `manual_review` / 错误码；解析失败不静默丢弃 |
| 冲突判定被 LLM 幻觉影响 | 冲突与优先级只由规则判；LLM 只做措辞；判不了进 `conflict` 不硬答 |
| 「更严」无法用元数据判定 | 无 `strictness` 元数据时不硬判，进 `conflict` 并列 |
| 私有资料外泄（LLM / 日志） | 默认禁止私有 → 外部 LLM；本地模型；日志脱敏 |
| 兼容性回归 | 每阶段跑既有 42 条 + 新评估；红线不通过不得进入下一阶段 |

**V2 整体验收（红线）**：① 跨租户访问 = 0；② 私有内容进平台库 = 0；③ 低于强制底线选项被采用 = 0；④ 冲突时输出单一结论 = 0；⑤ 两边都无时用相似规范替代 = 0；⑥ 私有内容默认外发外部 LLM = 0；⑦ 既有 42 条评估无退化；⑧ **平台强制底线因 `unverified` 被排除 = 0**（`unverified` 仅质量警告）。

**明确不做**：多 Agent 编排、法律意见 / 造价结论、图纸 BIM、账号体系 / 上传 UI / 多租户 SaaS、审批流。
**平台边界**：地方标准 / 企业标准 —— **平台基准库不主动收录**，**客户可在私有库自行上传**（B-11 口径不变）。

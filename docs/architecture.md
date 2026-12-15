# 当前架构

> 当前版本：3.1　｜　当前日期：2026-12-15
> 单 Agent（LLM 主链路）：**LLM Planner → 确定性工具 → LLM Synthesizer → Verifier → answer**；不做多 Agent。
> 核心边界：LLM 只负责规划、抽取与语言组织；强制底线、甲方要求优先级、可采性、冲突并列、引用与数字校验全部由确定性规则完成。

## 1. 链路总览

```text
用户 query + tenant_id
        │
        ▼
┌───────────────────────────────────────┐
│ Agent（src/agent/agent.py）            │
│ 预检：use_llm / AGENT_ENABLED          │
│       llm.configured                   │
│       llm_privacy_decision(...)        │
└──────────────┬────────────────────────┘
               │ 允许调用 LLM
               ▼
┌───────────────────────────────────────┐
│ LLM Planner（严格 JSON action 协议）   │
│ 判断意图 / 拆分子问题 / 抽取要求字段    │
│ 选择工具（不裁决规则）                 │
└──────────────┬────────────────────────┘
               │ action ∈ {search_knowledge, check_requirement,
               │           get_conflict_options, clarify}
               ▼
┌────────────────────────────────────────────────────────────┐
│ 确定性工具（复用现有规则，不复制、不改阈值）                 │
│  search_knowledge     → 检索 / 门控 / 双库合并              │
│  check_requirement    → requirement_check 规则判定          │
│  get_conflict_options → gate=conflict / options / 决策日志  │
│  clarify              → gate=clarify                       │
└──────────────┬─────────────────────────────────────────────┘
               │ 工具结果为准：clauses / citations / primary / supporting /
               │ options / gate / requirement_check
               ├── gate=conflict → 跳过 Synthesizer，并列 options（LLM 不得选边）
               ├── gate∈{fallback, clarify} → 确定性回退（不放宽门控）
               ▼ gate=answer
┌───────────────────────────────────────┐
│ LLM Synthesizer                        │
│ 只读主依据观测 + 规则结论              │
│ 先结论、1~2 主依据、其余见依据栏       │
│ 不得写入观测之外的数字/条文号/标准号/日期 │
└──────────────┬────────────────────────┘
               ▼
┌───────────────────────────────────────┐
│ Verifier                               │
│ schema、引用三校验、数值一致、          │
│ 条文号/标准号/日期白名单、             │
│ 主依据与依据栏提示、                   │
│ requirement 结论一致、工具字段未被修改  │
└──────────────┬────────────────────────┘
               ├── 通过 → answer（answer_llm_used=true）
               └── 失败 → 重试 1 次（带错误反馈）
                          → 仍失败 → 确定性短回答模板 + fallback 原因
```

## 2. 入口与调用方式

| 入口 | 说明 |
|---|---|
| `Agent(tenant_id=..., llm=None, use_llm=None)` | 构造时校验 `tenant_id`（`[a-z0-9_-]{1,32}`，私有租户禁用 `platform`） |
| `Agent.run(query)` / `Agent.check(query)` | 标准问答入口；`check` 额外返回 `schema_errors` 与引用/数值校验错误 |
| `Agent.run_requirement(text)` / `Agent.check_requirement(text)` | 显式要求判定入口：跳过 Planner，直接调用 `check_requirement` 工具，再按需经 Synthesizer/Verifier |
| `Agent.apply_choice(decision_id, option_id, chosen_by, reason="")` | 客户选择后的确定性结论（`resolve_decision`，不调用外部 LLM） |
| `web/server.py` `/api/ask` | 调用 `Agent.check(query)` |
| `web/server.py` `/api/requirement` | 调用 `Agent.check_requirement(text)` |
| `web/server.py` `/api/choice` | 调用 `Agent.apply_choice(...)` |

### 预检与回退

预检不调用 LLM：

1. `use_llm` / `AGENT_ENABLED`：`AGENT_ENABLED` 默认 `true`；显式 `use_llm=False` 或 `AGENT_ENABLED=false` 时直接返回确定性 Pipeline 结果，`fallback="agent_disabled"`。
2. `llm.configured`：远端模型需 `LLM_BASE_URL + LLM_MODEL + LLM_API_KEY`；本机地址（`localhost / 127.0.0.1 / ::1 / 0.0.0.0`）允许无 key。未配置时 `fallback="not_configured"`。
3. `llm_privacy_decision(tenant_id, True, base_url)`：私有租户 + 外部 LLM + `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 时直接回退，`fallback="privacy_blocked_external_llm"`，不调用外部 LLM，私有内容不进入请求体。

`USE_LLM` / `--use-llm` 是兼容语言层改写与 `requirement_check` 抽取入口的开关，不控制 Agent；隐私开关对两者都生效。

## 3. LLM Planner

当前 `LLMClient.chat()` 未实现 OpenAI tools/function calling，Planner 使用**严格 JSON action 协议**（不伪装为 function calling）：

```json
{
  "intent": "qa | requirement_check | clarify",
  "action": "search_knowledge | check_requirement | get_conflict_options | clarify",
  "query": "主问题原文",
  "sub_queries": ["拆分后的子问题（1~3 个）"],
  "requirement_fields": {
    "requirement_key": "...",
    "direction": "min | max | exact",
    "value": 0,
    "unit": "...",
    "condition": "...",
    "strictness": {},
    "components": {"included": [], "excluded": []}
  },
  "reason": "简短理由"
}
```

- Planner 职责：判断意图、拆分子问题、抽取要求字段、选择工具；不输出规则结论。
- JSON 校验：`action` 必须属于白名单；`sub_queries` 最多 3 条；`requirement_fields` 只保留抽取键（忽略 `executable / verdict` 等结论字段）。
- Planner 输出无法解析或字段非法时：记录 `planner_invalid_json / planner_invalid_action / planner_invalid_args` 回退原因，使用确定性启发式计划（要求结构问句走 `check_requirement`，否则 `search_knowledge`），并继续后续工具与 Synthesizer。
- Planner 请求异常：回退确定性 Pipeline 结果，`fallback="llm_error"`。
- `action=clarify`：直接返回 `gate=clarify` 的澄清请求，不调用工具与 Synthesizer。
- 子问题拆分：多个子问题各自执行同一工具（`check_requirement` 仅执行首个，要求判定不合并）；若任一结果为 `conflict` 则返回冲突；若不全为 `answer` 则返回首个非 `answer` 结果；全为 `answer` 时合并 `clauses / citations / retrieved_cids`，主依据上限 2 条。

## 4. 确定性工具

### 4.1 `search_knowledge`

实现：`Pipeline.run(query, allow_requirement_route=False)`（`src/generate/pipeline.py`）。

- **平台路径（`tenant_id=platform`）**：
  - 问题域路由：含合同词 → 只搜合同示范文本；否则只搜规范标准。
  - 检索：中文 2-gram BM25；含“强制”→ `dual_search`（现行强规 + 废止前强条元数据）；否则单路 BM25。
  - 门控：关键词越界/无召回/`top1 < 8.0` → `gate=fallback`；普通检索且 `coverage(query, top1) < 0.30` → `gate=fallback`；否则 `gate=answer`。
  - 多条文汇总：普通路径 `score >= 0.7 × top1`（上限 8 条）；双路带政策/公告条文。
  - 短回答：确定性主依据选择（锚点：查表条文 / 废止公告；其余按 coverage → 检索分数 → 既定顺序；第二条须 `>= 0.7 × 最高分`）；`answer` 只含 1~2 条主依据与“其余依据见依据栏”，`answer_full` 保留完整拼接，`clauses/citations` 保留完整依据。
- **租户路径（`tenant_id != platform`）**：
  - `search_libraries` 同时检索平台库与当前租户私有库（不设私有库优先），`domain` 过滤下推到 BM25 predicate；
  - `merge_candidates` 顺序：隔离守卫 → 适用性（jurisdiction/scope/status）→ 可采性（R0）→ 同版本去重/副本 → 版本 → 甲方明确要求（R0-8）→ 严格度（R5）→ 缺口互补 → 两边都无拒答；
  - 规则无法判定（版本冲突、strictness 缺失且不可比、同等严格度并列等）→ `gate=conflict` + `options[]` + `decision_id`，写决策日志；不输出单一结论。
- 强制底线优先级：**强制规范底线 > 甲方明确要求 >（无甲方明确要求时）同等适用取更严**。
- 不可采性：低于底线 `admissible=false`；非 floor 选项无法证明 ≥ floor（strictness 缺失/方向/单位/条件不同，或定性 `required_components` 不可比）→ `admissible=false` + `unverifiable_against_mandatory_floor`。
- 同版本平台已核验文本优先；客户副本标 `duplicate_of`；不同版本按甲方明确版本 + 现行/失效提醒。
- 平台强制底线不因 `unverified` 排除（仅质量警告）；`manual_review` 阻断；`status != in_force` 排除。
- 未标注条文保持 `null`，不硬判。

### 4.2 `check_requirement`

实现：`Pipeline._run_requirement_check` → `src/v2/requirement_check.py::check_requirement`。

- 解析顺序：自由文本规则解析优先；规则解析失败时，才使用 Planner 提供的 `requirement_fields` 作为 extractor fallback（仍经 `_from_struct` 校验）；不采信 LLM 结论字段。
- 支持类型：
  - **数值型**：`requirement_key` + `direction(min/max/exact)` + `value` + `unit` + `condition`；
  - **定性型**：`components.included / excluded / explicit_only` 映射到组件目录；任一组件不在目录（`主控项目`、`一般项目`）或非 list → 整体拒绝为 `qualitative_unrecognized`，不静默过滤。
- 最低标准：只看 `platform` 中 `authority_level=mandatory_engineering_code` 且 `status=in_force` 的现行强制条文；多条适用强制条文需全部满足；租户私有规范不构成底线，只提供相关/合同提醒。
- 判定：含 `executable`（true / false / null）、`reason`、`minimum_standards`、`related_standards`、`differences`、`contract_note`、`reminders`、`warnings`、`citations`；无适用基线/跨体系/不可比/缺结构化数据 → `null` 并给出原因，不编造。
- 合同状态四态：`not_provided` / `provided_no_match` / `provided_match` / `provided_incomplete`；仅 `client_contract` 或 `contract_included=true` 视为用户合同；未声明完整性时说明“以已提供文件为限”；没有用户合同只说“未提供合同：无法确认合同约定”，不推断“合同未约定”。GF-2017-0201 始终仅作参考模板（`binding_status=template`、`not_automatically_binding=true`）。
- 输出 `gate=answer`（有引用可执行结论）或 `gate=clarify`（`executable=null` / 需要人工复核）。

### 4.3 `get_conflict_options`

- 租户路径下调用同一双库检索/合并；出现冲突时返回 `gate=conflict`、`options`、`conflict_options`、`decision_id`、`previous_choice`，并追加 JSONL 决策记录。
- 每个选项包含 `option_id / ref / doc_id / doc_title / version / clause_no / issuer / scope / jurisdiction / effective_from / effective_to / authority_level / binding_status / source / verification_status / text / admissible / admissible_reason / requirement_key / conflict_reason`。
- Agent 对 `gate=conflict` 跳过 Synthesizer，直接返回并列选项（LLM 不能选择胜出方）。
- 客户选择：`resolve_decision` / `Agent.apply_choice` 校验选项可采性（不可选选项拒绝），生成确定性结论、引用与 `standard_reminders`（`client_choice_applied` + 其他并列选项 `relation=alternative`），追加 resolved 记录；不调用外部 LLM。

### 4.4 `clarify`

返回 `gate=clarify`，`clauses=[]`、`citations=[]`，提示补充具体规范/合同条文或要求内容。

## 5. LLM Synthesizer 与 Verifier

### Synthesizer

- 只读取主依据条文（1~2 条）与规则结论（`requirement_check` 时包含 `executable / reason / contract_status / contract_note / reminders / warnings`）；不读取辅助条文全文。
- 输出要求：先结论；只保留 1~2 条主依据；有辅助依据必须写“其余依据见依据栏”；不得改变或写入观测之外的数字、条文号、标准号、发布机关、生效日期；不得判断优先级或冲突结果；requirement 结论必须与规则一致；只输出回答正文。
- 生成文本上限 500 字；校验失败重试 1 次（把失败原因反馈给模型）；仍失败回退确定性短回答模板，记录 `fallback` 原因，不静默失败。

### Verifier

| 校验 | 说明 |
|---|---|
| schema | `validate_output`：必需字段、`gate` 合法性、answer 必须有 clauses/citations、fallback 不能带 clauses/citations、conflict 必须有 options 且 clauses/citations 为空、clause 字段完整 |
| 引用三校验 | `verify_citations`：引用存在、引用在召回集合内、`clauses[].text` 与 corpus 原文支持 |
| 数值一致 | `check_value_fabricated`：数值只允许来自主依据条文 / 已核对表格 / 用户输入；不得塞入辅助条文数字 |
| 条文号白名单 | 回答中“第 X 条”必须属于主依据条文号 |
| 标准号白名单 | 回答中标准号必须存在于观测条文/文档标识/问题 |
| 日期白名单 | 不得出现观测之外的日期 |
| 主依据与依据栏提示 | 回答需出现主依据条文号或文档名；存在辅助依据时必须包含“依据栏” |
| requirement 结论一致 | `executable=false` 必须表达不可执行/低于底线等否定结论；`true` 不得表达不可执行；不得推翻规则判定 |
| 工具字段保护 | `gate / clauses / citations / primary_citations / supporting_citations / options / decision_id / requirement_check` 不得被 LLM 修改 |

## 6. 输出字段与 gate

| 字段 | 说明 |
|---|---|
| `answer` | 当前回答（短回答：结论 + 1~2 主依据 + 其余见依据栏） |
| `clauses` / `citations` | 完整依据（来源于工具，不被 LLM 修改） |
| `primary_citations` / `supporting_citations` | 1~2 条主依据 / 其余依据（确定性拆分，不交叠） |
| `llm_used` | LLM 在主链路任一环节（Planner 或 Synthesizer）的输出被采用 |
| `answer_llm_used` | 最终 `answer` 由 Synthesizer 生成并通过 Verifier |
| `llm_roles` | 被采用的 LLM 角色列表：`planner` / `synthesizer` |
| `model` | 当前配置/使用的模型名（不含密钥） |
| `tool_trace` | 步骤记录：`plan`（llm/ok/action/sub_queries/requirement_fields/latency_ms）、`tool`（tool/gate/citations/requirement_executable/latency_ms）、`verify`（attempt/ok/errors）、`synthesizer`（ok/skipped/attempt）、`synthesize_fallback` |
| `fallback` / `llm_fallback` | 常见回退原因（含但不限于）：`agent_disabled`、`not_configured`、`privacy_blocked_external_llm`、`planner_invalid_json`、`planner_invalid_action`、`planner_invalid_args`、`llm_error`、`llm_empty`、`value_fabricated`、`clause_ref_invalid`、`standard_ref_invalid`、`date_fabricated`、`verdict_contradiction`、`missing_supporting_hint`、`missing_primary_citation`、`answer_too_long`、`tool_gate_fallback`、`tool_gate_clarify`、`conflict_requires_client_choice`；`None` 表示无回退 |
| `gate` | `answer` / `clarify` / `fallback` / `conflict`（由工具/规则决定，LLM 不能改变） |
| 其他 | `trace_id / intent / determinacy / confidence / retrieved_cids / tenant_id`；要求判定携带 `executable / reason / contract_status / contract_note / standard_reminders / requirement_check`；冲突携带 `options / decision_id / previous_choice` |

`answer_full` 保留完整拼接文本（主依据 + 辅助依据）用于审计/评估；对外展示只使用短 `answer` 与依据栏。

## 7. 数据与存储

| 数据 | 位置 / 规模 |
|---|---|
| 平台条文 JSONL | `data/parsed/GB50300-2013.clauses.jsonl`（92）、`GB55032-2022.clauses.jsonl`（69）、`GF-2017-0201.clauses.jsonl`（415）；共 576 chunk |
| 检索索引 | 538 条进入 BM25（条文说明、公告等按既有设计不全部入索引；公告在 support corpus 可引用校验） |
| 表格 | `data/parsed/tables/3.0.9.json`（`verified=true`） |
| 人工标注 | `data/annotations/requirements_v0.json`：5 条 requirement_key + 结构化 strictness；`data/annotations/obligations_v0.json`：1 条定性义务（GB55032-2022#4.2.2 `required_components=[主控项目, 一般项目]`） |
| 租户目录 | `tenants/<tenant_id>/raw|parsed|index|logs`；`client_requirements.json`（甲方要求 manifest）；合同完整性 manifest |
| 决策日志 | `data/runtime/decisions/<tenant>/<YYYY-MM-DD>.jsonl`；记录冲突选项、选择、结论、脱敏后的 query/内容 |
| 语料来源 | `data/raw/SOURCE.md`；原始 PDF/Word 与 `*.raw.txt` 本地保存、`.gitignore` 不入 Git |

隔离约束：平台库不得出现 `client_*`/非 platform chunk；租户库必须全部属于当前租户；跨租户/漏过滤直接 `ValueError`。`load_corpus(tenant_id)` 与 `load_support_corpus(tenant_id)` 必须显式传入 `tenant_id`。

## 8. 配置与隐私

| 配置 | 作用 |
|---|---|
| `AGENT_ENABLED`（默认 `true`） | 单 Agent Planner/Synthesizer 总开关；`false` 回退确定性 |
| `LLM_BASE_URL / LLM_API_KEY / LLM_MODEL` | OpenAI-compatible LLM 配置；不写入日志/报告 |
| `USE_LLM`（默认 `false`） | 兼容语言层改写与 requirement_check 抽取开关，不控制 Agent |
| `ALLOW_EXTERNAL_LLM_FOR_PRIVATE`（默认 `false`） | 私有租户外部 LLM 显式授权；仅发送最小必要内容 |

- 每次 LLM 调用前都调用 `llm_privacy_decision(tenant_id, True, base_url)`；Agent 的 Planner 与 Synthesizer 均不绕过。
- 私有租户 + 外部 LLM 默认返回确定性结果并标记 `privacy_blocked_external_llm`；本机模型允许；平台内容允许。
- `src/generate/redact.py` 负责输出/异常/日志脱敏（API key、Authorization、Bearer、`sk-`、手机号、身份证号、邮箱）。

## 9. Web 后端与前端状态

- 服务：`web/server.py` 使用 Python 标准库 `ThreadingHTTPServer`（`SingleBindHTTPServer`：`allow_reuse_address=False` + Windows `SO_EXCLUSIVEADDRUSE`）；同端口第二个实例报 `PORT_IN_USE` 并退出码 2，不结束其他进程。
- `/api/bootstrap` 返回 `app.agent`：`enabled / llm_configured / model / local_model / provider / external_allowed_for_private / use_llm_env`，并兼容保留 `app.privacy` 字段；`app.tests` 与 `stats.tests` 读取最新 `eval/acceptance_v3/*unittest*.log` 的 `Ran N tests`（当前 283）。
- 前端 `web/static/app.js` 读取真实字段显示：
  - assistant 消息 meta：`LLM · <model> · <roles>` 或 `规则回退 · <fallback>`；
  - 侧栏：Agent ON/OFF、LLM 配置/模型（未配置显示“未配置”）、资料域与隐私限制；
  - 折叠区“查看 Agent 步骤”：只展示 `tool_trace` 步骤与状态，不展示隐藏推理；
  - `privacy_blocked_external_llm`：显示“私有内容未外发…已回退规则”。
- 前端保持默认演示租户 `demo-acme` 与隐私策略，不因展示需要改变租户默认行为。

## 10. 确定性不变量

- 优先级：强制底线 > 甲方明确要求 > 同等适用取更严。
- 门控：平台路径阈值 8.0 + coverage 0.30；租户路径按双库合并；不对任一问题放宽门控。
- 冲突：规则无法判定必须 `gate=conflict` 并列 options，不输出单一结论，LLM 不参与裁决。
- 引用与数字：引用必须存在于语料且属于当前召回集合；答案数字必须来自引用条文/已核对表格/用户输入；LLM 输出均经 Verifier。
- 合同：示范文本不是用户合同；空白专用条款不覆盖通用条款；无合同时明确“未提供合同：无法确认合同约定”。
- 冲突选项：低于底线或不可验证对底线的选项不可选；客户选择结论由确定性模板生成。

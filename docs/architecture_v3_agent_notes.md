# 工程资料合规问答单 Agent 架构图（V3.1）— 说明与核对

- 图源（可编辑矢量）：[`docs/architecture_v3_agent.svg`](architecture_v3_agent.svg)
- 高清导出：[`docs/architecture_v3_agent.png`](architecture_v3_agent.png)
  - 逻辑画布：**1672 × 941**（16:9 横版）
  - 导出尺寸：**3344 × 1882**（1672×941 的 2× 高清渲染；缩放到 1672×941 仍按下列字号阅读）
- 当前口径：版本 3.1，日期 2026-12-15，**283 tests**，平台 576 chunk / 538 条进索引
- 读取依据：当前 `README.md`、`docs/architecture.md`、`docs/acceptance.md`、`docs/limitations.md`、`docs/sources_and_verification.md`、`web/README.md`、`web/server.py`、`src/agent/agent.py`、`src/generate/pipeline.py`、`src/v2/requirement_check.py`、`src/v2/merge.py`、`src/v2/decisions.py`、`eval/agent_smoke_report.md`、`eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.json`、`eval/ui_agent_browser_check.json`、`eval/acceptance_v3/01_unittest.log`～`06_run_c5_tenant.log`。历史归档文件（`docs/archive/` 下的 `agent_architecture.md`、`final_acceptance_report.md`、`known_data_gaps.md` 等）仅作背景，不作为当前数字口径。

---

## 1. 内容大纲 / 线框（渲染前）

```text
[标题] 基线 · 工程资料合规问答单 Agent 架构
[副标题] LLM 负责规划与生成；规则、证据与校验负责裁决。        [右上角：单 Agent · 非多 Agent]

[入口层] 资料员 Web UI | 项目技术负责人 | CLI / 脚本 | 验收与测试
[连接条] 本机 HTTP API / JSON action / 单 Agent 调用链
         preflight → Planner · JSON action → 确定性工具 → Synthesizer → Verifier → answer / fallback

[左支撑柱]                      [中央主平台 · 5 层]                      [右支撑柱]
资料域 / Tenant                 01 控制层：Orchestrator / preflight /     Fallback / 规则兜底
LLM 形态（DeepSeek/Ollama/Mock）  LLM Planner / 工具调度                  冲突并列与客户选择
隐私策略（P4 默认阻断）          02 生成层：LLM Synthesizer              决策日志回放
                                03 校验层：Verifier / 引用三校验 /
                                  数字校验 / 强制底线守卫 / P4 隐私门
                                04 工具层：search_knowledge /
                                  check_requirement / get_conflict_options /
                                  apply_choice / resolve_decision
                                05 数据/证据层：平台基准库 / 租户私有库 /
                                  人工标注 / 决策日志 / 评估与测试

[底部场景] 场景 01 条文问答（100 → 8 件；引用表 3.0.9）
           场景 02 要求判断（不可执行 → GB55032-2022 4.2.2）
           场景 03 冲突 / 隐私回退（gate=conflict → 客户选择 → JSONL；demo-acme 外部 LLM 被 P4 阻断）
[图例] BM25 检索 | R0 / R5 规则 | P4 隐私 | Agent · LLM | 确定性工具 | Fallback | 单 Agent（非多 Agent）
[脚注] 已知缺口：V2-22 / B-1 / B-24 / V2-19 / B-10 / B-18
```

---

## 2. 渲染前自检

| 检查项 | 结果 | 依据 |
|---|---|---|
| 所有模块真实存在 | 通过 | 每个框对应代码/文件见 §3；不存在图中虚构模块 |
| 单 Agent，不是多 Agent 网络 | 通过 | `src/agent/agent.py::Agent` 一个入口；只有 Planner / Synthesizer 两处 LLM 调用；无 Agent 间网络、无 MCP/SOA/SKILL 概念 |
| LLM 只做规划 + 生成 | 通过 | 图中 LLM 仅出现在橙色的 `LLM Planner` 与 `LLM Synthesizer`；Verifier、工具层、规则守卫均为确定性模块；已标注“不检索 / 不裁决”“规则结果为准”“LLM 不得选边 / 不裁决” |
| 不把 LLM 画成规则裁决者 | 通过 | 强制底线、甲方优先级、R0/R5、引用/数字校验全部在“校验层 / 确定性工具 / 规则守卫”；冲突 `gate=conflict` 跳过 Synthesizer |
| 没有伪造数据 | 通过 | 576 / 538 / 5 / 1 / 283 / 42 / 14/14 等均来自当前语料、README、验收日志与 JSON 证据；`required_facts` 同时说明 14/14 与 11/14 口径（见 §4） |
| 真实行为准确 | 通过 | 平台 `deepseek-flash` live smoke Planner+Synthesizer；`demo-acme` 默认 `privacy_blocked_external_llm`；前端只显示后端真实字段 |
| 不借用参考图内容 | 通过 | 只采用浅灰白 16:9、圆角卡片、彩色层带、左右支撑柱、底部场景与图例的版式；未出现汽车/多 Agent 网络/MCP/SOA/SKILL 或参考图水印 |
| 文字不溢出、不重叠 | 通过 | 以 1672×941 逻辑画布排版，Edge 2× 渲染后逐区核对卡片、标签、连接条与脚注；行标签、胶囊、侧栏注释与脚注边界均无溢出或重叠 |

---

## 3. 每个框对应的模块、文件与真实行为

### 3.1 顶部入口层

| 图中框 | 对应模块 / 文件 | 真实行为 / 说明 |
|---|---|---|
| 资料员 · Web UI | `web/static/index.html`、`web/static/app.js`、`web/static/app.css`、`web/server.py` | 本地 Web 问答界面；assistant meta 读取后端真实 `llm_used / model / llm_roles / answer_llm_used / fallback`；侧栏读取 `/api/bootstrap` 的 `app.agent`（Agent 开关、LLM 配置/模型、资料域、隐私限制）；“查看 Agent 步骤”只展示 `tool_trace` 的 plan/tool/verify/synthesizer，不展示隐藏推理；隐私阻断时提示私有内容未外发并已回退规则。 |
| 项目技术负责人 | `web/server.py` 的 `/api/ask`、`/api/requirement`、`/api/choice`、`/api/decisions`、`/api/decision` | 使用同一单 Agent 入口进行条文问答、要求可执行性判断、冲突选项查看、客户选择与决策回放；`tenant_id` 显式传入。 |
| CLI / 脚本 | `tools/run_agent_smoke.py`、`tools/run_requirement_check.py`、`tools/run_v2_query.py`、`tools/run_v2_choose.py`、`tools/tenant_admin.py`、`tools/demo_v2.py` | 运行 Agent smoke、强制 requirement CLI、租户两库查询/选择、租户 manifest 管理、演示租户重建；均复用同一套 Pipeline / v2 / decisions 规则。 |
| 验收与测试 | `tests/`、`eval/acceptance_v3/`、`eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.json`、`eval/ui_agent_browser_check.json` | 全量 283 tests；42 条基线（S-2 22 + B-25 10 + C5 10）；C5-tenant 14/14；Agent live smoke 与 UI 真实字段实测均有留档。 |

### 3.2 连接条

| 图中元素 | 对应实现 | 说明 |
|---|---|---|
| 本机 HTTP API / JSON action / 单 Agent 调用链 | `web/server.py`；`src/agent/agent.py::Agent.run` | 本地 Python 标准库 HTTP 服务（无 FastAPI），默认端口 8765；端口被占用时明确报 `PORT_IN_USE` 并退出 2，不自动杀进程。 |
| preflight → Planner · JSON action → 确定性工具 → Synthesizer → Verifier → answer / fallback | `Agent.run` / `_preflight` / `_chat` / `_tool_*` / `_synthesize` / `_verify_candidate` / `_finalize` | Planner 通过严格 JSON action 协议输出 `action`（`search_knowledge`、`check_requirement`、`get_conflict_options`、`clarify`），**不是 OpenAI function calling**；`LLMClient.chat()` 没有 tools 实现。 |
| 输出 / 回退 | `Agent._finalize` | 输出字段包括 `answer`、`clauses`、`citations`、`primary_citations`、`supporting_citations`、`llm_used`、`answer_llm_used`、`llm_roles`、`model`、`tool_trace`、`fallback`、`gate`、`agent_version=single-agent-v1`。 |

### 3.3 中央主平台 · 5 层

#### 01 控制层（蓝）

| 图中框 | 对应模块 / 文件 | 真实行为 |
|---|---|---|
| Agent Orchestrator | `src/agent/agent.py::Agent`（`run`、`check`、`check` / `run_requirement` / `apply_choice`） | 单 Agent 唯一入口；组装下游结果并统一输出 Agent 字段；不新建多 Agent 网络。 |
| preflight | `Agent._preflight`、`src/generate/privacy.py::llm_privacy_decision` | 检查 `AGENT_ENABLED`（默认 true）、LLM 是否已配置（无 key → `not_configured`）、隐私判定（`privacy_blocked_external_llm`）；关闭时 `agent_disabled`；任何阻断都回退确定性路径。`USE_LLM` 默认 false，仅兼容旧 Pipeline 语言层/抽取入口，不控制 Agent Planner/Synthesizer。 |
| LLM Planner | `PLANNER_ACTIONS`、`_validate_plan`、`_heuristic_plan`、`PLANNER_SYS`（`src/agent/agent.py`） | 严格 JSON object 校验：`action` 必须在 4 个白名单内；`intent / sub_queries / requirement_fields` 做类型/范围校验；`MAX_SUB_QUERIES=3`；字段只作为 requirement 规则的 fallback 抽取，不替代规则判定。 |
| 工具调度 | `Agent.run` 的工具执行分支、`Agent._tool_search` / `_tool_requirement` / `_tool_conflict` | 按 Planner 的 action 调用确定性工具；工具返回的 `gate`、`clauses`、`citations`、`options`、`requirement_check` 为规则结果，LLM 不得改写；`gate=conflict` 时跳过 Synthesizer。 |

#### 02 生成层（橙）

| 图中框 | 对应模块 / 文件 | 真实行为 |
|---|---|---|
| LLM Synthesizer | `Agent._synthesize`、`_synth_user_prompt`、`SYNTH_SYS`、`MAX_ANSWER_CHARS=500` | 只读取主依据观测、规则结论与规则短回答参考；要求先给结论、1~2 条主依据、其余提示“其余依据见依据栏”；不检索、不裁决、不得写入观测外的数字/条文号/标准号/日期；`answer` 上限 500 字。 |
| DeepSeek / 本地 Ollama / Mock | `src/generate/llm_client.py`（OpenAI-compatible HTTP）、`MockLLMClient`、`src/generate/privacy.py` | DeepSeek 为平台 live 配置（当前模型 `deepseek-flash`）；本机 `localhost / 127.0.0.1 / ::1 / 0.0.0.0` 视为本地模型、无需显式开关即可处理私有内容；Mock 仅用于离线测试。 |

#### 03 校验层（紫 / 红）

| 图中框 | 对应模块 / 文件 | 真实行为 |
|---|---|---|
| Verifier | `Agent._verify_candidate`、`src/generate/schema.py::validate_output` | 校验 schema、gate 未变、工具字段（`clauses/citations/primary_citations/supporting_citations/options/decision_id/requirement_check`）未被修改、非空、长度 ≤ 500；校验失败重试 1 次（attempt 1→2），仍失败回退确定性结果并记录 `fallback`。 |
| 引用三校验 | `schema.py::verify_citations`（在 `_verify_candidate` 与 `Pipeline.check` 中使用） | 校验引用存在性、在召回集合/允许范围内、`clauses[].text` 与原文支持性；LLM 不得新增或替换引用。 |
| 数字校验 | `schema.py::check_value_fabricated`；Agent 中只对主依据条文、已核对表格（`tables_text`）与用户输入放行 | 防数字编造；将辅助条文/观测外数字塞进回答会触发 `value_fabricated`；另有条文号白名单、标准号白名单、日期白名单（`clause_ref_invalid / standard_ref_invalid / date_fabricated`）。 |
| 强制底线守卫 | `src/adjudicate/admissibility.py`、`src/v2/merge.py`、`src/adjudicate/rules.py` | 规则优先级：**强制底线 > 甲方明确要求 >（无明确要求时）同等适用取更严**；R0-4 可采性、R0-5 去重、R0-8 甲方要求、R5 严格度；`unverified` 仅质量警告、不排除平台强制底线；`manual_review` 阻断、非现行状态排除；未知 strictness 不可默认放行（`unverifiable_against_mandatory_floor`）。 |
| P4 隐私门 | `src/generate/privacy.py::llm_privacy_decision`、`src/generate/redact.py` | 统一判定入口，Agent 每次 Planner/Synthesizer 调用前都重新判定；私有租户 + 外部 LLM 默认阻断（不调用、私有内容不进请求体）；本地模型放行；仅 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 时发送最小必要内容；输出/异常/决策日志脱敏。 |

#### 04 工具层（青绿）

| 图中框 | 对应模块 / 文件 | 真实行为 |
|---|---|---|
| search_knowledge | `Agent._tool_search` → `Pipeline.run(..., allow_requirement_route=False)`；BM25：`src/retrieval/bm25.py`；V2 两库：`src/v2/search.py::search_libraries`、`src/v2/merge.py::merge_candidates` | 中文 2-gram BM25 + 元数据双路检索 + 问题域路由（标准/合同）；平台路径保留 `THRESHOLD=8.0`、`COVERAGE_MIN=0.30`、`MULTI_RATIO=0.7`、`MULTI_CAP=8`；租户路径 `search_libraries` + `merge_candidates`，AI 不得放宽或绕过门控。 |
| check_requirement | `Agent._tool_requirement` → `Pipeline._run_requirement_check` → `src/v2/requirement_check.py::check_requirement` | 规则自由文本解析优先；Planner 抽取字段只作为规则失败时的 `extractor_override`；数值/定性 `required_components` 校验；**任一目录外/未知组件整体拒绝**（`qualitative_unrecognized`），不静默过滤；输出 `executable`（true/false/null）、合同四态、提醒与引用；无用户合同时只输出“未提供合同：无法确认合同约定”。 |
| get_conflict_options | `Agent._tool_conflict` → `Pipeline.run(..., allow_requirement_route=False)` → `src/v2/decisions.py::build_options` / `log_conflict` | 规则判不了/版本冲突/并列最严/不可比时 `gate=conflict`，不输出单一结论，列出 `options[]`（含 `admissible` / `admissible_reason`），写入 JSONL 决策日志。 |
| apply_choice / resolve_decision | `Agent.apply_choice`、`Pipeline.apply_choice` → `src/v2/decisions.py::record_choice` / `resolve_decision` | 只接受 `admissible` 选项；记录客户选择并追加 JSONL；`resolve_decision` 确定性生成最终 `answer + citations + reminders`（不调用外部 LLM）；可按 `decision_id` 回放。 |

#### 05 数据 / 证据层（青绿）

| 图中框 | 对应数据 / 文件 | 当前事实 |
|---|---|---|
| 平台基准库 | `data/parsed/GB50300-2013.clauses.jsonl`（92）、`GB55032-2022.clauses.jsonl`（69）、`GF-2017-0201.clauses.jsonl`（415）；`data/raw/SOURCE.md` | 共 **576 chunk**；进 BM25 索引 **538**（排除条文说明/front_matter 等非正文 chunk，见 `eval/acceptance_v3/02_run_baseline.log`）。 |
| 租户私有库 | `tenants/<tenant_id>/`、`src/tenancy/registry.py`、`src/tenancy/requirements.py` | 字段支持 `client_standard / client_contract / client_instruction` 等；`tenant_id` 强制过滤、不跨租户；平台 chunk 不得含 `client_*`，私有 chunk 必须含 `client_*`；私有内容不回流平台；`load_corpus(tenant_id)` / `load_support_corpus(tenant_id)` 必填。`demo-acme` 为 synthetic 演示租户，测试内临时创建/清理。 |
| 人工标注 | `data/annotations/requirements_v0.json`（**5 条**）、`data/annotations/obligations_v0.json`（**1 条**） | 5 条 requirement：GB50300-2013#3.0.9、#3.0.10、GF-2017-0201#通用#15.2.1、#通用#7.3.2、GB55032-2022#4.2.2；1 条 obligation：GB55032-2022#4.2.2 `required_components=[主控项目, 一般项目]`。未标注事项不硬判（走 conflict / 不比较）。 |
| 决策日志 | `data/runtime/decisions/<tenant_id>/<YYYY-MM-DD>.jsonl`（`.gitignore`，不入库） | 追加写入 `{decision_id, ts, tenant_id, trace_id, query, gate, conflict_options[], chosen_option_id, chosen_by, reason, citations[], latency_ms}`；按 `decision_id` 回放；改选/结论追加保持可追溯；写入前脱敏。 |
| 评估与测试 | `tests/`（283）、`eval/acceptance_v3/01_unittest.log`～`06_run_c5_tenant.log`、`eval/agent_smoke_*`、`eval/ui_*_browser_check.json` | 283 tests OK（干净环境 0 skip）；S-2 22 条：gate 22/22、L1 形式 22/22、hit@8 14/14；B-25 10/10；C5 10/10；C5-tenant 14/14；42 条基线 = S-2 22 + B-25 10 + C5 10（C5-tenant 14 为额外两库评估，不混算进 42）。 |

### 3.4 左右支撑柱

| 图中框 | 对应模块 / 文件 | 真实行为 |
|---|---|---|
| 资料域 / Tenant | `src/tenancy/registry.py`、`web/server.py` `/api/bootstrap`、`tools/tenant_admin.py` | 平台基准库与当前租户私有库；`tenant_id` 强制过滤；`demo-acme` 为默认演示私有租户（synthetic）；平台 / 私有库隔离与 `source_type` 约束由加载层执行。 |
| LLM 形态 | `src/generate/llm_client.py`、`src/generate/privacy.py`、`.env.example` | DeepSeek 为平台 live（模型 `deepseek-flash`）；本地 Ollama 通过本机 HTTP 地址访问；Mock 用于单元测试；`AGENT_ENABLED` 默认 true，`USE_LLM` 默认 false（仅旧 Pipeline 语言层/抽取兼容）。 |
| 隐私策略 | `src/generate/privacy.py`、`src/generate/redact.py` | `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 默认 false；私有 + 外部默认阻断，回退 `privacy_blocked_external_llm`；本地模型始终放行；显式授权只发送最小必要内容；日志/异常/决策脱敏。 |
| Fallback / 规则兜底 | `Agent._preflight`、`Agent._deterministic`、`Agent._synthesize` 回退分支、`Pipeline` 规则短回答 | 无 LLM/未配置/隐私阻断/Planner 失败/校验失败（重试 1 次后）/工具门控 `clarify` 或 `fallback` 均回退确定性结果；`fallback` 字段可见、不静默失败；live smoke 中 A4/A5 即 `tool_gate_fallback`（记录 planner，但回答由规则回退）。 |
| 冲突并列与客户选择 | `src/v2/decisions.py`、`src/v2/merge.py`、`web/server.py` `/api/choice`、`tools/tenant_admin.py` | `gate=conflict` 跳过 Synthesizer；`options[]` 列出全部选项及 `admissible` 原因；不可选/未知选项被 `record_choice` 拒绝；客户选择后由 `resolve_decision` 确定性生成结论；LLM 不得选边。 |
| 决策日志回放 | `src/v2/decisions.py`、`web/server.py` `/api/decisions` / `/api/decision` | JSONL 追加记录、按 `decision_id` 读取最新记录与回放；支持客户改选；写入前脱敏；运行目录在 `.gitignore`。 |

### 3.5 底部 3 个场景与脚注

| 场景 | 真实依据 |
|---|---|
| 场景 01：“检验批容量是 100 时，最小抽样数量是多少” → `LLM Planner + search_knowledge → 8 件 → 引用表 3.0.9`；`deepseek-flash · planner + synthesizer · 0 回退` | `eval/agent_smoke_results.json` 的 P1：`gate=answer`、`llm_used=true`、`answer_llm_used=true`、`model=deepseek-flash`、`llm_roles=["planner","synthesizer"]`、`fallback=null`、`answer_len=113`、`citations_count=1`；回答正文为“检验批容量为 100 时，最小抽样数量为 8”，引用 GB50300-2013 第 3.0.9 条（表 3.0.9 已核验 `verified=true`）。 |
| 场景 02：“甲方要求只验收一般项目可以吗” → `check_requirement → 不可执行 → GB55032-2022 4.2.2` | `eval/agent_smoke_results.json` 的 A3：Planner action=`check_requirement`；规则判定缺少强制组件“主控项目”，低于强制规范底线，输出“不可执行”，引用 GB55032-2022#4.2.2；`deepseek-flash` planner+synthesizer、`fallback=null`。 |
| 场景 03：`冲突并列 → 客户选择 → JSONL 回放`；`demo-acme 外部 LLM 被 P4 阻断 → 规则回退`；`privacy_blocked_external_llm` | `eval/agent_smoke_demo_acme.json`：6 个用例全部 `llm_used=false`、`answer_llm_used=false`、`llm_roles=[]`、`fallback=privacy_blocked_external_llm`；`eval/ui_agent_browser_check.json` 显示 `规则回退 · privacy_blocked_external_llm`、`私有内容未外发`；冲突选项与 JSONL 逻辑见 `src/v2/decisions.py` 与 `tests/` 中 C5-tenant/冲突用例。 |
| 脚注已知缺口 | 见 §6，与 `docs/limitations.md` 一致；脚注未隐藏任何缺口。 |

---

## 4. 数字口径核对表

| 数字 | 图中位置 | 核对来源 |
|---|---|---|
| 576 chunk = GB50300 92 + GB55032 69 + GF 415 | 数据层 / 左栏 / 脚注 | `data/parsed/*.clauses.jsonl` 行数；`README.md` |
| 538 进索引 | 数据层 / 左栏 | `eval/acceptance_v3/02_run_baseline.log`：“索引条数：538”（排除非正文/说明/front_matter） |
| 5 条 requirement + 1 条 obligation | 数据层 | `data/annotations/requirements_v0.json`、`obligations_v0.json` |
| 283 tests（干净环境 0 skip） | 入口层 / 数据层 / 脚注 | `eval/acceptance_v3/01_unittest.log`；`README.md`；`python -m unittest discover -s tests` |
| 42 条基线 = S-2 22 + B-25 10 + C5 10 | 入口层 / 数据层 | `eval/acceptance_v3/03_run_s2.log`、`04_run_b25.log`、`05_run_c5.log` |
| S-2：gate 22/22、L1 形式 22/22、hit@8 14/14 | 数据层 | `eval/acceptance_v3/03_run_s2.log` |
| required_facts：主回答+完整依据 14/14；仅 `answer` 11/14 | 底注 / 说明文档（图面用 42 条基线与数据层体现） | `docs/acceptance.md`；S-2 缺 C1-05 / C2-01 / C3-05 的部分事实位于辅助依据；不删事实、不弱化断言 |
| B-25 合同 10/10（两种口径均 10/10） | 数据层 | `eval/acceptance_v3/04_run_b25.log` |
| C5 10/10；C5-tenant 14/14 | 入口层 / 数据层 | `eval/acceptance_v3/05_run_c5.log`、`06_run_c5_tenant.log` |
| Agent live smoke：平台 `deepseek-flash` Planner+Synthesizer，P1/A1/A2/A3 无回退；A4/A5 `tool_gate_fallback`；demo-acme 全部 `privacy_blocked_external_llm` | 场景 / 右栏 / 左栏 | `eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.json`、`eval/agent_smoke_report.md` |
| GF-2017-0201：13/415 条 SAMR 抽样一致；约 402 条未逐条核对 | 脚注 / 说明 | `data/raw/SOURCE.md`、`docs/sources_and_verification.md`、`docs/limitations.md` |

> 图中未写 `required_facts` 的 11/14 细分，是为了避免把口径说明塞进 1672×941 图面；完整口径以本说明与 `docs/acceptance.md` 为准：**主回答 + 完整依据 14/14，仅 `answer` 11/14**。

---

## 5. 不变量与红线（图中“守卫 / 右栏”的真实约束）

1. **单 Agent**：唯一入口 `Agent`；Planner / Synthesizer 是仅有的 LLM 调用；不存在多 Agent、Agent 间通信、MCP/SOA/SKILL 协议接入。
2. **LLM 不裁决**：Planner 只输出严格 JSON action；Synthesizer 只改 `answer` 正文；`clauses/citations/options/gate/requirement_check` 等工具字段被 Verifier 保护，不得改写；冲突 `gate=conflict` 时跳过 Synthesizer。
3. **优先级不可变**：强制底线 > 甲方明确要求 >（无甲方明确要求时）同等适用取更严；`unverified` 仅警告、不排除平台强制底线；`manual_review` 阻断、非现行状态排除。
4. **R0 / R5**：可采性、同版本去重、版本处理、甲方明确要求、严格度比较均由 `src/v2/merge.py` 确定性完成；`requirement_key/strictness` 缺失时不硬判，走 conflict 或不比较。
5. **引用 / 数字校验**：引用三校验（存在、召回集合内、原文支持性）、数值来源校验、条文号/标准号/日期白名单、requirement 结论一致；失败重试 1 次，仍失败回退规则并记录 fallback。
6. **P4 隐私**：`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 时私有租户 + 外部 LLM 不调用、私有内容不进请求体、`fallback=privacy_blocked_external_llm`；本地模型放行；显式授权仅发送最小必要内容；Agent 不能绕过 `llm_privacy_decision`。
7. **合同口径**：GF-2017-0201 是参考模板，不是用户合同；无用户合同时只说“未提供合同：无法确认合同约定”，不推断“合同未约定”；合同状态四态为 `not_provided / provided_no_match / provided_match / provided_incomplete`。
8. **定性组件**：用 `required_components` 判断；Planner/LLM 返回目录外或非 list 组件时整体拒绝（`qualitative_unrecognized`），不静默过滤。
9. **未知 strictness**：非 floor 选项只有能证明等于/高于 floor 才 `admissible=true`；否则 `admissible=false`、`reason=unverifiable_against_mandatory_floor`，不得默认放行。
10. **前端真实字段**：Web UI 读取后端真实 `llm_used/model/llm_roles/answer_llm_used/fallback/tool_trace`，不硬编码模型/角色；`demo-acme` 默认外部 LLM 阻断，不为了展示 LLM 给私有租户默认外发。

---

## 6. 已知缺口（脚注全量）

- **V2-22**：平台数值型强制基线缺标注——GB55032 只有 `4.2.2` 做 ordinal=1 标注，无数值型（min/max）强制基线；纯数值要求常判 `no_mandatory_baseline`（`executable=null`）；测试中的数值强制底线使用 synthetic 夹具；不编造数值。
- **B-1**：GB55032-2022 68 条正文来自第三方建标库 HTML，`verification_status=unverified`，未逐条官方核验；强制底线仍作底线，仅质量警告。
- **B-24**：GF-2017-0201 约 **402/415** 条未逐条与 SAMR 官方发布版核对；仅 13/415 条抽样一致；合同条文引用以已核对范围为限。
- **V2-19**：合同/招标冲突为人工 manifest 标记（`tenant_admin.py mark --contract-conflict / --tender-conflict`），不做自动检测。
- **V2-20**：平台标注覆盖仅 5 条；其余 571 条 `requirement_key/strictness=null`，未标注事项不硬判。
- **B-10 / B-18**：部分标准题 top1 非期望；多条文完整依据上限 8 条；短回答只保留主依据，其余见依据栏。

---

## 7. 复现渲染

SVG 为最终可编辑源文件（内联 CSS/线性 SVG 图标/系统字体，不依赖外部图片或网络资源）。在 Windows 上用 headless Edge 渲染 2× 高清 PNG：

```bash
"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
  --headless=new --disable-gpu --hide-scrollbars --no-first-run \
  --window-size=1672,941 --force-device-scale-factor=2 \
  --screenshot="F:/engineering-compliance-agent/docs/architecture_v3_agent.png" \
  "file:///F:/engineering-compliance-agent/docs/architecture_v3_agent.svg"
```

- 逻辑视口：1672×941；输出 PNG：3344×1882。
- 字体：`Microsoft YaHei` / 系统等宽字体（Windows 内置），无需联网加载字体。
- 图中不包含任何真实密钥、租户敏感内容或参考图水印。

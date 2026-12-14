# V3 单 Agent（LLM 主链路）架构说明

> 目标：把项目从「规则问答 + 可选 LLM 润色」升级为真正的 **LLM 主链路单 Agent**；
> 仍保持 **单 Agent**（不做多 Agent），规则/门控/红线全部由确定性工具掌握。

## 1. 链路图

```text
用户 query + tenant_id
        │
        ▼
┌───────────────────────────────┐
│ Agent.run() / check()         │  src/agent/agent.py
│ preflight（不调用 LLM）        │
│  · use_llm / AGENT_ENABLED     │
│  · llm.configured ?            │
│  · llm_privacy_decision(...)   │  ← P4 唯一隐私入口（每次 LLM 调用前都会再判定）
└──────────────┬────────────────┘
               │ 允许
               ▼
┌───────────────────────────────┐
│ LLM Planner（真正的 LLM 参与） │  严格 JSON action 协议（非 function calling）
│ 判断意图 / 拆分问题 / 抽取要求 │  {"intent","action","query","sub_queries",
│ 选择工具（不裁决规则）         │   "requirement_fields","reason"}
└──────────────┬────────────────┘
               │ action ∈ {search_knowledge, check_requirement, get_conflict_options, clarify}
               ▼
┌────────────────────────────────────────────────────────────┐
│ 确定性工具（复用现有规则，不复制、不改阈值）                 │
│  search_knowledge        → Pipeline.run(allow_requirement_route=False)
│                             V1 BM25/dual/覆盖门控/V2 merge 全保持现状
│  check_requirement       → requirement_check（规则自由文本优先；
│                             Planner requirement_fields 仅规则解析失败时作 extractor fallback；
│                             未知组件整体拒绝；最低标准只看平台强制规范）
│  get_conflict_options    → tenant V2 merge 冲突 → gate=conflict + options[] + 决策日志
│  clarify                 → gate=clarify（不调用工具）                         │
└──────────────┬─────────────────────────────────────────────┘
               │ base = 工具结果（clauses/citations/primary/supporting/gate/options 以此为准）
               ├── gate=conflict → 跳过 Synthesizer，原样返回并列 options（LLM 不得选边）
               ├── gate∈{fallback,clarify} → 确定性回退（不放宽门控；fallback=tool_gate_*）
               ▼ gate=answer
┌───────────────────────────────┐
│ LLM Synthesizer                │  只读取主依据条文 + 规则结论（不读取辅助条文全文）
│ 先结论；只保留 1~2 主依据；    │  有其余依据必须写“其余依据见依据栏”
│ 不新增数字/条文号/标准号/日期  │
└──────────────┬────────────────┘
               ▼
┌───────────────────────────────┐
│ Verifier（必须通过）            │
│  · schema validate_output      │
│  · 引用三校验 verify_citations │
│  · 数值一致 check_value_fabricated（只允许主依据条文/已核表/query）
│  · 条文号白名单（只允许主依据条文号）
│  · 标准号白名单（不得出现观测之外的标准号）
│  · 日期白名单（不得新增生效日期）
│  · 主依据引用提示 + “依据栏”提示
│  · requirement_check 结论一致（不得推翻 executable）
│  · 工具字段未被修改（clauses/citations/primary/supporting/options/gate）
└──────────────┬────────────────┘
               ├── 通过 → answer = LLM 合成（answer_llm_used=true）
               └── 失败 → 重试 1 次（带校验错误反馈）；仍失败 → 回退规则短回答模板，
                          fallback / llm_fallback 记录原因（不静默失败）
```

## 2. Agent 输出标准字段

最终输出在原有 Pipeline 字段（`gate`、`answer`、`clauses`、`citations`、`primary_citations`、
`supporting_citations`、`options`、`requirement_check` 等）之上增加/统一：

| 字段 | 含义 |
|---|---|
| `answer` | 简短回答：先结论，1~2 条主依据，其余依据提示“见依据栏” |
| `clauses` / `citations` | 完整依据（保持工具结果，不被 LLM 修改；依据栏显示全部） |
| `primary_citations` / `supporting_citations` | 1~2 条主依据 / 其余依据（确定性拆分） |
| `llm_used` | LLM 在主链路某一环节（Planner 或 Synthesizer）输出被采用 |
| `answer_llm_used` | 最终 `answer` 是否由 Synthesizer 生成并通过 Verifier |
| `llm_roles` | 被采用的 LLM 角色列表（`planner` / `synthesizer`） |
| `model` | 当前配置/使用的模型名（不记录密钥） |
| `tool_trace` | 步骤轨迹：`plan`（llm/ok/action/sub_queries/requirement_fields/latency_ms）→ `tool`（tool/gate/citations）→ `verify`（attempt/ok/errors）→ `synthesizer` / `synthesize_fallback` |
| `fallback` / `llm_fallback` | 回退原因（`None` 表示 LLM 合成且校验通过）；如 `agent_disabled` / `not_configured` / `privacy_blocked_external_llm` / `planner_invalid_json` / `value_fabricated` / `clause_ref_invalid` / `standard_ref_invalid` / `verdict_contradiction` / `tool_gate_fallback` / `tool_gate_clarify` / `conflict_requires_client_choice` |
| `gate` | `answer` / `clarify` / `fallback` / `conflict`（由工具/规则决定，LLM 不能改变） |

## 3. 配置与隐私

- `AGENT_ENABLED`（默认 `true`）：`web/server.py` 的 `/api/ask`、`/api/requirement`、`/api/choice`
  经 `Agent` 调用；设为 `false`（测试/离线）或 LLM 未配置/模型不可用时自动回退确定性 Pipeline。
- `ALLOW_EXTERNAL_LLM_FOR_PRIVATE`（默认 `false`）继续有效：
  - 私有租户（`tenant_id != platform`）+ 外部 LLM + 开关 false → **不调用外部 LLM**、私有内容不进请求体、
    回退确定性结果，`fallback="privacy_blocked_external_llm"`；
  - 本地模型（`localhost/127.0.0.1/::1/0.0.0.0`）无需开关，可直接作为私有内容 LLM；
  - 平台内容按配置可用真实 LLM；
  - 开关 true 才显式允许发送最小必要内容（Planner 只发用户问题；Synthesizer 只发主依据观测 + 规则结论，
    不发送不相关私有库内容/整个语料）。
- `/api/choice` 的客户选择结论仍是确定性规则（`resolve_decision`，不调用外部 LLM），经 Agent 入口附带标准字段；
  冲突 `gate=conflict` 时 Agent 跳过 Synthesizer，LLM 不能选边。

## 4. 关键边界

- **不变量**：强制底线、甲方要求优先级、R0/R5、版本/副本、BM25/阈值（8.0）/coverage（0.30）、
  域路由、V2 merge 冲突门控、引用三校验、数值一致校验均未改动；没有借 Agent 名义放宽门控。
- **Planner 协议**：当前 `LLMClient.chat()` 未实现 OpenAI tools/function calling，
  因此采用**严格 JSON action 协议**（action 白名单 + 字段校验 + 非法即回退/启发式），不伪装成 function calling。
- **规则优先**：requirement_check 先走自由文本规则解析；Planner 抽取的 `requirement_fields`
  只作规则解析失败时的 extractor fallback，且正文不得含 executable/verdict 等结论字段。
- **前端状态显示（V3.1）**：`web/static/app.js` 已按后端真实字段显示：assistant 消息 meta
  `LLM · <model> · planner + synthesizer`（按 `llm_roles`）或 `规则回退 · <fallback>`；侧栏
  Agent ON/OFF、LLM 配置/模型（无 key 显示“未配置”）、资料域与隐私限制；assistant 消息折叠区
  “查看 Agent 步骤”只展示 `tool_trace` 步骤与状态（不展示隐藏推理）；私有租户被隐私阻止时显示
  “私有内容未外发，已回退规则”。`/api/bootstrap` 新增 `app.agent`（enabled / llm_configured / model /
  local_model / provider / external_allowed_for_private），旧 `app.privacy` 字段保留兼容。
- **端口独占（V3.1）**：`web/server.py` 同一端口只允许一个实例（`SingleBindHTTPServer`，
  Windows `SO_EXCLUSIVEADDRUSE`），占用时报 `PORT_IN_USE` 并以退出码 2 退出；不自动结束未知进程；
  `web/start_ui.bat` 支持可选端口参数并检测失败。

## 5. 运行与验收

```bash
# 离线（确定性回退，不联网）
python tools/run_agent_smoke.py
# 真实 LLM live smoke（读取 .env；不打印密钥）
python tools/run_agent_smoke.py --use-llm
# 测试
python -m unittest discover -s tests
```

留档：`eval/agent_smoke_report.md`、`eval/agent_smoke_results.json`
（模型、每例耗时、tool_trace、fallback、answer 字数/citations/主辅拆分）。

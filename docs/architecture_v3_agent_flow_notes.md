# 工程资料合规问答单 Agent 流程链路图（V3.1）— 说明与核对

- 图源（可编辑矢量）：[`docs/architecture_v3_agent_flow.svg`](architecture_v3_agent_flow.svg)
- 高清导出：[`docs/architecture_v3_agent_flow.png`](architecture_v3_agent_flow.png)
  - 逻辑画布：**1672 × 941**（16:9 横版）
  - 导出尺寸：**3344 × 1882**（1672×941 的 2× 高清渲染）
- 口径：版本 3.1，日期 2026-12-15，**283 tests**；平台 576 chunk / 538 条进索引
- 读取依据：当前 `README.md`、`docs/architecture.md`、`docs/acceptance.md`、`docs/limitations.md`、`web/README.md`、`web/server.py`、`src/agent/agent.py`、`src/generate/pipeline.py`、`src/v2/requirement_check.py`、`src/v2/merge.py`、`src/v2/decisions.py`、`eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.json`、`eval/agent_smoke_report.md`、`eval/acceptance_v3/`。

---

## 1. 内容大纲 / 线框

```text
基线 · 工程资料合规问答单 Agent 流程链路
preflight → LLM Planner（严格 JSON action）→ 确定性工具 → LLM Synthesizer → Verifier → answer / fallback

[入口层] query + tenant_id（Web/CLI） | /api/requirement | /api/choice | 283 tests / 回放

[单 Agent 主链路 · Agent.run(query + tenant_id)]
 STEP 01 preflight
   → 通过 → STEP 02 LLM Planner（严格 JSON action · 非 function calling）
      → action → STEP 03 确定性工具（search_knowledge / check_requirement /
        get_conflict_options / apply_choice / resolve_decision）
         ├─ gate=answer → STEP 04 LLM Synthesizer → STEP 05 Verifier → 输出
         ├─ gate=conflict → 跳过 Synthesizer → 冲突分支 · 客户选择 → JSONL
         └─ gate=fallback / clarify / Planner clarify → 规则回退 / 澄清
      │
      └─ 阻断 / 调用失败 / JSON 非法 → 回退分支

[下方分支]
 回退 / 阻断 · 规则兜底：preflight 阻断、Planner 失败、非法 JSON（heuristic plan）、
   tool fallback/clarify、Synthesizer/Verifier 失败；不静默失败，fallback 记录原因
 冲突分支 · 客户选择：gate=conflict → 跳过 Synthesizer → options[] →
   /api/choice → record_choice（拒绝不可选）→ resolve_decision 确定性结论 → JSONL 回放/改选
 输出契约 / 可追溯：answer / clauses / citations / primary / supporting /
   llm_used / answer_llm_used / model / llm_roles / tool_trace / fallback / gate / agent_version

[真实链路示例]
 01 P1 条文问答：search_knowledge → gate=answer → Synthesizer → Verifier ✓ → 8 件 / 表 3.0.9
 02 A3 要求判断：check_requirement → executable=false → Synthesizer → Verifier ✓ → 不可执行 / GB55032 4.2.2
 03 demo-acme 隐私阻断：preflight → privacy_blocked_external_llm → 确定性路径（不调用外部 LLM）
```

---

## 2. 自检结果

| 检查项 | 结果 | 依据 |
|---|---|---|
| 单 Agent，非多 Agent | 通过 | 图中只有一条 `Agent.run` 主链路；无多 Agent 网络、MCP/SOA/SKILL 或 Agent 间通信 |
| LLM 只负责规划与生成 | 通过 | 橙色仅用于 STEP 02 `LLM Planner` 与 STEP 04 `LLM Synthesizer`；STEP 03 确定性工具、STEP 05 Verifier、回退分支均为规则/确定性模块 |
| Planner 严格 JSON action，非 function calling | 通过 | STEP 02 标注严格 JSON action；合法 JSON 按 action 路由，非法 JSON → `_heuristic_plan`；`LLMClient.chat()` 未实现 tools |
| LLM 不裁决、不检索、不改工具字段 | 通过 | 工具层标注“规则结果为准 · LLM 不能绕过”；Synthesizer 标注“不检索 · 不裁决 · 不改 clauses / citations / gate”；Verifier 校验工具字段未被修改；冲突跳过 Synthesizer，LLM 不得选边 |
| 流程与代码一致 | 通过 | 各步骤、gate 分支、重试 1 次、fallback 原因与具体函数见 §3 |
| 数字与证据一致 | 通过 | 283 tests、576/538、P1/A3/demo-acme 行为均来自当前 README、验收日志与 smoke JSON；见 §4 |
| 无伪造数据 / 无假 LLM | 通过 | 输出契约与 Web UI 行明确“只显示真实字段 / 不硬编码模型、角色”；场景均来自真实 smoke 结果 |
| 文字与渲染 | 通过 | 1672×941 逻辑画布、Edge 2× 导出；逐区核对无文字溢出、遮挡或截断；SVG 为可编辑源 |
| 不照搬参考图内容 | 通过 | 沿用浅灰白 16:9 排版语言；无汽车、多 Agent 网络、MCP/SOA/SKILL 或参考图水印 |

---

## 3. 步骤与实现对应

| 图中步骤 / 分支 | 代码与文件 | 真实行为 |
|---|---|---|
| STEP 01 `preflight` | `src/agent/agent.py::Agent._preflight`、`_deterministic`、`src/generate/privacy.py::llm_privacy_decision` | 检查 `AGENT_ENABLED`（默认 true）、LLM 配置（无 key → `not_configured`）、隐私判定（私有 + 外部 LLM 默认阻断 → `privacy_blocked_external_llm`）；关闭时 `agent_disabled`；任一阻断走确定性路径并记录 `fallback`。`USE_LLM` 默认 false，仅兼容旧 Pipeline 语言层/抽取入口。 |
| STEP 02 `LLM Planner` | `Agent.run`、`_chat(PLANNER_SYS, ...)`、`_parse_json_obj`、`_validate_plan`、`_heuristic_plan`、`PLANNER_ACTIONS` | 调用 LLM 输出严格 JSON object；校验 `action ∈ {search_knowledge, check_requirement, get_conflict_options, clarify}`、`intent / sub_queries / requirement_fields`，`MAX_SUB_QUERIES=3`；合法 JSON 记录 `roles=["planner"]` 并按 action 路由；非法 JSON 记录 `fallback` 后使用 `_heuristic_plan` 确定性规划并继续；调用错误/隐私阻断直接确定性回退。`action=clarify` 直接返回 `_clarify_output` 澄清请求。 |
| STEP 03 确定性工具 | `Agent._tool_search` / `_tool_requirement` / `_tool_conflict`、`Pipeline.run(..., allow_requirement_route=False)`、`Pipeline._run_requirement_check`、`src/v2/search.py`、`src/v2/merge.py`、`src/v2/requirement_check.py`、`src/v2/decisions.py` | 按 Planner action 执行：`search_knowledge` 复用 BM25 + 元数据 + 域路由 + V2 `search_libraries` / `merge_candidates`，平台路径保留 `THRESHOLD=8.0 / COVERAGE_MIN=0.30 / MULTI_RATIO=0.7 / MULTI_CAP=8`；`check_requirement` 规则优先，Planner 抽取字段仅作为规则解析失败的 `extractor_override`，输出 `executable=true/false/null`、合同四态、定性组件；`get_conflict_options` 由 merge 的 `conflict_required` 进入 gate=conflict，生成 `options[]` 与决策日志；`apply_choice / resolve_decision` 只在客户选择分支使用。 |
| 主链路箭头 → Synthesizer | `Agent.run` 中 gate 判断 | 仅当工具结果为 `gate=answer` 才进入 Synthesizer；`gate=conflict` 跳过并记录 `conflict_requires_client_choice`；其他 gate 跳过并记录 `tool_gate_<gate>`（live smoke 的 A4/A5 即 `tool_gate_fallback`）；`action=clarify` 不进入工具/Synthesizer。 |
| STEP 04 `LLM Synthesizer` | `Agent._synthesize`、`_synth_user_prompt`、`_primary_clauses`、`MAX_ANSWER_CHARS=500` | 只把主依据观测、规则结论、规则短回答参考交给 LLM；要求先结论、1~2 主依据、其余写“其余依据见依据栏”；`answer` 不超过 500 字；隐私阻断/LLM 错误直接返回规则结果并记录 `fallback`；成功候选进入 Verifier，通过后才标记 `answer_llm_used=True` 并把 `synthesizer` 加入 `llm_roles`。 |
| STEP 05 `Verifier` | `Agent._verify_candidate`、`src/generate/schema.py::validate_output` / `verify_citations` / `check_value_fabricated` | 校验 `gate` 不变、工具字段（`clauses/citations/primary_citations/supporting_citations/options/decision_id/requirement_check`）未被修改、非空、≤500 字；schema、引用三校验（存在/集合内/原文支持性）、数值来源、条文号/标准号/日期白名单、requirement 结论一致、主依据引用与“依据栏”提示；失败重试 1 次（attempt 1→2），仍失败用首个错误码记录 `fallback` 并回退规则短回答。 |
| 回退 / 阻断 · 规则兜底 | `Agent._preflight` / `run` / `_deterministic` / `_synthesize`、`Pipeline.run` / `check` | 覆盖：preflight 阻断（`agent_disabled` / `not_configured` / `privacy_blocked_external_llm`）；Planner 调用失败/隐私阻断（`llm_error` / `privacy_blocked_external_llm`）；Planner JSON 非法（`_heuristic_plan` + 记录 fallback，继续工具）；工具 gate fallback/clarify（`tool_gate_fallback` / `tool_gate_clarify`）；Synthesizer 阻断/错误；Verifier 重试仍失败（如 `value_fabricated` / `clause_ref_invalid` / `verdict_contradiction` / `verify_failed`）。所有结果保留 `fallback` 原因与 `tool_trace`，不静默失败。 |
| 冲突分支 · 客户选择 | `Pipeline._run_v2`、`src/v2/decisions.py::build_options` / `log_conflict` / `record_choice` / `resolve_decision`、`web/server.py::_api_choice`、`Agent.apply_choice` / `Pipeline.apply_choice` | `gate=conflict` 跳过 Synthesizer，不输出单一结论；`build_options` 生成 `options[]`（含 `admissible` / `admissible_reason`）并追加 JSONL；`/api/choice` 走 `apply_choice` / `record_choice`，拒绝不可选选项；未知 strictness 不可默认放行（`unverifiable_against_mandatory_floor`）；`resolve_decision` 生成确定性 `answer + citations + reminders`（不调用外部 LLM），追加 `resolved` 记录；`/api/decision` 可按 `decision_id` 回放，可改选。 |
| 输出契约 / 可追溯 | `Agent._finalize`、`web/server.py`、`web/static/app.js` | Agent 统一输出 `answer / clauses / citations / primary_citations / supporting_citations / llm_used / answer_llm_used / model / llm_roles / tool_trace / fallback / gate / agent_version=single-agent-v1`；Web UI 读取真实字段渲染 meta 与步骤折叠，不伪造 LLM 状态；`demo-acme` 默认显示 `规则回退 · privacy_blocked_external_llm` 与“私有内容未外发”。 |

---

## 4. 真实链路示例（对应图中底部三张卡）

| 图中场景 | 真实数据 | 证据 |
|---|---|---|
| 01 条文问答：“检验批容量是 100 时，最小抽样数量是多少” | P1：Planner `search_knowledge` → `gate=answer` → Synthesizer → Verifier ✓；`llm_used=true`、`answer_llm_used=true`、`model=deepseek-flash`、`llm_roles=["planner","synthesizer"]`、`fallback=null`；回答 8 件，引用 GB50300-2013 表 3.0.9 / 第 3.0.9 条 | `eval/agent_smoke_results.json`（P1：`answer_len=113`、`citations_count=1`） |
| 02 要求判断：“甲方要求只验收一般项目可以吗” | A3：Planner `check_requirement` → 规则判断缺少强制组件“主控项目”，`requirement_executable=false`（不可执行）→ Synthesizer → Verifier ✓；`deepseek-flash`、`llm_used=true`、`answer_llm_used=true`、`fallback=null`；依据 GB55032-2022 第 4.2.2 条，并提示未提供合同、无法确认合同约定 | `eval/agent_smoke_results.json`（A3：`answer_len=158`、`citations_count=1`） |
| 03 `demo-acme` 私有租户 + 外部 LLM | `preflight` 被 `llm_privacy_decision` 阻断 → 确定性路径；6 个 smoke 用例全部 `llm_used=false`、`answer_llm_used=false`、`llm_roles=[]`、`fallback=privacy_blocked_external_llm`；不调用外部 LLM、私有内容不进请求体 | `eval/agent_smoke_demo_acme.json`、`eval/agent_smoke_demo_acme.md` |

> 平台 live smoke 另有 A4/A5：Planner 可用，但工具 `gate=fallback` → 跳过 Synthesizer，`answer_llm_used=false`、`fallback=tool_gate_fallback`，由规则短回答兜底；说明“LLM 参与规划”不等于“回答一定由 LLM 合成”。

---

## 5. 数字口径

- 平台 576 chunk（GB50300 92 + GB55032 69 + GF 415）→ BM25 索引 538（排除条文说明/front_matter 等非正文）。
- 人工标注 5 条 requirement + 1 条 obligation。
- 283 tests（干净环境 0 skip）；42 条基线 = S-2 22 + B-25 10 + C5 10；C5-tenant 14/14。
- `required_facts`：主回答 + 完整依据 14/14；仅看 `answer` 11/14（C1-05 / C2-01 / C3-05 部分事实位于辅助依据）；B-25 两种口径均 10/10。
- 完整口径说明见 `docs/acceptance.md`；数据缺口见 `docs/limitations.md`（V2-22、B-1、B-24、V2-19、V2-20、B-10/B-18）。

---

## 6. 不变量（图中的硬约束）

1. 单 Agent；LLM 仅 Planner 与 Synthesizer 两处调用；Planner 是严格 JSON action，不是 function calling。
2. 强制底线 > 甲方明确要求 >（无明确要求时）同等适用取更严；R0/R5；未知 strictness 不可默认放行。
3. LLM 不得检索/排序/裁决/改引用与数字/改工具字段；Verifier 重试 1 次仍失败即回退。
4. `gate=conflict` 跳过 Synthesizer，规则并列 `options[]`，客户选择后 `resolve_decision` 确定性结论，LLM 不得选边。
5. P4：私有租户 + 外部 LLM 默认阻断（`privacy_blocked_external_llm`）；本地模型放行；显式授权仅发送最小必要内容；Agent 不能绕过 `llm_privacy_decision`。
6. 不静默失败：`fallback` 原因可见；`llm_used` 与 `answer_llm_used` 分开表达；`tool_trace` 保留各步骤。
7. 前端只显示后端真实字段，不伪造 LLM 状态；`demo-acme` 默认不回退到外部 LLM。

---

## 7. 复现渲染

```bash
"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
  --headless=new --disable-gpu --hide-scrollbars --no-first-run \
  --window-size=1672,941 --force-device-scale-factor=2 \
  --screenshot="F:/engineering-compliance-agent/docs/architecture_v3_agent_flow.png" \
  "file:///F:/engineering-compliance-agent/docs/architecture_v3_agent_flow.svg"
```

- 逻辑视口 1672×941；输出 PNG 3344×1882（2× 高清）。
- SVG 为可编辑源；使用系统字体（Microsoft YaHei / 系统等宽），不依赖外部图片或网络资源；图中无真实密钥、租户敏感内容或参考图水印。

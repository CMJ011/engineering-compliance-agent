# 工程资料合规问答 Agent — V3 最终验收报告（含 V3.1 收尾）

> 日期：2026-12-15　｜　仓库：`F:\engineering-compliance-agent`
> 架构：**单 Agent（LLM 主链路）**：`LLM Planner → 确定性工具 → LLM Synthesizer → Verifier → answer`（不做多 Agent）
> 结论：**283 tests OK**（干净环境无 `tenants/demo-acme`：283 通过、0 skip；带 demo 环境：283 通过）；42 条基线 / C5 / C5-tenant 不退化；V3 live smoke 通过；前端真实字段显示与端口互斥已完成。
> 历史报告：`docs/final_acceptance_report.md` 明确为 **V2 最终验收（236 tests）**，不代表当前 V3 结论。

## 0. 验收基线与提交

| 项 | 值 |
|---|---|
| V3 单 Agent 落地提交 | `990f442` |
| V3.1 前端状态显示 + 端口独占提交 | `ee24adb` |
| 本轮收尾提交 | 见 `git log -1 --oneline`（测试可复现性、UI 测试数动态读取、文档口径统一、GBK 编码修复） |
| 全量测试 | **283 tests OK**（`python -m unittest discover -s tests`） |
| V3 验收日志 | `eval/acceptance_v3/01_unittest.log`（UI 测试数真实来源；不再读 V2 的 236 日志） |
| 判定规则 | 未改：强制底线 > 甲方明确要求 > 更严、R0/R5、版本/重复、BM25/阈值 8.0/coverage 0.30/域路由、引用三校验、数值校验 |

## 1. Agent 链路与入口

入口：`src/agent/agent.py::Agent`（`run / check / run_requirement / check_requirement / apply_choice`）

```text
用户 query + tenant_id
  → preflight（AGENT_ENABLED / llm.configured / llm_privacy_decision）
  → LLM Planner（严格 JSON action 协议：intent / action / query / sub_queries / requirement_fields / reason）
  → 确定性工具（复用现有规则，不复制、不放宽门控）
       search_knowledge     → Pipeline.run(allow_requirement_route=False)（V1/V2 merge 原样）
       check_requirement    → requirement_check（规则自由文本优先；Planner 抽取字段仅规则失败时作 extractor fallback）
       get_conflict_options → gate=conflict + options[] + JSONL 决策日志
       clarify              → gate=clarify
  → gate=conflict：跳过 Synthesizer，原样并列 options（LLM 不得选边）
  → gate=fallback/clarify：确定性回退（不放宽门控）
  → LLM Synthesizer（只读主依据观测；先结论、1~2 主依据、其余见依据栏）
  → Verifier（schema、引用三校验、数值一致、条文号/标准号/日期白名单、
              主依据与依据栏提示、requirement 结论一致、工具字段未被修改）
       失败 → 重试 1 次（带错误反馈）→ 仍失败 → 回退规则短回答模板 + fallback 原因
  → answer（标准字段：answer/clauses/citations/primary_citations/supporting_citations/
            llm_used/answer_llm_used/llm_roles/model/tool_trace/fallback/gate/agent_version）
```

- 开关关系：`AGENT_ENABLED` 默认 `true`，控制 V3 Agent 的 Planner/Synthesizer 是否调用 LLM；旧 `USE_LLM` / `--use-llm` 只控制旧 `Pipeline._try_llm` 语言层改写与 `requirement_check` 抽取，不控制 Agent。隐私开关 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 对两者都生效。
- 隐私：每次 LLM 调用前都调用 `llm_privacy_decision`；私有租户 + 外部 LLM 默认 `privacy_blocked_external_llm`（不调用、私有内容不进请求体）；本地模型放行；显式授权才发送最小必要内容。

## 2. live smoke 结果（真实 LLM）

命令：`python tools/run_agent_smoke.py --use-llm`（platform）；`python tools/run_agent_smoke.py --use-llm --tenant demo-acme --out eval/agent_smoke_demo_acme.md`。
模型：`deepseek-flash`（`.env` 配置；不记录任何密钥）。留档：`eval/agent_smoke_report.md`、`eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.md`、`eval/agent_smoke_demo_acme.json`。

### platform（LLM 允许）

| 用例 | 问题 | gate | llm_used / answer_llm | model | llm_roles | fallback | 耗时 | 回答字数 / 依据 |
|---|---|---|---|---|---|---|---|---|
| P1 | 检验批容量是 100 时，最小抽样数量是多少 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1500.5 ms | 113 / 1 |
| A1 | 检验批质量验收合格应符合哪些规定 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1746.4 ms | 166 / 8 |
| A2 | 单位工程验收合格应符合哪些规定 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1099.6 ms | 178 / 8 |
| A3 | 甲方要求只验收一般项目可以吗 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1936.8 ms | 158 / 1（`executable=false`，引 `GB55032-2022#4.2.2`） |
| A4 | 哪些文件必须归档？哪些不用归？ | fallback | True / False | deepseek-flash | planner | `tool_gate_fallback` | 1295.6 ms | 21 / 0（门控未放宽） |
| A5 | 合同、招投标、图纸会审、设计变更、洽商记录归到哪里？ | fallback | True / False | deepseek-flash | planner | `tool_gate_fallback` | 955.4 ms | 21 / 0（门控未放宽） |

### demo-acme（私有租户，P4 隐私默认阻止外部 LLM）

| 用例 | gate | llm_used / answer_llm | model | llm_roles | fallback | 外部调用 |
|---|---|---|---|---|---|---|
| P1/A1/A2/A3/A4/A5（全部） | answer | False / False | deepseek-flash | `[]` | `privacy_blocked_external_llm` | **0 次**，规则回退 |

## 3. 前端真实字段显示、测试数与端口互斥（V3.1 收尾）

- **测试数（真实数据，不硬编码）**：`web/server.py::_tests_count()` 读取 `eval/acceptance_v3/*unittest*.log`（按修改时间取最新；仅在 V3 日志缺失时回退 V2 日志），解析 `Ran N tests`。当前 `eval/acceptance_v3/01_unittest.log` 为 `Ran 283 tests ... OK`，`/api/bootstrap` 的 `app.tests` / `stats.tests` 与侧栏 `#sideTests` 显示 **283**；已用 Edge headless 刷新页面验证：刷新前后 `#sideTests` 均为 `283 TESTS`（`app.tests=283`、`stats.tests=283`），留档 `eval/ui_tests_count_browser_check.json`；不再出现旧的 236。
- **前端显示（读取后端真实字段，非硬编码）**：
  - assistant 消息 meta：`LLM · <model> · planner + synthesizer`（按 `llm_roles`）或 `规则回退 · <fallback>`；
  - 侧栏：Agent ON/OFF、LLM 配置/模型（无 key 显示“未配置”）、资料域、隐私限制；
  - assistant/要求判断折叠区“查看 Agent 步骤（N）”：只展示 `tool_trace` 的 plan/tool/verify/synthesizer 步骤与状态，不展示隐藏推理；
  - `fallback=privacy_blocked_external_llm` 显示“私有内容未外发…已回退规则”，不假装用了 LLM；
  - 去掉旧静态 `RULE ENGINE` / “不调用外部 LLM” 文案；静态测试禁止 JS/HTML 写死 `deepseek-flash`。
- **端口互斥**：`SingleBindHTTPServer`（`allow_reuse_address=False` + Windows `SO_EXCLUSIVEADDRUSE`）；同一端口第二次启动输出 `PORT_IN_USE` 且退出码 2；不自动结束其他进程；`web/start_ui.bat` 检测 errorlevel 并提示，支持可选端口。`web/server.py --port` 沿用现有参数。
- 浏览器实测留档：`eval/ui_agent_browser_check.json`（demo-acme 显示规则回退隐私提示；切到 platform 后显示 `LLM · deepseek-flash · planner + synthesizer` 与 4 步 tool_trace）。
- 前端保持 demo-acme 默认租户、P4 隐私默认 false、不改业务交互与高对比白底黑字样式（仅最小增量状态样式）。

## 4. required_facts 新口径（披露）

V3 短回答后，`answer` 只保留 1~2 条主依据（结论+主依据+其余见依据栏），完整依据仍在 `clauses/citations/answer_full`。因此 `required_facts` 的检查口径明确为 **「主回答 + 完整依据（clauses 原文）」**（`evidence_text`），未删除任何事实、未弱化断言文本：

| 评估集 | 应答题数 | answer-only | 主回答 + 完整依据 | 说明 |
|---|---|---|---|---|
| S-2 标准 22 条 | 14 | **11/14** | **14/14** | answer-only 缺：C1-05（专业监理工程师/专业质量检查员/专业工长，位于辅助依据）、C2-01（建设单位项目负责人）、C3-05（全部条文必须严格执行）；事实均保留在完整依据中 |
| B-25 合同 10 条 | 10 | **10/10** | **10/10** | 口径同样统一为「主回答+完整依据」；当前 answer-only 恰好也 10/10，无事实缺失 |

- `tools/run_s2.py` 与 `tools/run_b25.py` 报告均使用 `evidence_text(out)` 口径并写明；`tests/test_s2_generate.py`、`tests/test_b25_contract_qa.py` 同步断言同一口径，未删事实。

## 5. 42 条基线 / C5 / C5-tenant 当前结果

| 评估 | 当前结果 |
|---|---|
| `tools/run_baseline.py` | 索引 538；hit@8 **14/14 = 100%**；首条 9/14 |
| `tools/run_s2.py`（标准 22） | schema 22/22；引用越界 0；数值编造 0；门控准确率 22/22；引用集合命中 14/14；L1 形式 22/22；required_facts 14/14（主回答+完整依据；answer-only 11/14） |
| `tools/run_b25.py`（合同 10） | gate 10/10；hit@8 10/10；首条 9/10；L1 形式 10/10；required_facts 10/10（主回答+完整依据；answer-only 10/10） |
| `tools/run_c5.py` | C5 pass **10/10**（独立规则层报告；**不等于新冲突 UI 覆盖 C5**） |
| `tools/run_c5_tenant.py` | 全部断言通过 **14/14** |
| 42 条基线口径 | S-2 22 + B-25 10 + C5 10 = 42 条：不退化 |

## 6. 测试可复现性与编码

- **干净环境**：临时移走 `tenants/demo-acme`（gitignored）后运行全量测试 → `Ran 283 tests ... OK`，**0 skip**；`tests/test_v3_ui_agent_status.py` 中 demo-acme 两条测试会临时创建 demo 租户并在结束后清理（已有真实 demo-acme 时绝不删除）。带 demo 环境同样 283 通过。
- **S2 控制台编码**：`tools/run_s2.py` 入口对 `stdout/stderr` 调用 `reconfigure(encoding="utf-8", errors="replace")`，GBK 控制台不再因 `⊆` 等字符抛 `UnicodeEncodeError`；已实测 `PYTHONIOENCODING=gbk python tools/run_s2.py` 退出码 0。其余验收脚本 `run_baseline/run_b25/run_c5/run_c5_tenant` 及 `run_requirement_check`、`run_llm_smoke`（默认不联网）同样在 GBK 下退出码 0；README 验收命令给出 `PYTHONIOENCODING=utf-8`（Git Bash / PowerShell 写法）。
- 全量测试当前：**283 tests OK**（`eval/acceptance_v3/01_unittest.log`）。

## 7. 仍未解决的数据缺口（本轮不补）

| 编号 | 缺口 | 口径 |
|---|---|---|
| **V2-22** | 平台数值型强制底线缺失（GB55032 68 条仅 4.2.2 定性 ordinal 标注，无数值型 min/max 基线） | 数值要求常 `no_mandatory_baseline`；不编造数值 |
| **B-1** | GB55032 68 条正文来源建标库 HTML，未逐条官方核验，有标点噪声 | `verification_status=unverified`，强制底线仍作底线仅警告 |
| **B-24** | GF-2017-0201 402/415 条未逐条官方核对（13 条 SAMR 抽样一致） | 其余不标 `official_verified` |
| **V2-19** | 合同/招标冲突自动检测未做 | 仍由人工 manifest 标记，不伪装自动检测 |
| **V2-20** | 平台标注仅 5 条（其余 571 条 null） | 未标注事项不硬判 |
| B-10/B-18 | 部分标准题 top1 非期望；多条文证据上限 8 条 | 已知项，不在收尾轮修改 |

详见 `docs/known_data_gaps.md`、`docs/backlog.md`。

## 8. 红线与未改项确认

- 未改强制底线、甲方要求优先级、R0/R5、版本/重复、BM25/阈值 8.0/coverage 0.30/域路由、引用三校验、数值校验。
- 未改 P4 隐私策略与 `demo-acme` 默认隐私行为；没有为了让 UI 显示 LLM 而给 demo-acme 打开外部 LLM。
- 未改 Demo 默认租户选择；`demo-acme` 仍是默认租户；切到 platform 或使用本地模型才显示 LLM 参与。
- 未用 LLM 决定优先级/冲突：冲突 gate 跳过 Synthesizer，只返回并列 options；requirement 结论由规则判定且 Verifier 拦截矛盾。
- 未新增功能、未做多 Agent；本轮仅收尾（UI 测试数真实化、V3 验收文档、口径清理、测试可复现、GBK 编码修复、全量回归）。

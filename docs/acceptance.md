# 当前验收结果

> 当前版本：3.1　｜　当前日期：2026-12-15　｜　测试：**283 tests OK**（干净环境 283 通过、0 skip；带演示租户 283 通过）
> 验收记录：`eval/acceptance_v3/`（`01_unittest.log` ～ `06_run_c5_tenant.log` 与 `exit_codes.txt`）；六个命令退出码均为 0。

## 1. 测试

```bash
python -m unittest discover -s tests
```

```text
Ran 283 tests ... OK
```

- 测试覆盖：条文解析与元数据、检索与门控、引用三校验与数值校验、要求判定（数值/定性/合同状态）、两库检索与合并、冲突门控/options/客户选择/JSONL 决策日志、隐私开关与脱敏、单 Agent Planner/工具/Synthesizer/Verifier、本地 Web 接口与前端静态字段绑定、端口互斥与启动脚本。
- 复现环境：
  - 干净环境（无 `tenants/demo-acme`）：**283 通过、0 skip**。`tests/test_v3_ui_agent_status.py` 中相关用例在测试内临时创建 `demo-acme` 并在结束后清理（已有 `demo-acme` 时不会删除）。
  - 带演示租户环境（存在 `tenants/demo-acme`）：**283 通过**。
- 编码：`tools/run_s2.py` 入口将 stdout/stderr 切换为 UTF-8；`PYTHONIOENCODING=gbk` 下 `run_s2.py` 退出码 0。`run_baseline` / `run_b25` / `run_c5` / `run_c5_tenant` / `run_requirement_check` / `run_llm_smoke`（默认不联网）在 GBK 下同样退出码 0。
- 验收日志：`eval/acceptance_v3/01_unittest.log`（283 tests OK）、`02_run_baseline.log`、`03_run_s2.log`、`04_run_b25.log`、`05_run_c5.log`、`06_run_c5_tenant.log`、`exit_codes.txt`。

## 2. 评估结果

### 2.1 42 条基线（S-2 标准 22 + B-25 合同 10 + C5 10）

| 评估项 | 当前结果 | 证据 |
|---|---|---|
| 检索基线 `run_baseline.py` | 索引 538；hit@8 **14/14 = 100%**；首条 9/14 | `eval/day1_baseline.md` |
| S-2 标准 22 条 `run_s2.py` | schema 22/22；引用越界 0；数值编造 0；门控 **22/22**；引用集合命中 **14/14**；L1 形式 **22/22**；required_facts **14/14**（主回答+完整依据；仅 `answer` 为 11/14） | `eval/day2_s2_report.md` |
| B-25 合同 10 条 `run_b25.py` | gate **10/10**；hit@8 **10/10**；首条 9/10；L1 形式 **10/10**；required_facts **10/10**（主回答+完整依据；仅 `answer` 亦 10/10） | `eval/day4_b25_report.md` |
| C5 冲突规则层 `run_c5.py` | pass **10/10**（独立规则层评估；不等同于新冲突 UI 覆盖） | `eval/day3_c5_report.md` |
| C5-tenant 两库合并 `run_c5_tenant.py` | 全部断言 **14/14**（全 synthetic 用例） | `eval/day5_c5_tenant_report.md` |

### 2.2 required_facts 口径（必须同时说明）

短回答只把 1~2 条主依据放进 `answer`，完整依据仍保存在 `clauses / citations / answer_full`。`required_facts` 的检查口径为 **“主回答 + 完整依据（`clauses` 原文）”**（`evidence_text`），未删除任何事实，也未弱化断言：

| 评估集 | 应答题数 | 仅看 `answer` | 主回答 + 完整依据 | 差异说明 |
|---|---|---|---|---|
| S-2 标准 22 条 | 14 | **11/14** | **14/14** | 仅看 answer 缺 C1-05（专业监理工程师 / 专业质量检查员 / 专业工长）、C2-01（建设单位项目负责人）、C3-05（全部条文必须严格执行）；这些事实位于辅助依据，完整依据中保留 |
| B-25 合同 10 条 | 10 | **10/10** | **10/10** | 口径同样统一为“主回答 + 完整依据”；当前两种口径均为 10/10 |

- `tools/run_s2.py` 与 `tools/run_b25.py` 均按“主回答 + 完整依据”输出报告并写明口径；`tests/test_s2_generate.py`、`tests/test_b25_contract_qa.py` 使用同一口径。
- `L1 形式 22/22` 只表示结构/引用/数字不编造等形式项通过，不等同于语义正确率；语义要点由 required_facts 覆盖。

## 3. Agent live smoke

命令：

```bash
python tools/run_agent_smoke.py --use-llm
python tools/run_agent_smoke.py --use-llm --tenant demo-acme --out eval/agent_smoke_demo_acme.md
```

模型：`deepseek-flash`（通过 `.env` 配置；不记录任何密钥）。记录文件：[eval/agent_smoke_report.md](../eval/agent_smoke_report.md)、[eval/agent_smoke_results.json](../eval/agent_smoke_results.json)、[eval/agent_smoke_demo_acme.md](../eval/agent_smoke_demo_acme.md)、[eval/agent_smoke_demo_acme.json](../eval/agent_smoke_demo_acme.json)。

### 平台基准库（允许 LLM）

| 用例 | 问题 | gate | llm_used / answer_llm_used | model | llm_roles | fallback | 耗时 | 回答字数 / 依据 |
|---|---|---|---|---|---|---|---|---|
| 问答 1 | 检验批容量是 100 时，最小抽样数量是多少 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1500.5 ms | 113 / 1 |
| 问答 2 | 检验批质量验收合格应符合哪些规定 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1746.4 ms | 166 / 8 |
| 问答 3 | 单位工程验收合格应符合哪些规定 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1099.6 ms | 178 / 8 |
| 要求判定 | 甲方要求只验收一般项目可以吗 | answer | True / True | deepseek-flash | planner + synthesizer | 无 | 1936.8 ms | 158 / 1（`executable=false`，引 `GB55032-2022#4.2.2`） |
| 边界 1 | 哪些文件必须归档？哪些不用归？ | fallback | True / False | deepseek-flash | planner | `tool_gate_fallback` | 1295.6 ms | 21 / 0 |
| 边界 2 | 合同、招投标、图纸会审、设计变更、洽商记录归到哪里？ | fallback | True / False | deepseek-flash | planner | `tool_gate_fallback` | 955.4 ms | 21 / 0 |

- 前四行（gate=answer 的用例）的 `tool_trace` 为 `plan → tool → verify → synthesizer`，全部校验通过，无回退。
- 边界 1 / 边界 2 的工具结果仍为 `gate=fallback`：采用既有阈值/coverage 门控，不通过放宽门控让 LLM 回答；`fallback=tool_gate_fallback`，`answer_llm_used=false`。

### 租户私有库 `demo-acme`（隐私默认阻止外部 LLM）

| 用例 | gate | llm_used / answer_llm_used | model | llm_roles | fallback | 外部 LLM 调用 |
|---|---|---|---|---|---|---|
| 全部 6 个用例 | answer | False / False | deepseek-flash | `[]` | `privacy_blocked_external_llm` | 0 次；规则回退 |

- 私有内容不进入请求体；`tool_trace` 为 `plan`（跳过）→ `tool`（确定性 Pipeline 回退）。
- 平台或本地模型场景才允许 LLM 参与；显式授权时才发送最小必要内容。

## 4. 本地 Web UI 与 Agent 状态显示验收

- **真实字段显示**（浏览器实测记录：[eval/ui_agent_browser_check.json](../eval/ui_agent_browser_check.json)）：
  - 平台基准库：消息 meta 显示 `LLM · deepseek-flash · planner + synthesizer`；折叠区“查看 Agent 步骤（4）”显示 `plan / tool / verify / synthesizer` 状态；无隐私提示；
  - `demo-acme`：消息 meta 显示 `规则回退 · privacy_blocked_external_llm`；消息内提示“私有内容未外发…已回退规则”；折叠区显示跳过/确定性工具步骤；侧栏显示 Agent ON、LLM 配置、资料域与隐私限制。
- **UI 测试数**（浏览器实测记录：[eval/ui_tests_count_browser_check.json](../eval/ui_tests_count_browser_check.json)）：
  - `web/server.py::_tests_count()` 读取最新 `eval/acceptance_v3/*unittest*.log`，解析 `Ran N tests`；
  - 首次加载与刷新后，侧栏 `#sideTests` 均为 `283 TESTS`，`/api/bootstrap` 的 `app.tests = 283`、`stats.tests = 283`；不是手写数字。
- **端口互斥**：`SingleBindHTTPServer`（`allow_reuse_address=False` + Windows `SO_EXCLUSIVEADDRUSE`）；同端口第二个实例返回退出码 2 并输出 `PORT_IN_USE`，不自动结束其他进程；`web/start_ui.bat` 检测失败并提示，支持可选端口参数。对应测试在 `tests/test_web_server_port.py`。
- **GBK 控制台**：`tools/run_s2.py` 在入口对 stdout/stderr 重新配置 UTF-8；其余验收脚本在 GBK 下均正常退出。

## 5. 验收命令与日志

```bash
python -m unittest discover -s tests
python tools/run_baseline.py
python tools/run_s2.py
python tools/run_b25.py
python tools/run_c5.py
python tools/run_c5_tenant.py
```

| 日志 | 内容 | 退出码 |
|---|---|---|
| [eval/acceptance_v3/01_unittest.log](../eval/acceptance_v3/01_unittest.log) | 283 tests OK | 0 |
| [eval/acceptance_v3/02_run_baseline.log](../eval/acceptance_v3/02_run_baseline.log) | hit@8 14/14 | 0 |
| [eval/acceptance_v3/03_run_s2.log](../eval/acceptance_v3/03_run_s2.log) | schema 22/22、L1 22/22、required_facts 14/14 | 0 |
| [eval/acceptance_v3/04_run_b25.log](../eval/acceptance_v3/04_run_b25.log) | gate 10/10、hit@8 10/10、required_facts 10/10 | 0 |
| [eval/acceptance_v3/05_run_c5.log](../eval/acceptance_v3/05_run_c5.log) | C5 pass 10/10 | 0 |
| [eval/acceptance_v3/06_run_c5_tenant.log](../eval/acceptance_v3/06_run_c5_tenant.log) | C5-tenant 14/14 | 0 |

## 6. 口径与边界提示

- 测试结果只代表当前评估集与固定数据；不得对外宣称“语义正确率 100%”。
- C5 10/10 为独立规则层结果，不等于新冲突 UI 覆盖 C5；C5-tenant 覆盖两库合并与隔离 14 条 synthetic 用例。
- 平台 576 chunk / 538 索引、人工标注 5 条 requirement + 1 条 obligation；未标注事项不硬判。
- 已知数据缺口（V2-22、B-1、B-24、V2-19、V2-20、B-10/B-18）与范围限制见 [docs/limitations.md](limitations.md)；来源与核验范围见 [docs/sources_and_verification.md](sources_and_verification.md)。

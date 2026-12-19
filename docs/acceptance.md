# 验收结果

> 测试：**290 tests OK**（干净环境 290 通过、0 skip；带演示租户 290 通过）
> 验收记录：`eval/acceptance/`（`01_unittest.log` ～ `06_run_c5_tenant.log` 与 `exit_codes.txt`）；六个命令退出码均为 0。

## 1. 测试

```bash
python -m unittest discover -s tests
```

```text
Ran 290 tests ... OK
```

- 测试覆盖：条文解析与元数据、检索与门控、引用三校验与数值校验、要求判定（数值/定性/合同状态）、两库检索与合并、冲突门控/options/客户选择/JSONL 决策日志、隐私开关与脱敏、单 Agent Planner/工具/Synthesizer/Verifier、本地 Web 接口与前端静态字段绑定、端口互斥与启动脚本。
- 复现环境：
  - 干净环境（无 `tenants/demo-acme`）：**290 通过、0 skip**。`tests/test_v3_ui_agent_status.py` 中相关用例在测试内临时创建 `demo-acme` 并在结束后清理（已有 `demo-acme` 时不会删除）。
  - 带演示租户环境（存在 `tenants/demo-acme`）：**290 通过**。
- 编码：`tools/run_s2.py` 入口将 stdout/stderr 切换为 UTF-8；`PYTHONIOENCODING=gbk` 下 `run_s2.py` 退出码 0。`run_baseline` / `run_b25` / `run_c5` / `run_c5_tenant` / `run_requirement_check` / `run_llm_smoke`（默认不联网）在 GBK 下同样退出码 0。
- 验收日志：`eval/acceptance/01_unittest.log`（290 tests OK）、`02_run_baseline.log`、`03_run_s2.log`、`04_run_b25.log`、`05_run_c5.log`、`06_run_c5_tenant.log`、`exit_codes.txt`。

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

## 4. 本地 Web UI 验收（纯白问答封面）

- **页面范围**：类通用问答大模型的纯白首屏：左侧栏（品牌、新会话、当前项目、私域文档、历史会话、真实 Agent/模型状态）；居中封面（标题「探索合规的答案之境」、「知识范围 · 标准库 + 你提供的文件」、大圆角输入框、示例问题）；提问后进入对话区（用户气泡、助手回答、引用依据及「标准库」/「你提供的文件」出处标签、折叠步骤、底部输入框）。`gate=conflict` 时在回答内展示 `options[]`，可采用选项填写选择人后调用 `/api/choice` 生成确定性结论。不展示数据库统计、条文库内容、测试数、工作台/独立要求判断/决策日志页面，也不展示隐私提示横幅、规则回退胶囊或侧栏隐私说明。
- **多项目与会话持久化**：前端以「当前项目」为作用域（项目即私有租户，默认项目优先 `tenant-demo`）；提问自动做平台标准库 + 当前项目私有文件双库合并检索；上传与文档管理写入当前项目；问答与历史会话保存在 `data/runtime/sessions/` 并同步缓存到 `sessionStorage`，刷新/重开/重启服务后可在侧栏继续；「新会话」只开始新会话，不删除旧会话与上传文件。
- **真实字段显示**：左侧 `#agentStatus` 读取 `/api/bootstrap` 的 `app.agent`（`enabled / llm_configured / model / local_model / external_allowed_for_private`）；每条回答 meta 读取后端 `llm_used / model / llm_roles / answer_llm_used / fallback`，显示 `LLM · <model> · planner + synthesizer` 或 `规则回退 · <fallback>`；折叠区“查看步骤（N）”只展示 `tool_trace` 的步骤与状态。界面不展示隐私提示横幅、模型胶囊、规则回退胶囊或侧栏隐私说明。
- **自动化检查**：`tests/test_v3_ui_agent_status.py` 的静态断言覆盖真实字段绑定（非硬编码模型名）、纯白封面结构、不含数据库统计/决策日志接口/工作台节点；`tests/test_agent_web.py` 保持静态文件清单与 Agent 接口回归。
- **多项目浏览器实测（Edge）**：页面无「资料域」字样、无隐私提示横幅/规则回退胶囊/侧栏隐私说明；当前项目列表显示「默认项目」；文档列表显示当前项目已有文档并可打开详情弹窗；提问「本项目工期是多少天？」同时返回标准库与用户文件引用（共 16 条：标准库 8 / 你提供的文件 8），来源标签分别标注；历史会话保存在服务端并在侧栏显示，刷新/重开后仍在；页面无 JS 错误。无提示检查见 [eval/ui_single_workspace_check.json](../eval/ui_single_workspace_check.json)，来源计数见 [eval/ui_llm_refine_check.json](../eval/ui_llm_refine_check.json)。
- **本地账号、会话与使用日志实测**：首次打开显示「创建本地账号」页面，可创建账号或跳过直接使用；创建后 `/api/*` 要求登录 Cookie（未登录返回 401），登出后失效；使用日志写入 `data/runtime/logs/usage.jsonl` 且对手机号/邮箱/sk-/api_key 脱敏；`tests/test_runtime_state.py` 覆盖会话持久化、路径穿越校验、日志脱敏、密码哈希与登录令牌。
- **项目与私域文档 CRUD 实测**：创建项目可列出并重命名；上传文件可选 `参考资料 / 项目明确要求 / 本项目合同`；文档可查看片段预览、改名、改角色、替换文件、删除；删除文档同步清理解析文件、原始文件与明确要求 manifest，删除最后一个合同后合同完整性声明复位；跨项目按 `tenant_id` 隔离、不能用其他项目 `doc_id` 删除。`tests/test_projects_documents.py` 3 条覆盖上述路径；与 `test_runtime_state.py` 4 条合计计入全量 290 tests。
- **私有工作区 LLM 精炼实测（2026-12-16）**：本机 `.env` 显式设置 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true`；前端提问「本项目工期是多少天？」返回 `llm_used=true`、`answer_llm_used=true`、`model=deepseek-flash`、`llm_roles=["planner","synthesizer"]`、`fallback=null`，回答为一句结论（120 天）而非条文堆叠；引用 16 条中默认只显示 2 条主依据卡片，其余 14 条折叠，条文原文需点「查看原文」展开。记录见 [eval/ui_llm_refine_check.json](../eval/ui_llm_refine_check.json)，截图 `deliverables/test_docs/大模型精炼_回答.png`。
- **私有文件上传与隐私回退实测（`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 时）**：把 `deliverables/test_docs/项目专用质量与验收要求_测试私有文件.docx` 上传到默认项目（角色选「项目明确要求」），解析为 1 条片段并写入 `tenants/tenant-demo/parsed/` 与 manifest；提问「本项目工期是多少天？」返回 uploaded 文件引用，`gate=answer`、`fallback=privacy_blocked_external_llm`，无 `schema_errors/check_errors`。记录见 [eval/ui_upload_check.json](../eval/ui_upload_check.json)。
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
| [eval/acceptance/01_unittest.log](../eval/acceptance/01_unittest.log) | 290 tests OK | 0 |
| [eval/acceptance/02_run_baseline.log](../eval/acceptance/02_run_baseline.log) | hit@8 14/14 | 0 |
| [eval/acceptance/03_run_s2.log](../eval/acceptance/03_run_s2.log) | schema 22/22、L1 22/22、required_facts 14/14 | 0 |
| [eval/acceptance/04_run_b25.log](../eval/acceptance/04_run_b25.log) | gate 10/10、hit@8 10/10、required_facts 10/10 | 0 |
| [eval/acceptance/05_run_c5.log](../eval/acceptance/05_run_c5.log) | C5 pass 10/10 | 0 |
| [eval/acceptance/06_run_c5_tenant.log](../eval/acceptance/06_run_c5_tenant.log) | C5-tenant 14/14 | 0 |

## 6. 口径与边界提示

- 测试结果只代表当前评估集与固定数据；不得对外宣称“语义正确率 100%”。
- C5 10/10 为独立规则层结果，不等于新冲突 UI 覆盖 C5；C5-tenant 覆盖两库合并与隔离 14 条 synthetic 用例。
- 平台 576 chunk / 538 索引、人工标注 5 条 requirement + 1 条 obligation；未标注事项不硬判。
- 已知数据缺口（数值型强制基线、GB55032 官方核验、GF 逐条核对、合同/招标冲突人工标记、平台标注覆盖、检索排序/展示限制）与范围限制见 [docs/limitations.md](limitations.md)；来源与核验范围见 [docs/sources_and_verification.md](sources_and_verification.md)。

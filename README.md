# 工程资料合规问答 Agent

> 给资料员和项目技术员用的合规问答助手：把规范和合同条文变成**可查、可判、可追溯**的答案。
> 知识库：GB 50300-2013《建筑工程施工质量验收统一标准》+ GB 55032-2022《建筑与市政工程施工质量控制通用规范》+ GF-2017-0201《建设工程施工合同（示范文本）》（415 条，已进检索）+ 施工组织设计（脱敏样例，待建）
> 技术栈：Python / BM25（中文 2-gram 分词）+ 元数据双路检索 + 条款裁决规则 / 本地 Web UI：Python 标准库 HTTP 服务（`web/server.py`，`ThreadingHTTPServer`，无 FastAPI 依赖）/ LLM：V3 单 Agent LLM 主链路（`AGENT_ENABLED=true` 默认开启，Planner→确定性工具→Synthesizer→Verifier；旧 `USE_LLM=true` 仅控制旧 Pipeline 语言层改写/抽取入口；无 key/不可用自动回退规则；密钥由用户配置在 `.env`）

---

## 当前状态

### V3 单 Agent（LLM 主链路，2026-12-15）

- 入口 `src/agent/agent.py::Agent`（`query + tenant_id`），链路：**LLM Planner → 确定性工具 → LLM Synthesizer → Verifier → answer**；仍为单 Agent，不做多 Agent。
- Planner 用**严格 JSON action 协议**（当前 `LLMClient.chat()` 不支持 tools/function calling，不伪装）：判断意图、拆分 `sub_queries`、抽取 `requirement_fields`、选择 `search_knowledge / check_requirement / get_conflict_options / clarify`。
- 工具直接复用现有规则（`Pipeline.run(allow_requirement_route=False)`、`requirement_check`、V2 merge 冲突/options），**不改**强制底线/甲方要求优先级/R0/R5/阈值/coverage/域路由/引用校验/数字校验；`gate=conflict` 跳过 Synthesizer（LLM 不得选边），`gate=fallback/clarify` 确定性回退不放宽门控。
- Synthesizer 只读主依据观测输出短回答（先结论、1~2 主依据、其余见依据栏）；Verifier 校验 schema/引用三校验/数值/条文号白名单/标准号白名单/日期/主依据与依据栏提示/requirement 结论一致，失败重试 1 次后回退确定性模板，`fallback`/`llm_fallback` 记录原因。
- 标准字段：`answer / clauses / citations / primary_citations / supporting_citations / llm_used / answer_llm_used / llm_roles / model / tool_trace / fallback / gate`；`AGENT_ENABLED` 默认 `true`，测试/离线可关；无 key/不可用自动回退。**开关关系**：`AGENT_ENABLED` 控制 V3 单 Agent（Planner/Synthesizer）是否走 LLM 主链路；旧 `USE_LLM` / `--use-llm` 只控制旧 `Pipeline._try_llm` 语言层改写与 `requirement_check` 的 LLM 抽取，不控制 Agent；隐私开关 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 对两者都生效。
- 隐私：每次 LLM 调用前走 `llm_privacy_decision`；私有租户 + 外部 LLM 默认 `privacy_blocked_external_llm`（不调用、私有内容不进请求体）；本地模型放行；`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 才显式允许最小必要内容。
- `web/server.py` 的 `/api/ask`、`/api/requirement`、`/api/choice` 已接入 Agent（V3 仅后端接线；**V3.1 增加前端 LLM/回退状态显示**：`web/static/app.js` 读取真实 `llm_used/model/llm_roles/answer_llm_used/fallback/tool_trace` 与 `bootstrap.app.agent`，显示消息 meta、侧栏 Agent/LLM/资料域/隐私限制、折叠区“查看 Agent 步骤”，私有租户隐私阻断时明确提示“私有内容未外发，已回退规则”；新前端不改 demo-acme 默认租户与 P4 隐私策略）。
- 架构与字段说明：`docs/agent_architecture.md`；live smoke 留档：`eval/agent_smoke_report.md`、`eval/agent_smoke_results.json`（platform，`deepseek-flash`：P1 113 字 1 依据、A1 166 字 8 依据、A2 178 字 8 依据、A3 requirement_check 判 `executable=false` 引 `GB55032-2022#4.2.2`，均 `llm_roles=[planner, synthesizer]`、0 回退；A4/A5 截图问题仍 `gate=fallback`、`fallback=tool_gate_fallback`，未放宽门控）；`eval/agent_smoke_demo_acme.md/.json`（demo-acme：全部 `llm_used=false`、`fallback=privacy_blocked_external_llm`，规则回退）。
- **V3.1 前端状态显示（真实字段）**：`web/static/app.js` 读取 `result.llm_used / model / llm_roles / answer_llm_used / fallback / tool_trace` 与 `bootstrap.app.agent`，消息 meta 显示 `LLM · <model> · planner + synthesizer` 或 `规则回退 · <fallback>`；侧栏显示 Agent ON/OFF、LLM 配置/模型（未配置显示“未配置”）、资料域与隐私限制；助理消息折叠区“查看 Agent 步骤”只展示 tool_trace 步骤与状态（不展示隐藏推理）；`privacy_blocked_external_llm` 显示“私有内容未外发，已回退规则”。
- **端口独占**：`web/server.py` 用 `SingleBindHTTPServer`（`allow_reuse_address=False` + Windows `SO_EXCLUSIVEADDRUSE`），同端口第二次启动明确报错退出码 2（`PORT_IN_USE`），不自动结束其他进程；`web/start_ui.bat` 检测 errorlevel 并提示，支持可选端口参数。当前 8765 若有旧进程需手动关闭（本轮未自动杀进程）。
- 测试：`tests/test_agent.py` 21 条 + `tests/test_agent_web.py` 4 条 + `tests/test_v3_ui_agent_status.py` 10 条 + `tests/test_web_server_port.py` 4 条 → 全量 **283 tests OK**（干净 clone 无 `tenants/demo-acme` 同样 283 通过、0 skip：相关测试临时创建/清理 demo 租户；已有 demo-acme 时绝不删除）；42 条基线/C5/C5-tenant 不退化；浏览器实测留档 `eval/ui_agent_browser_check.json`。当前验收报告 `docs/v3_final_acceptance.md`。


### V2 历史进度（2026-12-14，已冻结 · 保留为历史记录；当前状态见上方 V3/V3.1）

**当前进度（2026-12-14）**：S-2 已关闭；S-3.1 完成 —— 合同语料进检索（索引 538）+ C5 规则裁决 10/10 + LLMClient/Mock + SAMR 抽样核对；**S-3.2 完成** —— LLM live 入口（`.env` + `USE_LLM` 开关 + 冒烟工具）+ B-25 合同问答评估集 10 条（gate 10/10 · hit@8 10/10 · 首条 9/10 · L1 形式 10/10 · required_facts 10/10）+ SAMR 核对扩至 13 条。标准 22 条基线无退化（hit@8 14/14、gate 22/22、L1 形式 22/22、required_facts 14/14）。**B-17 LLM live 通过（2026-12-14，model=`deepseek-flash`）；V2 Phase 0 设计定稿（含甲方明确要求优先级：强制底线 > 甲方明确要求 > 更严）+ **P1 租户骨架完成并修订**（tenant_id 强制过滤 / 租户管理 / 删除租户 / schema v2 回填 + source_type 持久化 / R0-4 核验语义修订（unverified 不排除、manual_review 阻断、official_verified/verification_scope）/ T 组 11 条 + 可采性 13 条，**133 tests**）；**P2 已完成**（C-34：`src/v2/search.py` `search_libraries` 两库同时检索 + `src/v2/merge.py` `merge_candidates`（R0-4/R0-8/R5/版本副本/互补/拒答）+ C5-tenant 14/14，**145 tests**）；**P2.5 已完成**（C-35：Pipeline 租户路径 `_run_v2` 接线 `search_libraries` + `merge_candidates`，平台-only 路径不变，`conflict_required` → 安全状态 fallback 不强行单答；甲方要求 manifest `tenants/<id>/client_requirements.json` + `tenant_admin.py mark`（未标记仍 advisory）；平台人工标注 `data/annotations/requirements_v0.json` 5 条（GB50300 3.0.9/3.0.10、GF2017 通用 15.2.1/7.3.2、GB55032 4.2.2）；R0-2 统一（推荐性国标参考并标「推荐性」）；`tests/test_v2_p25.py` 10 条，**155 tests**）；**P2.6 已完成**（C-36：A 规则 `src/v2/requirement_check.py::check_requirement()` 用户要求可执行性判定 executable(true/false/null) + minimum_standards/related_standards/differences/contract_note/reminders/citations（LLM 仅可选抽取、规则比较；unverified 强制底线仅警告；多个强制全部满足；引用过 verify_citations/check_value_fabricated）；`search_libraries(..., domain=standard|contract)` 域过滤下推到 BM25 predicate 修漏召回；`tools/run_requirement_check.py`；`tests/test_v2_p26.py` 18 条，**173 tests**）；**P2.7 已完成**（C-37：requirement_check 接入主 Pipeline 统一入口（『能否执行/可以吗』路由、平台-only 普通路径不变）；租户语料（最低标准仍只看平台强制规范；相关/合同提醒可看租户私有库，严格 tenant_id 隔离）；合同口径（GF 示范文本 `contract_template` 仅参考，不算用户合同；仅租户 `client_contract`/`contract_included=true` 算合同；无合同输出『未提供合同：无法确认合同约定』）；LLM 可选抽取（默认规则、失败回退规则、不采信 LLM 结论，CLI `--use-llm`）；`tests/test_v2_p27.py` 18 条，**191 tests**）；**P2.8 已完成**（C-38：合同状态补全 `has_contract`/`contract_status`（not_provided / provided_no_match / provided_match / provided_incomplete，完整性由 manifest `contract.complete` 或 chunk `contract_complete=true` 声明；未声明只能说『以已提供文件为限』）+ 按状态输出 `contract_note`；定性强制要求路由/判定（`is_requirement_check_query` 支持『甲方要求/取消/不验收/只验收/不得验收/可以吗』等要求结构；`data/annotations/obligations_v0.json` 为 `GB55032-2022#4.2.2` 标注 `required_components=[主控项目,一般项目]`；只验收一般项目/取消主控项目 → `executable=false` 引 `GB55032-2022#4.2.2`；无法识别 → unknown/需人工且不退回普通问答；LLM 仅映射目录）；`tests/test_v2_p28.py` 18 条，**209 tests**）；**P3 已完成**（C-39：完整 `gate=conflict`（`schema.GATES` 增 conflict；必须列 `options[]`，`clauses/citations` 为空，不输出单一结论红线）+ `src/v2/decisions.py` `build_options`（标准号/版本/条款/发布机关/生效日期、失效日/适用范围/效力层级/来源/原文/admissible+reason，低于强制底线选项 `admissible=false` 不可选）+ JSONL 决策日志 `data/runtime/decisions/<tenant>/<date>.jsonl`（`log_conflict`/`record_choice`/`load_decision`/`find_previous_choice`，同 query 带上次选择可改选）+ `tools/run_v2_choose.py`；`tests/test_v2_p3.py` 8 条，**217 tests**）；**P3.1 已完成**（C-40：选项可采性收紧——非 floor 选项**只有能证明等于/高于 floor 才 admissible=true**，无法比较（strictness 缺失/方向单位条件不同/定性 `required_components` 不可比）→ `admissible=false` + `unverifiable_against_mandatory_floor`，floor 本身可采；`record_choice` 继续拒绝不可选；新增 `resolve_decision()` + `Pipeline.apply_choice()` 生成最终结论（answer + clauses + citations + chosen_option + decision_id + reminders，确定性模板不调用外部 LLM，追加 resolved 记录可回放）；`find_previous_choice()` 带出已选结论/引用；CLI `run_v2_choose.py --resolve/--answer`；`tests/test_v2_p31.py` 8 条，**225 tests**）；**P4 已完成**（C-41：隐私开关 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 默认 false，统一判定 `src/generate/privacy.py::llm_privacy_decision` 接入 Pipeline `_try_llm`/`_run_requirement_check` 与 CLI `--tenant + --use-llm`（不得绕过）；租户+外部+开关 false → 不调用/私有内容不进请求体/规则回退 `privacy_blocked_external_llm`；本地 localhost/127.0.0.1 无需开关；平台-only 不受影响；`src/generate/redact.py` 日志/输出/异常脱敏（API key/Authorization/手机号/身份证号/邮箱，决策日志写入前脱敏）；`tests/test_v2_p4.py` 11 条，**236 tests**）；**V2 P1~P4 全部完成**（最终验收报告 `docs/final_acceptance_report.md`）**

| 产物 | 位置 | 说明 |
|---|---|---|
| 解析器 · GB 50300 | `src/ingest/parse_gb50300.py` | 条文级切块，52/52 条无缺号；OCR 文本修正；表格剥离；公告抽取 |
| 解析器 · GB 55032 | `src/ingest/parse_gb55032.py` | 68 条正文 + 1 条公告；全文强制 |
| 条文块 · GB 50300 | `data/parsed/GB50300-2013.clauses.jsonl` | 92 条（正文 52 / 说明 35 / 附录 4 / 公告 1） |
| 条文块 · GB 55032 | `data/parsed/GB55032-2022.clauses.jsonl` | 69 条（正文 68 / 公告 1）；**正文未官方核验**（官方 PDF 图片版，来源建标库 HTML） |
| 表 3.0.9 | `data/parsed/tables/3.0.9.json` | 已对照 PDF 第 12 页核对 8 行 → **`verified=true`**，chunk `table_status=rebuilt_verified` |
| 解析报告 | `data/parsed/*.parse_report.json` | 命中率、OCR 修复、表格剥离、强条口径 |
| 语料登记 | `data/raw/SOURCE.md` | 来源 / URL / SHA-256 / **标准状态最后核验日期** / 强条效力依据 / 合规声明 |
| 评估集 v0.6 | `eval/cases_v0.json` | 22 条（C1 7 / C2 4 / C3 5 / C4 6），含 8 条"应拒答"题、14 条 required_facts |
| 判定标准 | `docs/what_is_correct.md` | 6 项检查 + 3 条红线 |
| Day 0 报告 | `docs/day0_report.md` | 数字、清洗规则、待办 |

### ⚠️ 强条口径（P0-0 更正，2026-12-14）

**GB 50300-2013 的 5.0.8、6.0.6 条已不是现行强制性条文。**
住建部公告 2022 年第 117 号（发布 GB 55032-2022，2023-03-01 实施）废止了它们的强制性效力。
- 现行强制性要求 → **GB 55032-2022**（强制性工程建设规范，**全文强制**）
- GB 50300-2013 的 5.0.8 / 6.0.6 → `clause_type=recommended`，带 `mandatory_history{status=abolished, effective_to=2023-03-01, superseded_by=GB55032-2022}`

### S-1 基线结果（BM25 单路，无生成层）

| 指标 | 值 |
|---|---|
| 索引条数 | 124（GB50300 正文 52 + 附录 4；GB55032 正文 68） |
| 条文命中率@8 | **14/14 = 100%** |
| 首条命中率 | 9/14 = 64.3% |
| 双路检索 | C3-02 已修复（authority_level 过滤 + mandatory_history 元数据），hit@8 PASS |

详见 `eval/day1_baseline.md`

### S-2 结果（v0.5，结构化生成 + 引用三校验 + 数值一致 + L1 形式 + 语义要点）

| 指标 | 值 |
|---|---|
| schema 合法率 | 22/22 |
| 引用越界（红线） / 数值编造（红线） | 0 / 0 |
| 引用不存在 / 支持性失败 | 0 / 0 |
| 门控准确率 | **22/22 = 100%** |
| 答案引用集合命中期望条文 | **14/14** |
| **L1 形式检查（6 项全过）** | **22/22** |
| **语义要点检查（required_facts）** | **14/14**（全部应答题） |

> 注意：**L1 形式 22/22 ≠ 语义正确率**。形式检查只查结构/引用/数字不编造；
> 语义要点（required_facts）覆盖全部 14 条应答题（v0.6），由 `gold_clauses` 抽取关键表述。

生成层默认**确定性模板基线**（措辞=原文直引）；LLM 语言层改写已实现：`LLMClient` 读 `LLM_BASE_URL/LLM_API_KEY/LLM_MODEL`（或 `.env`），`USE_LLM=true` / `--use-llm` 显式开启；生成后仍过数值/条号校验，失败回退模板。真实密钥由用户配置。
- 门控 = 关键词意图 + 阈值 8.0 + coverage 0.30
- 多条文汇总 = score ≥ 0.7×top1（≤8 条，答案偏长 → B-18）
- C3-02 结论由 `mandatory_history` 元数据生成（「自 2023-03-01 起已废止该强制性」）
- C1-07 查表答案读自已核对 `tables/3.0.9.json`（verified=true），未命中区间不给数值
- 公告纳入 support corpus（可引用可校验，**不进 BM25**）

检索：**单路 BM25（中文 2-gram 分词）+ 元数据双路检索（dual）**，未做向量/混合检索（B-10）。
详见 `eval/day2_s2_report.md`；`tests/test_s2_generate.py` 锁死 gate 22/22、L1 22/22 与 required_facts。

### S-3 进行中：合同语料入库与解析（GF-2017-0201，2026-12-14）

- 来源：国家发改委官网 Word（SHA-256 `133eaf3b…`，见 `data/raw/SOURCE.md`）
- 提取：`tools/doc_text.py`（olefile 读 Word 97 piece table + 去域指令），不依赖 Word/LibreOffice
- 切块：`src/ingest/parse_gf2017.py` → **415 chunk**：协议 13 / 通用 286 / 专用 115 / 说明 1
- 叶子条款切块（纯标题不成块）；**专用 ↔ 通用同编号配对 114 条**，15.2 挂到通用分节（15.2.1–15.2.4）；
  专用条款缺第 19 章（索赔）——原文如此，已记入 parse_report
- 已进检索（S-3.1，414 条 / 总索引 538）；合同问答评估集见 S-3.2（`eval/contract_cases_v0.json`，10 条）
- 测试：`tests/test_parse_gf2017.py`（10 条）

### S-3.1（2026-12-14，历史记录）：合同进检索 + C5 规则裁决 + LLMClient

| 项 | 结果 |
|---|---|
| 索引 | **538** = 规范 124 + 合同 414（说明 chunk 不进索引，保留在 support corpus） |
| 域隔离 | `source_type` + 问题域路由：标准题只搜规范，合同题只搜合同 |
| 污染对比 | 未隔离：22 条标准题召回合同 chunk 10 次、C2-01 引用 2 条合同条款；隔离后：**0** |
| 既有基线 | hit@8 14/14、gate 22/22、L1 形式 22/22、required_facts 14/14（无退化） |
| 合同元数据 | `binding_status=template`、`not_automatically_binding=true`、专用条款 `blank_template=true` |
| C5 裁决 | `eval/c5_cases.json` 10 条，规则代码裁决 **10/10**（1 条 R4-tie → pending_v2，不硬答） |
| 规则 | R1 强制底线（合同可更高不可更低）、R2 1.5 优先顺序、R2b 专用>通用、R3 推荐标准未约定不约束、R4 同类最新签署 |
| LLM | `LLMClient`（OpenAI-compatible，环境变量 `LLM_BASE_URL/LLM_API_KEY/LLM_MODEL`）+ `MockLLMClient`；只做语言层改写，生成后仍过数值/条文号校验，失败回退模板 |
| 官方核对 | SAMR 合同示范文本库 DOCX 核对 7 条（后续 C-24 扩至 13 条）全部一致；其余 **402 条**未逐条核验 → `docs/corpus_verification.md` |

> **历史记录说明（S-3.1 当时状态）**：下列“未做”仅代表 S-3.1 当时；后续 V2 P1~P4 已全部完成（客户私有库/租户隔离/完整冲突门控/并列客户选择/决策日志/隐私脱敏，236 tests 历史基线，见 `docs/final_acceptance_report.md`），当前 V3 Agent 见 `docs/v3_final_acceptance.md`。
>
> 当时未做（保持单 Agent，本轮不做）：V2 客户私有库/多租户/完整冲突门控/并列客户选择（V2 Phase 0 设计见 `docs/gap_analysis.md`）；合同问答评估集 B-25 已建（10 条，见 S-3.2）。

### S-3.2（2026-12-14）：LLM live 入口 + B-25 合同问答评估

| 项 | 结果 |
|---|---|
| LLM 入口 | `LLMClient` 支持 `.env`（简单解析，不覆盖已有环境变量）；显式开关 `USE_LLM=true` / `--use-llm`，默认 False；本地 Ollama 允许无 key；`{{repr}}`/日志只显示 `set/unset` 或掩码 |
| live 冒烟 | `python tools/run_llm_smoke.py`（默认只看配置不联网）/ `--use-llm`（真实请求，失败自动回退模板并复跑校验） |
| live 结果 | **通过（2026-12-14，model=`deepseek-flash`）**：configured=True、llm_used=True、fallback=None、schema_errors=[]、check_errors=[] |
| B-25 评估集 | `eval/contract_cases_v0.json` 10 条（1.5 / 15.2 / 12.2 / 15.3 / 14.1 / 13.2 / 7.3 / 6.1 / 15.4 + 1 条 synthetic 专用条款） |
| B-25 结果 | gate 10/10、hit@8 10/10、首条命中 9/10、L1 形式 10/10、required_facts 10/10 |
| 标准 22 条 | 无退化：hit@8 14/14、gate 22/22、L1 形式 22/22、required_facts 14/14 |
| 范围锁定 | C5 规则层只出独立裁决报告，**不接入 pipeline**；完整冲突门控 / 并列客户选择 = V2（B-26 明确为 V2） |
| B-24 扩展 | SAMR 官方 DOCX 核对扩到 **13 条**（C5 + B-25 用到的全部条款），其余 402 条仍标未核验 → `docs/corpus_verification.md` |

**后端补充（短回答）**：`answer` 收敛为「1~2 条主依据 + 其余依据见依据栏」，新增 `primary_citations` / `supporting_citations` / `answer_full`；完整依据仍在 `clauses/citations`；主依据确定性选择（覆盖/检索分/锚点，LLM 不参与）；V3.1 已增加前端 LLM/回退状态显示（见上方；V3 当时仅后端接线）。
**历史下一步（V2 冻结口径，非当前）**：V2 P1~P4 已完成（P4/C-41：隐私开关 + 脱敏 + P 组 11 条，**236 tests** 历史；C5 10/10；C5-tenant 14/14；42 条基线无退化）。当前验收见 `docs/v3_final_acceptance.md`；V2 报告见 `docs/final_acceptance_report.md`（明确为 V2 历史报告）；已知缺口见 `docs/known_data_gaps.md`、`docs/backlog.md`。

---

## 目录结构

```
engineering-compliance-agent/
├─ README.md
├─ docs/
│  ├─ what_is_correct.md        # 什么叫"答对"（判定标准，先看这个）
│  ├─ day0_report.md            # Day 0 解析报告
│  ├─ backlog.md                # 未完成事项（不悄悄改状态）
│  └─ gap_analysis.md           # V2 缺口分析（只分析不实现）
├─ data/
│  ├─ raw/
│  │  ├─ SOURCE.md              # 来源登记 + 效力状态总表 + OCR 错字清单
│  │  ├─ GB50300-2013-shanghai.pdf
│  │  ├─ GB55032-2022.pdf
│  │  └─ GF-2017-0201.doc        # 发改委官网 Word（示范文本）
│  └─ parsed/
│     ├─ GB50300-2013.raw.txt
│     ├─ GB50300-2013.clauses.jsonl       # 92 条：正文 52 / 说明 35 / 附录 4 / 公告 1
│     ├─ GB50300-2013.parse_report.json
│     ├─ GB55032-2022.chapters.json       # 建标库章节 HTML 抽取结果
│     ├─ GB55032-2022.clauses.jsonl       # 69 条：正文 68 / 公告 1
│     ├─ GB55032-2022.parse_report.json
│     ├─ GF-2017-0201.raw.txt             # Word 97 二进制提取（tools/doc_text.py）
│     ├─ GF-2017-0201.clauses.jsonl       # 415 条：协议 13 / 通用 286 / 专用 115 / 说明 1
│     ├─ GF-2017-0201.parse_report.json
│     └─ tables/
│        ├─ 3.0.9.table.raw.txt           # 从 3.0.9 正文剥离的表格原文
│        └─ 3.0.9.json                    # 已核对（verified=true，8 行）
├─ eval/
│  ├─ cases_v0.json             # 22 条评估集（v0.6，含 required_facts）
│  ├─ c5_cases.json             # 10 条 C5 条款冲突用例（synthetic 项目文件）
│  ├─ contract_cases_v0.json    # 10 条 B-25 合同问答评估集
│  ├─ day3_c5_report.md         # C5 裁决报告（expected/actual + trace）
│  ├─ day4_b25_report.md        # B-25 合同问答报告
│  ├─ day1_baseline.md          # S-1 基线报告
│  └─ day2_s2_report.md         # S-2 报告（生成 + 引用三校验）
├─ src/
│  ├─ ingest/                   # parse_gb50300.py / parse_gb55032.py / parse_gf2017.py
│  ├─ adjudicate/rules.py       # C5 条款冲突裁决（1.5 优先顺序/底线/专用优先，纯规则）
│  ├─ generate/llm_client.py    # LLMClient（OpenAI-compatible）+ Mock，语言层改写
│  ├─ tenancy/registry.py       # V2 P1：tenant_id 校验/白名单、本地租户目录、创建/删除
│  ├─ tenancy/requirements.py   # V2 P2.5：甲方要求 manifest（client_requirements.json）读写
│  ├─ v2/search.py              # V2 P2：两库同时检索 search_libraries
│  ├─ v2/merge.py               # V2 P2：merge_candidates（R0-4/R0-8/R5）
│  ├─ v2/requirement_check.py   # V2 P2.6：A 规则 requirement_check（用户要求可执行性）
│  ├─ v2/decisions.py           # V2 P3：冲突 options + 客户选择 + JSONL 决策日志
│  ├─ generate/privacy.py       # V2 P4：隐私开关唯一判定（私有内容默认不外发）
│  ├─ generate/redact.py        # V2 P4：日志/输出/异常脱敏（key/PII）
│  ├─ retrieval/bm25.py         # BM25 + 元数据双路
│  └─ generate/                 # schema.py（引用三校验）/ pipeline.py
├─ tenants/                    # V2 私有租户目录（本地模拟，.gitignore 不入 Git）
├─ tests/
└─ tools/
```

## 怎么跑

```bash
# GB 50300-2013（PDF 有文字层）
pdftotext -enc UTF-8 -layout data/raw/GB50300-2013-shanghai.pdf data/parsed/GB50300-2013.raw.txt
python src/ingest/parse_gb50300.py

# GB 55032-2022（官方 PDF 图片版，先抓建标库章节 HTML）
python tools/fetch_gb55032.py
python src/ingest/parse_gb55032.py

# GF-2017-0201 合同示范文本（Word 97 .doc → 文本 → 条文切块）
python tools/doc_text.py data/raw/GF-2017-0201.doc data/parsed/GF-2017-0201.raw.txt
python src/ingest/parse_gf2017.py

# C5 条款冲突裁决（10 条，独立报告，不接入 pipeline）
python tools/build_c5_cases.py
python tools/run_c5.py

# B-25 合同问答评估（10 条）
python tools/build_b25_cases.py
python tools/run_b25.py

# LLM live 冒烟（默认不联网；加 --use-llm 或 USE_LLM=true 才请求）
python tools/run_llm_smoke.py
python tools/run_llm_smoke.py --use-llm

# V2 P1 租户管理（本地目录模拟租户）
python tools/tenant_admin.py list
python tools/tenant_admin.py create acme
python tools/tenant_admin.py delete acme

# V2 P2.5 标记甲方明确要求（不标记的上传规范仅 advisory）
python tools/tenant_admin.py mark acme --chunk <cid> --source client_instruction --id CR-01 --by 甲方代表 --at 2026-12-01 --written true
python tools/tenant_admin.py mark acme --chunk <cid> --unmark
# P2.8 声明已提供合同是否完整（未声明时合同结论只能说『以已提供文件为限』）
python tools/tenant_admin.py contract acme --complete true
# V2 P2.5 租户问答端到端（search_libraries + merge_candidates）
python tools/run_v2_query.py --tenant acme --query "检验批容量 91~150 的最小抽样数量是多少"

# V2 P3 冲突并列与客户选择（决策日志写入 data/runtime/decisions/<tenant>/<date>.jsonl）
python tools/run_v2_query.py --tenant acme --query "..."
python tools/run_v2_choose.py --tenant acme --decision D-xxxx --show
python tools/run_v2_choose.py --tenant acme --decision D-xxxx --option OPT-1 --by 张工 --reason "按强制规范执行"
# P3.1 选择并生成最终结论（回答 + 引用；不调用外部 LLM）
python tools/run_v2_choose.py --tenant acme --decision D-xxxx --option OPT-1 --by 张工 --reason "按强制规范执行" --resolve
python tools/run_v2_choose.py --tenant acme --query "..." --previous

# V2 P2.6 用户要求可执行性判定（A 规则 requirement_check）
python tools/run_requirement_check.py --text "检验批容量 91~150 的最小抽样数量不低于 10 件"
python tools/run_requirement_check.py --json '{"requirement_key":"inspection_batch_acceptance","strictness":{"ordinal":1,"unit":"ordinal"}}'
# P2.7：租户上下文（只看本租户私有库）与 LLM 仅抽取（--use-llm 显式开启；失败回退规则）
python tools/run_requirement_check.py --tenant acme --text "缺陷责任期不超过 18 个月，能否执行？"
python tools/run_requirement_check.py --use-llm --text "本项目检验批容量 91~150 的最小抽样数量按 10 件控制，能否执行？"

# GF-2017-0201 官方发布版抽样核对（B-24）
python tools/verify_gf2017_samr.py

# 测试（默认 mock LLM，不联网；干净 clone 无 tenants/demo-acme 也能跑：相关测试临时创建并清理）
python -m unittest discover -s tests -v

# 验收脚本（若终端是 GBK，脚本已自切 UTF-8；也可显式指定）：
#   Git Bash:     PYTHONIOENCODING=utf-8 python tools/run_s2.py
#   PowerShell:   $env:PYTHONIOENCODING="utf-8"; python tools/run_s2.py
python tools/run_baseline.py
python tools/run_s2.py
python tools/run_b25.py
python tools/run_c5.py
python tools/run_c5_tenant.py
```

## 本地 Web UI（零依赖，V3.1）

前端位于 `web/`，后端为 Python 标准库 HTTP 服务（`web/server.py`，无 FastAPI，无新增 Python 依赖）。

```powershell
python web/server.py --port 8765 --open
# 或双击 web\start_ui.bat（可选端口：web\start_ui.bat 8799）
```

打开 `http://127.0.0.1:8765/`。默认演示租户 `demo-acme`（保持 P4：私有租户默认不向外部 LLM 外发；要看 LLM 参与请切到“平台基准库”或配置本地模型）。用 `python tools/demo_v2.py` 可重建 demo-acme。

- `/api/ask`、`/api/requirement`、`/api/choice` 经 `src.agent.Agent`（V3 单 Agent：LLM Planner → 确定性工具 → LLM Synthesizer → Verifier）；`AGENT_ENABLED` 默认 `true`（测试/离线可设 `false`）；`USE_LLM` 仅旧 Pipeline 语言层开关，不控制 Agent。
- 前端（V3.1）真实字段显示：assistant meta `LLM · <model> · planner + synthesizer` 或 `规则回退 · <fallback>`；侧栏 Agent ON/OFF、LLM 配置/模型（未配置显示“未配置”）、资料域与隐私限制；折叠区“查看 Agent 步骤”只展示 `tool_trace` 步骤与状态；`privacy_blocked_external_llm` 提示“私有内容未外发，已回退规则”。
- 同端口只允许一个 `web/server.py`：端口被占用时明确报错 `PORT_IN_USE` 并退出码 2，不自动结束其他进程；`--port` 可指定端口。
- 前端状态来源 `/api/bootstrap` 的 `app.agent`（`enabled/llm_configured/model/local_model/provider/external_allowed_for_private`；旧 `app.privacy` 字段保留）；UI 测试数来自最新 `eval/acceptance_v3/01_unittest.log`（当前 283，非手写）。
- 涵盖工作台 / 合规问答 / 要求判断 / 决策日志 / 引用依据；设计说明见 `web/README.md`。

## 隐私与脱敏（P4，V3 Agent 沿用）

| 规则 | 说明 |
|---|---|
| 默认禁止 | `tenant != platform` 且 LLM 非本地 URL 且 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` 未显式开启 → **不调用外部 LLM**（Agent 下即使 `AGENT_ENABLED=true`、旧 Pipeline 下即使 `USE_LLM=true` 也一样）；回退规则，Agent `fallback` / 旧 Pipeline `extraction.fallback` = `privacy_blocked_external_llm`，私有库内容不进入请求体 |
| 显式授权 | `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true`（true/1/yes/on）+（Agent 的 `AGENT_ENABLED=true` 或旧 Pipeline 的 `USE_LLM=true`）→ 允许发送**最小必要**内容（如 requirement_check 只发用户要求原文，不发私有库条文） |
| 本地模型 | `localhost / 127.0.0.1 / ::1 / 0.0.0.0` 无需开关，始终视为本地（无 key 也可） |
| 平台-only | 不受隐私开关限制；是否调用 LLM 由 V3 Agent 的 `AGENT_ENABLED`（默认 true）/旧 Pipeline 的 `USE_LLM` / `--use-llm` 控制 |
| 唯一入口 | `src/generate/privacy.py::llm_privacy_decision()`；Agent 每次 Planner/Synthesizer 调用前均判定；Pipeline `_try_llm` / `_run_requirement_check` 与 `tools/run_requirement_check.py --tenant --use-llm` 均调用，不得绕过 |
| 脱敏 | `src/generate/redact.py`：输出/错误/决策日志不出现 API key/Bearer/Authorization（保留 `mask_key`）；决策日志 query/内容写入前对手机号、身份证号、邮箱、`sk-...`、`api_key=...` 脱敏 |

```bash
# 租户默认：外部 LLM 被阻止（fallback=privacy_blocked_external_llm）
python tools/run_requirement_check.py --tenant acme --use-llm --text "检验批容量 91~150 的最小抽样数量按 10 件控制，能否执行？"
# 本地 Ollama：无需开关
# LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b
# 显式授权外发最小必要内容：.env 设 ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true
```

## 边界（平台不收录；客户可私有上传）

| 不做 | 原因 |
|---|---|
| 地方标准 DBJ / 企业标准 | **平台基准库不收录**（版本不稳定）；**客户可在私有库自行上传**（V2-1 设计，见 gap_analysis §1） |
| 法律意见 / 造价结论 | 无资质，责任不可承担 |
| 图纸识别 / BIM 解析 | 与问答链路无关，工程量巨大 |
| 真实施工组织设计联网抓取 | 涉密与版权 |
| 全文入库（Git） | 规范全文受版权保护，仅本地存放 |

## 设计要点（可对外讲的三句）

1. **条文级原子切块**——引用必须精确到条文号，定长切块做不到
2. **版本与效力在检索前硬过滤**——版本错误、强条废止在答案里看不出来（数字都很合理）
3. **条款优先级由代码裁决，不由模型判断**——模型会给听起来合理的错误结论

## 合规声明

标准全文受版权保护。本仓库仅本地存放原文用于学习与个人项目，不随代码公开分发。
若公开仓库：`data/raw/`、`*.raw.txt`、`*.chapters.json` 应加入 `.gitignore`，只保留条文索引与少量示例。

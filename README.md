# 工程资料合规问答 Agent

面向施工资料员、项目技术员的工程资料合规问答助手：把规范条文与合同示范文本变成**可查、可判、可追溯**的回答，并对无法判定的冲突并列展示、交由客户选择并留痕。

- 测试：**290 tests OK**（干净环境同样 290 通过、0 skip）
- 核心原则：**确定性规则负责判定，LLM 只负责规划、抽取与语言组织**；强制底线、甲方要求优先级、可采性、引用与数字校验由规则完成。

---

## 产品介绍

系统面向三类日常问题：

1. **条文问答**：某事项规范/合同怎么规定？给出简洁结论、主依据与完整依据栏。
2. **要求可执行性判断**：甲方/项目提出的要求能不能执行？是否低于现行强制性规范底线？合同是否已提供、是否匹配？
3. **冲突与选择**：平台规范、甲方要求、项目私有文件并列且规则无法判定时，不硬答，列出全部可选条文及其可采性，由客户选择并写入本机决策日志。

知识库覆盖：

- 《建筑工程施工质量验收统一标准》GB 50300-2013
- 《建筑与市政工程施工质量控制通用规范》GB 55032-2022
- 《建设工程施工合同（示范文本）》GF-2017-0201
- 租户自有资料（企业标准、项目要求、合同文件等，存放于本地租户目录）

---

## 核心能力

| 能力 | 实现 |
|---|---|
| 条文级检索 | 中文 2-gram BM25；元数据双路检索；问题域路由（标准/合同）；阈值 8.0 + coverage 0.30 门控 |
| 短回答 | 一句结论 + 1~2 条主依据 + “其余依据见依据栏”；完整依据保留在 `clauses/citations`，支持 `primary_citations / supporting_citations / answer_full` |
| 要求可执行性判定 | `requirement_check`：数值型要求与定性要求；最低标准只看平台现行强制性规范；输出 `executable`（true / false / null）、最低依据、相关标准、差异、合同状态、提醒与引用 |
| 两库资料域 | 平台基准库 + 当前租户私有库；`tenant_id` 强制过滤；不设私有库优先；不跨租户可见 |
| 优先级裁决 | 强制底线 > 甲方明确要求 > 同等适用时取更严；可采性、版本/重复、缺口互补、两边都无则拒答 |
| 冲突处理 | `gate=conflict`：不输出单一结论，列出 `options[]` 与 `admissible` / `admissible_reason`；客户选择后由 `resolve_decision` / `apply_choice` 生成确定性结论并写入 JSONL 决策日志 |
| 单 Agent LLM 主链路 | LLM Planner（严格 JSON action 协议）→ 确定性工具 → LLM Synthesizer → Verifier；不做多 Agent |
| 隐私与脱敏 | 私有租户 + 外部 LLM 默认阻止；本地模型放行；显式授权才发送最小必要内容；输出/日志/异常脱敏 |
| 本地 Web UI | Python 标准库 HTTP 服务（`web/server.py`，无 FastAPI 依赖）；纯白问答封面（平台标准库 + 当前项目私有文件双库检索，引用标注「标准库」/「你提供的文件」）；支持多项目切换、私域文档增删改查、侧栏历史会话、可选本地账号与脱敏使用日志 |

---

## 架构摘要

```text
用户 query + tenant_id
  → 预检（AGENT_ENABLED / LLM 配置 / llm_privacy_decision）
  → LLM Planner（严格 JSON action：search_knowledge | check_requirement |
                 get_conflict_options | clarify）
  → 确定性工具（复用现有规则，不复制、不放宽门控）
       search_knowledge     → 平台路径 / 租户双库路径（检索、合并、门控）
       check_requirement    → 要求可执行性规则判定
       get_conflict_options → 冲突并列 options + 决策日志
       clarify              → 请求澄清
  → gate=conflict：跳过 Synthesizer，返回并列选项（LLM 不得选边）
  → gate=fallback/clarify：确定性回退
  → LLM Synthesizer（只读主依据观测 + 规则结论；输出简短回答）
  → Verifier（schema、引用、数值、条文号/标准号/日期白名单、
              requirement 结论一致、工具字段不被修改）
  → answer
```

- 入口：`src/agent/agent.py::Agent`（`run / check / run_requirement / check_requirement / apply_choice`）。
- 规则与门控：`src/generate/pipeline.py`、`src/v2/`、`src/adjudicate/`、`src/generate/schema.py`。
- 隐私：`src/generate/privacy.py::llm_privacy_decision` 为唯一判定入口。
- 详细设计：[docs/architecture.md](docs/architecture.md)。
- 架构图：[docs/architecture_agent.png](docs/architecture_agent.png)（可编辑源 [SVG](docs/architecture_agent.svg)，模块/字段/数字口径说明 [notes](docs/architecture_agent_notes.md)）。
- 流程链路图：[docs/architecture_agent_flow.png](docs/architecture_agent_flow.png)（可编辑源 [SVG](docs/architecture_agent_flow.svg)，步骤/分支/回退说明 [notes](docs/architecture_agent_flow_notes.md)）。

---

## 快速开始

### 环境

- Python 3.10+
- 本地 Web UI 使用 Python 标准库 HTTP 服务，无 FastAPI 依赖
- LLM 通过 OpenAI-compatible HTTP 接口配置；未配置或不可用时自动回退确定性规则结果
- 标准/合同原文受版权保护，本地 `data/raw/` 与解析原文不随仓库分发；仓库保留条文 JSONL 索引与核验记录

### 配置（可选）

复制 `.env.example` 为 `.env`（`.env` 不入 Git），按需填写：

| 变量 | 默认 | 说明 |
|---|---|---|
| `AGENT_ENABLED` | `true` | 是否启用单 Agent 的 LLM 主链路（Planner/Synthesizer）；`false` 时测试/离线直接回退确定性 Pipeline |
| `LLM_BASE_URL` | — | OpenAI-compatible 接口地址，如 `https://api.deepseek.com` 或本地 `http://localhost:11434/v1` |
| `LLM_API_KEY` | — | 远端模型必填；本地模型可留空；不写入日志/报告 |
| `LLM_MODEL` | — | 示例使用 `deepseek-flash`（备选 `deepseek-v4-pro`）或本地模型名 |
| `USE_LLM` | `false` | 仅控制 `Pipeline._try_llm` 语言层改写与 `requirement_check` 的 LLM 抽取入口；**不控制 Agent** |
| `ALLOW_EXTERNAL_LLM_FOR_PRIVATE` | `false` | 私有租户是否显式允许外部 LLM；`false` 时私有内容默认不外发（本地模型不受限）。本机演示可在 `.env` 显式设为 `true`，让上传文件问答由 DeepSeek 精炼答案（只发送用户问题 + 1~2 条主依据原文；真实合同慎用） |

> 无 key 或模型不可用时：Agent 自动回退确定性短回答模板，返回 `fallback=not_configured` / `llm_error` 等真实字段；不会假装调用 LLM。

### 常用命令

```bash
# 全量测试（干净环境同样可运行；测试内临时的 demo 租户会自行清理）
python -m unittest discover -s tests

# 验收脚本（GBK 终端可直接运行；工具报告中的字符已按 UTF-8 输出）
python tools/run_baseline.py
python tools/run_s2.py
python tools/run_b25.py
python tools/run_c5.py
python tools/run_c5_tenant.py

# 单 Agent smoke（默认不联网；--use-llm 调真实模型）
python tools/run_agent_smoke.py
python tools/run_agent_smoke.py --use-llm

# 本地 Web UI（默认 127.0.0.1:8765）
python web/server.py --port 8765 --open
# Windows 也可双击 web\start_ui.bat；可选端口：web\start_ui.bat 8799
```

PowerShell 如需显式指定 UTF-8：

```powershell
$env:PYTHONIOENCODING="utf-8"; python tools/run_s2.py
```

---

## 平台 / 租户资料域

| 资料域 | 内容 | 索引 / 数据 |
|---|---|---|
| 平台基准库（`platform`） | GB 50300-2013（92 chunk）、GB 55032-2022（69 chunk）、GF-2017-0201（415 chunk） | 共 **576 chunk**，其中 **538 条进入 BM25 索引**（条文说明、公告等按既有设计处理） |
| 平台人工标注 | `data/annotations/requirements_v0.json` 5 条 `requirement_key` + 结构化 `strictness`；`data/annotations/obligations_v0.json` 1 条定性义务（GB55032#4.2.2 要求主控项目+一般项目） | 其余条文保持 `null`，未标注事项不硬判 |
| 租户私有库（`tenants/<id>/`） | 当前租户的 `raw/parsed/index/logs`、`client_requirements.json`、合同完整性 manifest | 通过 `tenant_id` 强制过滤；删除租户后不可检索、manifest 一并清理 |
| 决策日志 | `data/runtime/decisions/<tenant>/<YYYY-MM-DD>.jsonl` | 记录冲突并列选项、客户选择与最终结论，可回放；写入前脱敏 |

- 平台-only 路径：平台检索、门控与短回答；平台问题与合同问题按域路由。
- 租户路径：两库同时检索（不设私有优先）→ 适用性 → 可采性 → 版本/重复 → 甲方明确要求 → 严格度 → 缺口互补 → 拒答；需要客户选择时返回 `gate=conflict`。
- 演示租户 `demo-acme` 位于 `tenants/demo-acme/`（`gitignored`，本地 synthetic 数据）；可用 `python tools/demo_v2.py` 重建；用于评估与 Agent smoke。
- Web UI 以“项目”为入口（每个项目对应一个私有租户）：侧栏可切换当前项目或新建项目；每次提问自动同时检索平台标准库 + 当前项目私有文件，引用标注出处；不向用户暴露“资料域/租户”抽象概念。
- 租户管理 CLI：`python tools/tenant_admin.py list|create|delete|paths|mark|contract`。

---

## CLI 与本地 Web UI

### CLI 工具

| 命令 | 用途 |
|---|---|
| `python tools/run_baseline.py` | 检索基线：索引 538、hit@8 等 |
| `python tools/run_s2.py` | 标准 22 条评估：门控、引用三校验、数值一致、L1 形式、required_facts |
| `python tools/run_b25.py` | 合同 10 条评估：gate、hit@8、L1、required_facts |
| `python tools/run_c5.py` | 冲突裁决规则层评估（独立规则报告，非 UI 覆盖） |
| `python tools/run_c5_tenant.py` | 两库合并与租户隔离 14 条评估（全 synthetic） |
| `python tools/run_agent_smoke.py [--use-llm] [--tenant ID]` | 单 Agent 链路 smoke；记录 model / llm_used / llm_roles / tool_trace / fallback |
| `python tools/run_requirement_check.py --text ... [--tenant ...] [--use-llm]` | 要求可执行性判定 CLI |
| `python tools/run_v2_query.py --tenant ... --query ...` | 租户两库查询与冲突 options 输出 |
| `python tools/run_v2_choose.py --tenant ... --decision ... --option ... --by ... [--resolve]` | 查看/记录客户选择并生成确定性结论 |
| `python tools/tenant_admin.py ...` | 租户目录与 manifest 管理（标记甲方要求、合同完整性） |
| `python tools/demo_v2.py` | 重建 synthetic 演示租户 `demo-acme` 并运行演示流程 |
| `python tools/verify_gf2017_samr.py` | GF-2017-0201 合同条款抽样核对 |

### 本地 Web UI

- 入口：`python web/server.py --host 127.0.0.1 --port 8765 --open`；默认只监听本机；支持可选本地账号（首次可创建账号或跳过直接使用；创建后 `/api/*` 需要登录 Cookie），无多租户 SaaS；支持本机私有资料上传（仅私有租户，PDF/DOCX/TXT/MD 基础文本解析）。
- 项目与私域文档：每个工程项目对应一个私有租户目录 `tenants/<project_id>/`；侧栏可切换「当前项目」或新建项目。上传时角色可选 `参考资料` / `项目明确要求` / `本项目合同`；文档列表支持查看原文预览、改名、改角色、替换文件、删除；平台基准库只读，不允许上传或修改文档。
- 文档元数据保存在项目目录 `documents.json`；删除文档会同步清理 `raw/parsed`、明确要求 manifest，若删除的是最后一个合同文件则合同完整性声明恢复为未声明；所有检索缓存立即刷新。
- 项目切换后：提问只检索平台标准库 + 当前项目私有库；历史会话按项目分开；使用日志记录项目（`tenant_id`）；不同项目的文档互不可见、不可操作。
- 历史会话：保存在 `data/runtime/sessions/<tenant>/<session_id>.json`；侧栏展示历史会话，可切换继续；「新会话」只开始新会话，不删除旧会话；浏览器同时保留 `sessionStorage` 缓存。
- 使用日志：`data/runtime/logs/usage.jsonl`；每条记录包含时间、租户、会话、脱敏问题摘要、`gate`、`llm_used/answer_llm_used/model/fallback`、引用数与耗时；不记录 API Key 与完整私有原文。
- 本地账号：`data/runtime/users.json`（PBKDF2-HMAC-SHA256 盐与哈希，不保存明文密码）；登录令牌只保存 SHA-256 摘要；账号与数据都只在本机。
- Windows 桌面快捷方式：`建咨询`（图标 `assets/jianzixun.ico`，双击运行 `start_ui.vbs` 启动服务并打开界面）。
- 后端：Python 标准库 `ThreadingHTTPServer`；静态页面位于 `web/static/`。
- 端口互斥：同一端口只允许一个 `web/server.py`；端口被占用时报 `PORT_IN_USE`、退出码 2，不自动结束其他进程；可用 `--port` 指定其他端口。
- 接口：
  - `GET /api/bootstrap`：应用信息、统计、租户列表、`workspace_tenant`（默认项目工作区）、隐私状态与 `app.agent`（`enabled / llm_configured / model / local_model / provider / external_allowed_for_private`；兼容保留 `app.privacy`）
  - `POST /api/ask`：`{tenant_id, query}` → Agent 结果
  - `POST /api/requirement`：`{tenant_id, text}` → 强制 requirement_check 工具 + Agent 字段
  - `POST /api/choice`：`{tenant_id, decision_id, option_id, chosen_by, reason}` → 客户选择后的确定性结论
  - `POST /api/upload`：`{tenant_id, filename, content_base64, mark_requirement?, document_role?}` → 本机私有资料上传到当前项目（PDF/DOCX/TXT/MD，≤8 MB；角色 `reference|requirement|contract`；不写入平台库）
  - `GET /api/projects`、`POST /api/projects`、`POST /api/projects/rename`：项目列表、新建项目、重命名
  - `GET /api/documents?tenant_id=`、`GET /api/document?tenant_id=&doc_id=`、`POST /api/document/update`、`POST /api/document/replace`、`POST /api/document/delete`：当前项目私域文档列表、查看、改名/改角色、替换、删除
  - `GET /api/sessions?tenant_id=`、`POST /api/sessions`、`GET /api/session?tenant_id=&session_id=`、`POST /api/session/save`：本地历史会话列表/读取/保存
  - `GET /api/auth/status`、`POST /api/auth/register`、`POST /api/auth/login`、`POST /api/auth/logout`：可选本地账号状态与登录
  - `GET /api/decisions`、`GET /api/decision`：决策日志查询与回放
- 界面：纯白问答封面（侧栏当前项目、私域文档、历史会话、Agent/模型状态、居中标题/大圆角输入框、对话区；不展示“资料域/租户”抽象概念）；左侧 `#agentStatus` 读取 `app.agent`（Agent 开关、LLM 模型/配置）；每条回答 meta 读取后端 `llm_used / model / llm_roles / answer_llm_used / fallback`，显示 `LLM · <model> · planner + synthesizer` 或 `规则回退 · <fallback>`；引用依据卡片分别标注「标准库」与「你提供的文件」；折叠区“查看步骤”仅展示 `tool_trace`。界面不展示隐私提示横幅、规则回退胶囊或侧栏隐私说明；隐私阻断策略仍由后端强制执行。上传文件与文档管理作用域为当前项目私有库；问答与历史会话保存在本机会话文件并同步缓存到 sessionStorage，关闭/刷新不丢；前端不展示数据库统计、条文库内容、工作台/要求判断/决策日志页面。
- 说明详见 [web/README.md](web/README.md)。

---

## 隐私与安全

| 规则 | 行为 |
|---|---|
| 私有租户 + 外部 LLM（默认） | `tenant != platform` 且 LLM 非本机地址且 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` → **不调用外部 LLM**，私有内容不进入请求体，回退确定性结果，`fallback=privacy_blocked_external_llm` |
| 本地模型 | `localhost / 127.0.0.1 / ::1 / 0.0.0.0` 视为本地，无需开关，可直接处理私有内容 |
| 平台内容 | 不受私有隐私开关限制；由 `AGENT_ENABLED`（Agent）或 `USE_LLM`（兼容语言层入口）控制是否调用 LLM |
| 显式授权 | `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 时允许发送**最小必要**内容（Planner 只发送用户问题；Synthesizer 只发送主依据观测与规则结论，不发送整个语料/不相关私有库内容） |
| 统一判定入口 | `src/generate/privacy.py::llm_privacy_decision`；Agent 每次 Planner/Synthesizer 调用前、Pipeline 语言层与 requirement_check 抽取、CLI 均调用，不能绕过 |
| 脱敏 | `src/generate/redact.py`：输出/异常/决策日志不出现 API key/Bearer/Authorization（保留 `mask_key`）；日志 query/内容对手机号、身份证号、邮箱、`sk-...`、`api_key=...` 脱敏 |
| 默认与项目 | Web UI 默认打开默认项目（存在 `tenant-demo` 时用 `tenant-demo`，否则第一个项目或新建项目）；项目可切换；私有项目下外部 LLM 默认被阻止并回退规则；后端 API/CLI 仍可按 `tenant_id` 查询其他租户 |

- **GF-2017-0201 是参考模板，不是用户合同**；未提供用户合同时只输出“未提供合同：无法确认合同约定”，不推断“合同未约定”。
- 冲突 `gate=conflict` 跳过 Synthesizer，LLM 不能选边；客户选择结论由 `resolve_decision` 确定性生成。
- 平台强制底线不因 `verification_status=unverified` 被排除（仅质量警告）；`manual_review` 阻断；非现行状态排除。

---

## 评估摘要

| 项目 | 结果 |
|---|---|
| 全量测试 | **290 tests OK**（干净环境无 `tenants/demo-acme`：290 通过、0 skip；带 demo 租户：290 通过） |
| S-2 标准 22 条 | gate 22/22；schema 22/22；引用越界/数值编造 0；L1 形式 22/22；引用集合 14/14；required_facts **14/14**（主回答+完整依据），仅看 `answer` 为 **11/14** |
| B-25 合同 10 条 | gate 10/10；hit@8 10/10；首条 9/10；L1 形式 10/10；required_facts **10/10**（主回答+完整依据；仅看 `answer` 亦 10/10） |
| 检索基线 | 索引 538；hit@8 14/14 = 100%；首条 9/14 |
| C5 冲突规则层 | 10/10（独立规则层测试，不等同于新冲突 UI 覆盖） |
| C5-tenant 两库合并 | 14/14 |
| Agent live smoke | 平台 `deepseek-flash`：planner + synthesizer，均 0 回退；默认阻断配置下 `demo-acme` 为 `fallback=privacy_blocked_external_llm`、外部调用 0 次 |
| 42 条基线 | S-2 22 + B-25 10 + C5 10 = 42 条，全部通过 |

`required_facts` 口径说明：短回答只把 1~2 条主依据放进 `answer`，其余事实位于 `clauses/citations`；S-2 仅看 `answer` 为 11/14（C1-05、C2-01、C3-05 的部分事实在辅助依据），按“主回答 + 完整依据（`clauses` 原文）”为 14/14，事实均保留、未弱化断言。详见 [docs/acceptance.md](docs/acceptance.md)。

---

## 已知边界

- 平台数值型强制基线尚未逐项标注：数值型要求常返回 `no_mandatory_baseline`；不编造数值。
- GB 55032-2022 68 条正文来自第三方建标库 HTML，未逐条官方核验。
- GF-2017-0201 约 **402/415** 条未逐条与官方发布版比对（13 条 SAMR 抽样一致）。
- 合同/招标冲突目前由人工 manifest 标记，不做自动检测。
- 平台人工标注覆盖仅 **5 条**，其余 571 条 `requirement_key/strictness=null`。
- 部分标准题 top1 非期望；多条文完整依据上限 8 条，短回答只引主依据。
- 单 Agent、无多 Agent；Planner 采用严格 JSON action 协议，不使用 OpenAI function calling。
- 输入支持文本层 PDF/docx/txt/JSONL 与前端私有资料上传（PDF/DOCX/TXT/MD，基础文本提取），不做扫描件 OCR；可选本地单账号（默认可直接本地使用），不做多租户 SaaS；上传文件默认作为参考资料，勾选“作为项目明确要求”才写入当前租户 manifest；使用日志保存在本机并脱敏。
- 平台-only 路径采用既有阈值与 coverage 门控；租户路径通过双库合并判定，同一问题两条路径可能一答一拒（当前路径行为，不是放宽阈值）。

完整限制与不宣称项见 [docs/limitations.md](docs/limitations.md)。

---

## 文档入口

- [docs/architecture.md](docs/architecture.md)：单 Agent 架构、工具、数据与边界
- [docs/architecture_agent.png](docs/architecture_agent.png)：单 Agent 架构总览图（PNG，3344×1882 高清；[SVG 源文件](docs/architecture_agent.svg)；[图注与模块映射](docs/architecture_agent_notes.md)）
- [docs/architecture_agent_flow.png](docs/architecture_agent_flow.png)：单 Agent 流程链路图（PNG，3344×1882 高清；[SVG 源文件](docs/architecture_agent_flow.svg)；[步骤/分支说明](docs/architecture_agent_flow_notes.md)）
- [docs/acceptance.md](docs/acceptance.md)：验收结果、测试、基线、live smoke 与口径说明
- [docs/limitations.md](docs/limitations.md)：已知数据缺口、范围限制与不宣称的能力
- [docs/sources_and_verification.md](docs/sources_and_verification.md)：语料来源与文本核验范围
- [web/README.md](web/README.md)：本地 Web UI 启动、接口、隐私与边界
- [data/raw/SOURCE.md](data/raw/SOURCE.md)：语料来源登记与元数据

---

## 交付物

所有本项目交付文件统一放在 `deliverables/`：

- [deliverables/README.md](deliverables/README.md)：设计流程文档、教学 PPT/讲稿、项目问答整理（62 题）与 UI 预览索引

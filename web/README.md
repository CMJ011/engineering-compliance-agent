# 基线 · 本地 Web UI

面向本机演示的**纯白问答封面**（类通用问答大模型首屏）。Web 层无第三方依赖：后端使用 Python 标准库 HTTP 服务（`web/server.py`，`ThreadingHTTPServer`，无 FastAPI 依赖），前端为原生 HTML/CSS/JS（`web/static/`）；业务能力经 `src/agent/agent.py::Agent` 调用现有规则与工具，不复制规则。

## 启动

在项目根目录执行：

```powershell
python web/server.py --port 8765 --open
# 或双击 web\start_ui.bat；可选端口：web\start_ui.bat 8799
```

默认只监听 `127.0.0.1`，打开 `http://127.0.0.1:8765/`。

- **端口互斥**：同一端口只允许一个 `web/server.py`；端口被占用时输出 `PORT_IN_USE` 并退出码 2，不自动结束其他进程。请手动关闭占用端口的服务，或改用其他 `--port`。
- Web UI 以「当前项目」组织私有资料（项目即私有租户，`tenants/<project_id>/`，`gitignored`）；侧栏可切换/新建项目，用户上传的私有文件保存在当前项目，提问时与平台标准库双库合并检索；不向用户展示“资料域/租户”抽象概念。
- 可选本地单账号（不创建账号时可直接本地使用；创建后仅当前本机需要登录）；不做公开注册、角色权限或多租户 SaaS；租户目录与 manifest 由本地 CLI 管理。

## 页面与交互

纯白首屏 + 对话态两段式，只保留关键功能：

| 区域 | 作用 |
|---|---|
| 侧栏 | 「当前项目」下拉与新建项目、私域文档上传（角色选择）与文档列表、历史会话、Agent/模型状态、可选本地账号 |
| 首屏封面 | 居中标题与副标题、静态「知识范围 · 标准库 + 你提供的文件」、大圆角输入框、两个示例问题、Enter / Shift + Enter 提示 |
| 提问框 | 多行输入、`+` 填入示例、圆形发送按钮；不显示模型/回退胶囊或隐私提示 |
| 对话区 | 提问后封面收起，显示用户气泡 + 助手回答；助手 meta 显示 `gate` 与真实 LLM/回退状态；回答下方默认只显示 1~2 条主依据卡片（「标准库」或「你提供的文件」），其余依据折叠为「其余依据 N 条 · 点击展开」，条文原文需点「查看原文」展开；并附折叠 Agent 步骤；输入框停靠底部；同一会话刷新后问答保留 |
| 私域文档 | 侧栏列出当前项目文档（名称、角色、片段数）；点击打开文档弹窗，可查看原文预览、改名、切换角色、替换文件、删除；切换项目后文档列表与历史会话随之切换 |
| 冲突选项 | `gate=conflict` 时在回答中列出 `options[]`；可采用选项点击「选择此项 →」，填写选择人后调用 `/api/choice` 生成确定性结论；不可采用选项只读并展示原因 |

不渲染以下内容：数据库/索引/标注/测试统计、条文库原始数据、工作台、独立要求判断页、独立决策日志页、右侧固定依据栏、内部调试字段；不向用户展示“资料域/租户”抽象概念。前端以「当前项目」为作用域；每次提问自动双库检索平台标准库 + 当前项目私有文件。要求判断类问题仍可通过提问框输入，由 Agent 自动路由到 `check_requirement`。

### 真实字段显示

前端只读取后端真实返回字段，不写死“使用了 LLM”或模型名：

- 左侧 `#agentStatus` 读取 `/api/bootstrap` 的 `app.agent`（`enabled / llm_configured / model / local_model / external_allowed_for_private`）：
  - 可用且未阻断场景：左侧显示 `Agent ON` 与模型名（`<model> · 外部`）；不显示模式胶囊或规则回退胶囊；
  - 当前项目为私有租户且外部 LLM 被阻断：左侧仍只显示真实模型配置，不显示隐私提示横幅、规则回退胶囊或侧栏隐私说明；
  - 无 key：`模型 未配置（规则引擎）`；Agent 关闭：`Agent OFF`。
- 每条回答 meta 读取后端 `llm_used / model / llm_roles / answer_llm_used / fallback`：
  - `llm_used=true`：`LLM · <model> · planner + synthesizer`（若回答未由 LLM 合成会显示「回答未由 LLM 合成」）；
  - `llm_used=false`：`规则回退 · <fallback>`（如 `privacy_blocked_external_llm`、`not_configured`、`agent_disabled`、`tool_gate_fallback`）。
- 隐私阻断 `fallback=privacy_blocked_external_llm` 仍由后端强制执行（私有租户不调用外部 LLM），界面不额外弹出隐私/回退提示；回答 meta 保留真实 fallback。
- 折叠区「查看步骤（N）」只展示 `tool_trace` 的 `plan / tool / verify / synthesizer` 步骤与状态，不展示隐藏推理内容。
- 引用依据只展示面向用户的字段：主/辅助依据、出处标签（`标准库` / `你提供的文件`）、文档名、条号和条文原文；不把数据库元数据或库表统计放到前端。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/bootstrap` | 租户列表、默认租户、`workspace_tenant`（默认项目工作区）与真实 `app.agent` 状态；后端兼容保留 `stats` / `app.tests` / `app.privacy` 字段，但前端不展示数据库统计 |
| POST | `/api/ask` | `{tenant_id, query, session_id?}` → Agent 结果并写入本机会话与脱敏使用日志（自动路由检索 / 要求判断 / 冲突）；响应返回 `session_id` |
| GET / POST | `/api/sessions` | `GET ?tenant_id=` 历史会话列表；`POST` 新建会话 |
| GET | `/api/session` | `?tenant_id=&session_id=` 读取历史会话消息 |
| POST | `/api/session/save` | 保存当前会话消息（如冲突选择后回填） |
| GET | `/api/auth/status` | 可选本地账号状态：`enabled / authenticated / username / local_mode` |
| POST | `/api/auth/register`、`/api/auth/login`、`/api/auth/logout` | 首次创建本地账号 / 登录 / 退出（登录令牌 HttpOnly Cookie；无账号时本地直接使用） |
| POST | `/api/choice` | `{tenant_id, decision_id, option_id, chosen_by, reason}` → 客户选择后的确定性结论（不调用外部 LLM）；冲突选项按钮使用 |
| POST | `/api/upload` | `{tenant_id, filename, content_base64, mark_requirement?, document_role?}` → 本机私有文件上传到当前项目（PDF/DOCX/TXT/MD，≤8 MB，基础文本提取；角色 `reference|requirement|contract`）；只写 `tenants/<id>/`，拒绝平台基准库；不调用外部 LLM |
| GET / POST | `/api/projects`、`/api/projects/rename` | 项目列表、新建项目、重命名（项目即私有租户，平台基准库不在项目列表中） |
| GET | `/api/documents`、`/api/document` | 当前项目私域文档列表；`?tenant_id=&doc_id=` 查看文档详情、片段与文本预览 |
| POST | `/api/document/update`、`/api/document/replace`、`/api/document/delete` | 改名/改角色、替换文件并重建索引、删除文档（同步清理 raw/parsed/manifest 与合同状态） |
| POST | `/api/requirement` | 后端兼容保留：强制 `check_requirement` 入口 |
| GET | `/api/decisions`、`/api/decision` | 后端兼容保留：决策日志查询与回放（当前前端不展示） |

响应保持原有字段兼容；`schema_errors` 与 `check_errors` 返回校验错误列表（空数组表示通过）。请求体上限 1 MB，query/text 上限 4000 字；参数校验失败返回 400，服务错误返回 500（不记录请求体原文）。

## 隐私与安全

- 每次 LLM 调用前执行 `llm_privacy_decision(tenant_id, True, base_url)`：
  - 私有租户（`tenant_id != platform`）+ 外部 LLM + `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false`（默认）→ **不调用外部 LLM**，私有内容不进入请求体，回退确定性结果，`fallback=privacy_blocked_external_llm`；
  - 本地模型（`localhost / 127.0.0.1 / ::1 / 0.0.0.0`）无需开关可直接处理私有内容；
  - 平台内容不受私有隐私开关限制，由 `AGENT_ENABLED`（默认 `true`）控制是否调用 LLM；
  - 显式授权 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 时仅发送最小必要内容（用户问题 + 主依据观测与规则结论）；本机演示的 `.env` 已显式开启，用于让上传文件问答由 LLM 精炼。真实合同请保持关闭或改用本地模型。
- 默认外部 LLM 配置（`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false`）下，默认项目 `tenant-demo` 是私有租户，外部 LLM 会被隐私阻止并回退规则；本机演示为让上传文件问答由 LLM 精炼，在本地 `.env` 显式设为 `true`（只发送用户问题 + 主依据原文），代码与 `.env.example` 默认值仍保持 `false`。真实合同请关闭该配置或改用本地模型；后端 API/CLI 仍可用 `tenant_id=platform` 或本地模型测试 LLM。
- 仅绑定本机回环地址；无 CORS、无外网请求、无 CDN/第三方字体；不返回 API key，不暴露 `.env`。
- 后端复用租户隔离与脱敏：输出、异常、决策日志不出现 API key / Authorization / Bearer，日志 query/内容对手机号、身份证号、邮箱、`sk-...`、`api_key=...` 脱敏。
- 会话与使用日志均在本机 `data/runtime/`：`sessions/<tenant>/<session_id>.json` 保存问答消息；`logs/usage.jsonl` 保存脱敏 query 摘要、gate、LLM/fallback、引用数与耗时；不记录 API Key 与完整私有原文。`data/runtime/` 不入 Git。
- 本地账号只保存在本机 `data/runtime/users.json`（PBKDF2-HMAC-SHA256 盐与哈希）；登录令牌只保存 SHA-256 摘要，Cookie 为 HttpOnly / SameSite=Lax。单机单账号，不等同生产多用户认证。

## 状态数据流

```text
浏览器 UI（web/static/app.js）
  → GET /api/bootstrap → 读取 workspace_tenant（隐藏）与模型/隐私状态
  → POST /api/upload / 文档管理 → 写入/更新当前项目私有库（不回流平台、不调用外部 LLM）
  → POST /api/ask → 平台 + 工作区双库检索与规则合并 → 回答 / 引用依据（标注标准库或你提供的文件）/ 状态 / 折叠步骤
  → 问答与历史会话保存在本机 data/runtime/sessions/；刷新、重开或重启服务后仍可在侧栏打开
  → 使用日志写入 data/runtime/logs/usage.jsonl（脱敏 query 摘要、gate、LLM/fallback、耗时）
  → gate=conflict 时 POST /api/choice → 确定性结论并回填当前回答
```

## 已知边界

- 平台 576 chunk / 538 索引；平台人工标注 5 条 requirement + 1 条 obligation；数值型强制基线缺失、GB 55032 68 条未逐条官方核验、GF-2017-0201 约 402/415 条未逐条比对、合同/招标冲突人工标记、标注覆盖 5 条等已知缺口见 [docs/limitations.md](../docs/limitations.md)。
- UI 为多项目问答页：每个项目有独立私域文档列表，支持上传基础文本文件（PDF/DOCX/TXT/MD）、查看预览、改名、改角色、替换与删除；不提供标注编辑器、不展示决策日志页面；补充标注与日志查看使用现有 CLI 与本地文件。
- 上传文件默认为未标注参考资料（advisory）；勾选「作为项目明确要求」才写当前租户 manifest 并参与明确要求裁决；扫描件 PDF 不做 OCR。
- 完整冲突门控（`gate=conflict` / `options[]` / 客户选择 / 决策日志）覆盖租户双库路径；平台基准库路径保留原阈值与覆盖率门控。
- 单 Agent，不做多 Agent；Planner 使用严格 JSON action 协议，不使用 OpenAI function calling。
- 前端说明与架构见 [docs/architecture.md](../docs/architecture.md)；验收与指标见 [docs/acceptance.md](../docs/acceptance.md)。

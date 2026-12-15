# 基线 · 本地 Web UI

面向本机演示与验收的前端界面。**Web 层无第三方依赖**：后端使用 Python 标准库 HTTP 服务（`web/server.py`，`ThreadingHTTPServer`，无 FastAPI 依赖），静态页面为原生 HTML/CSS/JS（`web/static/`）；业务能力经 `src/agent/agent.py::Agent` 调用现有规则与工具，不复制规则。

## 启动

在项目根目录执行：

```powershell
python web/server.py --port 8765 --open
# 或双击 web\start_ui.bat；可选端口：web\start_ui.bat 8799
```

默认只监听 `127.0.0.1`，打开 `http://127.0.0.1:8765/`。

可选参数：

```powershell
python web/server.py --port 8765 --host 127.0.0.1
```

- **端口互斥**：同一端口只允许一个 `web/server.py`；端口被占用时输出 `PORT_IN_USE` 并退出码 2，不自动结束其他进程。请手动关闭占用端口的服务，或改用其他 `--port`。
- 默认资料域为演示租户 `demo-acme`（synthetic 数据，`tenants/demo-acme/`，本地 `gitignored`；可用 `python tools/demo_v2.py` 重建）；可在下拉框切换至“平台基准库”。
- 不做账号、登录、上传或多租户 SaaS；资料域由本地目录与现有 CLI 管理。

## 页面

| 页面 | 作用 |
|---|---|
| 工作台 | 系统边界、索引/标注统计、隐私状态、快捷提问 |
| 合规问答 | 调用 `Agent.check()`；展示 gate、引用依据、冲突并列、Agent 状态与步骤 |
| 要求判断 | 强制走 `check_requirement` 工具；展示可执行 / 不可执行 / 无法判断、最低依据、合同状态、LLM 状态与步骤 |
| 决策日志 | 读取 `data/runtime/decisions/<tenant>/`；查看已选/已解决记录并按 `decision_id` 回放 |
| 右侧依据栏 | 引用条文、来源角色（强制底线 / 推荐性 / 合同约定 / 示范文本 / 甲方要求） |

### 真实字段显示

前端只读取后端真实返回字段，不写死“使用了 LLM”或模型名：

- 每条 assistant 消息 meta：
  - `result.llm_used=true`：`LLM · <model> · <llm_roles>`（如 `LLM · deepseek-flash · planner + synthesizer`）；
  - `result.llm_used=false`：`规则回退 · <fallback>`（如 `规则回退 · privacy_blocked_external_llm`、`规则回退 · not_configured`、`规则回退 · agent_disabled`）。
- 侧栏状态块（读取 `/api/bootstrap` 的 `app.agent` 与 `app.privacy`）：Agent ON/OFF；LLM 配置/模型（无 key 显示“未配置”）；当前资料域；隐私限制说明。
- 隐私与回退提示：`fallback=privacy_blocked_external_llm` 时显示“私有内容未外发…已回退规则”，不假装调用了 LLM。
- 折叠区“查看 Agent 步骤（N）”：只展示 `tool_trace` 的 `plan / tool / verify / synthesizer` 步骤与状态（不展示隐藏推理内容）；`gate=conflict` 时显示跳过 Synthesizer。
- 侧栏 `TEST SUITE` 数字读取最新 `eval/acceptance_v3/*unittest*.log` 的 `Ran N tests`（当前 283），不是手写数字。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/bootstrap` | 应用信息、统计、租户列表、隐私状态；`app.agent`：`enabled / llm_configured / model / local_model / provider / external_allowed_for_private / use_llm_env`；兼容保留 `app.privacy`（`private_external_allowed / use_llm / agent_enabled`） |
| GET | `/api/decisions?tenant_id=&limit=` | 当前租户最近决策（按 `decision_id` 取最新记录） |
| GET | `/api/decision?tenant_id=&decision_id=` | 按 `decision_id` 回放 |
| POST | `/api/ask` | `{tenant_id, query}` → Agent 结果，包含 `llm_used / answer_llm_used / model / llm_roles / fallback / tool_trace / agent_version` 及既有字段 |
| POST | `/api/requirement` | `{tenant_id, text}` → 强制 `check_requirement` 工具 + Agent 字段 |
| POST | `/api/choice` | `{tenant_id, decision_id, option_id, chosen_by, reason}` → 客户选择后的确定性结论（不调用外部 LLM） |

响应保持原有字段兼容；`schema_errors` 与 `check_errors` 返回校验错误列表（空数组表示通过）。

## 隐私与安全

- 每次 LLM 调用前执行 `llm_privacy_decision(tenant_id, True, base_url)`：
  - 私有租户（`tenant_id != platform`）+ 外部 LLM + `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false`（默认）→ **不调用外部 LLM**，私有内容不进入请求体，回退确定性结果，`fallback=privacy_blocked_external_llm`；
  - 本地模型（`localhost / 127.0.0.1 / ::1 / 0.0.0.0`）无需开关可直接处理私有内容；
  - 平台内容不受私有隐私开关限制，由 `AGENT_ENABLED`（默认 `true`）控制是否调用 LLM；
  - 显式授权 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 时仅发送最小必要内容（用户问题 + 主依据观测与规则结论）。
- 默认演示租户 `demo-acme` 为私有租户：在默认外部 LLM 配置下会被隐私阻止；切到“平台基准库”或配置本地模型即可看到 LLM 参与。**不通过改变默认租户或隐私策略来展示 LLM。**
- 仅绑定本机回环地址；无 CORS、无外网请求、无 CDN/第三方字体；不返回 API key，不暴露 `.env`。
- 后端复用租户隔离与脱敏：输出、异常、决策日志不出现 API key / Authorization / Bearer（保留 `mask_key`），日志 query/内容对手机号、身份证号、邮箱、`sk-...`、`api_key=...` 脱敏。

## 接口与状态数据流

```text
浏览器 UI（web/static/app.js）
  → GET /api/bootstrap → 渲染 Agent ON/OFF、LLM 配置/模型、资料域、隐私限制
  → POST /api/ask /api/requirement → result 真实字段 → 消息 meta、隐私提示、步骤折叠区
  → POST /api/choice → 客户选择结论（确定性 resolve_decision）
```

- 非平台租户的 `gate=conflict`：展示全部 `options[]`；只有 `admissible=true` 的选项可选；填写选择人与理由后提交，后端写入 JSONL 决策记录并返回确定性结论与引用。
- 请求体上限 1 MB，query/text 上限 4000 字；参数校验失败返回 400，服务错误返回 500（不记录请求体原文）。

## 视觉

高对比纯白界面：白色背景、近黑正文、细黑边框，去除纸感底色、渐变、装饰网格与印章；标题使用系统衬线字体，正文使用系统无衬线字体，引用使用等宽字体；仅保留深绿/深红等低饱和功能状态色；所有字体栈本地化，无外链资源。Agent 状态与步骤折叠区使用最小增量样式，不改变现有布局与交互。

## 已知边界

- 平台 576 chunk / 538 索引；平台人工标注 5 条 requirement + 1 条 obligation；数值型强制基线缺失（V2-22）、GB 55032 68 条未逐条官方核验（B-1）、GF-2017-0201 约 402/415 条未逐条比对（B-24）、合同/招标冲突人工标记（V2-19）、标注覆盖 5 条（V2-20）等已知缺口见 [docs/limitations.md](../docs/limitations.md)。
- UI 只读展示当前资料域，不提供上传/标注编辑器；补充资料使用现有 CLI 与本地文件。
- 完整冲突门控（`gate=conflict` / `options[]` / 客户选择 / 决策日志）覆盖租户双库路径；平台基准库路径保留原阈值与覆盖率门控。
- 单 Agent，不做多 Agent；Planner 使用严格 JSON action 协议，不使用 OpenAI function calling。
- 前端说明与架构见 [docs/architecture.md](../docs/architecture.md)；验收与指标见 [docs/acceptance.md](../docs/acceptance.md)。

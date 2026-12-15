# 基线 · 本地 Web UI（V3.1）

面向 `F:\engineering-compliance-agent` 的本地演示/验收前端。**零新增依赖**：Python 标准库 HTTP 服务（`web/server.py`，`ThreadingHTTPServer`，无 FastAPI）+ 原生 HTML/CSS/JS；后端经 `src.agent.Agent`（V3 单 Agent）调用现有 `Pipeline` / V2 规则，不复制规则。

## 启动

在项目根目录：

```powershell
python web/server.py --port 8765 --open
# 或双击 web\start_ui.bat（可选端口：web\start_ui.bat 8799）
```

默认只监听 `127.0.0.1`，打开 `http://127.0.0.1:8765/`。

可选参数：

```powershell
python web/server.py --port 8765 --host 127.0.0.1
```

**端口互斥**：同一端口只允许一个 `web/server.py`；端口被占用时明确报错 `PORT_IN_USE` 并退出码 2，不自动结束其他进程。若启动失败，请手动关闭旧服务窗口或改用其他 `--port`。

> 本 UI 不做账号、登录、上传和多租户 SaaS；资料域（tenant）仍由现有 CLI/本地目录管理。默认租户为演示租户 `demo-acme`（可用 `python tools/demo_v2.py` 重建）；**保持 P4：私有租户默认不向外部 LLM 外发**，要看 LLM 参与请切到“平台基准库”或配置本地模型。

## 页面与 Agent 状态显示

| 页面 | 作用 |
|---|---|
| 工作台 | 系统边界、索引/标注统计、隐私状态、快捷提问 |
| 合规问答 | 调 `Agent.check()`；显示 gate、引用依据、冲突并列；消息 meta 显示真实 `LLM · <model> · planner + synthesizer` 或 `规则回退 · <fallback>`；折叠区“查看 Agent 步骤”展示 `tool_trace` 步骤与状态（不展示隐藏推理） |
| 要求判断 | 强制走 `requirement_check` 工具；显示 **可执行 / 不可执行 / 无法判断**、最低依据、合同状态、真实 LLM 状态与步骤 |
| 决策日志 | 读取 `data/runtime/decisions/<tenant>/`；查看已选/已解决记录并按 decision_id 回放 |
| 右侧依据栏 | 引用条文、来源角色（强制底线 / 推荐性 / 合同约定 / 示范文本 / 甲方要求） |

侧栏状态块（来自 `/api/bootstrap` 的 `app.agent`，不硬编码）：Agent ON/OFF；LLM 配置/模型（无 key 显示“未配置”）；当前资料域；隐私限制说明。`privacy_blocked_external_llm` 时消息内明确提示“私有内容未外发，已回退规则”。

冲突流程：问答返回 `gate=conflict` 时展示全部选项；只有 `admissible=true` 的选项可以选中；在选择弹窗里填写选择人与理由后调用 `apply_choice()`，生成最终结论并追加 JSONL 决策记录（确定性规则，不调用外部 LLM）。

## 安全边界

- 后端经 `Agent`（`AGENT_ENABLED` 默认 `true`，测试/离线可设 `false`）；旧 `USE_LLM` 仅旧 Pipeline 语言层开关，不控制 Agent。无 key/模型不可用自动回退规则并记录 `fallback`。
- 每次 LLM 调用前走 `llm_privacy_decision`：私有租户 + 外部 LLM 默认阻止（不调用、私有内容不进请求体）；本地模型放行；`ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true` 才显式允许最小必要内容。
- 仅绑定本机回环地址；无 CORS、无外网请求、无 CDN/第三方字体。
- 不返回 API key，不暴露 `.env`。
- 后端复用 V2 的 tenant 隔离与决策日志脱敏；租户资料域不会跨域混用。
- 页面只展示**已知边界**，不把未标注事项硬判为可执行/不可执行。
- UI 测试数读取 `eval/acceptance_v3/01_unittest.log`（真实日志解析，不手写数字）。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/bootstrap` | 应用信息、统计、租户列表、隐私状态、`app.agent`（enabled / llm_configured / model / local_model / provider / external_allowed_for_private；旧 `app.privacy` 字段保留） |
| GET | `/api/decisions?tenant_id=&limit=` | 当前租户最近决策（按 decision_id 取最新记录） |
| GET | `/api/decision?tenant_id=&decision_id=` | 按 decision_id 回放 |
| POST | `/api/ask` | `{tenant_id, query}` → Agent 结果（含 `llm_used/answer_llm_used/model/llm_roles/fallback/tool_trace/agent_version`） |
| POST | `/api/requirement` | `{tenant_id, text}` → 强制 `check_requirement` 工具 + Agent 字段 |
| POST | `/api/choice` | `{tenant_id, decision_id, option_id, chosen_by, reason}` → `apply_choice` 最终结论（确定性规则） |

## 视觉

高对比纯白界面：**白色背景、近黑正文、细黑边框**，去除纸感底色、渐变、装饰网格与印章。标题保留系统衬线字体，正文用系统无衬线字体，引用用等宽字体；只保留深绿/深红等低饱和功能状态色，不使用大面积底色。所有字体栈本地化，无外链资源。V3.1 仅增加 Agent/LLM 状态与步骤折叠区的最小增量样式，不改业务交互。

## 已知边界

- 平台 576 条中仅 5 条有结构化标注；纯数值强制基线（V2-22）仍待逐条核对后补标注。
- UI 只读展示当前租户，不提供上传/标注编辑器；新增资料仍走现有 CLI。
- 新 `gate=conflict` 只接入非 platform 的 V2 租户路径；平台-only 仍走原 V1 问答。

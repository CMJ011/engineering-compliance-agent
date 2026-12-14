# 基线 · 本地 Web UI

面向 `F:\engineering-compliance-agent` 的本地演示/验收前端。**零新增依赖**：Python 标准库 HTTP 服务 + 原生 HTML/CSS/JS，直接复用现有的 `Pipeline` 与 V2 规则，不复制规则、不调用外部 LLM。

## 启动

在项目根目录：

```powershell
python web/server.py --port 8765 --open
```

或双击 `web\start_ui.bat`。默认只监听 `127.0.0.1`，打开：

```
http://127.0.0.1:8765/
```

可选参数：

```powershell
python web/server.py --port 8765 --host 127.0.0.1
```

> 本 UI 不做账号、登录、上传和多租户 SaaS；资料域（tenant）仍由项目现有 CLI/本地目录管理。演示租户可以用 `python tools/demo_v2.py` 重建。

## 页面

| 页面 | 作用 |
|---|---|
| 工作台 | 系统边界、索引/标注统计、隐私状态、快捷提问 |
| 合规问答 | 调 `Pipeline(tenant_id).check()`；显示 gate、引用依据、冲突并列 |
| 要求判断 | 强制走 `requirement_check`；显示 **可执行 / 不可执行 / 无法判断**、最低依据、合同状态 |
| 决策日志 | 读取 `data/runtime/decisions/<tenant>/`；查看已选/已解决记录并按 decision_id 回放 |
| 右侧依据栏 | 引用条文、来源角色（强制底线 / 推荐性 / 合同约定 / 示范文本 / 甲方要求） |

冲突流程：问答返回 `gate=conflict` 时展示全部选项；只有 `admissible=true` 的选项可以选中；在选择弹窗里填写选择人与理由后调用 `apply_choice()`，生成最终结论并追加 JSONL 决策记录。

## 安全边界

- 服务端**硬编码** `Pipeline(..., use_llm=False)`，本 UI 不会启用外部 LLM。
- 仅绑定本机回环地址；无 CORS、无外网请求、无 CDN/第三方字体。
- 不返回 API key，不暴露 `.env`。
- 后端复用 V2 的 tenant 隔离与决策日志脱敏；租户资料域不会跨域混用。
- 页面只展示**已知边界**，不把未标注事项硬判为可执行/不可执行。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/bootstrap` | 应用信息、统计、租户列表、隐私状态 |
| GET | `/api/decisions?tenant_id=&limit=` | 当前租户最近决策（按 decision_id 取最新记录） |
| GET | `/api/decision?tenant_id=&decision_id=` | 按 decision_id 回放 |
| POST | `/api/ask` | `{tenant_id, query}` → `Pipeline.check` 结果 |
| POST | `/api/requirement` | `{tenant_id, text}` → 强制 requirement_check 结果 |
| POST | `/api/choice` | `{tenant_id, decision_id, option_id, chosen_by, reason}` → `apply_choice` 最终结论 |

## 视觉

高对比纯白界面：**白色背景、近黑正文、细黑边框**，去除纸感底色、渐变、装饰网格与印章。标题保留系统衬线字体，正文用系统无衬线字体，引用用等宽字体；只保留深绿/深红等低饱和功能状态色，不使用大面积底色。所有字体栈本地化，无外链资源。

## 已知边界

- 平台 576 条中仅 5 条有结构化标注；纯数值强制基线（V2-22）仍待逐条核对后补标注。
- UI 只读展示当前租户，不提供上传/标注编辑器；新增资料仍走现有 CLI。
- 新 `gate=conflict` 只接入非 platform 的 V2 租户路径；平台-only 仍走原 V1 问答。

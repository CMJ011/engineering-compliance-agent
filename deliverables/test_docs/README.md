# 公开测试文档（标书）

## 1. 公开招标文件

- 文件名：`公开招标文件_HXJC2025GG056_实验楼修缮改造工程.pdf`
- 全文提取：`公开招标文件_HXJC2025GG056_全文提取.txt`（由 PDF 自动提取，便于检索/对比）
- 来源：国家林业和草原局政府网公开招标文件 PDF  
  `https://www.forestry.gov.cn/u/cms/www/202508/05150801nrq8.pdf`
- 项目名称：华林中心植物新品种测试分中心科研条件改造提升项目-植物新品种测试分中心实验楼修缮改造工程
- 采购编号：`HXJC2025GG/056`
- 采购人：中国林业科学研究院华北林业实验中心
- 招标代理机构：北京华夏京诚咨询有限公司
- 日期：2025-07-04
- 页数：168 页
- 大小：1,616,120 字节
- SHA-256：`ee10b057bf49c28d5e9f5b65eab5ea35c24b1eed86d7ad86638939b9b9696752`

> 该文件来自政府网站公开发布页面，仅用于本项目测试；自动提取文本未逐条人工核验，不作为正式合规依据。

## 2. 已准备的测试资料域

已将本招标文件解析为本地测试租户 `public-tender`：

- 位置：`F:\engineering-compliance-agent\tenants\public-tender\`
- 解析结果：423 个 chunk，其中 410 条进入 BM25 检索索引
- 关键要求：8 条已通过 `client_requirements.json` 标记为招标文件明确要求（`requirement_source=tender`）
- 说明：`public-tender` 是私有测试租户（本地 `tenants/`，不上传 GitHub）；Web 前端固定使用隐藏工作区 `tenant-demo`，不在界面展示 `public-tender` 选择器。需要测试该招标文件时，使用后端 API/CLI 指定 `tenant_id=public-tender`（例如 `tools/run_v2_query.py --tenant public-tender`）。本机演示已显式开启 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true`，私有租户问答可由外部 LLM 精炼；默认 `.env.example` 仍为 `false`。

### 建议测试问题

1. 本项目工期是多少天？
2. 投标人需要什么资质？
3. 质量标准是什么？
4. 本项目是否接受联合体投标？
5. 投标保证金需要提交吗？
6. 项目经理需要什么资格？

### 已知解析限制

- 文档是 168 页公开 PDF，当前按页面+段落自动切 chunk，不是人工逐条条款切分；个别回答会带出同一 chunk 内的相邻段落。
- 仅标记了 8 条关键要求为明确要求，其余内容为未标记的参考资料（可能返回 `ask_adopt` / advisory 提示）。
- 自动提取文本未与官方纸质版逐字核对。

## 3. 私有文件上传演示

- 测试文件：`项目专用质量与验收要求_测试私有文件.docx`（synthetic，仅用于演示上传）
- 演示租户：隐藏工作区 `tenant-demo`（前端不展示资料域选择；上传即写入当前会话的私有资料库）
- 前置状态：该租户为空（`tenant-demo` 为本地私有租户；前端隐藏工作区，不展示资料域选择）
- 上传结果：1 条片段，已勾选「作为项目明确要求」，写入 `tenants/tenant-demo/parsed/` 与 `client_requirements.json`
- 默认阻断配置下实测：`gate=answer`，引用 uploaded 文件 `UPLOAD-D9EB9228E4#001`，`fallback=privacy_blocked_external_llm`，`schema_errors=[]`、`check_errors=[]`（记录见 `eval/ui_upload_check.json`）
- 本机显式开启外部 LLM 后实测：`llm_used=true`、`answer_llm_used=true`、`model=deepseek-flash`、`llm_roles=["planner","synthesizer"]`，回答为一句结论（120 天），引用 16 条中默认展示 2 条主依据，其余 14 条折叠（记录见 `eval/ui_llm_refine_check.json`）
- 截图：`上传演示_上传完成.png`、`上传演示_回答.png`、`大模型精炼_回答.png`、`无提示_封面.png`、`无提示_回答.png`
- 说明：公开招标文件 PDF 与自动提取全文为第三方原始资料，留在本地 `deliverables/test_docs/`，按 `.gitignore` 不上传 GitHub（README 保留来源 URL、SHA-256 与测试说明）。

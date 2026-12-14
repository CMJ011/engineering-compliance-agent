# 已知数据缺口（V2 冻结轮 · 单独记录，不在本轮补）

> 日期：2026-12-14　｜　状态：**V2 代码与规则冻结**；本文件只记录演示/报告口径与数据缺口，**本轮不补数据、不改规则**。
> 若演示前需要补：另开任务逐项处理（不编造数值、不把未核验文本说成官方核验）。

## 1. 演示/报告口径（固定说法）

| 口径 | 当前值 |
|---|---|
| 平台 chunk 总数 | **576**（GB50300 92 + GB55032 69 + GF-2017-0201 415；其中进 BM25 的正文 538） |
| 平台人工标注（`data/annotations/requirements_v0.json`） | **5 条**：GB50300-2013#3.0.9、GB50300-2013#3.0.10、GF-2017-0201#通用#15.2.1、GF-2017-0201#通用#7.3.2、GB55032-2022#4.2.2 |
| 结构化定性义务（`data/annotations/obligations_v0.json`） | **1 条**：GB55032-2022#4.2.2 `required_components=[主控项目, 一般项目]` |
| GB55032 正文核验 | **68 条未逐条官方核验**（来源建标库 HTML，标 `unverified`；强制底线仍作底线，仅警告） |
| GF-2017-0201 核验 | 13/415 条经 SAMR 官方发布版抽样核对一致；**其余约 402 条未逐条核对** |
| 合同/招标冲突识别 | **V2-19：人工 manifest 标记**（`tenant_admin.py mark --contract-conflict/--tender-conflict`），未做自动检测 |
| LLM live | **P4 未重跑 LLM live**；live 记录仍为 2026-12-14 `deepseek-flash`（B-17）；P4 隐私/脱敏为离线 mock 验证 |
| 测试口径 | 全量 **236 tests OK**；C5 独立规则测试 10/10、C5-tenant 14/14 —— **不得说成「新冲突 UI 已覆盖 C5」**（C5 是独立规则层报告；V2 路径另有 C5-tenant / p3 / p31 测试） |

## 2. 未完成数据项（backlog 原样）

| 编号 | 缺口 | 影响 | 处理方式 |
|---|---|---|---|
| **V2-22** | 平台**数值型强制底线基线缺失**：GB55032 68 条仅 `4.2.2` 做 ordinal=1 标注，无数值型（min/max）强制基线 | 纯数值要求（如最小抽样数量）常判 `no_mandatory_baseline`（`executable=null`）；测试中的数值强制底线用 synthetic 夹具 | 需逐条核对原文后补标注；**不编造数值** |
| **B-1** | GB55032 68 条正文来自建标库 HTML，未官方核验，且有标点噪声 | 强制底线文本未逐条对官方版；演示只能说「来源建标库，未官方核验」 | 官方版核对后再改 `verification_status` |
| **B-24** | GF-2017-0201 约 402/415 条未逐条与官方发布版比对 | 合同条文引用仅 13 条经 SAMR 抽样一致 | 逐条核对后再标 `official_verified` |
| V2-19 | 合同/招标冲突自动检测未做 | `contract_conflict` / `tender_conflict` 需人工 manifest 标记 | MVP 人工标记（不伪装自动检测） |
| V2-20 | 平台标注覆盖仅 5 条（其余 571 条 `requirement_key/strictness=null`） | 未标注事项不硬判（走 conflict / 不比较） | 按需扩展标注 |
| B-10 / B-18 | 部分标准题 top1 非期望；多条文答案偏长（上限 8 条） | 检索排序/展示体验 | 已知项，不在冻结轮修改 |
| — | P4 未重跑 LLM live | 隐私开关/脱敏仅 mock 验证；平台 live 改写未在本轮复测 | 需要时在配置好 `.env` 的本机另跑 `tools/run_llm_smoke.py --use-llm` |

## 3. 冻结约束（本轮遵守）

- 不开始 P5、不加多 Agent、不改动强制底线/甲方要求判定、不改引用校验逻辑。
- 远端 LLM 默认被 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 阻止（租户私有内容不发外部 LLM）。
- 演示租户 `demo-acme` 位于 `tenants/demo-acme/`（`.gitignore`，不进 Git）；由 `tools/demo_v2.py` 可重建。

# 已知数据缺口与报告口径（V3.1 收尾 · 数据缺口仍不补）

> 日期：2026-12-15　｜　状态：**V3.1 收尾验收（283 tests）**；数据缺口保持原事实，不在收尾轮补数据、不改规则。
> 若演示前需要补：另开任务逐项处理（不编造数值、不把未核验文本说成官方核验）。

## 1. 演示/报告口径（固定说法）

| 口径 | 当前值（V3.1） |
|---|---|
| 平台 chunk 总数 | **576**（GB50300 92 + GB55032 69 + GF-2017-0201 415；其中进 BM25 的正文 538） |
| 平台人工标注（`data/annotations/requirements_v0.json`） | **5 条**：GB50300-2013#3.0.9、GB50300-2013#3.0.10、GF-2017-0201#通用#15.2.1、GF-2017-0201#通用#7.3.2、GB55032-2022#4.2.2 |
| 结构化定性义务（`data/annotations/obligations_v0.json`） | **1 条**：GB55032-2022#4.2.2 `required_components=[主控项目, 一般项目]` |
| GB55032 正文核验 | **68 条未逐条官方核验**（来源建标库 HTML，标 `unverified`；强制底线仍作底线，仅警告） |
| GF-2017-0201 核验 | 13/415 条经 SAMR 官方发布版抽样核对一致；**其余约 402 条未逐条核对** |
| 合同/招标冲突识别 | **V2-19：人工 manifest 标记**（`tenant_admin.py mark --contract-conflict/--tender-conflict`），未做自动检测 |
| LLM live | V3.1 已跑 Agent live smoke：platform `deepseek-flash`（P1/A1/A2/A3：Planner+Synthesizer，0 回退）；demo-acme 隐私回退 `privacy_blocked_external_llm`（0 次外部调用）。留档 `eval/agent_smoke_report.md`、`eval/agent_smoke_results.json`、`eval/agent_smoke_demo_acme.md/.json`；旧 Pipeline 的 `run_llm_smoke --use-llm` 未在本轮单独重跑；P4 脱敏/隐私仍为离线测试验证 |
| 测试口径 | 全量 **283 tests OK**（干净 clone 无 `tenants/demo-acme` 同样 283 通过、0 skip：测试内临时创建/清理 demo 租户）；C5 独立规则测试 10/10、C5-tenant 14/14 —— **不得说成「新冲突 UI 已覆盖 C5」**（C5 是独立规则层报告；V2 路径另有 C5-tenant / p3 / p31 测试） |
| required_facts 口径（V3 短回答后） | **主回答 + 完整依据（clauses 原文）**：S-2 标准 22 条中 14 条应答题 **14/14**；仅看 `answer` 时为 **11/14**（C1-05 / C2-01 / C3-05 的部分事实位于辅助依据）。B-25 合同 10 条：主回答+完整依据 **10/10**，仅看 `answer` 亦 **10/10**。未删除任何事实、未弱化断言文本，仅把检查口径明确为「主回答+完整依据」。 |
| 42 条基线（当前） | S-2 标准 22：gate 22/22、schema 22/22、L1 形式 22/22、hit@8 14/14、required_facts 14/14（主回答+完整依据；answer-only 11/14）；B-25 10：gate 10/10、hit@8 10/10、L1 形式 10/10、required_facts 10/10；C5 10/10；C5-tenant 14/14 |

## 2. 未完成数据项（backlog 原样，未变）

| 编号 | 缺口 | 影响 | 处理方式 |
|---|---|---|---|
| **V2-22** | 平台**数值型强制底线基线缺失**：GB55032 68 条仅 `4.2.2` 做 ordinal=1 标注，无数值型（min/max）强制基线 | 纯数值要求（如最小抽样数量）常判 `no_mandatory_baseline`（`executable=null`）；测试中的数值强制底线用 synthetic 夹具 | 需逐条核对原文后补标注；**不编造数值** |
| **B-1** | GB55032 68 条正文来自建标库 HTML，未官方核验，且有标点噪声 | 强制底线文本未逐条对官方版；演示只能说「来源建标库，未官方核验」 | 官方版核对后再改 `verification_status` |
| **B-24** | GF-2017-0201 约 402/415 条未逐条与官方发布版比对 | 合同条文引用仅 13 条经 SAMR 抽样一致 | 逐条核对后再标 `official_verified` |
| V2-19 | 合同/招标冲突自动检测未做 | `contract_conflict` / `tender_conflict` 需人工 manifest 标记 | MVP 人工标记（不伪装自动检测） |
| V2-20 | 平台标注覆盖仅 5 条（其余 571 条 `requirement_key/strictness=null`） | 未标注事项不硬判（走 conflict / 不比较） | 按需扩展标注 |
| B-10 / B-18 | 部分标准题 top1 非期望；多条文答案偏长（上限 8 条） | 检索排序/展示体验 | 已知项，不在收尾轮修改 |
| V2-22 之外的 P4 live | 旧 Pipeline `run_llm_smoke.py --use-llm` 未在本轮单独重跑 | 旧语言层 live 冒烟仍以 2026-12-14 记录为准（B-17）；V3 Agent live 已通过 | 需要时在本机 `.env` 配置下另跑旧冒烟 |

## 3. 收尾约束（本轮遵守）

- 不加新功能、不做多 Agent、不改强制底线/甲方要求优先级/R0/R5/检索门控/引用与数字校验。
- 远端 LLM 默认被 `ALLOW_EXTERNAL_LLM_FOR_PRIVATE=false` 阻止（租户私有内容不发外部 LLM）；`demo-acme` 默认租户与 P4 隐私行为未改。
- 演示租户 `demo-acme` 位于 `tenants/demo-acme/`（`.gitignore`，不进 Git）；由 `tools/demo_v2.py` 可重建；测试在缺失时会临时创建并清理，已有 demo-acme 不删除。

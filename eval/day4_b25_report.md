# B-25 报告：合同问答评估（合同语料 + source_type 域隔离，模板生成）

- 评估集：`eval/contract_cases_v0.json` v0.1（10 条）
- 管线：问题域路由 `domain()=contract` → 只搜 `source_type=contract_template`（414 条）
- 生成层：确定性模板（原文直引），LLM 未启用；主回答只引 1~2 主依据（primary_citations），完整依据仍在 clauses/citations/answer_full（required_facts 口径：主回答+完整依据）
- 说明：条目 `synthetic=true` 为合成项目专用条款（非示范文本原文）

## 汇总

| 指标 | 值 | 结论 |
|---|---|---|
| 用例数 | 10 | — |
| gate 准确率 | 10/10 | PASS |
| 条文命中率@8 | 10/10 | PASS |
| 首条命中率 | 9/10 | 参考值 |
| L1 形式检查（6 项全过） | 10/10 | PASS |
| required_facts 要点（主回答+完整依据） | 10/10 | PASS |

## 逐条 expected / actual

| id | query | 期望条文 | gate | top1 | hit@8 | 首条 | L1 | chk | 要点 | 条数 | synthetic |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B25-01 | 合同文件解释的优先顺序是什么 | 1.5 | answer | 1.5 | PASS | PASS | PASS | 111111 | PASS | 2 | 否 |
| B25-02 | 缺陷责任期从什么时候开始计算，最长不超过多久 | 15.2.1 | answer | 15.2.1 | PASS | PASS | PASS | 111111 | PASS | 1 | 否 |
| B25-03 | 预付款最迟应在什么时候支付，发包人逾期支付怎么办 | 12.2.1 | answer | 12.2.1 | PASS | PASS | PASS | 111111 | PASS | 2 | 否 |
| B25-04 | 承包人提供质量保证金有哪几种方式 | 15.3.1 | answer | 15.3.1 | PASS | PASS | PASS | 111111 | PASS | 1 | 否 |
| B25-05 | 通用合同条款 14.1 规定竣工结算申请单在何时提交 | 14.1 | answer | 14.1 | PASS | PASS | PASS | 111111 | PASS | 4 | 否 |
| B25-06 | 合同里申请竣工验收应具备哪些条件 | 13.2.1 | answer | 13.2.2 | PASS | FAIL | PASS | 111111 | PASS | 3 | 否 |
| B25-07 | 监理人应在什么时候发出开工通知 | 7.3.2 | answer | 7.3.2 | PASS | PASS | PASS | 111111 | PASS | 2 | 否 |
| B25-08 | 承包人应编制哪些安全生产保证措施 | 6.1.2 | answer | 6.1.2 | PASS | PASS | PASS | 111111 | PASS | 2 | 否 |
| B25-09 | 工程保修期从什么时候起算，保修期由谁在专用合同条款中约定 | 15.4.1 | answer | 15.4.1 | PASS | PASS | PASS | 111111 | PASS | 1 | 否 |
| B25-10 | 本项目专用条款约定缺陷责任期为 24 个月，通用条款对缺陷责任期上限是怎么规定的 | 15.2.1 | answer | 15.2.1 | PASS | PASS | PASS | 111111 | PASS | 6 | 是 |

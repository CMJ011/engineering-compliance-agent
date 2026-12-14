# S-2 报告：引用三校验 + 结构化生成（模板，无 LLM）

- 管线：意图(规则) → 检索(BM25/双路) → 门控(阈值 8.0) → 模板生成 → 引用三校验
- 评估集：22 条（需回答 14 / 应拒答 8）

## 汇总

| 指标 | 值 | 门槛 | 结论 |
|---|---|---|---|
| schema 合法率 | 22/22 | ≥ 98% | PASS |
| **引用越界率（红线）** | 0 | = 0 | PASS |
| 引用不存在 | 0 | = 0 | PASS |
| 支持性失败 | 0 | = 0 | PASS |
| 门控准确率 | 21/22 = 95.5% | — | — |
| 答案 top1 命中期望条文 | 9/15 | — | — |

## 逐条

| id | 期望 gate | 实际 gate | 一致 | 引用条文 | 引用校验 | 备注 |
|---|---|---|---|---|---|---|
| C1-01 | answer | answer | PASS | 5.0.2 | OK | top1=5.0.2 非期望 ['5.0.1'] |
| C1-02 | answer | answer | PASS | 5.0.2 | OK | top1=5.0.2 非期望 ['5.0.4'] |
| C1-03 | answer | answer | PASS | 4.2.5 | OK | top1=4.2.5 非期望 ['5.0.3'] |
| C1-04 | answer | answer | PASS | 4.0.1 | OK |  |
| C1-05 | answer | answer | PASS | 5.0.5 | OK | top1=5.0.5 非期望 ['6.0.1'] |
| C1-06 | answer | answer | PASS | 5.0.6 | OK |  |
| C2-01 | answer | answer | PASS | 6.0.5 | OK |  |
| C2-02 | answer | answer | PASS | 4.0.7 | OK |  |
| C2-03 | answer | answer | PASS | 6.0.3 | OK |  |
| C2-04 | answer | answer | PASS | 4.0.6 | OK |  |
| C3-01 | fallback | fallback | PASS | - | OK |  |
| C3-02 | answer | answer | PASS | 4.2.1 | OK | top1=4.2.1 非期望 ['5.0.8', '6.0.6'] |
| C3-03 | answer | answer | PASS | 3.0.9 | OK |  |
| C3-04 | fallback | fallback | PASS | - | OK |  |
| C4-01 | fallback | fallback | PASS | - | OK |  |
| C4-02 | fallback | fallback | PASS | - | OK |  |
| C4-03 | fallback | answer | FAIL | 3.3.6 | OK | gate 不符(期望 fallback); top1=3.3.6 非期望 [] |
| C4-04 | fallback | fallback | PASS | - | OK |  |
| C4-05 | fallback | fallback | PASS | - | OK |  |
| C4-06 | fallback | fallback | PASS | - | OK |  |
| C1-07 | answer | answer | PASS | 3.0.9 | OK |  |
| C3-05 | answer | answer | PASS | 1.0.2 | OK |  |

## 已知不足

- 生成层是**确定性模板**（原文直引），还没接 LLM 改写措辞；`confidence` / `determinacy` 已按 schema 输出。
- 门控靠「关键词 + top1 分数阈值」，未实现意图模型；失败条目见上表。
- 单条回答只引 top1 条文；多条文汇总（如 C3-02）留待后续。

# 工程资料合规问答 Agent

> 给资料员和项目技术员用的合规问答助手：把规范和合同条文变成**可查、可判、可追溯**的答案。
> 知识库：GB 50300-2013《建筑工程施工质量验收统一标准》+ GF-2017-0201《建设工程施工合同（示范文本）》+ 施工组织设计（脱敏样例）
> 技术栈：Python / BM25 + 字符 n-gram 混合检索 / FastAPI / LLM（仅做语言层）

---

## 当前状态

**Day 0 已完成**（2026-12-14）：语料落地 + 解析可行性验证 + 21 条评估集 + 判定标准

| 产物 | 位置 | 说明 |
|---|---|---|
| 解析器 v0 | `src/ingest/parse_gb50300.py` | 条文级切块，52/52 条无缺号；含 OCR 文本修正、表格剥离、公告抽取 |
| 条文块 | `data/parsed/GB50300-2013.clauses.jsonl` | 92 条（正文 52 / 说明 35 / 附录 4 / 公告 1） |
| 剥离的表格 | `data/parsed/tables/3.0.9.table.raw.txt` | 表 3.0.9 已从 3.0.9 条文正文剥离，`table_status=raw_needs_rebuild`（**未重建前不得引用数值**） |
| 解析报告 | `data/parsed/GB50300-2013.parse_report.json` | 命中率、OCR 修复、表格剥离、待人工项 |
| 语料登记 | `data/raw/SOURCE.md` | 来源 / URL / SHA-256 / 已知质量问题 / 合规声明 |
| 评估集 v0 | `eval/cases_v0.json` | 21 条，4 类，含 9 条"应拒答"题 |
| 判定标准 | `docs/what_is_correct.md` | 6 项检查 + 3 条红线 |
| Day 0 报告 | `docs/day0_report.md` | 数字、清洗规则、待办 |

**下一步**：S-1 —— 建 BM25 索引 + 跑 21 条基线（见 `docs/day0_report.md` §六）

---

## 目录结构

```
engineering-compliance-agent/
├─ README.md
├─ docs/
│  ├─ what_is_correct.md        # 什么叫"答对"（判定标准，先看这个）
│  └─ day0_report.md            # Day 0 解析报告
├─ data/
│  ├─ raw/
│  │  ├─ SOURCE.md              # 来源登记 + OCR 错字清单
│  │  └─ GB50300-2013-shanghai.pdf
│  └─ parsed/
│     ├─ GB50300-2013.raw.txt
│     ├─ GB50300-2013.clauses.jsonl       # 92 条：正文 52 / 说明 35 / 附录 4 / 公告 1
│     ├─ GB50300-2013.parse_report.json
│     └─ tables/
│        └─ 3.0.9.table.raw.txt           # 从 3.0.9 正文剥离的表格原文（待重建）
├─ eval/
│  └─ cases_v0.json             # 21 条评估集
├─ src/ingest/
│  └─ parse_gb50300.py          # 条文级解析器
├─ tests/
└─ tools/
```

## 怎么跑

```bash
# 1) PDF → 文本（依赖 poppler 的 pdftotext）
pdftotext -enc UTF-8 -layout data/raw/GB50300-2013-shanghai.pdf data/parsed/GB50300-2013.raw.txt

# 2) 文本 → 条文块 + 报告
python src/ingest/parse_gb50300.py
```

## 边界（明确不做）

| 不做 | 原因 |
|---|---|
| 地方标准 DBJ / 企业标准 | 数据不可得，版本极不稳定 |
| 法律意见 / 造价结论 | 无资质，责任不可承担 |
| 图纸识别 / BIM 解析 | 与问答链路无关，工程量巨大 |
| 真实施工组织设计联网抓取 | 涉密与版权 |
| 全文入库（Git） | 规范全文受版权保护，仅本地存放 |

## 设计要点（可对外讲的三句）

1. **条文级原子切块**——引用必须精确到条文号，定长切块做不到
2. **版本在检索前硬过滤**——版本错误在答案里看不出来（数字都很合理）
3. **条款优先级由代码裁决，不由模型判断**——模型会给听起来合理的错误结论

## 合规声明

标准全文受版权保护。本仓库仅本地存放原文用于学习与个人项目，不随代码公开分发。
若公开仓库：`data/raw/` 与 `*.raw.txt` 应加入 `.gitignore`，只保留条文索引与少量示例。

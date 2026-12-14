# 工程资料合规问答 Agent

> 给资料员和项目技术员用的合规问答助手：把规范和合同条文变成**可查、可判、可追溯**的答案。
> 知识库：GB 50300-2013《建筑工程施工质量验收统一标准》+ GB 55032-2022《建筑与市政工程施工质量控制通用规范》+ GF-2017-0201《建设工程施工合同（示范文本）》（Day 4）+ 施工组织设计（脱敏样例，Day 4–5）
> 技术栈：Python / BM25（中文 2-gram 分词，单路）+ 元数据双路检索 / FastAPI / LLM（仅做语言层，尚未接入）

---

## 当前状态

**Day 0 已完成（v0.3，2026-12-14）**：语料落地 + 解析可行性验证 + 22 条评估集 + 判定标准

| 产物 | 位置 | 说明 |
|---|---|---|
| 解析器 · GB 50300 | `src/ingest/parse_gb50300.py` | 条文级切块，52/52 条无缺号；OCR 文本修正；表格剥离；公告抽取 |
| 解析器 · GB 55032 | `src/ingest/parse_gb55032.py` | 68 条正文 + 1 条公告；全文强制 |
| 条文块 · GB 50300 | `data/parsed/GB50300-2013.clauses.jsonl` | 92 条（正文 52 / 说明 35 / 附录 4 / 公告 1） |
| 条文块 · GB 55032 | `data/parsed/GB55032-2022.clauses.jsonl` | 69 条（正文 68 / 公告 1）；**正文未官方核验**（官方 PDF 图片版，来源建标库 HTML） |
| 表 3.0.9 | `data/parsed/tables/3.0.9.json` | 已对照 PDF 第 12 页核对 8 行 → **`verified=true`**，chunk `table_status=rebuilt_verified` |
| 解析报告 | `data/parsed/*.parse_report.json` | 命中率、OCR 修复、表格剥离、强条口径 |
| 语料登记 | `data/raw/SOURCE.md` | 来源 / URL / SHA-256 / **标准状态最后核验日期** / 强条效力依据 / 合规声明 |
| 评估集 v0.3 | `eval/cases_v0.json` | 22 条（C1 7 / C2 4 / C3 5 / C4 6），含 8 条"应拒答"题 |
| 判定标准 | `docs/what_is_correct.md` | 6 项检查 + 3 条红线 |
| Day 0 报告 | `docs/day0_report.md` | 数字、清洗规则、待办 |

### ⚠️ 强条口径（P0-0 更正，2026-12-14）

**GB 50300-2013 的 5.0.8、6.0.6 条已不是现行强制性条文。**
住建部公告 2022 年第 117 号（发布 GB 55032-2022，2023-03-01 实施）废止了它们的强制性效力。
- 现行强制性要求 → **GB 55032-2022**（强制性工程建设规范，**全文强制**）
- GB 50300-2013 的 5.0.8 / 6.0.6 → `clause_type=recommended`，带 `mandatory_history{status=abolished, effective_to=2023-03-01, superseded_by=GB55032-2022}`

### S-1 基线结果（BM25 单路，无生成层）

| 指标 | 值 |
|---|---|
| 索引条数 | 124（GB50300 正文 52 + 附录 4；GB55032 正文 68） |
| 条文命中率@8 | **14/14 = 100%** |
| 首条命中率 | 9/14 = 64.3% |
| 双路检索 | C3-02 已修复（authority_level 过滤 + mandatory_history 元数据），hit@8 PASS |

详见 `eval/day1_baseline.md`

### S-2 结果（v0.5，结构化生成 + 引用三校验 + 数值一致 + L1 形式 + 语义要点）

| 指标 | 值 |
|---|---|
| schema 合法率 | 22/22 |
| 引用越界（红线） / 数值编造（红线） | 0 / 0 |
| 引用不存在 / 支持性失败 | 0 / 0 |
| 门控准确率 | **22/22 = 100%** |
| 答案引用集合命中期望条文 | **14/14** |
| **L1 形式检查（6 项全过）** | **22/22** |
| **语义要点检查（required_facts）** | **2/2**（仅 C1-07 / C3-02） |

> 注意：**L1 形式 22/22 ≠ 语义正确率**。形式检查只查结构/引用/数字不编造；
> 语义要点仅覆盖 C1-07（表 3.0.9 → 91~150、8）与 C3-02（已废止 / 2023-03-01 / GB 55032），
> 其余 case 没有 required_facts → backlog B-19。

生成层是**确定性模板基线（未接 LLM）**：措辞=原文直引；LLM 改写见 backlog B-17。
- 门控 = 关键词意图 + 阈值 8.0 + coverage 0.30
- 多条文汇总 = score ≥ 0.7×top1（≤8 条，答案偏长 → B-18）
- C3-02 结论由 `mandatory_history` 元数据生成（「自 2023-03-01 起已废止该强制性」）
- C1-07 查表答案读自已核对 `tables/3.0.9.json`（verified=true），未命中区间不给数值
- 公告纳入 support corpus（可引用可校验，**不进 BM25**）

检索：**单路 BM25（中文 2-gram 分词）+ 元数据双路检索（dual）**，未做向量/混合检索（B-10）。
详见 `eval/day2_s2_report.md`；`tests/test_s2_generate.py` 锁死 gate 22/22、L1 22/22 与 required_facts。

**下一步**：S-3 —— 合同语料入库 + 条款优先级裁决

---

## 目录结构

```
engineering-compliance-agent/
├─ README.md
├─ docs/
│  ├─ what_is_correct.md        # 什么叫"答对"（判定标准，先看这个）
│  ├─ day0_report.md            # Day 0 解析报告
│  ├─ backlog.md                # 未完成事项（不悄悄改状态）
│  └─ gap_analysis.md           # V2 缺口分析（只分析不实现）
├─ data/
│  ├─ raw/
│  │  ├─ SOURCE.md              # 来源登记 + 效力状态总表 + OCR 错字清单
│  │  ├─ GB50300-2013-shanghai.pdf
│  │  └─ GB55032-2022.pdf
│  └─ parsed/
│     ├─ GB50300-2013.raw.txt
│     ├─ GB50300-2013.clauses.jsonl       # 92 条：正文 52 / 说明 35 / 附录 4 / 公告 1
│     ├─ GB50300-2013.parse_report.json
│     ├─ GB55032-2022.chapters.json       # 建标库章节 HTML 抽取结果
│     ├─ GB55032-2022.clauses.jsonl       # 69 条：正文 68 / 公告 1
│     ├─ GB55032-2022.parse_report.json
│     └─ tables/
│        ├─ 3.0.9.table.raw.txt           # 从 3.0.9 正文剥离的表格原文
│        └─ 3.0.9.json                    # 已核对（verified=true，8 行）
├─ eval/
│  ├─ cases_v0.json             # 22 条评估集（v0.3）
│  ├─ day1_baseline.md          # S-1 基线报告
│  └─ day2_s2_report.md         # S-2 报告（生成 + 引用三校验）
├─ src/
│  ├─ ingest/                   # parse_gb50300.py / parse_gb55032.py
│  ├─ retrieval/bm25.py         # BM25 + 元数据双路
│  └─ generate/                 # schema.py（引用三校验）/ pipeline.py
├─ tests/
└─ tools/
```

## 怎么跑

```bash
# GB 50300-2013（PDF 有文字层）
pdftotext -enc UTF-8 -layout data/raw/GB50300-2013-shanghai.pdf data/parsed/GB50300-2013.raw.txt
python src/ingest/parse_gb50300.py

# GB 55032-2022（官方 PDF 图片版，先抓建标库章节 HTML）
python tools/fetch_gb55032.py
python src/ingest/parse_gb55032.py

# 测试
python -m unittest discover -s tests -v
```

## 边界（明确不做）

| 不做 | 原因 |
|---|---|
| 地方标准 DBJ / 企业标准 | **平台基准库不收录**（版本不稳定）；**客户可在私有库自行上传**（V2-1 设计，见 gap_analysis §1） |
| 法律意见 / 造价结论 | 无资质，责任不可承担 |
| 图纸识别 / BIM 解析 | 与问答链路无关，工程量巨大 |
| 真实施工组织设计联网抓取 | 涉密与版权 |
| 全文入库（Git） | 规范全文受版权保护，仅本地存放 |

## 设计要点（可对外讲的三句）

1. **条文级原子切块**——引用必须精确到条文号，定长切块做不到
2. **版本与效力在检索前硬过滤**——版本错误、强条废止在答案里看不出来（数字都很合理）
3. **条款优先级由代码裁决，不由模型判断**——模型会给听起来合理的错误结论

## 合规声明

标准全文受版权保护。本仓库仅本地存放原文用于学习与个人项目，不随代码公开分发。
若公开仓库：`data/raw/`、`*.raw.txt`、`*.chapters.json` 应加入 `.gitignore`，只保留条文索引与少量示例。

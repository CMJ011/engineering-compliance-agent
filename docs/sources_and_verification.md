# 来源与文本核验范围

> 当前日期：2026-12-15　｜　标准状态核验日期：2026-12-14
> 语料来源登记与元数据见 [data/raw/SOURCE.md](../data/raw/SOURCE.md)；本文汇总当前来源、效力状态与核验范围。

## 1. 来源总表

| 文档 | 版本 / 实施日 | 性质 / 状态 | 来源渠道 | chunk / 索引 | 核验状态（当前） |
|---|---|---|---|---|---|
| 《建筑工程施工质量验收统一标准》GB 50300-2013 | 2013 / 2014-06-01 实施 | 国家标准；现全部为推荐性条文；原 5.0.8、6.0.6 强制性自 2023-03-01 废止（住建部公告 2022 年第 117 号） | 上海市住房和城乡建设管理委员会公开 PDF（文字层 OCR 产物） | 92 chunk（正文 52 / 说明 35 / 附录 4 / 公告 1）；正文与附录进入索引 | `verification_status=verified`、`official_verified=false`、`verification_scope=official_pdf_ocr_fixed_self_check`；表 3.0.9 已对照 PDF 第 12 页核对 8 行并标 `verified=true` |
| 《建筑与市政工程施工质量控制通用规范》GB 55032-2022 | 2022 / 2023-03-01 实施 | 强制性工程建设规范（全文强制）；公告 2022 年第 117 号 | 官方 PDF 为图片版（无文字层）；正文来自建标库章节 HTML（第三方） | 69 chunk（正文 68 / 公告 1）；正文进入索引 | `verification_status=unverified`、`official_verified=false`、`verification_scope=third_party_html_jianbiaoku`；公告 117 号文本与住建部公告页逐字一致；68 条正文未逐条官方核验（B-1） |
| 《建设工程施工合同（示范文本）》GF-2017-0201 | 2017 / 2017-10-01 起执行；替代 GF-2013-0201 | 示范文本（非强制使用）；`binding_status=template`、`not_automatically_binding=true`；`authority_level=model_contract` | 国家发展改革委官网 Word 97-2003（`.doc`）；市场监管总局合同示范文本库 DOCX（抽样核对用） | 415 chunk（协议书 13 / 通用 286 / 专用 115 / 说明 1）；专用↔通用同编号配对 114 条；专用条款缺第 19 章（原文如此） | 13 条经 SAMR 官方发布版抽样核对一致：`verified`、`official_verified=true`、`verification_scope=samr_official_sample_check`；其余约 402 条 `unverified`、`official_verified=false`、`verification_scope=none`（B-24） |

> 版权与合规：标准/合同全文受版权保护；原文仅本地保存用于学习与个人项目，`data/raw/` 与 `data/parsed/*.raw.txt`、`*.chapters.json` 不随仓库分发（`.gitignore`）；仓库保留条文 JSONL 索引与来源登记。

## 2. 关键效力口径

- **GB 50300-2013**：原第 5.0.8、6.0.6 条曾为强制性条文（公告第 193 号）；自 2023-03-01 起被住建部公告 2022 年第 117 号废止其强制性，现为推荐性条文；相关 chunk 带 `mandatory_history{status=abolished, effective_to=2023-03-01, superseded_by=GB55032-2022}`。公告 193 号 chunk 标 `partially_superseded`。
- **GB 55032-2022**：全部条文必须严格执行（公告 2022 年第 117 号）；所有正文 chunk `authority_level=mandatory_engineering_code`、`binding_status=mandatory`、`status=in_force`。`unverified` 仅是文本质量警告，不排除其作为平台强制底线（`manual_review` 阻断，非现行排除）。
- **GF-2017-0201**：示范文本本身 `status=in_force`，但不自动对项目产生约束力；专用条款为空白模板（`blank_template=true`），不覆盖通用条款；未提供用户合同时不能说“合同未约定”。

## 3. 文本处理与核验范围

### GB 50300-2013

- 来源 PDF 为 OCR 文字层；解析器通过 `TEXT_FIXES` 校正约 16 组中文/英文错字，并处理条号中字母 `O/l` 冒充 `0/1` 的情况；1 条条号损坏通过人工确认表校正。
- 表 3.0.9（最小抽样数量）已从 3.0.9 条文正文剥离，并用 `pdfplumber` 对照 PDF 第 12 页提取的 8 行逐行核对，保存于 [data/parsed/tables/3.0.9.json](../data/parsed/tables/3.0.9.json)，`verified=true`、`status=rebuilt_verified`。
- 附录 B/C/E/F/G 为纯表格，当前未产出条文 chunk；附录 A/D 等已有对应条文 chunk。
- `official_verified=false` 表示未逐条与官方勘误/纸质版完成官方级复核，自检范围与 OCR 校正记录在 chunk 元数据与 `data/raw/SOURCE.md`。

### GB 55032-2022

- 官方 PDF 为图片版（仅水印，无文字层），正文文本来自建标库第三方章节 HTML；解析时已归一化条号，标点保持原样（可能与官方文本存在标点差异）。
- 公告 117 号文本与住建部公告页逐字一致；正文 68 条未逐条官方核验（已知缺口 B-1）；附录表体未纳入 HTML 文本。
- 该文档的 `unverified` 状态仅作质量警告，平台强制底线仍可用；任何场景均不得表述为“GB 55032-2022 全文已官方核验”。

### GF-2017-0201

- 采用发改委官网 `.doc` 为底本，用 `tools/doc_text.py`（olefile piece table）提取，不依赖 Office；空白专用条款与填空方框已清洗。
- 用市场监管总局合同示范文本库 DOCX 对 13 条抽样核对（C5 与 B-25 使用面）全部一致；其余约 402 条未逐条比对（已知缺口 B-24）。
- 当前核验条目：通用 1.5、15.2.1、15.2.2、15.3.1、1.1.1.1、12.2.1、14.1、13.2.1、7.3.2、6.1.2、15.4.1；专用 1.5、15.2。

## 4. 检索语料统计与核验文件

| 项 | 当前值 / 位置 |
|---|---|
| 平台 chunk 总数 | 576（92 + 69 + 415） |
| 进入 BM25 索引 | 538（124 规范 + 414 合同；说明/公告等按既有设计处理，公告在 support corpus 可引用校验） |
| 人工标注 | 5 条 requirement（`data/annotations/requirements_v0.json`）；1 条定性义务（`data/annotations/obligations_v0.json`） |
| 表 3.0.9 核验记录 | [data/parsed/tables/3.0.9.json](../data/parsed/tables/3.0.9.json) |
| 合同抽样核对脚本 | `tools/verify_gf2017_samr.py`（输出核对报告） |
| 来源登记 | [data/raw/SOURCE.md](../data/raw/SOURCE.md) |

未解决的数据缺口清单与影响见 [docs/limitations.md](limitations.md)。

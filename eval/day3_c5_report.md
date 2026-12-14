# S-3 C5 报告：条款冲突裁决（规则代码，未接 LLM）

- 评估集：`eval/c5_cases.json`（vv0.1，10 条）
- 裁决器：`src/adjudicate/rules.py`（依据 GF-2017-0201 通用条款 1.5；纯规则，无 LLM）
- 文件优先级核对（常量 vs 1.5 原文顺序）：True
- 项目侧文件均为**合成（synthetic）**，不冒充示范文本原文

## 汇总

| 指标 | 值 | 结论 |
|---|---|---|
| C5 用例数 | 10 | — |
| expected == actual（status + winner + rule） | **10/10** | PASS |
| pending_v2（规则无法判定，不硬答） | 1 | — |

## 逐条 expected / actual

| id | 场景 | expected 状态 | expected 胜出 | expected 规则 | actual 状态 | actual 胜出 | actual 规则 | 结果 |
|---|---|---|---|---|---|---|---|---|
| C5-01 | 协议书 vs 通用条款：协议书约定质量保证金预留方式 | decided | SYNTH-C5-01#协议#六 | R2-priority-order | decided | SYNTH-C5-01#协议#六 | R2-priority-order | PASS |
| C5-02 | 专用 vs 通用：专用条款约定质量保证金用工程款预留 | decided | SYNTH-C5-02#专用#15.3.1 | R2b-special-over-general | decided | SYNTH-C5-02#专用#15.3.1 | R2b-special-over-general | PASS |
| C5-03 | 底线 vs 约定：专用条款取消主控项目，低于强制规范 | decided | GB55032-2022#4.2.2 | R1-mandatory-floor | decided | GB55032-2022#4.2.2 | R1-mandatory-floor | PASS |
| C5-04 | 合同高于强制规范：专用条款加重检验批合格要求 | decided | SYNTH-C5-04#专用#4.2.2 | R1-contract-stricter | decided | SYNTH-C5-04#专用#4.2.2 | R1-contract-stricter | PASS |
| C5-05 | 合同 vs 推荐性标准：未约定采用 GB 50300 表 3.0.9 时按合同 | decided | SYNTH-C5-05#专用#12.3.1 | R3-rec-nonbinding | decided | SYNTH-C5-05#专用#12.3.1 | R3-rec-nonbinding | PASS |
| C5-06 | 事后补充协议：后签的补充协议变更预付款比例 | decided | SYNTH-C5-06#补充协议#一 | R4-latest-signed | decided | SYNTH-C5-06#补充协议#一 | R4-latest-signed | PASS |
| C5-07 | 专用 1.5 改顺序：当事人另行约定文件优先顺序 | decided | SYNTH-C5-07#专用#1.5 | R2b-special-over-general | decided | SYNTH-C5-07#专用#1.5 | R2b-special-over-general | PASS |
| C5-08 | 中标通知书 vs 专用条款：保证金比例不一致 | decided | SYNTH-C5-08#中标通知书 | R2-priority-order | decided | SYNTH-C5-08#中标通知书 | R2-priority-order | PASS |
| C5-09 | 图纸 vs 已标价工程量清单：混凝土强度等级不一致 | decided | SYNTH-C5-09#图纸#结构-03 | R2-priority-order | decided | SYNTH-C5-09#图纸#结构-03 | R2-priority-order | PASS |
| C5-10 | 规则无法判定：同类型同日签署的两份专用条款补充约定冲突 | pending_v2 | — | R4-tie | pending_v2 | — | R4-tie | PASS |

## Decision Trace（译出依据 + 原文引用）

### C5-01 协议书 vs 通用条款：协议书约定质量保证金预留方式

- 规则：`R2-priority-order` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [skipped] R4-latest-signed：无同类同编号的重复候选
  - [skipped] R2b-special-over-general：非同编号的专用/通用对
  - [applied] R2-priority-order：按 1.5 优先顺序：合同协议书（第 1 位）优先于其余候选
  - [decided] final：winner=SYNTH-C5-01#协议#六
- 胜出依据原文（SYNTH-C5-01#协议#六，synthetic）：协议书六、合同文件构成：双方约定质量保证金采用工程款预留方式，按签约合同价的 3% 预留。

### C5-02 专用 vs 通用：专用条款约定质量保证金用工程款预留

- 规则：`R2b-special-over-general` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [skipped] R4-latest-signed：无同类同编号的重复候选
  - [applied] R2b-special-over-general：同编号 15.3.1：专用合同条款优先于通用合同条款
  - [decided] final：winner=SYNTH-C5-02#专用#15.3.1
- 胜出依据原文（SYNTH-C5-02#专用#15.3.1，synthetic）：专用合同条款 15.3.1：质量保证金采用第（2）种方式，按工程款 3% 预留。

### C5-03 底线 vs 约定：专用条款取消主控项目，低于强制规范

- 规则：`R1-mandatory-floor` → 状态 `decided`
  - [applied] R1-mandatory-floor：合同约定低于强制性工程建设规范底线 → 强制规范胜（不得更松）
  - [decided] final：winner=GB55032-2022#4.2.2
- 胜出依据原文（GB55032-2022#4.2.2）：检验批质量应按主控项目和一般项目验收,并应符合下列规定，1、主控项目和一般项目的确定应符合国家现行强制性工程建设规范和现行相关标准的规定。2，主控项目的质量经抽样检验应全部合格，3 一般项目的质量应符合国家现行相关标准的规定、4 应具有完整的施工操作依据和质量验收记录，

### C5-04 合同高于强制规范：专用条款加重检验批合格要求

- 规则：`R1-contract-stricter` → 状态 `decided`
  - [applied] R1-contract-stricter：合同约定严于强制性工程建设规范 → 合同可更高，合同胜
  - [decided] final：winner=SYNTH-C5-04#专用#4.2.2
- 胜出依据原文（SYNTH-C5-04#专用#4.2.2，synthetic）：专用合同条款补充约定：检验批主控项目抽样检验全部合格，一般项目合格点率不低于 95%（严于现行标准）。

### C5-05 合同 vs 推荐性标准：未约定采用 GB 50300 表 3.0.9 时按合同

- 规则：`R3-rec-nonbinding` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [applied] R3-rec-nonbinding：推荐性条文未被合同约定采用 → 合同优先（非强制）
  - [decided] final：winner=SYNTH-C5-05#专用#12.3.1
- 胜出依据原文（SYNTH-C5-05#专用#12.3.1，synthetic）：专用合同条款 12.3.1：检验批抽样数量按合同附件一执行，不适用 GB 50300-2013 表 3.0.9 的最小抽样数量。

### C5-06 事后补充协议：后签的补充协议变更预付款比例

- 规则：`R4-latest-signed` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [applied] R4-latest-signed：同一类内容的文件以最新签署为准：SYNTH-C5-06#补充协议#一
  - [decided] final：winner=SYNTH-C5-06#补充协议#一
- 胜出依据原文（SYNTH-C5-06#补充协议#一，synthetic）：补充协议（2026-12-01 签署）：将专用合同条款 12.2.1 预付款支付比例调整为 15%。

### C5-07 专用 1.5 改顺序：当事人另行约定文件优先顺序

- 规则：`R2b-special-over-general` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [skipped] R4-latest-signed：无同类同编号的重复候选
  - [applied] R2b-special-over-general：同编号 1.5：专用合同条款优先于通用合同条款
  - [decided] final：winner=SYNTH-C5-07#专用#1.5
- 胜出依据原文（SYNTH-C5-07#专用#1.5，synthetic）：专用合同条款 1.5：双方另行约定合同文件优先顺序为（1）合同协议书（2）补充协议（3）专用合同条款（4）通用合同条款（5）中标通知书（6）投标函及其附录（7）技术标准和要求（8）图纸（9）已标价工程量清单。

### C5-08 中标通知书 vs 专用条款：保证金比例不一致

- 规则：`R2-priority-order` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [skipped] R4-latest-signed：无同类同编号的重复候选
  - [skipped] R2b-special-over-general：非同编号的专用/通用对
  - [applied] R2-priority-order：按 1.5 优先顺序：中标通知书（第 2 位）优先于其余候选
  - [decided] final：winner=SYNTH-C5-08#中标通知书
- 胜出依据原文（SYNTH-C5-08#中标通知书，synthetic）：中标通知书：质量保证金为签约合同价的 3%。

### C5-09 图纸 vs 已标价工程量清单：混凝土强度等级不一致

- 规则：`R2-priority-order` → 状态 `decided`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [skipped] R4-latest-signed：无同类同编号的重复候选
  - [skipped] R2b-special-over-general：非同编号的专用/通用对
  - [applied] R2-priority-order：按 1.5 优先顺序：图纸（第 7 位）优先于其余候选
  - [decided] final：winner=SYNTH-C5-09#图纸#结构-03
- 胜出依据原文（SYNTH-C5-09#图纸#结构-03，synthetic）：结构图 S-03 注明：二层梁混凝土强度等级 C35。

### C5-10 规则无法判定：同类型同日签署的两份专用条款补充约定冲突

- 规则：`R4-tie` → 状态 `pending_v2`
  - [skipped] R1-mandatory-floor：无强制性工程建设规范候选
  - [skipped] R3-rec-nonbinding：无推荐性标准候选
  - [applied] R4-tie：同类型（special_condition）同编号（12.2.1）同日签署，无法判定先后 → pending_v2
  - [pending_v2] final：无胜出方（pending）
- 胜出依据：无（规则无法判定 → pending_v2，交给 V2 的并列展示 / 客户选择）


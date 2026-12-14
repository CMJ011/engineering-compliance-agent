# V3 单 Agent smoke 报告

- 模式：live（use_llm 请求=True；LLM configured=True）
- 模型：deepseek-flash
- 租户：demo-acme
- 记录：`eval/agent_smoke_demo_acme.json`（不含任何密钥）

## 汇总

| id | 类型 | gate | llm_used | answer_llm | model | fallback | 耗时ms | answer字数 | citations | 主/辅 |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | platform_qa_exact | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 56.0 | 152 | 9 | 2/7 |
| A1 | platform_qa | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 52.0 | 140 | 10 | 2/8 |
| A2 | platform_qa | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 52.0 | 233 | 9 | 2/7 |
| A3 | requirement_check | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 27.0 | 100 | 1 | 1/0 |
| A4 | platform_fallback_preserved | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 65.0 | 159 | 8 | 1/7 |
| A5 | platform_fallback_preserved | answer | False | False | deepseek-flash | privacy_blocked_external_llm | 55.0 | 390 | 8 | 2/6 |

## 逐条记录

### P1 · 检验批容量是 100 时，最小抽样数量是多少

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=56.0ms
- citations=9；primary=['Q/ACME-001#4.2', 'CR-DEMO-02#5.0']；supporting=7；schema_errors=[]；check_errors=[]

回答：

> 【按甲方明确要求执行】《企业标准（synthetic）》第 4.2 条：检验批容量 91~150 时，最小抽样数量按企业标准 10 件执行。；《甲方现场指示（synthetic）》第 5.0 条：检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。 其余依据见依据栏。 提醒：相关规范要求更宽

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 9
  }
]
```

### A1 · 检验批质量验收合格应符合哪些规定

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=52.0ms
- citations=10；primary=['CR-DEMO-02#5.0', 'Q/ACME-001#4.2']；supporting=8；schema_errors=[]；check_errors=[]

回答：

> 【按甲方明确要求执行】《甲方现场指示（synthetic）》第 5.0 条：检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。；《企业标准（synthetic）》第 4.2 条：检验批容量 91~150 时，最小抽样数量按企业标准 10 件执行。 其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 10
  }
]
```

### A2 · 单位工程验收合格应符合哪些规定

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=52.0ms
- citations=9；primary=['CR-DEMO-02#5.0', 'GB50300-2013#5.0.4']；supporting=7；schema_errors=[]；check_errors=[]

回答：

> 【按甲方明确要求执行】《甲方现场指示（synthetic）》第 5.0 条：检验批质量按甲方要求验收，主控项目与一般项目验收按甲方意见执行。；《建筑工程施工质量验收统一标准》第 5.0.4 条：单位工程质量验收合格应符合下列规定： 1 所含分部工程的质量均应验收合格；2 质量控制资料应完整；3 所含分部工程中有关安全、节能、环境保护和主要使用功能的检验资料应完整；4 主要使用功能的抽查结果应符合相关专业验收规范的规定；5 观感质量应符合要求。 其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 9
  }
]
```

### A3 · 甲方要求只验收一般项目可以吗

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=27.0ms
- requirement_check.executable=False
- citations=1；primary=['GB55032-2022#4.2.2']；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 不可执行：该要求低于强制规范底线，不能作为合规结论依据。 该要求缺少强制规范必需的组件（主控项目），低于强制规范底线，不可采用；在已提供合同文件中未找到该事项的对应条款；属额外项目要求，建议书面确认。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 1
  }
]
```

### A4 · 哪些文件必须归档？哪些不用归？

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=65.0ms
- citations=8；primary=['GB55032-2022#4.1.5']；supporting=7；schema_errors=[]；check_errors=[]

回答：

> 《建筑与市政工程施工质量控制通用规范》第 4.1.5 条：工程资料归档应符合下列规定 1 勘察 设计,施工.监理等单位应将本单位形成的工程文件立卷后向建设单位移交 2，工程竣工验收备案前,建设单位应根据工程类别和当地城建档案管理机构的要求 将全部工程文件收集齐全。整理立卷,向城建档案管理机构移交、 其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 8
  }
]
```

### A5 · 合同、招投标、图纸会审、设计变更、洽商记录归到哪里？

- gate=answer；llm_used=False；answer_llm_used=False；model=deepseek-flash；roles=[]；fallback=privacy_blocked_external_llm；耗时=55.0ms
- citations=8；primary=['GF-2017-0201#通用#1.6.1', 'GF-2017-0201#通用#10.2']；supporting=6；schema_errors=[]；check_errors=[]

回答：

> 《建设工程施工合同（示范文本）》第 1.6.1 条：发包人应按照专用合同条款约定的期限、数量和内容向承包人免费提供图纸，并组织承包人、监理人和设计人进行图纸会审和设计交底。发包人至迟不得晚于第7.3.2项〔开工通知〕载明的开工日期前14天向承包人提供图纸。 因发包人未按合同约定提供图纸导致承包人费用增加和（或）工期延误的，按照第7.5.1项〔因发包人原因导致工期延误〕约定办理。；《建设工程施工合同（示范文本）》第 10.2 条：发包人和监理人均可以提出变更。变更指示均通过监理人发出，监理人发出变更指示前应征得发包人同意。承包人收到经发包人签认的变更指示后，方可实施变更。未经许可，承包人不得擅自对工程的任何部分进行变更。 涉及设计变更的，应由设计人提供变更后的图纸和说明。如变更超过原设计标准或批准的建设规模时，发包人应及时办理规划、设计变更等审批手续。 其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "skipped",
    "llm": false,
    "reason": "privacy_blocked_external_llm",
    "action": "pipeline_fallback"
  },
  {
    "step": "tool",
    "tool": "pipeline_fallback",
    "mode": "deterministic",
    "ok": true,
    "gate": "answer",
    "citations": 8
  }
]
```


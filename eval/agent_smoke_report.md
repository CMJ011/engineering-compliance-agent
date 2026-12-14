# V3 单 Agent smoke 报告

- 模式：live（use_llm 请求=True；LLM configured=True）
- 模型：deepseek-flash
- 租户：platform
- 记录：`eval/agent_smoke_results.json`（不含任何密钥）

## 汇总

| id | 类型 | gate | llm_used | answer_llm | model | fallback | 耗时ms | answer字数 | citations | 主/辅 |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | platform_qa | answer | True | True | deepseek-flash | - | 1757.0 | 145 | 8 | 2/6 |
| A2 | platform_qa | answer | True | True | deepseek-flash | - | 2297.6 | 152 | 8 | 2/6 |
| A3 | requirement_check | answer | True | True | deepseek-flash | - | 1986.2 | 114 | 1 | 1/0 |
| A4 | platform_fallback_preserved | fallback | True | False | deepseek-flash | tool_gate_fallback | 2739.0 | 21 | 0 | 0/0 |
| A5 | platform_fallback_preserved | fallback | True | False | deepseek-flash | tool_gate_fallback | 1185.5 | 21 | 0 | 0/0 |

## 逐条记录

### A1 · 检验批质量验收合格应符合哪些规定

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1757.0ms
- citations=8；primary=['GB50300-2013#5.0.1', 'GB50300-2013#5.0.2']；supporting=6；schema_errors=[]；check_errors=[]

回答：

> 检验批质量验收合格应符合《建筑工程施工质量验收统一标准》第 5.0.1 条的规定：1 主控项目的质量经抽样检验均应合格；2 一般项目的质量经抽样检验合格，当采用计数抽样时，合格点率应符合有关专业验收规范的规定，且不得存在严重缺陷；3 具有完整的施工操作依据、质量验收记录。其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "llm",
    "llm": true,
    "ok": true,
    "intent": "qa",
    "action": "search_knowledge",
    "sub_queries": [
      "检验批质量验收合格应符合哪些规定"
    ],
    "requirement_fields": null,
    "reason": "属于普通规范条文问答，询问检验批质量验收合格的规定，无甲方面要求判定或冲突选择结构，也不缺失必要信息。",
    "latency_ms": 930.6
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "检验批质量验收合格应符合哪些规定"
    },
    "gate": "answer",
    "citations": 8,
    "primary_citations": [
      "GB50300-2013#5.0.1",
      "GB50300-2013#5.0.2"
    ],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 2.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 824.4
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 824.4
  }
]
```

### A2 · 单位工程验收合格应符合哪些规定

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=2297.6ms
- citations=8；primary=['GB50300-2013#5.0.4', 'GB55032-2022#4.2.6']；supporting=6；schema_errors=[]；check_errors=[]

回答：

> 单位工程质量验收合格应符合下列规定：所含分部工程质量均验收合格；质量控制资料完整；有关安全、节能、环境保护和主要使用功能检验资料完整；主要使用功能抽查结果符合规定；观感质量符合要求。见《建筑工程施工质量验收统一标准》第5.0.4条、《建筑与市政工程施工质量控制通用规范》第4.2.6条。其余依据见依据栏。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "llm",
    "llm": true,
    "ok": true,
    "intent": "qa",
    "action": "search_knowledge",
    "sub_queries": [
      "单位工程验收合格应符合哪些规定"
    ],
    "requirement_fields": null,
    "reason": "属于普通规范条文问答，询问验收合格应满足的规定，无甲方要求判定或条款冲突结构，单一问句无需拆分。",
    "latency_ms": 882.5
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "单位工程验收合格应符合哪些规定"
    },
    "gate": "answer",
    "citations": 8,
    "primary_citations": [
      "GB50300-2013#5.0.4",
      "GB55032-2022#4.2.6"
    ],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 2.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 1412.1
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 1412.1
  }
]
```

### A3 · 甲方要求只验收一般项目可以吗

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1986.2ms
- requirement_check.executable=False
- citations=1；primary=['GB55032-2022#4.2.2']；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 不可以。该要求低于强制规范底线，不可采用。《建筑与市政工程施工质量控制通用规范》第4.2.2条规定，检验批质量应按主控项目和一般项目验收，仅验收一般项目缺少强制规范必需的主控项目。未提供合同，此要求属额外项目要求，建议书面确认。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "llm",
    "llm": true,
    "ok": true,
    "intent": "requirement_check",
    "action": "check_requirement",
    "sub_queries": [
      "甲方要求只验收一般项目、不验收主控项目，是否可以执行"
    ],
    "requirement_fields": {
      "requirement_key": "inspection_batch_acceptance",
      "components": {
        "included": [
          "一般项目"
        ],
        "excluded": [
          "主控项目"
        ]
      }
    },
    "reason": "问题属于甲方/项目要求能否执行的要求判定，且涉及检验批验收范围（仅一般项目、排除主控项目），交由 check_requirement 规则判定",
    "latency_ms": 1213.4
  },
  {
    "step": "tool",
    "tool": "check_requirement",
    "ok": true,
    "args": {
      "query": "甲方要求只验收一般项目、不验收主控项目，是否可以执行"
    },
    "gate": "answer",
    "citations": 1,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": false,
    "latency_ms": 21.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 751.8
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 751.8
  }
]
```

### A4 · 哪些文件必须归档？哪些不用归？

- gate=fallback；llm_used=True；answer_llm_used=False；model=deepseek-flash；roles=['planner']；fallback=tool_gate_fallback；耗时=2739.0ms
- citations=0；primary=[]；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 未在知识库中检索到足够依据，无法给出结论。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "llm",
    "llm": true,
    "ok": true,
    "intent": "qa",
    "action": "search_knowledge",
    "sub_queries": [
      "哪些文件必须归档？",
      "哪些文件不用归档？"
    ],
    "requirement_fields": null,
    "reason": "普通规范条文问答，询问归档范围（应归档与不需归档的文件），无要求判定或冲突选择结构，走知识检索。",
    "latency_ms": 2737.0
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "哪些文件必须归档？"
    },
    "gate": "fallback",
    "citations": 0,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 0.0
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "哪些文件不用归档？"
    },
    "gate": "fallback",
    "citations": 0,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 1.0
  },
  {
    "step": "synthesizer",
    "skipped": true,
    "reason": "tool_gate_fallback"
  }
]
```

### A5 · 合同、招投标、图纸会审、设计变更、洽商记录归到哪里？

- gate=fallback；llm_used=True；answer_llm_used=False；model=deepseek-flash；roles=['planner']；fallback=tool_gate_fallback；耗时=1185.5ms
- citations=0；primary=[]；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 未在知识库中检索到足够依据，无法给出结论。

tool_trace：

```json
[
  {
    "step": "plan",
    "mode": "llm",
    "llm": true,
    "ok": true,
    "intent": "qa",
    "action": "search_knowledge",
    "sub_queries": [
      "合同、招投标、图纸会审、设计变更、洽商记录归到哪里？"
    ],
    "requirement_fields": null,
    "reason": "这是询问工程资料归档归属的普通规范问答，没有甲方或项目要求的可执行性判定，也不涉及多条款冲突。",
    "latency_ms": 1184.5
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "合同、招投标、图纸会审、设计变更、洽商记录归到哪里？"
    },
    "gate": "fallback",
    "citations": 0,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 1.0
  },
  {
    "step": "synthesizer",
    "skipped": true,
    "reason": "tool_gate_fallback"
  }
]
```


# V3 单 Agent smoke 报告

- 模式：live（use_llm 请求=True；LLM configured=True）
- 模型：deepseek-flash
- 租户：platform
- 记录：`F:/engineering-compliance-agent/eval/agent_smoke_results.json`（不含任何密钥）

## 汇总

| id | 类型 | gate | llm_used | answer_llm | model | fallback | 耗时ms | answer字数 | citations | 主/辅 |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | platform_qa_exact | answer | True | True | deepseek-flash | - | 1500.5 | 113 | 1 | 1/0 |
| A1 | platform_qa | answer | True | True | deepseek-flash | - | 1746.4 | 166 | 8 | 2/6 |
| A2 | platform_qa | answer | True | True | deepseek-flash | - | 1099.6 | 178 | 8 | 2/6 |
| A3 | requirement_check | answer | True | True | deepseek-flash | - | 1936.8 | 158 | 1 | 1/0 |
| A4 | platform_fallback_preserved | fallback | True | False | deepseek-flash | tool_gate_fallback | 1295.6 | 21 | 0 | 0/0 |
| A5 | platform_fallback_preserved | fallback | True | False | deepseek-flash | tool_gate_fallback | 955.4 | 21 | 0 | 0/0 |

## 逐条记录

### P1 · 检验批容量是 100 时，最小抽样数量是多少

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1500.5ms
- citations=1；primary=['GB50300-2013#3.0.9']；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 检验批容量为 100 时，最小抽样数量为 8。依据《建筑工程施工质量验收统一标准》第 3.0.9 条，当采用计数抽样时，最小抽样数量应符合表 3.0.9 的要求；容量 100 落在 91~150 区间，对应最小抽样数量为 8。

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
      "检验批容量是 100 时，最小抽样数量是多少"
    ],
    "requirement_fields": null,
    "reason": "这是询问规范中最小抽样数量的条文问答，属于普通规范问答，不涉及甲方要求能否执行，也不涉及多条款冲突。",
    "latency_ms": 876.3
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "检验批容量是 100 时，最小抽样数量是多少"
    },
    "gate": "answer",
    "citations": 1,
    "primary_citations": [
      "GB50300-2013#3.0.9"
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
    "latency_ms": 622.3
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 622.3
  }
]
```

### A1 · 检验批质量验收合格应符合哪些规定

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1746.4ms
- citations=8；primary=['GB50300-2013#5.0.1', 'GB50300-2013#5.0.2']；supporting=6；schema_errors=[]；check_errors=[]

回答：

> 检验批质量验收合格应符合《建筑工程施工质量验收统一标准》第 5.0.1 条的规定：1 主控项目的质量经抽样检验均应合格；2 一般项目的质量经抽样检验合格，采用计数抽样时合格点率应符合有关专业验收规范的规定且不得存在严重缺陷，正常检验一次、二次抽样可按本标准附录 D 判定；3 具有完整的施工操作依据、质量验收记录。其余依据见依据栏。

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
    "reason": "属于普通规范条文问答，询问检验批质量验收合格的规定，无甲方要求或冲突判断结构，直接检索规范知识。",
    "latency_ms": 748.0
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
    "latency_ms": 3.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 995.4
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 995.4
  }
]
```

### A2 · 单位工程验收合格应符合哪些规定

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1099.6ms
- citations=8；primary=['GB50300-2013#5.0.4', 'GB55032-2022#4.2.6']；supporting=6；schema_errors=[]；check_errors=[]

回答：

> 单位工程质量验收合格应符合《建筑工程施工质量验收统一标准》第5.0.4条的规定：所含分部工程的质量均应验收合格；质量控制资料应完整；所含分部工程中有关安全、节能、环境保护和主要使用功能的检验资料应完整；主要使用功能的抽查结果应符合相关专业验收规范的规定；观感质量应符合要求。同时可参见《建筑与市政工程施工质量控制通用规范》第4.2.6条。其余依据见依据栏。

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
    "reason": "这是普通规范条文问答，询问单位工程验收合格的规定，不涉及甲方要求可执行性判定或多条款冲突选择。",
    "latency_ms": 550.1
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
    "latency_ms": 1.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 548.5
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 548.5
  }
]
```

### A3 · 甲方要求只验收一般项目可以吗

- gate=answer；llm_used=True；answer_llm_used=True；model=deepseek-flash；roles=['planner', 'synthesizer']；fallback=None；耗时=1936.8ms
- requirement_check.executable=False
- citations=1；primary=['GB55032-2022#4.2.2']；supporting=0；schema_errors=[]；check_errors=[]

回答：

> 不可以。该要求缺少强制规范必需的主控项目，低于强制规范底线，不可采用；规则判定为不可执行。依据《建筑与市政工程施工质量控制通用规范》GB55032-2022 第 4.2.2 条，检验批质量应按主控项目和一般项目验收，主控项目质量经抽样检验应全部合格。另因未提供合同，无法确认合同约定，此属额外项目要求，建议书面确认。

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
      "甲方要求只验收一般项目可以吗"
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
    "reason": "用户询问甲方提出的“只验收一般项目”要求能否执行，属于要求可执行性判定，需抽取验收组件范围交由规则判定",
    "latency_ms": 1147.0
  },
  {
    "step": "tool",
    "tool": "check_requirement",
    "ok": true,
    "args": {
      "query": "甲方要求只验收一般项目可以吗"
    },
    "gate": "answer",
    "citations": 1,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": false,
    "latency_ms": 19.0
  },
  {
    "step": "verify",
    "attempt": 1,
    "ok": true,
    "errors": [],
    "latency_ms": 769.8
  },
  {
    "step": "synthesizer",
    "llm": true,
    "ok": true,
    "attempt": 1,
    "latency_ms": 769.8
  }
]
```

### A4 · 哪些文件必须归档？哪些不用归？

- gate=fallback；llm_used=True；answer_llm_used=False；model=deepseek-flash；roles=['planner']；fallback=tool_gate_fallback；耗时=1295.6ms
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
      "工程文件归档范围中，哪些文件必须归档、哪些不需归档？"
    ],
    "requirement_fields": null,
    "reason": "用户询问归档范围中必须归档与无需归档的文件，属于普通规范条文问答，不含甲方要求判定或冲突并列结构。",
    "latency_ms": 1294.6
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "工程文件归档范围中，哪些文件必须归档、哪些不需归档？"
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

- gate=fallback；llm_used=True；answer_llm_used=False；model=deepseek-flash；roles=['planner']；fallback=tool_gate_fallback；耗时=955.4ms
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
      "合同、招投标、图纸会审、设计变更、洽商记录归入哪类工程资料归档？"
    ],
    "requirement_fields": null,
    "reason": "询问工程资料归档分类，属普通规范条文问答，单一问句无需拆分，不涉及要求可执行性判定或条款冲突并列。",
    "latency_ms": 952.4
  },
  {
    "step": "tool",
    "tool": "search_knowledge",
    "ok": true,
    "args": {
      "query": "合同、招投标、图纸会审、设计变更、洽商记录归入哪类工程资料归档？"
    },
    "gate": "fallback",
    "citations": 0,
    "primary_citations": [],
    "conflict": false,
    "requirement_executable": null,
    "latency_ms": 2.0
  },
  {
    "step": "synthesizer",
    "skipped": true,
    "reason": "tool_gate_fallback"
  }
]
```


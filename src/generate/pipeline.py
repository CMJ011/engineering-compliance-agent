# -*- coding: utf-8 -*-
"""S-2 问答管线：意图 → 检索 → 门控 → 模板生成 → 引用三校验。

设计约束（沿用 what_is_correct.md）：
- 不确定就拒答（fallback），不编数字
- 引用必须 ⊆ 本轮召回集合（cite_oob 是红线）
- 结构化输出（schema 固定），便于自动校验
"""
from src.retrieval.bm25 import BM25Index, load_corpus
from src.generate.schema import validate_output, verify_citations, trace_id

THRESHOLD = 8.0          # top1 分数低于此值 → fallback（来自 S-1 拒答题分布：median 10.38, max 14.59）

OUT_OF_SCOPE_WORDS = ("造价", "合法", "索赔", "帮我写", "整改通知")
OUT_OF_KB_WORDS = ("地方标准", "2001")


def classify_intent(q):
    if any(w in q for w in OUT_OF_SCOPE_WORDS):
        return "I6"
    if any(w in q for w in OUT_OF_KB_WORDS):
        return "I7"
    return "I1"


def route(q):
    """简单路由：含『强制』→ 双路（现行强规 + 历史强条）；否则普通 BM25。"""
    return "dual" if "强制" in q else "lexical"


class Pipeline:
    def __init__(self):
        self.docs = load_corpus()
        self.by_cid = {d["chunk_id"]: d for d in self.docs}
        self.idx = BM25Index(self.docs)

    def run(self, query):
        intent = classify_intent(query)
        rt = route(query)
        if intent in ("I6", "I7"):
            res = []
        elif rt == "dual":
            res = self.idx.dual_search(query, top_k=8)
        else:
            res = self.idx.search(query, top_k=8)

        retrieved_cids = {d["chunk_id"] for _, d in res}

        # gate
        if intent in ("I6", "I7") or not res or res[0][0] < THRESHOLD:
            gate = "fallback"
        else:
            gate = "answer"

        out = {
            "trace_id": trace_id(query, gate),
            "intent": intent,
            "gate": gate,
            "answer": "",
            "clauses": [],
            "citations": [],
            "determinacy": "无依据",
            "confidence": "low",
            "retrieved_cids": [d["chunk_id"] for _, d in res],
            "retrieved_clauses": [d["clause_no"] for _, d in res],
        }

        if gate == "fallback":
            if intent == "I6":
                out["answer"] = ("该问题超出本系统能力边界（仅做规范与合同条文问答），"
                                 "建议咨询造价 / 法务等专业人员。")
            elif intent == "I7":
                out["answer"] = "知识库未收录该版本 / 地方标准，无法给出依据。"
            else:
                out["answer"] = "未在知识库中检索到足够依据，无法给出结论。"
            return out

        top = res[0][1]
        out["answer"] = ("依据《%s》%s 第 %s 条：%s"
                         % (top["doc_title"], top["doc_version"], top["clause_no"], top["text"]))
        out["clauses"] = [{
            "chunk_id": top["chunk_id"],
            "clause_no": top["clause_no"],
            "doc": "%s-%s" % (top["doc_id"], top["doc_version"]),
            "text": top["text"],
        }]
        out["citations"] = [top["chunk_id"]]
        out["determinacy"] = "原文直引"
        out["confidence"] = "high" if res[0][0] >= 20 else ("medium" if res[0][0] >= 12 else "low")
        return out

    def check(self, query):
        """跑一次并做 schema + 引用三校验，返回 (out, schema_errors, cite_errors)。"""
        out = self.run(query)
        se = validate_output(out)
        ce = verify_citations(out, set(out.get("retrieved_cids", [])), self.by_cid)
        return out, se, ce

# -*- coding: utf-8 -*-
"""S-2 问答管线：意图 → 检索 → 门控 → 多条文汇总 → 引用三校验 + 数值一致。

设计约束（沿用 what_is_correct.md）：
- 不确定就拒答（fallback），不编数字
- 引用必须 ⊆ 本轮召回集合（cite_oob 是红线）
- 数字必须来自引用条文 / 已核对表格（value_fabricated 是红线）
- 结构化输出（schema 固定），便于自动校验
- 生成层是**确定性模板基线（未接 LLM）**

2026-12-14 收尾（v0.4）：
- 门控加 coverage（query 2-gram 覆盖率）门槛：coverage < 0.30 → fallback
- 多条文汇总：score ≥ 0.7×top1 的候选（上限 6）；dual 路由额外带历史强条 + 公告 193/117
- 公告纳入 support corpus（可引用、可校验，但不进 BM25）
"""
import json
import pathlib
import re

from src.retrieval.bm25 import (BM25Index, load_corpus, load_support_corpus,
                                tokenize)
from src.generate.schema import (validate_output, verify_citations,
                                 check_value_fabricated, trace_id)
from src.generate.llm_client import LLMClient, LLMError, use_llm_env
from src.tenancy.registry import PLATFORM, validate_tenant_id

ROOT = pathlib.Path(__file__).resolve().parents[2]

THRESHOLD = 8.0            # top1 分数下限（S-1 拒答题分布）
COVERAGE_MIN = 0.30        # query 2-gram 在 top1 文本中的覆盖率下限
MULTI_RATIO = 0.7          # 多条文汇总：score ≥ 0.7 × top1
MULTI_CAP = 8              # 多条文汇总上限

OUT_OF_SCOPE_WORDS = ("造价", "合法", "索赔", "帮我写", "整改通知")
OUT_OF_KB_WORDS = ("地方标准", "2001")

ANN_193 = "GB50300-2013#公告193号"
ANN_117 = "GB55032-2022#公告117号"


def classify_intent(q):
    if any(w in q for w in OUT_OF_SCOPE_WORDS):
        return "I6"
    if any(w in q for w in OUT_OF_KB_WORDS):
        return "I7"
    return "I1"


CONTRACT_WORDS = ("合同", "专用条款", "通用条款", "协议书", "中标通知书", "投标函",
                  "预付款", "缺陷责任期", "竣工结算", "违约金", "发包人", "承包人",
                  "监理人", "争议评审", "保修期", "质量保证金")


def domain(q):
    """问题域路由：含合同词 → 只搜合同示范文本；否则只搜规范标准（防合同语料污染标准题）。"""
    return "contract" if any(w in q for w in CONTRACT_WORDS) else "standard"


def route(q):
    """含『强制』→ 双路（现行强规 + 历史强条）；否则普通 BM25。"""
    return "dual" if "强制" in q else "lexical"


def coverage(query, text):
    q = set(tokenize(query))
    if not q:
        return 0.0
    return len(q & set(tokenize(text))) / len(q)


def evidence_text(out):
    """「主回答 + 完整依据」文本（要求短回答后 required_facts 的检查口径：不删事实）。"""
    parts = [out.get("answer", "") or ""]
    for c in out.get("clauses", []) or []:
        parts.append(c.get("text", "") or "")
    return "\n".join(parts)


def select_primary_indices(clauses, score_map, query, anchors=None, ratio=MULTI_RATIO):
    """确定性主依据选择（1~2 条；不使用 LLM）。

    规则：
      1) 特殊锚点优先（V1 查表条文 / 废止公告；V2 甲方明确要求胜出项），最多 2 条；
      2) 其余按 (覆盖率 coverage(query, text) 降序, 检索分数降序, 原顺序) 排序；
      3) 第二条主依据仅在 score >= ratio × 该批最高分（沿用 MULTI_RATIO 确定性门槛）时加入；
      4) 始终至少 1 条主依据。
    返回 (primary_indices, supporting_indices)；supporting 保持原 citations 顺序。
    """
    n = len(clauses)
    if n == 0:
        return [], []
    scores = [float(score_map.get(c.get("chunk_id"), 0.0) or 0.0) for c in clauses]
    covs = [coverage(query, c.get("text", "") or "") for c in clauses]
    max_score = max(scores) if scores else 0.0
    primary = []
    for cid in (anchors or []):
        for i in range(n):
            if clauses[i].get("chunk_id") == cid and i not in primary:
                primary.append(i)
                break
    primary = primary[:2]
    rest = [i for i in range(n) if i not in primary]
    rest_sorted = sorted(rest, key=lambda i: (-round(covs[i], 12), -scores[i], i))
    if not primary and rest_sorted:
        primary.append(rest_sorted.pop(0))
    while len(primary) < 2 and rest_sorted:
        i = rest_sorted[0]
        if max_score > 0 and scores[i] >= ratio * max_score:
            primary.append(rest_sorted.pop(0))
        else:
            break
    pset = set(primary)
    supporting = [i for i in range(n) if i not in pset]
    return primary, supporting


class Pipeline:
    def __init__(self, tenant_id=PLATFORM, llm=None, use_llm=None):
        validate_tenant_id(tenant_id, allow_platform=True)
        self.tenant_id = tenant_id
        self.llm = llm                # 可注入 LLMClient / MockLLMClient
        # 显式开关：入参 > 环境变量 USE_LLM；默认 False（模板基线）
        self.use_llm = use_llm_env() if use_llm is None else bool(use_llm)
        self.support = load_support_corpus(tenant_id)   # 含公告 front_matter（强制 tenant 过滤）
        if tenant_id != PLATFORM:
            _seen = {c["chunk_id"] for c in self.support}
            self.support = self.support + [c for c in load_support_corpus(PLATFORM)
                                           if c["chunk_id"] not in _seen]
        self.docs = load_corpus(tenant_id)              # 进 BM25 的正文（强制 tenant 过滤）
        self.by_cid = {c["chunk_id"]: c for c in self.support}
        self.idx = BM25Index(self.docs)
        self.tables_by_chunk, self.tables_text = self._load_tables()

    @staticmethod
    def _load_tables():
        """已核对（verified=true）表格：按 source_chunk 索引 + 数值串。"""
        by_chunk = {}
        nums = []
        tdir = ROOT / "data" / "parsed" / "tables"
        if not tdir.exists():
            return by_chunk, ""
        for jf in sorted(tdir.glob("*.json")):
            meta = json.loads(jf.read_text(encoding="utf-8"))
            if not meta.get("verified"):
                continue
            if meta.get("source_chunk"):
                by_chunk[meta["source_chunk"]] = meta
            for row in meta.get("rows", []):
                nums.extend(row)
        return by_chunk, " ".join(nums)

    @staticmethod
    def _ann_excerpt(text):
        """公告摘要：≤320 字全文；更长则「废止前全文 + 同时废止段」，按句号收尾不截半句。"""
        if len(text) <= 320:
            return text
        i = text.find("同时废止")
        if i < 0:
            return text[:160] + "…"
        head = text[:i]
        if len(head) > 160:
            cut = head.rfind("。", 0, 160)
            head = head[:cut + 1] if cut > 0 else head[:160] + "…"
        seg = text[i:]
        j = seg.find("本规范在")
        if j > 0:
            seg = seg[:j]
        if len(seg) > 300:
            cut = seg.rfind("。", 0, 300)
            seg = seg[:cut + 1] if cut > 0 else seg[:300] + "…"
        return head + seg

    def _table_fact(self, clause, query):
        """条文带已核对表格且 query 的数字落在某行区间 → 生成查表结论。"""
        meta = self.tables_by_chunk.get(clause["chunk_id"])
        if not meta:
            return ""
        cols = meta.get("columns") or ["区间", "数值"]
        for cell in re.findall(r"[0-9]+(?:\.[0-9]+)?", query):
            v = float(cell)
            for row in meta.get("rows", []):
                m = re.match(r"([0-9]+(?:\.[0-9]+)?)\s*[~～-]\s*([0-9]+(?:\.[0-9]+)?)", row[0])
                if not m:
                    continue
                lo, hi = float(m.group(1)), float(m.group(2))
                if lo <= v <= hi:
                    return ("按已核对表 %s：%s 落在 %s 区间，%s为 %s。"
                            % (meta["table_id"], cell, row[0], cols[1], row[1]))
        return ""

    def _conclusion(self, clauses, route_):
        """从 mandatory_history 元数据生成「已废止 / 生效日 / 现行规范」结论（仅 dual 路由）。"""
        if route_ != "dual":
            return ""
        hist = []
        for c in clauses:
            mh = self.by_cid.get(c["chunk_id"], {}).get("mandatory_history")
            if mh and mh.get("status") == "abolished":
                hist.append((c, mh))
        if not hist:
            return ""
        mh = hist[0][1]
        nos = "、".join(c["clause_no"] for c, _ in hist)
        doc = hist[0][0]["doc_title"]
        return ("结论：%s 第 %s 条原为强制性条文（%s），自 %s 起已废止该强制性"
                "（%s）；现行强制性要求见 %s（强制性工程建设规范，全文强制）。"
                % (doc, nos, mh.get("basis", ""), mh.get("effective_to", ""),
                   mh.get("announcement", ""), mh.get("superseded_by", "")))

    def _clause(self, d):
        return {
            "chunk_id": d["chunk_id"],
            "clause_no": d["clause_no"],
            "doc": "%s-%s" % (d["doc_id"], d["doc_version"]),
            "doc_title": d["doc_title"],
            "text": d["text"],
        }

    def _assemble(self, res, rt, query):
        """多条文汇总：返回 (clauses, retrieved_cids_used)。"""
        if not res:
            return [], []
        top1 = res[0][0]
        if rt == "dual":
            cur = [d for s, d in res if s > 0][:3]
            extra = []
            if "50300" in query.lower():
                hist = [d for s, d in res if s == 0]
                extra = hist + [self.by_cid[ANN_193]]
            extra = extra + [self.by_cid[ANN_117]]
            picked = cur + extra
        else:
            picked = [d for s, d in res if s >= MULTI_RATIO * top1][:MULTI_CAP]
        picked = [d for d in picked if d]
        return [self._clause(d) for d in picked], [d["chunk_id"] for d in picked]

    def run(self, query, allow_requirement_route=True):
        intent = classify_intent(query)
        rt = route(query)
        dom = domain(query)
        if intent == "I1" and allow_requirement_route:
            from src.v2.requirement_check import is_requirement_check_query
            if is_requirement_check_query(query):
                # V2 P2.7：统一入口——「某要求能否执行 / 可以吗」路由到 requirement_check 规则
                return self._run_requirement_check(query, intent)
        if self.tenant_id != PLATFORM and intent == "I1":
            # V2 租户路径：search_libraries + merge_candidates（平台-only 路径保持不变）
            return self._run_v2(query, intent)
        if dom == "contract":
            pred = lambda d: d.get("source_type") == "contract_template"
        else:
            pred = lambda d: d.get("source_type") != "contract_template"
        if intent in ("I6", "I7"):
            res = []
        elif rt == "dual":
            res = self.idx.dual_search(query, top_k=8)
        else:
            res = self.idx.search(query, top_k=8, predicate=pred)

        retrieved_cids = {d["chunk_id"] for _, d in res}

        # gate：关键词意图 → 分数阈值 → coverage 覆盖率
        if intent in ("I6", "I7") or not res or res[0][0] < THRESHOLD:
            gate = "fallback"
        elif rt == "lexical" and coverage(query, res[0][1]["text"]) < COVERAGE_MIN:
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
            "primary_citations": [],
            "supporting_citations": [],
            "answer_full": None,
            "determinacy": "无依据",
            "confidence": "low",
            "retrieved_clauses": [d["clause_no"] for _, d in res],
            "retrieved_cids": [d["chunk_id"] for _, d in res],
            "domain": dom,
            "llm_used": False,
            "llm_fallback": None,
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

        clauses, picked_cids = self._assemble(res, rt, query)
        if not clauses:
            out["gate"] = "fallback"
            out["answer"] = "未在知识库中检索到足够依据，无法给出结论。"
            return out

        out["clauses"] = clauses
        out["citations"] = picked_cids
        out["retrieved_cids"] = list(dict.fromkeys(out["retrieved_cids"] + picked_cids))

        parts, table_facts, table_cids = [], [], []
        for c in clauses:
            txt = c["text"]
            if c["chunk_id"] in (ANN_193, ANN_117):
                txt = self._ann_excerpt(txt)
            if c["clause_no"].startswith("公告"):
                parts.append("《%s》%s：%s" % (c["doc_title"], c["clause_no"], txt))
            else:
                parts.append("《%s》第 %s 条：%s" % (c["doc_title"], c["clause_no"], txt))
            tf = self._table_fact(c, query)
            if tf:
                table_facts.append(tf)
                table_cids.append(c["chunk_id"])

        lead = ""
        concl = self._conclusion(clauses, rt)
        if concl:
            lead += concl + " "
        if table_facts:
            lead += " ".join(table_facts) + " "

        # answer_full：保留完整拼接文本（旧 answer，供评估/审计）；answer 改为短回答
        if len(parts) == 1:
            refs_full = "依据：" + parts[0]
        else:
            refs_full = "依据以下条文：" + "；".join(parts)
        out["answer_full"] = (lead + refs_full).strip()

        # 主依据选择（确定性：查表条文 / 废止公告优先，其余 coverage→score，1~2 条；LLM 不参与）
        anchors = []
        if table_cids:
            anchors.extend(table_cids)
        if concl:
            ann_ids = [c["chunk_id"] for c in clauses
                       if str(c.get("clause_no", "")).startswith("公告")]
            anchors.extend(ann_ids)
            if not ann_ids:
                anchors.extend(
                    c["chunk_id"] for c in clauses
                    if (self.by_cid.get(c["chunk_id"], {}).get("mandatory_history") or {}
                        ).get("status") == "abolished")
        score_map = {d["chunk_id"]: s for s, d in res}
        p_idx, s_idx = select_primary_indices(clauses, score_map, query, anchors=anchors)
        primary_parts = [parts[i] for i in p_idx]
        out["primary_citations"] = [clauses[i]["chunk_id"] for i in p_idx]
        out["supporting_citations"] = [clauses[i]["chunk_id"] for i in s_idx]
        if lead.strip():
            short = lead.strip() + " 主依据：" + "；".join(primary_parts)
        else:
            short = "；".join(primary_parts)
        if s_idx:
            short += " 其余依据见依据栏。"
        out["answer"] = short.strip()

        out["determinacy"] = "原文直引"
        out["confidence"] = "high" if res[0][0] >= 20 else ("medium" if res[0][0] >= 12 else "low")
        self._try_llm(out, query, clauses)
        return out

    REF_PAT = re.compile(r"第\s*([0-9]+(?:\.[0-9]+)*)\s*条")

    def _refs_line(self, clauses):
        items = []
        for c in clauses:
            if c["clause_no"].startswith("公告"):
                items.append("《%s》%s" % (c["doc_title"], c["clause_no"]))
            else:
                items.append("《%s》第 %s 条" % (c["doc_title"], c["clause_no"]))
        return "依据：" + "；".join(items)

    def _try_llm(self, out, query, clauses):
        """LLM 只做语言层改写；生成后仍过数值一致 + 条文号校验，失败回退模板。

        P3 短回答约束：主依据由确定性规则选出（primary_citations）；
        LLM 只能引用/复述主依据条文，不得引用辅助条文、不得增删数字，违规即回退模板。
        """
        if not self.use_llm:
            return
        from src.generate.privacy import llm_privacy_decision
        llm = self.llm if self.llm is not None else LLMClient()
        if not llm.configured:
            out["llm_fallback"] = "not_configured"
            return
        # P4：隐私判定（租户私有内容 + 外部 LLM 且未显式授权 → 不调用）
        allowed, preason = llm_privacy_decision(self.tenant_id, self.use_llm,
                                                getattr(llm, "base_url", ""))
        out["llm_privacy"] = preason
        if not allowed:
            out["llm_fallback"] = preason
            return
        primary_ids = set(out.get("primary_citations") or [])
        primary_clauses = [c for c in clauses if c["chunk_id"] in primary_ids] or clauses[:1]
        sys_prompt = ("你是工程规范/合同合规问答的『语言层改写器』。只把给定答案改写得更简洁通顺；"
                      "不得新增或修改任何数字、条文号、结论；不得判断条款优先级；"
                      "只能引用给定主依据条文号；不得把其他辅助条文写进回答。只输出改写后的正文，不要输出解释。")
        user = "问题：%s\n\n可引用条文号（仅主依据）：%s\n\n待改写答案：%s" % (
            query, "、".join(c["clause_no"] for c in primary_clauses), out["answer"])
        try:
            reply = llm.chat(sys_prompt, user)
        except LLMError:
            out["llm_fallback"] = "llm_error"
            return
        except Exception:  # noqa: BLE001
            out["llm_fallback"] = "llm_error"
            return
        reply = (reply or "").strip()
        if not reply:
            out["llm_fallback"] = "llm_empty"
            return
        cand = reply + "\n" + self._refs_line(primary_clauses)
        # 数值校验只允许引用主依据条文 + 已核对表格 + query 中的数字（防 LLM 塞入辅助条文数字）
        restricted = dict(out, answer=cand, clauses=primary_clauses)
        if check_value_fabricated(restricted, self.by_cid, self.tables_text, query):
            out["llm_fallback"] = "value_fabricated"
            return
        allowed_refs = {c["clause_no"] for c in primary_clauses}
        bad_refs = [x for x in self.REF_PAT.findall(reply) if x not in allowed_refs]
        if bad_refs:
            out["llm_fallback"] = "clause_ref_invalid"
            return
        out["answer"] = cand
        out["llm_used"] = True
        out["llm_model"] = getattr(llm, "model", "")
        out["determinacy"] = "LLM语言层改写（引用/数值已校验）"

    def apply_choice(self, decision_id, option_id, chosen_by, reason=""):
        """V2 P3.1：对某次 gate=conflict 决策应用客户选择 → 生成最终结论（不调用外部 LLM）。"""
        from src.v2.decisions import resolve_decision
        return resolve_decision(self.tenant_id, decision_id, option_id, chosen_by, reason=reason)

    def _run_requirement_check(self, query, intent, requirement=None, extractor_override=None):
        """V2 P2.7：requirement_check 接入主 Pipeline（平台-only 路径不变）。

        - 最低标准只看平台强制规范；相关/合同提醒可看租户私有库（严格按 tenant_id 隔离）
        - 未提供用户合同时输出「未提供合同：无法确认…」，GF 示范文本仅作参考
        - LLM 仅可选抽取（use_llm 显式开启；失败回退规则）；比较/判定全部由规则完成
        """
        from src.v2.requirement_check import check_requirement, make_llm_extractor

        tenant_corpus = load_support_corpus(self.tenant_id) if self.tenant_id != PLATFORM else []
        extractor = None
        extraction = {"llm_used": False, "source": "rule", "fallback": None}
        if self.use_llm:
            from src.generate.privacy import llm_privacy_decision
            llm = self.llm if self.llm is not None else LLMClient()
            # P4：统一隐私判定（租户私有 + 外部 LLM + 开关 false → 不调用、不外发）
            allowed, preason = llm_privacy_decision(self.tenant_id, self.use_llm,
                                                    getattr(llm, "base_url", ""))
            extraction["privacy"] = preason
            if not llm.configured:
                extraction["fallback"] = "not_configured"
            elif not allowed:
                extraction["fallback"] = preason
            else:
                extractor = make_llm_extractor(llm)
        if extractor is None and extractor_override is not None:
            # Agent Planner 抽取字段只作「自由文本规则解析失败」时的 fallback（规则优先）
            extractor = extractor_override
        r = check_requirement(requirement if requirement is not None else query,
                              corpus=load_support_corpus(PLATFORM),
                              tenant_corpus=tenant_corpus, tenant_id=self.tenant_id,
                              extractor=extractor)
        parsed = r.get("parsed", {})
        if parsed.get("extract_source") == "llm":
            extraction["llm_used"] = True
            extraction["source"] = "llm"
        elif extractor is not None:
            if getattr(extractor, "last_error", None):
                extraction["fallback"] = extractor.last_error
            elif parsed.get("ok"):
                extraction["source"] = "rule"          # 规则先解析成功，无需 LLM

        executable = r["executable"]
        if executable is None:
            gate = "clarify"
        else:
            gate = "answer" if (r["clauses"] and r["citations"]) else "clarify"

        out = {
            "trace_id": trace_id(query, gate),
            "intent": intent,
            "gate": gate,
            "answer": r["answer"],
            "clauses": r["clauses"] if gate == "answer" else [],
            "citations": r["citations"] if gate == "answer" else [],
            "determinacy": "requirement_check 规则判定（executable=%s）" % (
                "null" if executable is None else str(executable).lower()),
            "confidence": "high" if gate == "answer" else "medium",
            "retrieved_clauses": [c.get("clause_no") for c in r["clauses"]],
            "retrieved_cids": list(r["citations"]),
            "domain": domain(query),
            "llm_used": False,
            "llm_fallback": extraction["fallback"],
            "tenant_id": self.tenant_id,
            "gate_hint": "requirement_check",
            "executable": executable,
            "reason": r["reason"],
            "has_contract": r.get("has_contract", False),
            "contract_status": r.get("contract_status", "not_provided"),
            "need_manual_review": bool(r.get("need_manual_review", False)),
            "contract_note": r["contract_note"],
            "requirements_warnings": r["warnings"],
            "standard_reminders": r["reminders"],
            "decision_trace": r["trace"],
            "requirement_check": {
                "executable": executable,
                "reason": r["reason"],
                "has_contract": r.get("has_contract", False),
                "contract_status": r.get("contract_status", "not_provided"),
                "need_manual_review": bool(r.get("need_manual_review", False)),
                "parsed": r["parsed"],
                "minimum_standards": r["minimum_standards"],
                "related_standards": r["related_standards"],
                "uncomparable": r["uncomparable"],
                "differences": r["differences"],
                "contract_note": r["contract_note"],
                "reminders": r["reminders"],
                "warnings": r["warnings"],
                "citations": r["citations"],
                "extraction": extraction,
            },
        }
        return out

    def _run_v2(self, query, intent):
        """V2 租户路径（P2.5 接线）：两库同时检索 → merge_candidates → gate_hint。

        - 保留标准/合同域路由（domain）
        - merge 返回 conflict_required → 安全状态 gate=fallback（不强行输出单一答案；P3 完整 conflict）
        - 不调用外部 LLM（租户私有内容默认不外发；P4 再做开关）
        """
        from src.v2.search import search_libraries
        from src.v2.merge import merge_candidates

        dom = domain(query)
        lib = search_libraries(self.tenant_id, query, top_k=8, domain=dom)

        plat = [d for _, d in lib["platform_hits"]]
        ten = [d for _, d in lib["tenant_hits"]]
        juris = ["CN", "enterprise:%s" % self.tenant_id, "project:%s" % self.tenant_id]
        for d in ten:
            j = d.get("jurisdiction")
            if j and j not in juris:
                juris.append(j)
        m = merge_candidates(plat, ten, self.tenant_id, query, {"jurisdictions": juris})
        hint = m["gate_hint"]
        gate = {"answer": "answer", "clarify": "clarify",
                "conflict_required": "conflict", "fallback": "fallback"}[hint]

        all_hits = lib["platform_hits"] + lib["tenant_hits"]
        out = {
            "trace_id": trace_id(query, gate),
            "intent": intent,
            "gate": gate,
            "answer": "",
            "clauses": [],
            "citations": [],
            "primary_citations": [],
            "supporting_citations": [],
            "answer_full": None,
            "determinacy": "v2-merge规则裁决",
            "confidence": "medium",
            "retrieved_clauses": [d.get("clause_no") for _, d in all_hits],
            "retrieved_cids": [d["chunk_id"] for _, d in all_hits],
            "domain": dom,
            "llm_used": False,
            "llm_fallback": None,
            "tenant_id": self.tenant_id,
            "gate_hint": hint,
            "conflict_required": m["conflict_required"],
            "client_requirement_applied": m["client_requirement_applied"],
            "standard_reminders": m["standard_reminders"],
            "advisory": m["advisory"],
            "ask_adopt": m["ask_adopt"],
            "blocked": m["blocked"],
            "duplicates": m["duplicates"],
            "merge_warnings": m["warnings"],
            "decision_trace": m["trace"],
        }

        if hint == "answer" and m["winners"]:
            clauses = []
            for w in m["winners"]:
                d = self.by_cid.get(w["ref"])
                if d is not None:
                    clauses.append(self._clause(d))
            out["clauses"] = clauses
            out["citations"] = [c["chunk_id"] for c in clauses]
            parts = ["《%s》第 %s 条：%s" % (c["doc_title"], c["clause_no"], c["text"])
                     if not c["clause_no"].startswith("公告")
                     else "《%s》%s：%s" % (c["doc_title"], c["clause_no"], c["text"])
                     for c in clauses]
            lead = "【按甲方明确要求执行】" if m["client_requirement_applied"] else ""
            refs = ("依据：" + parts[0]) if len(parts) == 1 \
                else ("依据以下条文：" + "；".join(parts))
            notes = []
            for r in m["standard_reminders"]:
                if r["note"] not in notes:
                    notes.append(r["note"])
            tail = (" 提醒：" + "；".join(notes)) if notes else ""
            out["answer_full"] = (lead + refs + tail).strip()

            # 主依据选择（确定性）：甲方明确要求胜出项优先，其余 coverage→score（1~2 条；LLM 不参与）
            anchors = [w["ref"] for w in m["winners"] if w.get("client_requirement_applied")]
            score_map = {d["chunk_id"]: s for s, d in all_hits}
            p_idx, s_idx = select_primary_indices(clauses, score_map, query, anchors=anchors)
            primary_parts = [parts[i] for i in p_idx]
            out["primary_citations"] = [clauses[i]["chunk_id"] for i in p_idx]
            out["supporting_citations"] = [clauses[i]["chunk_id"] for i in s_idx]
            short = lead + "；".join(primary_parts)
            if s_idx:
                short += " 其余依据见依据栏。"
            out["answer"] = (short + tail).strip()
            if any(w.get("binding_status") == "recommended"
                   and not w.get("client_requirement_applied") for w in m["winners"]):
                out["confidence"] = "medium"
        elif hint == "conflict_required":
            # V2 P3：完整 gate=conflict —— 并列 options[]（不输出单一结论）+ 决策日志
            from src.v2.decisions import (build_options, find_previous_choice,
                                          log_conflict, new_decision_id)
            options = build_options(m.get("conflicts") or [])
            prev = find_previous_choice(self.tenant_id, query)
            if prev:
                for o in options:
                    o["previously_chosen"] = (o["option_id"] == prev.get("chosen_option_id"))
            decision_id = new_decision_id()
            log_conflict(self.tenant_id, query, out["trace_id"], options,
                         citations=[o["ref"] for o in options],
                         decision_id=decision_id)
            out["options"] = options
            out["conflict_options"] = options
            out["decision_id"] = decision_id
            out["previous_choice"] = prev
            out["retrieved_cids"] = [o["ref"] for o in options]
            out["answer"] = ("检测到条款冲突：已并列列出可选条文（详见 options），请客户选择；"
                             "系统已记录本次冲突，不输出单一结论。")
        elif hint == "clarify":
            out["answer"] = ("该上传规范尚未标记为甲方要求，仅作参考；是否采纳为甲方要求？"
                             "请通过 tenant_admin mark 写入 client_requirements 清单。")
        else:
            out["answer"] = "未在知识库中检索到足够依据，无法给出结论。"
        return out

    def check(self, query, allow_requirement_route=True):
        """跑一次并做 schema + 引用三校验 + 数值一致校验。返回 (out, se, ce)。"""
        out = self.run(query, allow_requirement_route=allow_requirement_route)
        se = validate_output(out)
        ce = verify_citations(out, set(out.get("retrieved_cids", [])), self.by_cid)
        for bad in check_value_fabricated(out, self.by_cid, self.tables_text, query):
            ce.append(("value_fabricated", bad))
        return out, se, ce

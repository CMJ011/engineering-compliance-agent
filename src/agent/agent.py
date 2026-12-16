# -*- coding: utf-8 -*-
"""V3 单 Agent（LLM 主链路）—— Planner → 确定性工具 → Synthesizer → Verifier。

定位与边界：
  · 单 Agent：只有 Planner / Synthesizer 两处 LLM 调用；不做多 Agent。
  · LLM 只做「意图/工具规划（Planner）+ 语言组织（Synthesizer）」；
    强制底线、甲方要求优先级、R0/R5、版本/重复、冲突门控、引用校验、数字校验
    全部复用现有确定性工具/规则，LLM 不能绕过、不能改 clauses/citations/options/gate。
  · 工具层直接复用 Pipeline / requirement_check / merge_candidates / decisions，
    不复制规则。
  · 门控不放宽：search_knowledge 走既有 Pipeline（BM25/阈值/coverage/域路由/V2 merge 全部不变）。
  · 隐私：每次 LLM 调用前都调用 llm_privacy_decision(tenant_id, True, base_url)：
      私有租户 + 外部 LLM 默认阻止（不调用、私有内容不进请求体）；
      本地模型放行；平台内容放行；ALLOW_EXTERNAL_LLM_FOR_PRIVATE=true 才显式允许最小必要内容。
  · 无 LLM/未配置/隐私阻止/Planner 失败/Verifier 失败 → 回退确定性结果，并在
    fallback / llm_fallback 记录原因，不静默失败。
  · 冲突：gate=conflict 时跳过 Synthesizer，原样返回工具并列 options（LLM 不得选边站）。
"""
import json
import os
import re
import time

from src.generate.llm_client import LLMClient, LLMError, load_env
from src.generate.pipeline import Pipeline, domain, trace_id
from src.generate.privacy import llm_privacy_decision
from src.generate.redact import redact_text
from src.generate.schema import (check_value_fabricated, validate_output,
                                 verify_citations)
from src.tenancy.registry import PLATFORM, validate_tenant_id
from src.v2.requirement_check import (COMPONENT_CATALOG, EXTRACT_KEYS,
                                      is_requirement_check_query)

AGENT_ENABLED_ENV = "AGENT_ENABLED"
_TRUTHY = ("1", "true", "yes", "on")
_FALSY = ("0", "false", "no", "off")

PLANNER_ACTIONS = ("search_knowledge", "check_requirement",
                   "get_conflict_options", "clarify")
REQ_FIELD_KEYS = ("requirement_key", "direction", "value", "unit", "condition",
                  "strictness", "components")
MAX_SUB_QUERIES = 3
MAX_ANSWER_CHARS = 500

REF_PAT = re.compile(r"第\s*([0-9]+(?:\.[0-9]+)*)\s*条")
STD_RE = re.compile(
    r"(?:GB\s*/?\s*T?\s*\d{3,}(?:\s*-\s*\d{4})?"
    r"|JGJ\s*/?\s*T?\s*\d{2,}(?:\s*-\s*\d{4})?"
    r"|GF\s*-\s*\d{4}\s*-\s*\d{4}"
    r"|DBJ\s*\d+\s*-\s*\d{2,})", re.I)
DATE_RE = re.compile(r"\d{4}\s*[-/年.]\s*\d{1,2}\s*[-/月.]\s*\d{1,2}\s*日?")


def agent_enabled():
    """AGENT_ENABLED 开关：默认开启；测试/离线可设 AGENT_ENABLED=false 关闭。"""
    v = os.environ.get(AGENT_ENABLED_ENV)
    if v is None:
        try:
            load_env()
        except Exception:  # noqa: BLE001
            pass
        v = os.environ.get(AGENT_ENABLED_ENV)
    if v is None or str(v).strip() == "":
        return True
    return str(v).strip().lower() in _TRUTHY


class _PrivacyBlocked(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _norm_code(s):
    return re.sub(r"\s+", "", str(s or "")).upper()


def _norm_date(s):
    nums = re.findall(r"\d+", str(s or ""))
    if len(nums) < 3:
        return str(s or "")
    try:
        return "%04d-%02d-%02d" % (int(nums[0]), int(nums[1]), int(nums[2]))
    except ValueError:
        return str(s or "")


def _join_fallback(a, b):
    if not a:
        return b
    if not b or b == a:
        return a
    parts = str(a).split("+")
    if b in parts:
        return a
    return "%s+%s" % (a, b)


def _err_code(err):
    return str(err or "verify_failed").split(":", 1)[0]


def _parse_json_obj(reply):
    """严格读取 JSON 对象（容忍代码块围栏；对象结构由调用方校验）。"""
    if not isinstance(reply, str):
        return None
    s = reply.strip()
    if not s:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, flags=re.S)
    if m:
        s = m.group(1)
    else:
        m = re.search(r"\{.*\}", s, flags=re.S)
        if not m:
            return None
        s = m.group(0)
    try:
        obj = json.loads(s)
    except Exception:  # noqa: BLE001
        return None
    return obj if isinstance(obj, dict) else None


def _clean_requirement_fields(rf):
    """只保留抽取字段（忽略 executable/verdict 等结论字段；规则会再次校验）。"""
    if not isinstance(rf, dict):
        return None
    cleaned = {}
    for k in REQ_FIELD_KEYS:
        if k not in rf:
            continue
        v = rf[k]
        if k == "strictness":
            if isinstance(v, dict):
                st = {}
                for sk in ("direction", "value", "unit", "condition", "ordinal", "source"):
                    if sk in v:
                        st[sk] = v[sk]
                cleaned["strictness"] = st
            continue
        if k == "components":
            if isinstance(v, dict):
                comps = {}
                for ck in ("included", "excluded", "explicit_only"):
                    if ck in v:
                        comps[ck] = v[ck]
                cleaned["components"] = comps
            continue
        cleaned[k] = v
    return cleaned or None


def _validate_plan(obj, original):
    if not isinstance(obj, dict):
        return None, "planner_invalid_json"
    action = obj.get("action")
    if action not in PLANNER_ACTIONS:
        return None, "planner_invalid_action"
    q = obj.get("query")
    if q is not None and not isinstance(q, str):
        return None, "planner_invalid_args"
    base_q = ((q or "").strip() or original).strip()[:1000]
    subs = obj.get("sub_queries")
    if subs is not None:
        if not isinstance(subs, list) or not subs or len(subs) > MAX_SUB_QUERIES:
            return None, "planner_invalid_args"
        cleaned = []
        for x in subs:
            if not isinstance(x, str) or not x.strip():
                return None, "planner_invalid_args"
            cleaned.append(x.strip()[:500])
        subs = cleaned
    if action == "clarify":
        sub_queries = subs or [base_q]
    else:
        sub_queries = subs or [base_q]
        if not sub_queries or not any(sub_queries):
            return None, "planner_invalid_args"
    rf = obj.get("requirement_fields")
    if rf is not None and not isinstance(rf, dict):
        return None, "planner_invalid_args"
    intent = obj.get("intent")
    if not isinstance(intent, str) or not intent.strip():
        intent = ("requirement_check" if action == "check_requirement"
                  else ("clarify" if action == "clarify" else "qa"))
    return {
        "intent": intent.strip()[:40],
        "action": action,
        "query": base_q,
        "sub_queries": sub_queries,
        "requirement_fields": (_clean_requirement_fields(rf)
                               if action == "check_requirement" and rf else None),
        "reason": str(obj.get("reason") or "")[:200],
    }, None


def _heuristic_plan(query):
    action = "check_requirement" if is_requirement_check_query(query) else "search_knowledge"
    return {
        "intent": "requirement_check" if action == "check_requirement" else "qa",
        "action": action,
        "query": query,
        "sub_queries": [query],
        "requirement_fields": None,
        "reason": "deterministic_heuristic",
    }


PLANNER_SYS = (
    "你是「工程资料合规问答 Agent」的 Planner（规划器）。"
    "你只负责判断意图、拆分问题、抽取要求字段并选择调用哪个确定性工具；"
    "不得输出规则结论、不得判断条款优先级或冲突听谁的、不得编造条文/数字。\n"
    "可用工具（每次只选一个 action）：\n"
    "- search_knowledge：普通规范/合同条文问答（检索走既有门控，不绕过阈值/coverage）；\n"
    "- check_requirement：判断甲方/项目要求能否执行（可执行性由规则判定）；"
    "args 可给 query + requirement_fields；\n"
    "- get_conflict_options：检查是否存在需客户选择的多条款冲突并列；\n"
    "- clarify：问题过于含糊或缺少必要信息，需要向用户澄清。\n"
    "只输出一个严格 JSON 对象（不要代码块、不要解释），字段：\n"
    '{"intent":"qa|requirement_check|clarify",'
    '"action":"search_knowledge|check_requirement|get_conflict_options|clarify",'
    '"query":"主问题原文","sub_queries":["拆分后的子问题（1~3 个；要求判定通常 1 个）"],'
    '"requirement_fields":{...仅 check_requirement 可选...},"reason":"简短理由"}\n'
    "requirement_fields 允许键：requirement_key, direction, value, unit, condition, "
    "strictness, components（不得输出 executable/verdict 等结论字段）；"
    "当 action=check_requirement 时，尽量从要求原文抽取并填写 requirement_fields"
    "（只填原文有的内容，不得补原文没有的数字/条件；定性要求用 components 映射到组件目录，"
    '例如 {"requirement_key":"inspection_batch_acceptance","components":'
    '{"included":["一般项目"],"excluded":["主控项目"]}}）。\n'
    "注意：问题本身是完整单一问句时，sub_queries 只放 1 条，不要过度拆分；"
    "只有明确包含多个独立子问题才拆（最多 3 条）。\n"
    "允许的 requirement_key：%s\n定性组件目录：%s\n"
    "判断规则：含『可以吗/能否执行/甲方要求/只验收/取消/不验收/不得…』等要求结构 → "
    "check_requirement；问多条规范/甲方要求冲突或听谁的 → get_conflict_options；"
    "普通规范/合同条文问答 → search_knowledge；信息不足 → clarify。"
) % ("、".join(EXTRACT_KEYS), "、".join(COMPONENT_CATALOG))

SYNTH_SYS = (
    "你是工程资料合规问答 Agent 的 Synthesizer（回答组织器）。"
    "只能基于工具观测中的主依据条文与规则结论组织简洁中文回答：\n"
    "1) 先给出一句明确结论；\n"
    "2) 只保留 1~2 条主依据，回答中引用其条文号或文档名；\n"
    "3) 若观测提示还有其余依据，必须写“其余依据见依据栏”，不得展开或引用其他条文；\n"
    "4) 不得新增或修改任何数字、条文号、发布机关、生效日期；不得编造观测中没有的内容；\n"
    "5) 不得判断条款优先级或冲突结果；requirement_check 的可执行性结论必须与规则判定一致；\n"
    "6) 只输出回答正文（尽量 200 字内），不要输出解释、标题或代码块。"
)


class Agent:
    """LLM 主链路单 Agent 入口（支持注入 Mock/自定义 LLM 供离线测试）。"""

    def __init__(self, tenant_id=PLATFORM, llm=None, use_llm=None):
        validate_tenant_id(tenant_id, allow_platform=True)
        self.tenant_id = tenant_id
        if use_llm is None:
            use_llm = agent_enabled()
        self.use_llm = bool(use_llm)
        self.llm = llm if llm is not None else (LLMClient() if self.use_llm else None)
        self.model = getattr(self.llm, "model", "") if self.llm is not None else ""
        self._pipeline = Pipeline(tenant_id, llm=None, use_llm=False)
        self.by_cid = self._pipeline.by_cid
        self.tables_text = self._pipeline.tables_text

    # ---------------- preflight / LLM 调用（隐私统一入口） ----------------
    def _preflight(self):
        if not self.use_llm:
            return False, "agent_disabled"
        if self.llm is None or not getattr(self.llm, "configured", False):
            return False, "not_configured"
        allowed, reason = llm_privacy_decision(
            self.tenant_id, True, getattr(self.llm, "base_url", ""))
        if not allowed:
            return False, reason
        return True, None

    def _chat(self, system, user):
        if self.llm is None:
            raise LLMError("not configured")
        # 每次调用都重新走隐私判定（Agent 不能绕开 llm_privacy_decision）
        allowed, reason = llm_privacy_decision(
            self.tenant_id, True, getattr(self.llm, "base_url", ""))
        if not allowed:
            raise _PrivacyBlocked(reason)
        return self.llm.chat(system, user)

    # ---------------- 确定性工具（直接复用现有规则） ----------------
    def _tool_search(self, query):
        return self._pipeline.run(query, allow_requirement_route=False)

    def _tool_requirement(self, query, requirement_fields=None):
        # Planner 抽取字段只作为「规则自由文本解析失败」时的 extractor fallback；
        # 规则优先，且未知组件/非法字段仍由 parse_requirement / _from_struct 整体校验。
        if requirement_fields:
            def _extractor(_text):
                _extractor.last_error = None
                return requirement_fields
            _extractor.last_error = None
            return self._pipeline._run_requirement_check(
                query, "I1", extractor_override=_extractor)
        return self._pipeline._run_requirement_check(query, "I1")

    def _tool_conflict(self, query):
        # tenant 路径 _run_v2 在 merge 判冲突时返回完整 gate=conflict + options + 决策日志
        return self._pipeline.run(query, allow_requirement_route=False)

    # ---------------- 结构化字段归一 ----------------
    def _normalize_clause_fields(self, out):
        cl = list(out.get("citations") or [])
        primary = [x for x in (out.get("primary_citations") or []) if x in cl][:2]
        if not primary and cl:
            primary = cl[:2] if out.get("gate") == "answer" else cl[:1]
        supporting = [x for x in cl if x not in primary]
        out["primary_citations"] = primary
        out["supporting_citations"] = supporting
        return out

    def _finalize(self, out, llm_used, roles, tool_trace, fallback,
                  answer_llm_used=False):
        out = dict(out)
        self._normalize_clause_fields(out)
        out["tenant_id"] = self.tenant_id
        out["llm_used"] = bool(llm_used)
        out["answer_llm_used"] = bool(answer_llm_used)
        out["model"] = self.model or ""
        out["llm_roles"] = list(roles or [])
        out["tool_trace"] = list(tool_trace or [])
        out["fallback"] = fallback
        out["llm_fallback"] = fallback
        out["agent_version"] = "single-agent-v1"
        return out

    def _deterministic(self, query, reason, trace, force_requirement=False):
        if force_requirement:
            out = self._pipeline._run_requirement_check(query, "I1")
            tool = "check_requirement"
        else:
            out, _, _ = self._pipeline.check(query)
            tool = "pipeline_fallback"
        trace = list(trace or [])
        trace.append({
            "step": "tool", "tool": tool, "mode": "deterministic",
            "ok": True, "gate": out.get("gate"),
            "citations": len(out.get("citations") or []),
        })
        return self._finalize(out, llm_used=False, roles=[], tool_trace=trace,
                              fallback=reason)

    # ---------------- Planner → 工具执行 ----------------
    def _combine_results(self, results):
        if len(results) == 1:
            return dict(results[0])
        for r in results:
            if r.get("gate") == "conflict":
                return dict(r)
        if all(r.get("gate") == "answer" for r in results):
            base = dict(results[0])
            clauses, seen = [], set()
            citations, primary, retrieved = [], [], []
            for r in results:
                for c in (r.get("clauses") or []):
                    if c.get("chunk_id") not in seen:
                        seen.add(c.get("chunk_id"))
                        clauses.append(c)
                for cid in (r.get("citations") or []):
                    if cid not in citations:
                        citations.append(cid)
                for cid in (r.get("primary_citations") or []):
                    if cid not in primary:
                        primary.append(cid)
                for cid in (r.get("retrieved_cids") or []):
                    if cid not in retrieved:
                        retrieved.append(cid)
            primary = primary[:2]
            if not primary and citations:
                primary = [citations[0]]
            base["clauses"] = clauses
            base["citations"] = citations
            base["primary_citations"] = primary
            base["supporting_citations"] = [x for x in citations if x not in primary]
            base["retrieved_cids"] = retrieved
            base["answer"] = " ".join(r.get("answer", "") for r in results
                                      if r.get("answer")).strip()
            base["answer_full"] = " ".join(
                (r.get("answer_full") or r.get("answer", "")) for r in results).strip()
            return base
        for r in results:
            if r.get("gate") != "answer":
                return dict(r)
        return dict(results[0])

    def _clarify_output(self, query):
        return {
            "trace_id": trace_id(query, "clarify"),
            "intent": "I1",
            "gate": "clarify",
            "answer": "问题信息不足或过于含糊，请补充具体规范/合同条文或要求内容后再提问。",
            "clauses": [],
            "citations": [],
            "primary_citations": [],
            "supporting_citations": [],
            "determinacy": "LLM Planner 请求澄清",
            "confidence": "low",
            "retrieved_clauses": [],
            "retrieved_cids": [],
            "domain": domain(query),
        }

    def _workspace_docs(self):
        """当前工作区已上传的私有文件名（仅标题，用于 Planner 判断能否检索，不进入日志）。"""
        if self.tenant_id == "platform":
            return []
        from src.tenancy.registry import TENANTS_ROOT
        parsed = TENANTS_ROOT / self.tenant_id / "parsed"
        if not parsed.exists():
            return []
        docs = []
        for f in sorted(parsed.glob("*.clauses.jsonl")):
            try:
                first = f.read_text(encoding="utf-8").splitlines()[0]
                title = json.loads(first).get("doc_title") or f.name
            except Exception:  # noqa: BLE001
                title = f.name
            if title not in docs:
                docs.append(title)
        return docs[:8]

    def _planner_context(self):
        docs = self._workspace_docs()
        if not docs:
            return ""
        return (
            "当前工作区已上传 %d 个私有文件（文件名不发送给模型）。\n"
            "涉及本项目、上传文件或项目要求的问题应选择 search_knowledge"
            "（系统会自动合并检索平台标准库与此工作区私有文件），"
            "不要仅因用户未提供文件名而 clarify；只有无法对应任何规范、文件或要求时才 clarify。\n"
            % len(docs)
        )

    def run(self, query):
        query = str(query or "").strip()
        if not query:
            raise ValueError("query 不能为空")
        trace, roles = [], []
        fallback = None

        ok, preason = self._preflight()
        if not ok:
            trace.append({"step": "plan", "mode": "skipped", "llm": False,
                          "reason": preason, "action": "pipeline_fallback"})
            return self._deterministic(query, preason, trace)

        # ---- LLM Planner（严格 JSON action 协议；非 function calling） ----
        t0 = time.time()
        try:
            planner_user = "%s用户问题：%s\n只输出严格 JSON 对象。" % (
                self._planner_context(), query)
            reply = self._chat(PLANNER_SYS, planner_user)
        except _PrivacyBlocked as e:
            trace.append({"step": "plan", "mode": "llm", "llm": True, "ok": False,
                          "reason": e.reason, "latency_ms": round((time.time() - t0) * 1000, 1)})
            return self._deterministic(query, e.reason, trace)
        except LLMError as e:
            trace.append({"step": "plan", "mode": "llm", "llm": True, "ok": False,
                          "reason": "llm_error", "error": redact_text(str(e))[:200],
                          "latency_ms": round((time.time() - t0) * 1000, 1)})
            return self._deterministic(query, "llm_error", trace)
        except Exception as e:  # noqa: BLE001
            trace.append({"step": "plan", "mode": "llm", "llm": True, "ok": False,
                          "reason": "llm_error", "error": redact_text(str(e))[:200],
                          "latency_ms": round((time.time() - t0) * 1000, 1)})
            return self._deterministic(query, "llm_error", trace)
        plan_ms = round((time.time() - t0) * 1000, 1)
        plan, perr = _validate_plan(_parse_json_obj(reply), query)
        if plan is None:
            trace.append({"step": "plan", "mode": "llm", "llm": True, "ok": False,
                          "reason": perr, "latency_ms": plan_ms,
                          "raw_len": len(reply or "")})
            fallback = _join_fallback(fallback, perr)
            plan = _heuristic_plan(query)
            trace.append({"step": "plan_fallback", "mode": "deterministic", "ok": True,
                          "intent": plan["intent"], "action": plan["action"],
                          "reason": "heuristic"})
        else:
            trace.append({"step": "plan", "mode": "llm", "llm": True, "ok": True,
                          "intent": plan["intent"], "action": plan["action"],
                          "sub_queries": [redact_text(x)[:200] for x in plan["sub_queries"]],
                          "requirement_fields": plan.get("requirement_fields"),
                          "reason": plan.get("reason", ""), "latency_ms": plan_ms})
            roles.append("planner")

        action = plan["action"]
        if action == "clarify":
            trace.append({"step": "tool", "tool": "clarify", "ok": True, "skipped": True})
            return self._finalize(self._clarify_output(query), llm_used=bool(roles),
                                  roles=roles, tool_trace=trace, fallback=fallback)

        # ---- 执行工具（LLM 不能绕过规则） ----
        results = []
        for sq in plan["sub_queries"][:MAX_SUB_QUERIES]:
            t_tool = time.time()
            if action == "search_knowledge":
                res = self._tool_search(sq)
            elif action == "check_requirement":
                res = self._tool_requirement(sq, plan.get("requirement_fields"))
            else:
                res = self._tool_conflict(sq)
            results.append(res)
            trace.append({
                "step": "tool", "tool": action, "ok": True,
                "args": {"query": redact_text(sq)[:200]},
                "gate": res.get("gate"),
                "citations": len(res.get("citations") or []),
                "primary_citations": res.get("primary_citations") or [],
                "conflict": res.get("gate") == "conflict",
                "requirement_executable": (
                    (res.get("requirement_check") or {}).get("executable")
                    if action == "check_requirement" else None),
                "latency_ms": round((time.time() - t_tool) * 1000, 1),
            })
            if action == "check_requirement":
                break   # requirement_fields 绑定首个子问题；要求判定不拆分合并

        base = self._combine_results(results)
        base = self._normalize_clause_fields(dict(base))
        gate = base.get("gate")
        if gate == "conflict":
            trace.append({"step": "synthesizer", "skipped": True,
                          "reason": "conflict_gate_no_llm_selection"})
            return self._finalize(base, llm_used=bool(roles), roles=roles,
                                  tool_trace=trace,
                                  fallback=_join_fallback(fallback,
                                                          "conflict_requires_client_choice"))
        if gate != "answer":
            trace.append({"step": "synthesizer", "skipped": True,
                          "reason": "tool_gate_" + str(gate)})
            return self._finalize(base, llm_used=bool(roles), roles=roles,
                                  tool_trace=trace,
                                  fallback=_join_fallback(fallback,
                                                          "tool_gate_" + str(gate)))

        intent_kind = ("requirement_check"
                       if (base.get("requirement_check")
                           or base.get("gate_hint") == "requirement_check") else "qa")
        return self._synthesize(base, query, intent_kind, trace, fallback, roles)

    # ---------------- Synthesizer + Verifier ----------------
    def _primary_clauses(self, base):
        clauses = base.get("clauses") or []
        ids = set(base.get("primary_citations") or [])
        picked = [c for c in clauses if c.get("chunk_id") in ids]
        if not picked:
            picked = clauses[:2]
        return picked

    def _allowed_codes(self, base, query):
        texts = [query]
        for c in (base.get("clauses") or []):
            for k in ("chunk_id", "doc", "doc_title", "clause_no", "text"):
                texts.append(str(c.get(k, "")))
            src = self.by_cid.get(c.get("chunk_id"))
            if src:
                texts.append(str(src.get("doc_id", "")))
                texts.append(str(src.get("doc_version", "")))
        codes = set()
        for txt in texts:
            for m in STD_RE.findall(txt):
                codes.add(_norm_code(m))
        return codes

    def _verify_candidate(self, cand, base, query, intent_kind, primary_clauses):
        errs = []
        if cand.get("gate") != base.get("gate"):
            errs.append("gate_changed")
        for k in ("clauses", "citations", "primary_citations",
                  "supporting_citations", "options", "decision_id",
                  "requirement_check"):
            if cand.get(k) != base.get(k):
                errs.append("tool_fields_modified:" + k)
        ans = cand.get("answer", "")
        if not isinstance(ans, str) or not ans.strip():
            return ["llm_empty"]
        if len(ans) > MAX_ANSWER_CHARS:
            errs.append("answer_too_long:%d" % len(ans))
        for e in validate_output(cand):
            errs.append("schema:" + e)
        retrieved = set(base.get("retrieved_cids") or []) | set(base.get("citations") or [])
        for code, detail in verify_citations(cand, retrieved, self.by_cid):
            errs.append("%s:%s" % (code, detail))
        # 数值校验只允许主依据条文 + 已核对表格 + 用户输入（防把辅助条文数字塞进回答）
        restricted = dict(cand, clauses=primary_clauses)
        for bad in check_value_fabricated({"answer": ans, "clauses": primary_clauses},
                                          self.by_cid, self.tables_text, query):
            errs.append("value_fabricated:" + bad)
        # 条文号白名单：只能出现主依据条文号
        allowed_refs = {str(c.get("clause_no", "")) for c in primary_clauses}
        for r in REF_PAT.findall(ans):
            if r not in allowed_refs:
                errs.append("clause_ref_invalid:" + r)
        # 标准号白名单：不得出现观测之外的标准号
        allowed_codes = self._allowed_codes(base, query)
        for m in STD_RE.findall(ans):
            if _norm_code(m) not in allowed_codes:
                errs.append("standard_ref_invalid:" + m)
        # 日期白名单：不得新增生效日期等日期
        allowed_text = " ".join(
            [query] + [str(c.get(k, "")) for c in (base.get("clauses") or [])
                       for k in ("clause_no", "doc", "doc_title", "text")]
            + [base.get("answer", "") or "", self.tables_text or ""])
        allowed_dates = {_norm_date(x) for x in DATE_RE.findall(allowed_text)}
        for x in DATE_RE.findall(ans):
            if _norm_date(x) not in allowed_dates:
                errs.append("date_fabricated:" + x)
        # 主依据引用提示 / 其余依据提示
        if primary_clauses:
            if not any(str(c.get("clause_no", "")) in ans
                       or str(c.get("doc_title", "")) in ans
                       for c in primary_clauses):
                errs.append("missing_primary_citation")
        if base.get("supporting_citations") and "依据栏" not in ans:
            errs.append("missing_supporting_hint")
        # requirement_check 结论一致（LLM 不得推翻规则判定）
        if intent_kind == "requirement_check":
            rc = base.get("requirement_check") or {}
            ex = rc.get("executable", base.get("executable"))
            if ex is False:
                neg = ("不可执行", "不可行", "不能执行", "不可采用", "不得采用",
                       "不符合", "低于强制", "违反强制", "缺少强制")
                if not any(k in ans for k in neg):
                    errs.append("verdict_contradiction")
            elif ex is True:
                if any(k in ans for k in ("不可执行", "不可行", "不能执行",
                                          "不可采用", "不得采用")):
                    errs.append("verdict_contradiction")
        return errs

    def _synth_user_prompt(self, query, base, intent_kind, primary_clauses):
        lines = ["用户问题：%s" % query, "类型：%s" % intent_kind]
        if intent_kind == "requirement_check":
            rc = base.get("requirement_check") or {}
            ex = rc.get("executable", base.get("executable"))
            lines.append("规则工具判定（不可更改）：executable=%s；reason=%s；contract_status=%s" % (
                "null" if ex is None else str(ex).lower(),
                rc.get("reason", base.get("reason", "")),
                rc.get("contract_status", base.get("contract_status", ""))))
            lines.append("contract_note：%s" % (rc.get("contract_note", base.get("contract_note", "")) or ""))
            rems = rc.get("reminders") or base.get("standard_reminders") or []
            warns = rc.get("warnings") or base.get("requirements_warnings") or []
            lines.append("提醒：%s" % json.dumps(rems, ensure_ascii=False))
            lines.append("警告：%s" % json.dumps(warns, ensure_ascii=False))
        lines.append("主依据条文（只能引用这些，且只保留 1~2 条）：")
        for c in primary_clauses:
            lines.append("- 《%s》第 %s 条（文档：%s）：%s" % (
                c.get("doc_title", ""), c.get("clause_no", ""),
                c.get("doc", ""), c.get("text", "")))
        sup = base.get("supporting_citations") or []
        lines.append("其余依据条数：%d%s" % (
            len(sup), "（正文必须写“其余依据见依据栏”，不得展开其内容）" if sup else ""))
        lines.append("规则短回答参考：%s" % (base.get("answer", "") or ""))
        lines.append("请只输出简洁回答正文。")
        return "\n".join(lines)

    def _synthesize(self, base, query, intent_kind, trace, fallback, roles):
        primary_clauses = self._primary_clauses(base)
        sys_prompt = SYNTH_SYS
        base_prompt = self._synth_user_prompt(query, base, intent_kind, primary_clauses)
        last_errors = None
        accepted = None
        for attempt in (1, 2):
            prompt = base_prompt
            if attempt == 2 and last_errors:
                prompt += ("\n\n上一次回答未通过校验：%s\n请重写，严格遵守全部约束。"
                           % "；".join(last_errors[:5]))
            t0 = time.time()
            try:
                reply = self._chat(sys_prompt, prompt)
            except _PrivacyBlocked as e:
                trace.append({"step": "synthesizer", "llm": True, "ok": False,
                              "reason": e.reason,
                              "latency_ms": round((time.time() - t0) * 1000, 1)})
                return self._finalize(base, llm_used=bool(roles), roles=roles,
                                      tool_trace=trace,
                                      fallback=_join_fallback(fallback, e.reason))
            except LLMError as e:
                trace.append({"step": "synthesizer", "llm": True, "ok": False,
                              "reason": "llm_error", "error": redact_text(str(e))[:200],
                              "latency_ms": round((time.time() - t0) * 1000, 1)})
                return self._finalize(base, llm_used=bool(roles), roles=roles,
                                      tool_trace=trace,
                                      fallback=_join_fallback(fallback, "llm_error"))
            except Exception as e:  # noqa: BLE001
                trace.append({"step": "synthesizer", "llm": True, "ok": False,
                              "reason": "llm_error", "error": redact_text(str(e))[:200],
                              "latency_ms": round((time.time() - t0) * 1000, 1)})
                return self._finalize(base, llm_used=bool(roles), roles=roles,
                                      tool_trace=trace,
                                      fallback=_join_fallback(fallback, "llm_error"))
            reply_text = (reply or "").strip()
            if not reply_text:
                errors = ["llm_empty"]
            else:
                cand = dict(base)
                cand["answer"] = reply_text
                errors = self._verify_candidate(cand, base, query, intent_kind,
                                                primary_clauses)
            trace.append({"step": "verify", "attempt": attempt, "ok": not errors,
                          "errors": errors[:5],
                          "latency_ms": round((time.time() - t0) * 1000, 1)})
            if not errors:
                accepted = dict(base)
                accepted["answer"] = reply_text
                accepted["determinacy"] = "LLM Agent Synthesizer（Verifier 校验通过）"
                accepted["confidence"] = base.get("confidence", "medium")
                trace.append({"step": "synthesizer", "llm": True, "ok": True,
                              "attempt": attempt,
                              "latency_ms": round((time.time() - t0) * 1000, 1)})
                if "synthesizer" not in roles:
                    roles.append("synthesizer")
                break
            last_errors = errors
        if accepted is not None:
            return self._finalize(accepted, llm_used=bool(roles), roles=roles,
                                  tool_trace=trace, fallback=fallback,
                                  answer_llm_used=True)
        reason = _err_code((last_errors or ["verify_failed"])[0])
        trace.append({"step": "synthesize_fallback", "deterministic": True,
                      "reason": reason, "errors": (last_errors or [])[:5]})
        return self._finalize(base, llm_used=bool(roles), roles=roles,
                              tool_trace=trace,
                              fallback=_join_fallback(fallback, reason))

    # ---------------- 显式 requirement 入口（web /api/requirement 用） ----------------
    def run_requirement(self, text):
        text = str(text or "").strip()
        if not text:
            raise ValueError("text 不能为空")
        trace, roles = [], []
        fallback = None
        ok, preason = self._preflight()
        if not ok:
            trace.append({"step": "plan", "mode": "skipped", "llm": False,
                          "reason": preason, "tool": "check_requirement",
                          "forced": True})
            return self._deterministic(text, preason, trace, force_requirement=True)
        trace.append({"step": "plan", "mode": "skipped", "llm": False,
                      "reason": "explicit_requirement_endpoint",
                      "tool": "check_requirement", "forced": True})
        t0 = time.time()
        base = self._tool_requirement(text, None)
        base = self._normalize_clause_fields(dict(base))
        trace.append({"step": "tool", "tool": "check_requirement", "ok": True,
                      "forced": True, "gate": base.get("gate"),
                      "citations": len(base.get("citations") or []),
                      "requirement_executable": (base.get("requirement_check") or {}).get("executable"),
                      "latency_ms": round((time.time() - t0) * 1000, 1)})
        if base.get("gate") != "answer":
            reason = _join_fallback(fallback, "tool_gate_" + str(base.get("gate")))
            trace.append({"step": "synthesizer", "skipped": True,
                          "reason": "tool_gate_" + str(base.get("gate"))})
            return self._finalize(base, llm_used=False, roles=roles,
                                  tool_trace=trace, fallback=reason)
        return self._synthesize(base, text, "requirement_check", trace,
                                fallback, roles)

    # ---------------- 客户选择（确定性，不调用 LLM） ----------------
    def apply_choice(self, decision_id, option_id, chosen_by, reason=""):
        out = self._pipeline.apply_choice(decision_id, option_id, chosen_by, reason=reason)
        trace = [{"step": "tool", "tool": "resolve_decision", "ok": True,
                  "decision_id": decision_id, "option_id": option_id}]
        return self._finalize(out, llm_used=False, roles=[], tool_trace=trace,
                              fallback=None)

    # ---------------- 校验入口 ----------------
    def check(self, query):
        out = self.run(query)
        se = validate_output(out)
        ce = verify_citations(out, set(out.get("retrieved_cids", [])), self.by_cid)
        for bad in check_value_fabricated(out, self.by_cid, self.tables_text, query):
            ce.append(("value_fabricated", bad))
        return out, se, ce

    def check_requirement(self, text):
        out = self.run_requirement(text)
        se = validate_output(out)
        ce = verify_citations(out, set(out.get("retrieved_cids", [])), self.by_cid)
        for bad in check_value_fabricated(out, self.by_cid, self.tables_text, text):
            ce.append(("value_fabricated", bad))
        return out, se, ce

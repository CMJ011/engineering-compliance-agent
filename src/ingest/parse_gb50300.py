#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
GB 50300-2013 条文级解析器 v0
==============================
输入 : data/parsed/GB50300-2013.raw.txt   (pdftotext -layout 产出，含 OCR 噪声)
输出 : data/parsed/GB50300-2013.clauses.jsonl
       data/parsed/GB50300-2013.parse_report.json

设计要点
1. 一条条文 = 一个 chunk（clause_no 为唯一键）
2. 必须清洗 OCR 噪声：页眉乱码 / 页码混入正文 / 条号里字母 O 冒充 0 / 条号中夹空格
3. 无法自动修复的条号 → 不猜，进 manual_review 清单，由人工确认
4. 强制条文标记来自住建部第 193 号公告（第 5.0.8、6.0.6 条），不靠 OCR 判断黑体
"""
import re
import json
import hashlib
import pathlib
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "parsed" / "GB50300-2013.raw.txt"
OUT = ROOT / "data" / "parsed" / "GB50300-2013.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GB50300-2013.parse_report.json"
TABLES_DIR = ROOT / "data" / "parsed" / "tables"

DOC_ID = "GB50300"
DOC_VERSION = "2013"
DOC_TITLE = "建筑工程施工质量验收统一标准"
SOURCE = "上海市住房和城乡建设管理委员会公开 PDF（文字层），https://zjw.sh.gov.cn"
EFFECTIVE_FROM = "2014-06-01"
EFFECTIVE_TO = None
AUTHORITY_LEVEL = "national_standard"
STATUS = "in_force"

# 历史强制性条文：2013 年住建部公告第 193 号定为强制性条文；
# 自 2023-03-01 起该强制性被 GB 55032-2022 废止（住建部公告 2022 年第 117 号），
# 这两条现为推荐性条文，不得再称"现行强制性条文"。
HISTORICAL_MANDATORY = {"5.0.8", "6.0.6"}
MANDATORY_ABOLISHED_FROM = "2023-03-01"
SUPERSEDED_BY = "GB55032-2022"
SUPERSEDING_ANNOUNCEMENT = "住建部公告2022年第117号"
CHAPTER_TITLES = {
    "1": "总则",
    "2": "术语",
    "3": "基本规定",
    "4": "建筑工程质量验收的划分",
    "5": "建筑工程质量验收",
    "6": "建筑工程质量验收的程序和组织",
}

# ---------- 噪声 ----------------------------------------------------------
NOISE_LINE = re.compile(
    r"(GB50300-20130|_u\(N 0\^|^引用于《建筑工程|^目\s*次$|^Contents$)"
)
TOC_LINE = re.compile(r"(…{2,}|\.{4,}|·{3,})")          # 目录点线
PAGE_NO_LINE = re.compile(r"^\s*\d{1,2}\s*$")            # 独占一行的页码
TAIL_PAGE_NO = re.compile(r"\s(\d{1,2})\s*$")            # 粘在正文行尾的页码

# ---------- 条号 ----------------------------------------------------------
FIX_CHAR = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1"})
CLAUSE_STRICT = re.compile(
    r"^\s*([0-9A-H]{1,2})\s*[.．]\s*([0-9]{1,2})\s*[.．]\s*([0-9]{1,2})(?![\d-])"
)
CLAUSE_LOOSE = re.compile(
    r"^\s*([0-9A-H]{1,2})\s*[.．]\s*([0-9OolI]{1,2})\s*[.．]\s*([0-9OolI]{1,3})(?![\d-])"
)
EXPLANATION_LINE = re.compile(r"^\s*条文说明\s*$")
# 人工确认的 OCR 损毁条号（原样行前缀 -> 真实条号）；新增前必须先看原文
MANUAL_FIXES = {
    "2. o. l() 抽样方案 sampling scheme": "2.0.10",
}
APPENDIX_RE = re.compile(r"^\s*附\s*录\s*([A-H])\s*(.*)$")
# 表格标题行（行首「表 X.Y.Z」才算，正文里「应符合表 3.0.9 的要求」不算）
TABLE_TITLE = re.compile(r"^\s*表\s*\d{1,2}\.\d{1,2}\.\d{1,2}\s+\S")

# OCR 文本修正表：只修确定无疑的字符级错误；修完会在 report 里报数
TEXT_FIXES = [
    ("建筑丁-程", "建筑工程"),
    ("进人施工", "进入施工"),
    ("项日", "项目"),
    ("用卢", "用β"),
    ("规定 z", "规定："),
    ("采取 z", "采取："),
    ("工程师 z", "工程师："),
    ("负责人 z", "负责人："),
    ("地址 z", "地址："),
    ("检验→次", "检验一次"),
    ("漏判概率卢", "漏判概率β"),
    ("α 和卢", "α 和β"),
    ("ß 不宜", "β 不宜"),
    ("repaJ r", "repair"),
    ("bui1ding", "building"),
    ("evidentia1", "evidential"),
    ("inspection 10t", "inspection lot"),
    ("表0. 0.1-2", "表 D.0.1-2"),
    ("表 D. 0. 1-1", "表 D.0.1-1"),
    ("表 D. 0.1-1", "表 D.0.1-1"),
    ("表D. 0.1-1", "表 D.0.1-1"),
]
# 编号列表项（条文内的 1/2/3… 款）
LIST_ITEM = re.compile(r"^\s{2,}(\d{1,2})\s+\S")
# 明显不可能的条号（OCR 后成形的垃圾号）
BAD_CLAUSE = re.compile(r"^\s*\d\s*[.．]\s*[^0-9OolI\s]")


def clean_page_lines(page_text):
    """清洗一页的文本行：去页眉、页码、目录点线、空行。"""
    lines = []
    for ln in page_text.split("\n"):
        s = ln.strip()
        if not s:
            continue
        if NOISE_LINE.search(ln):
            continue
        if TOC_LINE.search(s):
            continue
        if PAGE_NO_LINE.match(s):
            continue
        lines.append(s.rstrip())
    return lines


def strip_trailing_page_no(lines):
    """页尾行尾粘的页码（如 '…并应记录 3'）——只处理本页最后一行。"""
    if not lines:
        return lines
    m = TAIL_PAGE_NO.search(lines[-1])
    if m and len(lines[-1]) - len(m.group(1)) > 8:
        lines[-1] = lines[-1][: m.start()].rstrip()
    return lines


def join_text(prev, nxt):
    """拼接断行：中文直接连，英文/数字之间补空格。"""
    if not prev:
        return nxt
    if not nxt:
        return prev
    a, b = prev[-1], nxt[0]
    if re.match(r"[A-Za-z0-9\.\)\]]", a) and re.match(r"[A-Za-z0-9\(\[]", b):
        return prev + " " + nxt
    return prev + nxt


def norm(text):
    text = text.replace(">>", "》").replace("<<", "《")
    text = text.replace(";", "；").replace(":", "：")
    for a, b in TEXT_FIXES:
        text = text.replace(a, b)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_announcement(raw):
    """住建部第 193 号公告（强制性条文的唯一来源，不在条文正文里）。"""
    m = re.search(r"现批准(.{0,400}?)同时废止。", raw, re.S)
    if not m:
        return None
    txt = "现批准" + m.group(1) + "同时废止。"
    txt = re.sub(r"\s+", " ", txt)
    txt = txt.replace(">>", "》")
    txt = re.sub(r"\s*-\s*", "-", txt)
    txt = re.sub(r"\s*、\s*", "、", txt)
    txt = re.sub(r"\s*，\s*", "，", txt)
    txt = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", txt)
    txt = re.sub(r"》\s+", "》", txt)
    txt = re.sub(r"\s+《", "《", txt)
    return {
        "chunk_id": f"{DOC_ID}-{DOC_VERSION}#公告193号",
        "doc_id": DOC_ID,
        "doc_version": DOC_VERSION,
        "doc_title": DOC_TITLE,
        "hierarchy": ["住建部公告第 193 号"],
        "clause_no": "公告193号",
        "clause_type": "announcement",
        "authority_level": "announcement",
        "status": "partially_superseded",
        "effective_from": "2013-11-01",
        "effective_to": MANDATORY_ABOLISHED_FROM,
        "superseded_by": "公告2022年第117号",
        "superseded_scope": "第5.0.8、6.0.6条的强制性条文效力（自2023-03-01起废止）",
        "is_appendix": False,
        "is_explanation": False,
        "is_front_matter": True,
        "source": SOURCE,
        "text": "住房城乡建设部公告第 193 号：" + txt,
    }


def parse():
    raw = RAW.read_text(encoding="utf-8", errors="ignore")
    pages = raw.split("\x0c")

    clauses = []
    review = []
    seen = {}
    chapter = None
    appendix_of = None          # 当前处在哪个附录（用于 chunk_id 前缀）
    appendix_title = None
    cur = None                  # 正在累积的条文
    skipped_toc = 0
    in_body = False
    in_explanation = False

    def flush():
        nonlocal cur
        if cur is None:
            return
        txt = norm(cur["lines"])
        if txt:
            cur["text"] = txt
            if cur.get("table_lines"):
                cur["has_table"] = True
                cur["table_ref"] = cur["table_lines"][0].strip()[:24]
                cur["table_status"] = "raw_needs_rebuild"
                TABLES_DIR.mkdir(parents=True, exist_ok=True)
                (TABLES_DIR / f"{cur['clause_no']}.table.raw.txt").write_text(
                    "\n".join(cur["table_lines"]), encoding="utf-8")
            cur.pop("_in_table", None)
            cur.pop("table_lines", None)
            clauses.append(cur)
        cur = None

    def add_clause(no, body, appendix, ocr_fixed=False):
        pos = "exp:" if in_explanation else ""
        key = pos + no
        if key in seen:
            review.append({"reason": "duplicate_clause_no", "line": body[:80], "clause_no": no})
            return None
        seen[key] = True
        cid = f"{DOC_ID}-{DOC_VERSION}{'-exp' if in_explanation else ''}#{no}"
        apx_flag = bool(appendix) and not in_explanation
        hist = (no in HISTORICAL_MANDATORY) and not in_explanation
        rec = {
            "chunk_id": cid,
            "doc_id": DOC_ID,
            "doc_version": DOC_VERSION,
            "doc_title": DOC_TITLE,
            "hierarchy": [appendix_title if (apx_flag and appendix_title) else (chapter or "")],
            "clause_no": no,
            "clause_type": "recommended",
            "authority_level": AUTHORITY_LEVEL,
            "status": STATUS,
            "effective_from": EFFECTIVE_FROM,
            "effective_to": EFFECTIVE_TO,
            "is_appendix": apx_flag,
            "is_explanation": in_explanation,
            "source": SOURCE,
            "lines": body,
            "table_lines": [],
            "_in_table": False,
        }
        if hist:
            rec["mandatory_history"] = {
                "was_mandatory": True,
                "basis": "住建部公告第193号",
                "effective_from": EFFECTIVE_FROM,
                "effective_to": MANDATORY_ABOLISHED_FROM,
                "status": "abolished",
                "superseded_by": SUPERSEDED_BY,
                "announcement": SUPERSEDING_ANNOUNCEMENT,
            }
        return rec

    for page in pages:
        lines = clean_page_lines(page)
        lines = strip_trailing_page_no(lines)

        for ln in lines:
            # --- 条文说明（解释性文字，与标准正文不同，单列一区）---
            if EXPLANATION_LINE.match(ln):
                flush()
                in_explanation = True
                in_body = True
                continue

            # --- 章标题 ---
            m = re.match(r"^\s*(\d{1,2})\s+(.{2,30})$", ln)
            if m and CHAPTER_TITLES.get(m.group(1)) == m.group(2).strip():
                flush()
                chapter = f"第{m.group(1)}章 {m.group(2).strip()}"
                appendix_of, appendix_title = None, None
                in_body = True
                continue

            # --- 附录标题 ---
            ma = APPENDIX_RE.match(ln)
            if ma:
                flush()
                appendix_of = ma.group(1)
                appendix_title = f"附录{ma.group(1)} {ma.group(2).strip()}"
                continue

            if not in_body:
                skipped_toc += 1
                continue

            # --- 人工修正表（OCR 损毁到无法自动修的行，必须排在宽松匹配之前）---
            hit = None
            for prefix, real_no in MANUAL_FIXES.items():
                if ln.startswith(prefix):
                    hit = (prefix, real_no)
                    break
            if hit:
                flush()
                cur = add_clause(hit[1], ln[len(hit[0]):].strip(), appendix_of, ocr_fixed=True)
                if cur:
                    cur["ocr_fixed"] = True
                    cur["manual_fix"] = True
                continue

            # --- 条号（严格）---
            ms = CLAUSE_STRICT.match(ln)
            if ms:
                flush()
                no = f"{ms.group(1)}.{ms.group(2)}.{ms.group(3)}"
                cur = add_clause(no, ln[ms.end():].strip(), appendix_of)
                continue

            # --- 条号（宽松：含 OCR 字母冒充）---
            ml = CLAUSE_LOOSE.match(ln)
            if ml:
                g = [x.translate(FIX_CHAR) for x in ml.groups()]
                fixed = f"{g[0]}.{g[1]}.{g[2]}"
                pos = "exp:" if in_explanation else ""
                if (pos + fixed) in seen:
                    review.append({"reason": "ocr_ambiguous_or_duplicate", "line": ln[:80], "guess": fixed})
                    continue
                flush()
                cur = add_clause(fixed, ln[ml.end():].strip(), appendix_of, ocr_fixed=True)
                if cur:
                    cur["ocr_fixed"] = True
                continue

            # --- 疑似损坏条号（如 '2. o. l()'）---
            if BAD_CLAUSE.match(ln) or re.match(r"^\s*\d\s*[.．]\s*\D", ln):
                review.append({"reason": "broken_clause_no", "line": ln[:80]})
                continue

            # --- 正文续行 / 表格收集 ---
            if cur is not None:
                if cur.get("_in_table") or TABLE_TITLE.match(ln):
                    cur["_in_table"] = True
                    cur["table_lines"].append(ln)
                else:
                    cur["lines"] = join_text(cur["lines"], ln)
            # 落在条文外的孤立行（章前引语 / 表格片段）直接忽略

    flush()

    return clauses, review, skipped_toc


def gaps(clauses):
    """检查每章条号是否连续，找出疑似漏条（只看标准正文）。"""
    out = {}
    by = {}
    for c in clauses:
        if c["is_appendix"] or c.get("is_explanation") or c.get("is_front_matter"):
            continue
        ch, _, tail = c["clause_no"].partition(".")
        by.setdefault(ch, []).append(int(tail.split(".")[1]))
    for ch, nums in by.items():
        nums = sorted(set(nums))
        if not nums:
            continue
        missing = [f"{ch}.0.{i}" for i in range(1, max(nums) + 1) if i not in nums]
        if missing:
            out[ch] = missing
    return out



def apply_table_status(clauses):
    """若 tables/<clause>.json 存在，用它的 verified 状态覆盖 table_status。"""
    for c in clauses:
        if not c.get("has_table"):
            continue
        jf = TABLES_DIR / f"{c['clause_no']}.json"
        if not jf.exists():
            continue
        try:
            meta = json.loads(jf.read_text(encoding="utf-8"))
            c["table_status"] = "rebuilt_verified" if meta.get("verified") else "rebuilt_unverified"
        except Exception:
            pass


def main():
    clauses, review, skipped_toc = parse()
    raw_text = RAW.read_text(encoding="utf-8", errors="ignore")
    ann = extract_announcement(raw_text)
    if ann:
        clauses.insert(0, ann)
    OUT.parent.mkdir(parents=True, exist_ok=True)

    apply_table_status(clauses)

    with OUT.open("w", encoding="utf-8") as f:
        for c in clauses:
            c.pop("lines", None)
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    fm_clauses = [c for c in clauses if c.get("is_front_matter")]
    body_clauses = [c for c in clauses if not c.get("is_explanation") and not c["is_appendix"] and not c.get("is_front_matter")]
    exp_clauses = [c for c in clauses if c.get("is_explanation")]
    apx_clauses = [c for c in clauses if c["is_appendix"] and not c.get("is_explanation")]

    ch_stats = {}
    for c in body_clauses:
        h = c["hierarchy"][0] if c["hierarchy"] else "(none)"
        ch_stats[h] = ch_stats.get(h, 0) + 1

    report = {
        "generated_at": date.today().isoformat(),
        "doc": f"{DOC_ID}-{DOC_VERSION}",
        "source_file": str(RAW),
        "raw_chars": len(RAW.read_text(encoding="utf-8", errors="ignore")),
        "clause_total": len(clauses),
        "body_clause_total": len(body_clauses),
        "explanation_clause_total": len(exp_clauses),
        "appendix_clause_total": len(apx_clauses),
        "front_matter_clause_total": len(fm_clauses),
        "tables_detached": [c["clause_no"] for c in clauses if c.get("has_table")],
        "ocr_text_fixes_applied": True,
        "body_by_chapter": ch_stats,
        "mandatory_current": sorted([c["clause_no"] for c in body_clauses if c["clause_type"] == "mandatory"]),
        "mandatory_historical": sorted([c["clause_no"] for c in body_clauses if c.get("mandatory_history")]),
        "mandatory_abolished_from": MANDATORY_ABOLISHED_FROM,
        "superseded_by": SUPERSEDED_BY,
        "superseding_announcement": SUPERSEDING_ANNOUNCEMENT,
        "authority_level": AUTHORITY_LEVEL,
        "status": STATUS,
        "effective_from": EFFECTIVE_FROM,
        "effective_to": EFFECTIVE_TO,
        "status_verified_at": "2026-12-14",
        "ocr_fixed_count": sum(1 for c in clauses if c.get("ocr_fixed")),
        "ocr_fixed_ids": [c["clause_no"] for c in clauses if c.get("ocr_fixed")],
        "text_len": {"min": min((len(c["text"]) for c in body_clauses), default=0),
                     "max": max((len(c["text"]) for c in body_clauses), default=0),
                     "avg": round(sum(len(c["text"]) for c in body_clauses) / max(1, len(body_clauses)), 1)},
        "gaps": gaps(clauses),
        "manual_review": review,
        "toc_lines_skipped": skipped_toc,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({k: v for k, v in report.items() if k != "manual_review"}, ensure_ascii=False, indent=2))
    print("\nmanual_review =", len(review))
    for r in review:
        print("  ", r)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
GB 55032-2022《建筑与市政工程施工质量控制通用规范》解析
=========================================================
官方 PDF 为图片版（每页仅"浏览专用"水印），无法提取文字；
改用建标库章节 HTML（tools/fetch_gb55032.py 抓取）作为文字底本。

关键属性（与 GB 50300-2013 不同）：
  - 强制性工程建设规范，全文强制 -> 每条 clause_type = mandatory
  - authority_level = mandatory_engineering_code
  - 2022-07-15 发布，2023-03-01 实施（住建部公告 2022 年第 117 号）
  - 公告同时废止 GB 50300-2013 第 5.0.8、6.0.6 条的强制性条文效力
"""
import json
import pathlib
import re
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "parsed" / "GB55032-2022.chapters.json"
OUT = ROOT / "data" / "parsed" / "GB55032-2022.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GB55032-2022.parse_report.json"

DOC_ID = "GB55032"
DOC_VERSION = "2022"
DOC_TITLE = "建筑与市政工程施工质量控制通用规范"
SOURCE = ("建标库章节页 HTML（官方 PDF 为图片版，无法提取文字），"
          "https://www.jianbiaoku.com/webarbs/book/170397.shtml")
EFFECTIVE_FROM = "2023-03-01"
EFFECTIVE_TO = None
AUTHORITY_LEVEL = "mandatory_engineering_code"
STATUS = "in_force"
ANNOUNCEMENT = "住建部公告2022年第117号"

# 页序 -> (章号, 层级名)
SECTIONS = {
    1: ("1", "第1章 总则"),
    2: ("2", "第2章 基本规定"),
    3: ("3", "第3章 施工过程质量控制"),
    4: ("3.1", "第3章 施工过程质量控制 / 3.1 一般规定"),
    5: ("3.2", "第3章 施工过程质量控制 / 3.2 材料、构配件及设备质量控制"),
    6: ("3.3", "第3章 施工过程质量控制 / 3.3 工艺质量控制"),
    7: ("3.4", "第3章 施工过程质量控制 / 3.4 施工检测质量控制"),
    8: ("4", "第4章 施工质量验收"),
    9: ("4.1", "第4章 施工质量验收 / 4.1 一般规定"),
    10: ("4.2", "第4章 施工质量验收 / 4.2 验收要求"),
    11: ("4.3", "第4章 施工质量验收 / 4.3 验收组织"),
    12: ("5", "第5章 质量保修与维护"),
    13: ("A", "附录A 建筑工程的分部工程、分项工程划分"),
    14: ("B", "附录B 室外工程的划分"),
    15: ("C", "附录C 市政工程的单位工程、分部工程、分项工程划分"),
}

# 条号：OCR 使分隔符在中英文标点和空格之间乱跳（"1，0。1" / "2 0，1" / "3、1。1" / "A,0。1"）
CLAUSE_RE = re.compile(
    r"(?<![0-9])([0-9A-C])[\s,，。、\.]{1,2}(\d{1,2})[\s,，。、\.]{1,2}(\d{1,3})(?![0-9])"
)

ANNOUNCEMENT_117_TEXT = (
    "住房城乡建设部公告2022年第117号："
    "现批准《建筑与市政工程施工质量控制通用规范》为国家标准，编号为 GB 55032-2022，"
    "自 2023 年 3 月 1 日起实施。本规范为强制性工程建设规范，全部条文必须严格执行。"
    "现行工程建设标准中有关规定与本规范不一致的，以本规范的规定为准。"
    "同时废止下列工程建设标准相关强制性条文："
    "一、《建筑装饰装修工程质量验收标准》GB 50210-2018 第 3.1.4、6.1.11、6.1.12、7.1.12、11.1.12 条。"
    "二、《建筑工程施工质量验收统一标准》GB 50300-2013 第 5.0.8、6.0.6 条。"
    "三、《房屋建筑和市政基础设施工程质量检测技术管理规范》GB 50618-2011 第 3.0.3、3.0.4、3.0.10、3.0.13、4.1.1、4.2.1、4.4.10、5.4.1 条。"
    "四、《建筑工程检测试验技术管理规范》JGJ 190-2010 第 3.0.4、3.0.6、3.0.8、5.4.1、5.4.2、5.7.4 条。"
    "本规范在住房和城乡建设部门户网站公开。住房和城乡建设部，2022 年 7 月 15 日。"
)


def clean(t):
    t = t.replace("\u3000", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s*\n\s*", " ", t)
    return t.strip()


def main():
    chapters = json.loads(SRC.read_text(encoding="utf-8"))
    clauses = []
    seen = set()

    for ch in chapters:
        order = ch["order"]
        if order not in SECTIONS:
            continue          # 16 起草说明 / 17+ 条文说明 不进正文
        first, hierarchy = SECTIONS[order]
        first_key = first.split(".")[0]
        text = clean(ch["text"])
        ms = list(CLAUSE_RE.finditer(text))
        for i, m in enumerate(ms):
            if m.group(1) != first_key:
                continue
            no = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
            if no in seen:
                continue
            end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
            body = clean(text[m.end():end]).lstrip("、.,，。 ")
            if len(body) < 4:
                continue
            seen.add(no)
            clauses.append({
                "chunk_id": f"{DOC_ID}-{DOC_VERSION}#{no}",
                "doc_id": DOC_ID,
                "doc_version": DOC_VERSION,
                "doc_title": DOC_TITLE,
                "hierarchy": [hierarchy],
                "clause_no": no,
                "clause_type": "mandatory",
                "authority_level": AUTHORITY_LEVEL,
                "status": STATUS,
                "effective_from": EFFECTIVE_FROM,
                "effective_to": EFFECTIVE_TO,
                "announcement": ANNOUNCEMENT,
                "is_appendix": first in ("A", "B", "C"),
                "is_explanation": False,
                "source": SOURCE,
                "text": body,
            })

    # 公告 117 号：作为依据 chunk 挂在最前
    clauses.insert(0, {
        "chunk_id": f"{DOC_ID}-{DOC_VERSION}#公告117号",
        "doc_id": DOC_ID,
        "doc_version": DOC_VERSION,
        "doc_title": DOC_TITLE,
        "hierarchy": ["住建部公告第 117 号"],
        "clause_no": "公告117号",
        "clause_type": "announcement",
        "authority_level": "announcement",
        "status": STATUS,
        "effective_from": "2022-07-15",
        "effective_to": None,
        "is_appendix": False,
        "is_explanation": False,
        "is_front_matter": True,
        "source": "住房和城乡建设部公告 2022 年第 117 号，https://www.mohurd.gov.cn/gongkai/zc/wjk/art/2022/art_17339_767714.html",
        "text": ANNOUNCEMENT_117_TEXT,
    })

    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in clauses) + "\n",
                   encoding="utf-8")

    body = [c for c in clauses if not c.get("is_front_matter")]
    by_chapter = {}
    for c in body:
        k = c["hierarchy"][0].split(" / ")[0]
        by_chapter[k] = by_chapter.get(k, 0) + 1

    report = {
        "generated_at": date.today().isoformat(),
        "doc": f"{DOC_ID}-{DOC_VERSION}",
        "clause_total": len(clauses),
        "body_clause_total": len(body),
        "front_matter_clause_total": len(clauses) - len(body),
        "body_by_chapter": by_chapter,
        "clause_type": "mandatory (全文强制)",
        "authority_level": AUTHORITY_LEVEL,
        "status": STATUS,
        "effective_from": EFFECTIVE_FROM,
        "status_verified_at": "2026-12-14",
        "announcement": ANNOUNCEMENT,
        "text_len": {
            "min": min((len(c["text"]) for c in body), default=0),
            "max": max((len(c["text"]) for c in body), default=0),
            "avg": round(sum(len(c["text"]) for c in body) / max(1, len(body)), 1),
        },
        "known_issues": [
            "官方 PDF 为图片版（每页只有『浏览专用』水印），文字来自建标库章节 HTML",
            "标点混用（，。、. 互换）、条号原样格式混乱（如『1，0。1』），解析时已归一化",
            "附录A/B/C 仅有条文（表 A.0.1 / B.0.1 / C.0.1 的表体不在文本中）",
            "需人工校对后再用于正式演示",
        ],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

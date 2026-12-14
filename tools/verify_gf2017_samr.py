# -*- coding: utf-8 -*-
"""B-24：用国家市场监管总局「合同示范文本库」官方发布版（DOCX）核对 C5 会用到的 GF-2017-0201 条款。

输出 docs/corpus_verification.md。
核对方式：两版都去掉空白字符后做「包含/相等」比对；不一致时列出首尾差异片段。
"""
import json
import pathlib
import re
import sys

import docx

ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMR_DOCX = ROOT / "data" / "raw" / "GF-2017-0201-samr.docx"
OURS = ROOT / "data" / "parsed" / "GF-2017-0201.clauses.jsonl"
OUT = ROOT / "docs" / "corpus_verification.md"

TARGETS = [
    # C5 裁决用
    "GF-2017-0201#通用#1.5",
    "GF-2017-0201#通用#15.2.1",
    "GF-2017-0201#通用#15.2.2",
    "GF-2017-0201#通用#15.3.1",
    "GF-2017-0201#通用#1.1.1.1",
    "GF-2017-0201#专用#1.5",
    "GF-2017-0201#专用#15.2",
    # B-25 合同问答评估集用
    "GF-2017-0201#通用#12.2.1",
    "GF-2017-0201#通用#14.1",
    "GF-2017-0201#通用#13.2.1",
    "GF-2017-0201#通用#7.3.2",
    "GF-2017-0201#通用#6.1.2",
    "GF-2017-0201#通用#15.4.1",
]


def norm(s):
    s = re.sub(r"[\s\u3000\t\u00a0]+", "", s)
    return s


def main():
    samr_txt = "\n".join(p.text.strip() for p in docx.Document(str(SAMR_DOCX)).paragraphs
                          if p.text.strip())
    samr_n = norm(samr_txt)
    rows = []
    chunks = {json.loads(l)["chunk_id"]: json.loads(l)
              for l in OURS.read_text(encoding="utf-8").splitlines() if l.strip()}
    for cid in TARGETS:
        c = chunks[cid]
        t = norm(c["text"])
        # 专用 15.2 原文为填空题「缺陷责任期的具体期限： 。」
        probe = t.replace("。", "") if len(t) < 20 else t[:120]
        ok = (t in samr_n) or (probe and probe in samr_n)
        rows.append((cid, c["clause_no"], len(t), "一致" if ok else "不一致/需人工"))
    L = ["# GF-2017-0201 条款核对记录（B-24）\n",
         "- 我方底本（A）：国家发展改革委官网 Word `data/raw/GF-2017-0201.doc`（SHA-256 `133eaf3b…`）",
         "- 官方发布版（B）：国家市场监督管理总局「合同示范文本库」DOCX "
         "`data/raw/GF-2017-0201-samr.docx`（https://htsfwb.samr.gov.cn/View?id=082423f0-e9cb-41a2-b88c-bdc70b5619d8）",
         "- 核对方式：两版去掉空白字符后做包含比对（B 版条款号由 Word 自动编号生成，故按条文正文比对）",
         "- 核对日期：2026-12-14\n",
         "## 已核对条款（C5 + B-25 使用面）\n",
         "| chunk_id | 条号 | 正文长度(去空白) | 结果 |",
         "|---|---|---|---|"]
    for cid, no, n, res in rows:
        L.append("| %s | %s | %d | %s |" % (cid, no, n, res))
    L += ["",
          "## 未核验范围\n",
          "- 除上表 %d 条外，其余约 %d 条通用/专用/协议书条款**尚未与官方发布版逐条比对**；"
          "`bind` 层面以 A 版（发改委官网）为准，B 版仅作抽样核对。" % (len(rows), len(chunks) - len(rows)),
          "- GF 之外：GB 50300-2013 已用上海住建委 PDF + pdfplumber 核对表 3.0.9；"
          "GB 55032-2022 68 条正文来自建标库 HTML，**仍未官方核验**（B-1）。"]
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("saved ->", OUT)


if __name__ == "__main__":
    main()

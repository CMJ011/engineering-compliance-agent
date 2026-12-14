# -*- coding: utf-8 -*-
"""解析 GF-2017-0201《建设工程施工合同（示范文本）》：协议书 / 通用条款 / 专用条款 条文级切块。

输入：data/parsed/GF-2017-0201.raw.txt（由 tools/doc_text.py 从官方 .doc 提取）
输出：
  data/parsed/GF-2017-0201.clauses.jsonl
  data/parsed/GF-2017-0201.parse_report.json

切块口径：取「叶子条款」（无更深一级子条款）为一个 chunk；纯标题（有子条款）不单独成块。
chunk_id = GF-2017-0201#{协议|通用|专用}#{clause_no}
"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "parsed" / "GF-2017-0201.raw.txt"
OUT = ROOT / "data" / "parsed" / "GF-2017-0201.clauses.jsonl"
REPORT = ROOT / "data" / "parsed" / "GF-2017-0201.parse_report.json"

DOC_ID = "GF2017"
DOC_TITLE = "建设工程施工合同（示范文本）"
DOC_VERSION = "2017"
SOURCE = ("国家发展改革委官网 标准文本栏目 Word 文档 "
          "https://www.ndrc.gov.cn/xwdt/ztzl/gbmjcbzc/zfjsb/201801/P020191205538277820810.doc")
EFFECTIVE_FROM = "2017-10-01"

NUM = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,3})\s*\.?\s*(.*)$")
AGR = re.compile(r"^\s*([一二三四五六七八九十]+)、\s*(.+)$")


def _clean(s):
    s = re.sub(r"[-]", "", s)      # 去掉 Word 填空方框字符（私有区）
    return re.sub(r"\s+", " ", s).strip()


def _section(text, header):
    """取标题 header 与下一个『第X部分/附件』之间的正文（用 rfind 跳过目录）。"""
    idx = text.rfind(header)
    if idx < 0:
        raise ValueError("section not found: %s" % header)
    body_start = idx + len(header)
    if header.startswith("第三部分"):
        end = text.rfind("\n附件\n")
        return text[body_start:end]
    m = re.search(r"\n(第[一二三]部分 [^\n]+)\n", text[body_start:] + "\n")
    if not m:
        raise ValueError("next section not found after %s" % header)
    return text[body_start:body_start + m.start()]


def parse_numbered(seg, top_allowed=None):
    """按层级编号切段。

    规则：只接受「父编号已出现过」的行，一级条款必须从 1 起顺序出现，
    防止把正文里的数字列表（1. …）当成条款。
    """
    allowed = set(range(1, 21)) if top_allowed is None else set(top_allowed)
    items, seen, top_seen, cur = [], set(), [], None
    for raw_line in seg.split("\n"):
        line = raw_line.rstrip()
        if not line.strip():
            continue
        m = NUM.match(line)
        ok = False
        if m:
            no, rest = m.group(1), m.group(2)
            depth = no.count(".") + 1
            if depth == 1:
                n = int(no)
                ok = (n in allowed and n > (top_seen[-1] if top_seen else 0)
                      and bool(rest) and len(rest) <= 30
                      and rest[-1] not in "。，；、,.;")
                if ok:
                    top_seen.append(n)
            else:
                ok = no.rsplit(".", 1)[0] in seen
        if ok:
            seen.add(no)
            cur = {"no": no, "rest": _clean(rest), "lines": []}
            items.append(cur)
        elif cur is not None:
            cur["lines"].append(line.strip())

    by_no = {it["no"]: it for it in items}
    for it in items:
        it["children"] = []
    for it in items:
        if "." in it["no"]:
            p = it["no"].rsplit(".", 1)[0]
            if p in by_no:
                by_no[p]["children"].append(it["no"])
    for it in items:
        body = " ".join(it["lines"]).strip()
        rest = it["rest"]
        # 短标题（无冒号、≤20 字）且有正文行：标题与正文分开；否则整行都是条文正文
        if body and len(rest) <= 20 and "：" not in rest and ":" not in rest:
            it["title"] = rest
            it["text"] = _clean(body)
        else:
            it["title"] = _short_title(rest)
            it["text"] = _clean(rest + " " + body)
        it["is_leaf"] = not it["children"]
        it["all_nos"] = [it["no"]] + it["children"]
    return items


def parse_agreement(seg):
    items, cur = [], None
    for raw_line in seg.split("\n"):
        line = raw_line.rstrip()
        m = AGR.match(line)
        if m:
            cur = {"no": m.group(1), "title": _clean(m.group(2))[:40], "lines": []}
            items.append(cur)
        elif cur is not None and line.strip():
            cur["lines"].append(line.strip())
    out = []
    for it in items:
        out.append((it["no"], it["title"],
                    _clean(" ".join(it["lines"]))))
    return out


def _chunk(part, clause_no, title, text, hierarchy, clause_type, chunk_id):
    return {
        "chunk_id": chunk_id,
        "doc_id": DOC_ID,
        "doc_version": DOC_VERSION,
        "doc_title": DOC_TITLE,
        "part": part,
        "hierarchy": hierarchy,
        "clause_no": clause_no,
        "title": title,
        "clause_type": clause_type,
        "authority_level": "model_contract",
        "source_type": "contract_template",
        "binding_status": "template",
        "not_automatically_binding": True,
        "binding_note": "示范文本仅作模板；对具体项目有约束力以当事人签署的合同文件为准",
        "status": "in_force",
        "effective_from": EFFECTIVE_FROM,
        "effective_to": None,
        "supersedes": "GF-2013-0201",
        "is_front_matter": False,
        "source": SOURCE,
        "text": text,
    }


def _short_title(rest, n=36):
    label = rest.split("：")[0].split(":")[0].strip()
    return (label if len(label) <= n else label[:n])


def main():
    txt = RAW.read_text(encoding="utf-8")

    i0 = txt.find("说  明")
    i_toc = txt.find("目  录")
    note_text = _clean(txt[i0 + 3:i_toc]) if i0 >= 0 and i_toc > i0 else ""

    agr = parse_agreement(_section(txt, "第一部分 合同协议书"))
    gen = parse_numbered(_section(txt, "第二部分 通用合同条款"))
    gen_top_allowed = [int(it["no"]) for it in gen if "." not in it["no"]]
    spec = parse_numbered(_section(txt, "第三部分 专用合同条款"),
                          top_allowed=gen_top_allowed)

    gen_titles = {it["no"]: _short_title(it["rest"]) for it in gen if "." not in it["no"]}
    gen_sec_titles = {it["no"]: _short_title(it["rest"]) for it in gen
                      if it["no"].count(".") == 1}

    chunks = []
    if note_text:
        chunks.append({
            **_chunk("说明", "说明", "示范文本说明", note_text, ["说明"],
                     "front_matter", "GF-2017-0201#说明"),
            "is_front_matter": True,
        })

    for no, title, body in agr:
        if not body:
            continue
        chunks.append(_chunk("合同协议书", no, title, body,
                             ["合同协议书", "%s、%s" % (no, title)],
                             "agreement", "GF-2017-0201#协议#%s" % no))

    gen_chunks, spec_chunks = {}, {}

    def _collect(items, part, short, ctype, store):
        for it in items:
            if not it["is_leaf"]:
                continue
            body = it["text"]
            if len(body) < 2:
                continue
            no = it["no"]
            lvl1 = no.split(".")[0]
            lvl2 = ".".join(no.split(".")[:2])
            hier = [part,
                    "%s. %s" % (lvl1, gen_titles.get(lvl1, "")),
                    "%s %s" % (lvl2, gen_sec_titles.get(lvl2, ""))]
            store[no] = _chunk(part, no, _short_title(it["rest"]), body, hier,
                               ctype, "GF-2017-0201#%s#%s" % (short, no))

    _collect(gen, "通用合同条款", "通用", "general_condition", gen_chunks)
    _collect(spec, "专用合同条款", "专用", "special_condition", spec_chunks)
    for c in spec_chunks.values():
        c["blank_template"] = True
        c["binding_note"] = "专用条款为空白填空模板；未填写时不构成对通用条款的覆盖/修改"

    for no, c in gen_chunks.items():
        if no in spec_chunks:
            c["paired_special"] = spec_chunks[no]["chunk_id"]
    for no, c in spec_chunks.items():
        if no in gen_chunks:
            c["paired_general"] = gen_chunks[no]["chunk_id"]
        else:
            sec = next((it for it in gen if it["no"] == no), None)
            if sec is not None:
                c["paired_general_section"] = "GF-2017-0201#通用#%s" % no
                c["paired_general_children"] = list(sec["children"])

    chunks.extend(gen_chunks.values())
    chunks.extend(spec_chunks.values())

    with OUT.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    gen_nos = list(gen_chunks)
    spec_nos = list(spec_chunks)
    dup_gen = sorted({n for n in gen_nos if gen_nos.count(n) > 1})
    dup_spec = sorted({n for n in spec_nos if spec_nos.count(n) > 1})
    paired = set(gen_chunks) & set(spec_chunks)
    report = {
        "doc_id": DOC_ID,
        "source": SOURCE,
        "total_chunks": len(chunks),
        "agreement_chunks": sum(1 for c in chunks if c["part"] == "合同协议书"),
        "general_chunks": len(gen_chunks),
        "special_chunks": len(spec_chunks),
        "front_matter_chunks": 1 if note_text else 0,
        "general_top_level": sorted({n.split(".")[0] for n in gen_nos}, key=int),
        "special_top_level": sorted({n.split(".")[0] for n in spec_nos}, key=int),
        "special_missing_top_level": sorted(
            set(gen_titles) - {n.split(".")[0] for n in spec_nos}, key=int),
        "duplicate_general": dup_gen,
        "duplicate_special": dup_spec,
        "paired_clause_count": len(paired),
        "special_without_general_leaf": sorted(set(spec_chunks) - paired),
        "special_paired_to_general_section": sorted(
            c["clause_no"] for c in spec_chunks.values()
            if not c.get("paired_general") and c.get("paired_general_section")),
        "special_unpaired": sorted(
            c["clause_no"] for c in spec_chunks.values()
            if not c.get("paired_general") and not c.get("paired_general_section")),
        "general_without_special": len(set(gen_chunks) - paired),
        "depth_distribution_general": {},
        "note": "叶子条款切块；纯标题不成块；专用↔通用按同编号配对",
    }
    from collections import Counter
    report["depth_distribution_general"] = dict(Counter(n.count(".") + 1 for n in gen_nos))
    report["depth_distribution_special"] = dict(Counter(n.count(".") + 1 for n in spec_nos))
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    slim = {k: v for k, v in report.items() if not isinstance(v, list) or len(v) < 10}
    print(json.dumps(slim, ensure_ascii=False, indent=2))
    print("dups:", dup_gen, dup_spec)


if __name__ == "__main__":
    main()

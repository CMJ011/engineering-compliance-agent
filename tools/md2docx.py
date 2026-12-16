# -*- coding: utf-8 -*-
"""
markdown -> docx (中文排版优化)
用法: python md2docx.py input.md output.docx "文档标题"
"""
import re
import sys
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

CN_BODY = "宋体"
CN_HEAD = "微软雅黑"
MONO = "Consolas"

C_H1 = RGBColor(0x1F, 0x3A, 0x5F)
C_H2 = RGBColor(0x1F, 0x4E, 0x79)
C_H3 = RGBColor(0x2E, 0x54, 0x72)
C_H4 = RGBColor(0x38, 0x38, 0x38)
C_GRAY = RGBColor(0x59, 0x59, 0x59)

EMOJI_MAP = {
    "\u26a0\ufe0f": "\u25b2", "\u26a0": "\u25b2",
    "\u2714\ufe0f": "\u221a", "\u2714": "\u221a",
    "\u2718": "\u00d7", "\u2705": "\u221a", "\u274c": "\u00d7",
    "\u27e8": "\u3010", "\u27e9": "\u3011",
}


def clean(text):
    for k, v in EMOJI_MAP.items():
        text = text.replace(k, v)
    return text


def set_run_font(run, cn=CN_BODY, size=None, bold=None, color=None, mono=False):
    if mono:
        run.font.name = MONO
        run._element.rPr.rFonts.set(qn("w:eastAsia"), MONO)
    else:
        run.font.name = cn
        rPr = run._element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.append(rFonts)
        rFonts.set(qn("w:ascii"), cn)
        rFonts.set(qn("w:hAnsi"), cn)
        rFonts.set(qn("w:eastAsia"), cn)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


INLINE_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def add_inline(p, text, size=10.5, bold=False, color=None):
    text = clean(text)
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            r = p.add_run(part[2:-2])
            set_run_font(r, size=size, bold=True, color=color)
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            r = p.add_run(part[1:-1])
            set_run_font(r, size=size - 0.5, bold=bold, color=RGBColor(0xC7, 0x25, 0x4E), mono=True)
        elif part.startswith("[") and "](" in part:
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            r = p.add_run(m.group(1) if m else part)
            set_run_font(r, size=size, bold=bold, color=color)
        else:
            r = p.add_run(part)
            set_run_font(r, size=size, bold=bold, color=color)


def shade_para(p, fill):
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)


def para_border(p, side="left", color="B7C9DE", sz=18, space=8):
    pPr = p._p.get_or_add_pPr()
    pbdr = pPr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        pPr.append(pbdr)
    el = OxmlElement("w:" + side)
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(sz))
    el.set(qn("w:space"), str(space))
    el.set(qn("w:color"), color)
    pbdr.append(el)


def shade_cell(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def mark_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def style_heading(doc, name, size, color, before, after, bold=True):
    st = doc.styles[name]
    st.font.name = CN_HEAD
    st.font.size = Pt(size)
    st.font.bold = bold
    st.font.color.rgb = color
    rPr = st.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        rFonts.set(qn(attr), CN_HEAD)
    pf = st.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.keep_with_next = True
    pf.line_spacing = 1.25


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p.add_run("\u2014 ")
    set_run_font(r1, size=9, color=C_GRAY)
    run = p.add_run()
    set_run_font(run, size=9, color=C_GRAY)
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " PAGE "
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1); run._r.append(it); run._r.append(f2)
    r2 = p.add_run(" \u2014")
    set_run_font(r2, size=9, color=C_GRAY)


def is_table_sep(line):
    s = line.strip()
    if not s.startswith("|"):
        return False
    return bool(re.match(r"^\|[\s:|-]+\|?$", s)) and "-" in s


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def add_cover(doc, cover):
    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(cover.get("title", ""))
    set_run_font(r, cn=CN_HEAD, size=30, bold=True, color=C_H1)

    if cover.get("subtitle"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(10)
        r = p.add_run(cover["subtitle"])
        set_run_font(r, cn=CN_HEAD, size=14, color=RGBColor(0x44, 0x5A, 0x72))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(24)
    para_border(p, "bottom", "1F3A5F", 12, 1)
    p.add_run("").font.size = Pt(2)

    for line in cover.get("meta", []):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(0)
        add_inline(p, line, size=10.5, color=RGBColor(0x33, 0x33, 0x33))

    for _ in range(6):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(cover.get("footer", ""))
    set_run_font(r, cn=CN_HEAD, size=10, color=C_GRAY)

    doc.add_page_break()


def build(src, out, title=None, cover=None):
    with open(src, "r", encoding="utf-8") as f:
        lines = f.read().split("\n")

    doc = Document()

    # 页面设置
    for s in doc.sections:
        s.top_margin = Cm(2.2)
        s.bottom_margin = Cm(2.2)
        s.left_margin = Cm(2.4)
        s.right_margin = Cm(2.2)
        add_page_number(s)

    # 正文默认样式
    normal = doc.styles["Normal"]
    normal.font.name = CN_BODY
    normal.font.size = Pt(10.5)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts"); rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        rFonts.set(qn(attr), CN_BODY)
    normal.paragraph_format.line_spacing = 1.45
    normal.paragraph_format.space_after = Pt(4)

    style_heading(doc, "Heading 1", 19, C_H1, 22, 10)
    style_heading(doc, "Heading 2", 15, C_H2, 16, 8)
    style_heading(doc, "Heading 3", 12.5, C_H3, 12, 6)
    style_heading(doc, "Heading 4", 11, C_H4, 10, 4)

    for sname in ("List Bullet", "List Number"):
        st = doc.styles[sname]
        st.font.name = CN_BODY
        st.font.size = Pt(10.5)
        st.paragraph_format.space_after = Pt(2)
        st.paragraph_format.line_spacing = 1.4

    if cover:
        add_cover(doc, cover)

    i = 0
    in_code = False
    code_buf = []

    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip("\n")
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_buf = []
            else:
                in_code = False
                cn_heavy = False
                for cl in code_buf:
                    if any("\u4e00" <= ch <= "\u9fff" for ch in cl):
                        cn_heavy = True
                        break
                for cl in code_buf:
                    p = doc.add_paragraph()
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.15
                    p.paragraph_format.left_indent = Cm(0.3 if cn_heavy else 0.5)
                    p.paragraph_format.right_indent = Cm(0.2)
                    shade_para(p, "F4F5F7")
                    r = p.add_run(clean(cl) if cl else " ")
                    if cn_heavy:
                        set_run_font(r, size=9.2, mono=False, color=RGBColor(0x1F, 0x1F, 0x1F))
                    else:
                        set_run_font(r, size=8.8, mono=True, color=RGBColor(0x2B, 0x2B, 0x2B))
                # 代码块后留白
                sp = doc.add_paragraph()
                sp.paragraph_format.space_after = Pt(0)
                sp.paragraph_format.space_before = Pt(0)
                sp.paragraph_format.line_spacing = 1.0
                for r in sp.runs:
                    r.font.size = Pt(4)
                sp.add_run("").font.size = Pt(4)
            i += 1
            continue

        if in_code:
            code_buf.append(line)
            i += 1
            continue

        # 空行
        if not stripped:
            i += 1
            continue

        # 表格
        if stripped.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            if len(block) >= 2 and is_table_sep(block[1]):
                header = split_row(block[0])
                rows = [split_row(b) for b in block[2:] if not is_table_sep(b)]
                ncol = len(header)
                table = doc.add_table(rows=1, cols=ncol)
                table.style = "Table Grid"
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                table.autofit = False
                tblPr = table._tbl.tblPr
                tblW = OxmlElement("w:tblW")
                tblW.set(qn("w:w"), "5000")
                tblW.set(qn("w:type"), "pct")
                tblPr.append(tblW)
                layout = OxmlElement("w:tblLayout")
                layout.set(qn("w:type"), "fixed")
                tblPr.append(layout)
                hdr = table.rows[0]
                mark_header_row(hdr)
                for ci, txt in enumerate(header):
                    cell = hdr.cells[ci]
                    cell.text = ""
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(1)
                    p.paragraph_format.space_before = Pt(1)
                    p.paragraph_format.line_spacing = 1.2
                    add_inline(p, txt, size=9.5, bold=True, color=C_H1)
                    shade_cell(cell, "E9EFF7")
                for r in rows:
                    cells = table.add_row().cells
                    for ci in range(ncol):
                        txt = r[ci] if ci < len(r) else ""
                        cell = cells[ci]
                        cell.text = ""
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_after = Pt(1)
                        p.paragraph_format.space_before = Pt(1)
                        p.paragraph_format.line_spacing = 1.25
                        add_inline(p, txt, size=9.5)
                # 按内容长度分配列宽（可用宽度 16.4cm）
                avail = 16.4
                weights = []
                for ci in range(ncol):
                    lens = [len(header[ci])] + [len(r[ci]) for r in rows if ci < len(r)]
                    weights.append(max(4.0, sum(lens) / max(1, len(lens))))
                tot = sum(weights)
                cw = [avail * w / tot for w in weights]
                scale = avail / sum(cw)
                cw = [c * scale for c in cw]
                for row in table.rows:
                    for ci in range(ncol):
                        row.cells[ci].width = Cm(cw[ci])

                sp = doc.add_paragraph()
                sp.paragraph_format.space_after = Pt(2)
                sp.paragraph_format.line_spacing = 1.0
                sp.add_run("").font.size = Pt(5)
            continue

        # 标题
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            if level == 1 and title and text == title:
                pass  # 首页标题后面单独处理
            p = doc.add_paragraph(style="Heading %d" % min(level, 4))
            add_inline(p, text, size={1: 19, 2: 15, 3: 12.5, 4: 11}.get(level, 11),
                       bold=True, color={1: C_H1, 2: C_H2, 3: C_H3}.get(level, C_H4))
            i += 1
            continue

        # 水平线
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(6)
            para_border(p, "bottom", "D0D7E2", 6, 1)
            p.add_run("").font.size = Pt(2)
            i += 1
            continue

        # 引用块
        if stripped.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.right_indent = Cm(0.3)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.4
            shade_para(p, "FBF7EC")
            para_border(p, "left", "D9B66B", 18, 6)
            add_inline(p, " ".join([b for b in buf if b]), size=10, color=RGBColor(0x5A, 0x46, 0x1E))
            continue

        # 无序列表
        m = re.match(r"^(\s*)[-*+]\s+(.*)$", line)
        if m:
            indent = len(m.group(1))
            text = m.group(2)
            style_name = "List Bullet" if indent < 2 else "List Bullet 2"
            try:
                p = doc.add_paragraph(style=style_name)
            except KeyError:
                p = doc.add_paragraph(style="List Bullet")
            if indent >= 2:
                p.paragraph_format.left_indent = Cm(1.6)
            add_inline(p, text, size=10)
            i += 1
            continue

        # 有序列表
        m = re.match(r"^(\s*)(\d+)[.)]\s+(.*)$", line)
        if m:
            text = m.group(3)
            p = doc.add_paragraph(style="List Number")
            add_inline(p, text, size=10)
            i += 1
            continue

        # 普通段落
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0.0)
        add_inline(p, stripped, size=10.5)
        i += 1

    doc.save(out)
    return out


if __name__ == "__main__":
    src = sys.argv[1]
    out = sys.argv[2]
    title = sys.argv[3] if len(sys.argv) > 3 else None
    build(src, out, title)
    print("OK ->", out)

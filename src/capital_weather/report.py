#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""报告模板：按《写作模板》的格式规范实现，两份报告共用。

格式依据（来自质量模板"格式规范速查"）：
  A4 纵向，四边 2.54cm，页眉页脚 1.5cm
  中文思源宋体，英文与数字 TeX Gyre Termes（Times 的开源等价，字形一致、许可干净）
  正文 小四 12pt，固定行距 22 磅，首行缩进 2 字符，两端对齐
  一级标题 三号 16pt 加粗、每章另起一页、下方细线；二级 四号 14pt；三级 小四加粗
  表格 表题在上居中五号加粗；表内五号、固定行距 16 磅；深蓝表头、隔行浅底、跨页重复表头
  图片 图题在下居中五号加粗；宽 ≤15.9cm；图下方配"图表解读"框

五种元素（模板的约定）：
  写作指引 绿框（提交前删） / 占位内容 黄底 / 示例文字 普通正文
  图表解读 蓝框 / 结论框 深蓝或橙框
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# ── 配色：主色取自项目主题图，深蓝沿用模板的公文感 ──────────────────
NAVY = "1F3864"        # 模板深蓝：表头、色块条
NAVY_LIGHT = "E8EDF5"  # 隔行浅底
RED = "9E2B22"         # 章标题深红（可莉帽色暗部）
RED_BRIGHT = "C84838"  # 强调（可莉衣服）
INK = "1A1A1A"         # 正文
MUTED = "595959"       # 次要文字
GREEN = "2E7D5B"       # 写作指引框
BLUE = "2F5C8F"        # 图表解读框
ORANGE = "C05621"      # 结论框（橙）
GOLD_BG = "FFF2CC"     # 占位黄底

# ── 字体：中文思源宋体，西文 TeX Gyre Termes ─────────────────────────
CN = "Noto Serif CJK SC"
EN = "TeX Gyre Termes"
CN_SANS = "Source Han Sans SC"

# ── 字号（磅）────────────────────────────────────────────────────────
SZ_BODY = 12       # 小四
SZ_H1 = 16         # 三号
SZ_H2 = 14         # 四号
SZ_H3 = 12         # 小四
SZ_TABLE = 10.5    # 五号
SZ_CAPTION = 10.5  # 五号
SZ_SMALL = 9       # 小五

LINE_BODY = 22     # 固定行距 22 磅
LINE_TABLE = 16    # 表内固定行距 16 磅

PAGE_W, PAGE_H = Cm(21), Cm(29.7)
MARGIN = Cm(2.54)
CONTENT_W = 15.92  # 21 − 2.54×2
FIG_MAX_W = 13.6


# ── 底层 ──────────────────────────────────────────────────────────────
def set_font(run, size=None, bold=False, color=INK, *, cn=CN, en=EN,
             italic=False):
    """中英文字体分开设：中文走 eastAsia，西文走 ascii/hAnsi。"""
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:ascii"), en)
    rf.set(qn("w:hAnsi"), en)
    rf.set(qn("w:eastAsia"), cn)
    rf.set(qn("w:cs"), en)
    if size:
        run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def shade(cell, hexv):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hexv)
    tc_pr.append(shd)


def borders(cell, **kw):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        spec = kw.get(side)
        if spec is None:
            el.set(qn("w:val"), "nil")
        else:
            sz, color = spec
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        tc_b.append(el)
    tc_pr.append(tc_b)


def hrule(paragraph, hexv, size=8):
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single")
    b.set(qn("w:sz"), str(size))
    b.set(qn("w:space"), "4")
    b.set(qn("w:color"), hexv)
    pbdr.append(b)
    ppr.append(pbdr)


def exact_line(p, pt=LINE_BODY):
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(pt)


def keep_with_next(p):
    p.paragraph_format.keep_with_next = True


# ── 文档 ──────────────────────────────────────────────────────────────
def new_doc() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = PAGE_W, PAGE_H
    sec.top_margin = sec.bottom_margin = MARGIN
    sec.left_margin = sec.right_margin = MARGIN
    sec.header_distance = Cm(1.5)
    sec.footer_distance = Cm(1.5)
    # 首页页眉单独设，用来放封面背景图
    sec.different_first_page_header_footer = True

    n = doc.styles["Normal"]
    n.font.size = Pt(SZ_BODY)
    n.font.name = EN
    n._element.rPr.rFonts.set(qn("w:eastAsia"), CN)
    n.paragraph_format.space_after = Pt(0)
    n.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    n.paragraph_format.line_spacing = Pt(LINE_BODY)
    return doc


def cover_background(doc, img_path, width_cm=21.0):
    """把图锚定在首页页眉、置于文字之后，做成真正的背景而不是贴图。

    behindDoc=1 让图片在文字下层，所以标题压上去不会被挡。
    只出现在首页（different_first_page_header_footer）。
    """
    sec = doc.sections[0]
    hdr = sec.first_page_header
    p = hdr.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(img_path), width=Cm(width_cm))

    # 取出刚插入的 inline 图形，改成锚定 + 置于文字后
    drawing = run._element.find(qn("w:drawing"))
    inline = drawing.find(qn("wp:inline"))
    if inline is None:
        return
    anchor = OxmlElement("wp:anchor")
    for k, v in {"distT": "0", "distB": "0", "distL": "0", "distR": "0",
                 "simplePos": "0", "relativeHeight": "1", "behindDoc": "1",
                 "locked": "0", "layoutInCell": "1", "allowOverlap": "1"}.items():
        anchor.set(k, v)
    sp = OxmlElement("wp:simplePos")
    sp.set("x", "0")
    sp.set("y", "0")
    anchor.append(sp)
    for tag, rel in (("wp:positionH", "page"), ("wp:positionV", "page")):
        pos = OxmlElement(tag)
        pos.set("relativeFrom", rel)
        off = OxmlElement("wp:posOffset")
        off.text = "0"
        pos.append(off)
        anchor.append(pos)
    for child in list(inline):
        anchor.append(child)
    drawing.remove(inline)
    drawing.append(anchor)


def header_text(doc, left_text, right_text):
    """第 2 页起的页眉：左标题、右密级版本，下方一条细线。"""
    sec = doc.sections[0]
    hdr = sec.header
    p = hdr.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    # 用制表位把右侧文字推到版心右边界
    tabs = p.paragraph_format.tab_stops
    tabs.add_tab_stop(Cm(CONTENT_W), 2)          # 2 = RIGHT
    set_font(p.add_run(left_text), SZ_SMALL, False, MUTED)
    p.add_run("\t")
    set_font(p.add_run(right_text), SZ_SMALL, False, MUTED)
    hrule(p, NAVY, 6)


def footer_page(doc):
    """页脚：居中页码。"""
    sec = doc.sections[0]
    for f in (sec.footer, sec.first_page_footer):
        p = f.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        run._element.addnext(fld)
        set_font(run, SZ_SMALL, False, MUTED)


# ── 五种元素 ──────────────────────────────────────────────────────────
def guide_box(doc, text):
    """写作指引：绿色竖条框。提交前应删除（本报告保留供自查）。"""
    _bar_box(doc, "写作指引", text, GREEN, "F3F9F5", small=True)


def figure_read_box(doc, kan, kandao, weishenme, suoyi):
    """图表解读：蓝色竖条框，四要素。"""
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))
    c = t.cell(0, 0)
    shade(c, "F4F7FB")
    borders(c, left=(18, BLUE))
    p = c.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.3)
    set_font(p.add_run("图表解读"), SZ_SMALL + 0.5, True, BLUE)
    for label, txt in (("看什么　", kan), ("看到什么　", kandao),
                       ("为什么　", weishenme), ("所以呢　", suoyi)):
        q = c.add_paragraph()
        q.paragraph_format.left_indent = Cm(0.3)
        q.paragraph_format.space_after = Pt(1)
        exact_line(q, 16)
        set_font(q.add_run(label), SZ_SMALL + 0.5, True, BLUE)
        set_font(q.add_run(txt), SZ_SMALL + 0.5, False, INK)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    exact_line(spacer, 10)


def conclusion_box(doc, text, *, kind="navy"):
    """结论框：深蓝或橙色竖条。"""
    fill, bar = (("EAF0F8", NAVY) if kind == "navy" else ("FDF1E8", ORANGE))
    _bar_box(doc, "结论", text, bar, fill, small=False)


def _bar_box(doc, title, text, bar, fill, *, small):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = t.cell(0, 0)
    shade(c, fill)
    borders(c, left=(18, bar))
    p = c.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.left_indent = Cm(0.3)
    exact_line(p, 18 if small else 20)
    set_font(p.add_run(title), SZ_SMALL + 0.5, True, bar)
    set_font(p.add_run("　" + text), SZ_BODY - 0.5, False, INK)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    exact_line(spacer, 10)


# ── 标题与正文 ────────────────────────────────────────────────────────
def h1(doc, number, text, *, new_page=True):
    p = doc.add_paragraph()
    if new_page:
        # 用"段前分页"而不是插分页符：封面刚好占满一页时，插分页符会多出一张空白页
        p.paragraph_format.page_break_before = True
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    exact_line(p, 26)
    keep_with_next(p)
    set_font(p.add_run(f"{number}　{text}"), SZ_H1, True, RED, cn=CN_SANS)
    hrule(p, RED, 8)
    return p


def h2(doc, number, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    exact_line(p, 22)
    keep_with_next(p)
    set_font(p.add_run(f"{number}　{text}"), SZ_H2, True, INK, cn=CN_SANS)
    return p


def h3(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    exact_line(p, 22)
    keep_with_next(p)
    set_font(p.add_run(text), SZ_H3, True, INK, cn=CN_SANS)
    return p


def body(doc, text, *, indent=True, align_justify=True):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    exact_line(p, LINE_BODY)
    if indent:
        p.paragraph_format.first_line_indent = Pt(SZ_BODY * 2)
    if align_justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_font(p.add_run(text), SZ_BODY, False, INK)
    return p


def rich(doc, parts, *, indent=True):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    exact_line(p, LINE_BODY)
    if indent:
        p.paragraph_format.first_line_indent = Pt(SZ_BODY * 2)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for text, bold, color in parts:
        set_font(p.add_run(text), SZ_BODY, bold, color)
    return p


def bullets(doc, items):
    for it in items:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.74)
        p.paragraph_format.first_line_indent = Cm(-0.37)
        p.paragraph_format.space_after = Pt(0)
        exact_line(p, LINE_BODY)
        if isinstance(it, tuple):
            head, rest = it
            set_font(p.add_run("— "), SZ_BODY, False, MUTED)
            set_font(p.add_run(head), SZ_BODY, True, INK)
            set_font(p.add_run(rest), SZ_BODY, False, INK)
        else:
            set_font(p.add_run("— " + it), SZ_BODY, False, INK)


# ── 表格 ──────────────────────────────────────────────────────────────
def _fix_widths(table, widths):
    tbl = table._tbl
    pr = tbl.tblPr
    for tag in ("w:tblLayout", "w:tblW"):
        el = pr.find(qn(tag))
        if el is not None:
            pr.remove(el)
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    pr.append(lay)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:type"), "dxa")
    tw.set(qn("w:w"), str(int(sum(widths) * 567)))
    pr.append(tw)

    old = tbl.find(qn("w:tblGrid"))
    if old is not None:
        tbl.remove(old)
    grid = OxmlElement("w:tblGrid")
    for w in widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(w * 567)))
        grid.append(gc)
    tbl.insert(list(tbl).index(pr) + 1, grid)

    for row in table.rows:
        for j, cell in enumerate(row.cells):
            if j < len(widths):
                cell.width = Cm(widths[j])


def table(doc, headers, rows, widths, *, caption_text=None, aligns=None,
          zebra=True, header_fill=NAVY):
    """模板式表格：表题在上、深蓝表头、隔行浅底、跨页重复表头。"""
    if caption_text:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        exact_line(p, 16)
        set_font(p.add_run(caption_text), SZ_CAPTION, True, INK, cn=CN_SANS)

    t = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    aligns = aligns or (["l"] + ["c"] * (len(headers) - 1))
    amap = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
            "r": WD_ALIGN_PARAGRAPH.RIGHT}

    for j, h in enumerate(headers):
        c = t.rows[0].cells[j]
        shade(c, header_fill)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        exact_line(p, LINE_TABLE)
        set_font(p.add_run(str(h)), SZ_TABLE, True, "FFFFFF", cn=CN_SANS)
        borders(c, top=(8, header_fill), bottom=(8, header_fill),
                left=(4, "FFFFFF"), right=(4, "FFFFFF"))

    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    tr_pr.append(hdr)

    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row):
            c = t.rows[i].cells[j]
            if zebra and i % 2 == 0:
                shade(c, NAVY_LIGHT)
            p = c.paragraphs[0]
            p.alignment = amap[aligns[j]]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            exact_line(p, LINE_TABLE)
            set_font(p.add_run(str(v)), SZ_TABLE, False, INK, cn=CN_SANS)
            borders(c, top=(4, "D9D9D9"), bottom=(4, "D9D9D9"),
                    left=(4, "D9D9D9"), right=(4, "D9D9D9"))

    _fix_widths(t, widths)
    return t


# ── 图 ────────────────────────────────────────────────────────────────
def figure(doc, img_path, width_cm=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    # 图片段落必须用单倍行距：Normal 是"固定行距 22 磅"，
    # 继承下来会把 12cm 高的图裁成 0.78cm 的一条。
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.paragraph_format.line_spacing = 1.0
    w = min(width_cm or FIG_MAX_W, FIG_MAX_W)
    p.add_run().add_picture(str(img_path), width=Cm(w))
    return p


def figure_caption(doc, number, title):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    exact_line(p, 16)
    keep_with_next(p)
    set_font(p.add_run(f"图 {number}　{title}"), SZ_CAPTION, True, INK, cn=CN_SANS)
    return p

# ── 封面 ──────────────────────────────────────────────────────────────
def cover(doc, *, doc_no, secret, band_en, title, subtitle_en,
          info_rows, org, date_text, bg_path=None):
    """封面：背景图在首页页眉锚定、置于文字之后，正文压在上面。

    结构照模板：文档编号/密级 → 深蓝英文色块条 → 大标题 → 斜体英文副题
    → 短横线 → 信息表 → 编制单位与日期。
    """
    if bg_path:
        cover_background(doc, bg_path, width_cm=21.0)

    p = doc.add_paragraph()
    exact_line(p, 14)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    exact_line(p, 20)
    set_font(p.add_run("文档编号："), SZ_SMALL, False, MUTED)
    set_font(p.add_run(doc_no), SZ_SMALL, False, INK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    exact_line(p, 20)
    set_font(p.add_run("密　　级："), SZ_SMALL, False, MUTED)
    set_font(p.add_run(secret), SZ_SMALL, False, INK)

    # 深蓝英文色块条：用段落下边框做满宽色带
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(78)
    p.paragraph_format.space_after = Pt(0)
    exact_line(p, 30)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p.add_run(band_en), 12, True, NAVY)
    hrule(p, NAVY, 30)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(2)
    exact_line(p, 40)
    set_font(p.add_run(title), 30, True, NAVY, cn=CN_SANS)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    exact_line(p, 22)
    set_font(p.add_run(subtitle_en), 11, False, MUTED, italic=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    exact_line(p, 8)
    set_font(p.add_run("　　　　　　"), 8, False, RED_BRIGHT)
    hrule(p, RED_BRIGHT, 12)

    widths = [4.6, 11.0]
    t = doc.add_table(rows=len(info_rows), cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, (k, v) in enumerate(info_rows):
        c0, c1 = t.rows[i].cells
        shade(c0, "F2F2F2")
        for c in (c0, c1):
            borders(c, top=(4, "BFBFBF"), bottom=(4, "BFBFBF"),
                    left=(4, "BFBFBF"), right=(4, "BFBFBF"))
        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p0.paragraph_format.space_before = Pt(3)
        p0.paragraph_format.space_after = Pt(3)
        exact_line(p0, 15)
        set_font(p0.add_run(k), SZ_TABLE, False, INK, cn=CN_SANS)
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(3)
        p1.paragraph_format.space_after = Pt(3)
        p1.paragraph_format.left_indent = Cm(0.2)
        exact_line(p1, 15)
        set_font(p1.add_run(v), SZ_TABLE, False, INK, cn=CN_SANS)
    _fix_widths(t, widths)


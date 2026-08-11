from pathlib import Path
from shutil import copy2

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


ROOT = Path(r"C:\Users\86191\eldercare")
SOURCE = Path(r"C:\Users\86191\Desktop\2026计算机应用大型作业_xxx题目_xxx组.docx")
BASE = ROOT / "2026计算机应用大型作业_第七章测试用例_三线表修正版.docx"
BACKUP = Path(r"C:\Users\86191\Desktop\2026计算机应用大型作业_xxx题目_xxx组_改前备份.docx")
TMP = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_源文件格式修正版.docx"


def set_run(run, size, bold=False, east_asia="宋体", ascii_font="Times New Roman"):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    run._element.rPr.rFonts.set(qn("w:ascii"), ascii_font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), ascii_font)
    run.font.size = Pt(size)
    run.bold = bold


def set_paragraph_runs(paragraph, size, bold=False, east_asia="宋体"):
    if not paragraph.runs:
        paragraph.add_run("")
    for run in paragraph.runs:
        set_run(run, size=size, bold=bold, east_asia=east_asia)


def border_element(name, val="single", size="8", color="000000"):
    el = OxmlElement(f"w:{name}")
    el.set(qn("w:val"), val)
    el.set(qn("w:sz"), size)
    el.set(qn("w:space"), "0")
    el.set(qn("w:color"), color)
    return el


def set_tc_border(cell, **kwargs):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        existing = borders.find(qn(f"w:{edge}"))
        if existing is not None:
            borders.remove(existing)
        if edge in kwargs:
            borders.append(border_element(edge, **kwargs[edge]))
        else:
            borders.append(border_element(edge, val="nil", size="0", color="FFFFFF"))


def set_table_three_line(table):
    rows = table.rows
    if not rows:
        return
    for ri, row in enumerate(rows):
        for cell in row.cells:
            tc_pr = cell._tc.get_or_add_tcPr()
            shd = tc_pr.find(qn("w:shd"))
            if shd is not None:
                tc_pr.remove(shd)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent = None
                p.paragraph_format.line_spacing = 1.05
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if len(p.text.strip()) <= 10 else WD_ALIGN_PARAGRAPH.LEFT
                for run in p.runs:
                    set_run(run, size=10.5, bold=(ri == 0), east_asia="宋体")
            top = {"val": "single", "size": "12", "color": "000000"} if ri == 0 else None
            bottom = {"val": "single", "size": "12", "color": "000000"} if ri == len(rows) - 1 else None
            if ri == 0:
                bottom = {"val": "single", "size": "8", "color": "000000"}
            kwargs = {}
            if top:
                kwargs["top"] = top
            if bottom:
                kwargs["bottom"] = bottom
            set_tc_border(cell, **kwargs)


def is_body_range(paragraphs, idx):
    start = None
    end = None
    for i, p in enumerate(paragraphs):
        t = p.text.strip()
        if t.startswith("第七章 测试用例"):
            start = i
        if start is not None and t.startswith("第八章 用户手册"):
            end = i
            break
    in_ch7 = start is not None and end is not None and start <= idx < end

    start = None
    end = None
    for i, p in enumerate(paragraphs):
        t = p.text.strip()
        if t.startswith("第九章"):
            start = i
        if start is not None and t.startswith("参考文献"):
            end = i
            break
    in_ch9 = start is not None and end is not None and start <= idx < end
    return in_ch7 or in_ch9


def apply_format(doc):
    paragraphs = list(doc.paragraphs)
    for idx, p in enumerate(paragraphs):
        text = p.text.strip()
        if not text:
            continue
        if text.startswith("第七章") or text.startswith("第八章") or text.startswith("第九章") or text.startswith("参考文献"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = None
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(12)
            set_paragraph_runs(p, 18, True, "黑体")
        elif text.startswith("7.") or text.startswith("9.1"):
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.first_line_indent = None
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(6)
            set_paragraph_runs(p, 14, True, "黑体")
        elif text.startswith("表7.") or text.startswith("图7."):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = None
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(4)
            set_paragraph_runs(p, 10.5, False, "宋体")
        elif is_body_range(paragraphs, idx):
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Pt(24)
            p.paragraph_format.line_spacing = Pt(20)
            p.paragraph_format.space_after = Pt(0)
            set_paragraph_runs(p, 12, False, "宋体")

    # The first three tables are template-native; the test chapter tables start after them.
    for table in doc.tables[3:]:
        set_table_three_line(table)


def main():
    if not SOURCE.exists():
        raise FileNotFoundError(SOURCE)
    if not BASE.exists():
        raise FileNotFoundError(BASE)
    if not BACKUP.exists():
        copy2(SOURCE, BACKUP)
    copy2(BASE, TMP)
    doc = Document(str(TMP))
    apply_format(doc)
    doc.save(str(TMP))
    copy2(TMP, SOURCE)
    print(SOURCE)
    print(BACKUP)


if __name__ == "__main__":
    main()

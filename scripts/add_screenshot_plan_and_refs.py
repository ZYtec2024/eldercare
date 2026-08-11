from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


ROOT = Path(r"C:\Users\86191\eldercare")
SRC = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_正文统一无图版.docx"
OUT = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_截图说明与参考文献版.docx"


def set_run(run, size, bold=False, east="宋体", ascii_font="Times New Roman"):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east)
    run._element.rPr.rFonts.set(qn("w:ascii"), ascii_font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), ascii_font)
    run.font.size = Pt(size)
    run.bold = bold


def style_body(p):
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.space_after = Pt(0)
    for r in p.runs:
        set_run(r, 12, False, "宋体")


def style_caption(p):
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = None
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.space_after = Pt(0)
    for r in p.runs:
        set_run(r, 10.5, False, "宋体")


def style_ref(p):
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = None
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.space_after = Pt(0)
    for r in p.runs:
        set_run(r, 12, False, "宋体")


def find_body_para(doc, exact_text):
    for idx, p in enumerate(doc.paragraphs):
        if idx > 60 and p.text.strip() == exact_text:
            return p
    raise ValueError(exact_text)


def insert_para_before(anchor, text, styler=style_body):
    p = anchor.insert_paragraph_before(text)
    styler(p)
    return p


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
        old = borders.find(qn(f"w:{edge}"))
        if old is not None:
            borders.remove(old)
        if edge in kwargs:
            borders.append(border_element(edge, **kwargs[edge]))
        else:
            borders.append(border_element(edge, val="nil", size="0", color="FFFFFF"))


def make_three_line(table):
    for ri, row in enumerate(table.rows):
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent = None
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if len(p.text.strip()) <= 10 else WD_ALIGN_PARAGRAPH.LEFT
                for r in p.runs:
                    set_run(r, 10.5, ri == 0, "宋体")
            kwargs = {}
            if ri == 0:
                kwargs["top"] = {"val": "single", "size": "12", "color": "000000"}
                kwargs["bottom"] = {"val": "single", "size": "8", "color": "000000"}
            if ri == len(table.rows) - 1:
                kwargs["bottom"] = {"val": "single", "size": "12", "color": "000000"}
            set_tc_border(cell, **kwargs)


def insert_table_before(anchor, headers, rows):
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    for j, h in enumerate(headers):
        table.cell(0, j).text = h
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            table.cell(i, j).text = val
    make_three_line(table)
    anchor._p.addprevious(table._tbl)
    return table


def body_text(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t"))).strip()


def replace_real_references(doc):
    body = doc.element.body
    children = list(body)
    ref_idx = None
    for idx, child in enumerate(children):
        text = body_text(child)
        # skip static TOC; actual reference heading is near the end and styled as heading paragraph
        if idx > 60 and text.startswith("参考文献"):
            ref_idx = idx
    if ref_idx is None:
        return
    for child in list(body)[ref_idx + 1 :]:
        body.remove(child)
    ref_p = None
    for p in doc.paragraphs:
        if p._p is body[ref_idx]:
            ref_p = p
            break
    refs = [
        "[1] Docker Inc. Docker Compose documentation[EB/OL]. https://docs.docker.com/compose/.",
        "[2] Pallets Projects. Flask Documentation[EB/OL]. https://flask.palletsprojects.com/.",
        "[3] openGauss Community. openGauss Documentation[EB/OL]. https://docs.opengauss.org/.",
        "[4] 高德开放平台. 高德地图 JavaScript API 2.0 文档[EB/OL]. https://lbs.amap.com/api/javascript-api-v2/summary/.",
        "[5] 高德开放平台. Web服务 API 文档[EB/OL]. https://lbs.amap.com/api/webservice/summary/.",
        "[6] OWASP Foundation. Application Security Verification Standard[EB/OL]. https://owasp.org/www-project-application-security-verification-standard/.",
        "[7] React Team. React Documentation[EB/OL]. https://react.dev/.",
        "[8] Ant Design Team. Ant Design Components Overview[EB/OL]. https://ant.design/components/overview/.",
    ]
    anchor = ref_p
    for ref in refs:
        p = doc.add_paragraph(ref)
        style_ref(p)
        anchor._p.addnext(p._p)
        anchor = p


doc = Document(str(SRC))

# Insert screenshot plan before the existing defect summary table, keeping all original chapter content.
anchor = find_body_para(doc, "表7.8 缺陷汇总表")
insert_para_before(
    anchor,
    "真实测试截图建议围绕一条完整演示链路保留：管理员登录系统，张大爷在老人端以锦秋路地址下单，志愿者王佳明接单并触发导航，管理员和家属分别查看服务进度，最后补充 AI 陪聊与登录审计截图。这样可以证明系统不是单页面展示，而是多角色流程已经实际跑通。",
)
insert_para_before(anchor, "表7.8 真实测试截图说明", style_caption)
insert_table_before(
    anchor,
    ["序号", "截图内容", "说明"],
    [
        ["1", "总管理员登录成功页面", "使用 admin 登录系统，展示系统可正常访问，并证明账号登录和角色跳转功能正常。"],
        ["2", "张大爷端普通下单页面", "老人端选择服务类型，将服务地点设置为上海市宝山区锦秋路699弄8区1号楼101室，证明老人可以发起普通服务请求。"],
        ["3", "志愿者王佳明接单页面", "王佳明在志愿者端收到推荐订单并点击接单，证明智能推荐和志愿者接单流程可用。"],
        ["4", "接单后导航路线页面", "接单后系统显示到服务地点的路线、距离和预计时间，证明地图导航和路线规划功能可用。"],
        ["5", "管理员实时调度页面", "管理员在调度看板中查看订单服务点、志愿者状态和服务进度，证明后台调度监控可用。"],
        ["6", "家属端实时守护页面", "家属张三查看张大爷订单进度、服务地点和志愿者状态，证明家属端能够跟踪服务过程。"],
        ["7", "AI 智能陪聊页面", "张大爷向 AI 陪聊提问，例如“我最近血压有点高怎么办”，证明系统能够结合老人信息进行陪伴式回复。"],
        ["8", "登录审计与 IP 记录页面", "总管理员查看登录时间、账号、角色、完整 IP、脱敏 IP 和登录结果，证明安全审计功能可用。"],
    ],
)
insert_para_before(
    anchor,
    "以上截图覆盖老人端、志愿者端、管理员端、家属端和 AI 功能，能够形成“下单—接单—导航—监管—家属查看—安全审计”的完整证据链。",
)

replace_real_references(doc)
doc.save(str(OUT))
print(OUT)

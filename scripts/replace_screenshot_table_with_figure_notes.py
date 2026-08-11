from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt


ROOT = Path(r"C:\Users\86191\eldercare")
SRC = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_截图说明与参考文献版.docx"
OUT = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_截图逐张说明版.docx"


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


def style_fig_caption(p):
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = None
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.space_after = Pt(0)
    for r in p.runs:
        set_run(r, 10.5, False, "宋体")


def body_text(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t"))).strip()


def find_body_child_index(doc, text):
    body = doc.element.body
    for i, child in enumerate(list(body)):
        if body_text(child).strip() == text:
            return i
    raise ValueError(text)


def remove_between_body(doc, start_text, end_text):
    body = doc.element.body
    children = list(body)
    start = find_body_child_index(doc, start_text)
    end = find_body_child_index(doc, end_text)
    for child in children[start:end]:
        body.remove(child)


def insert_before(anchor, text, styler):
    p = anchor.insert_paragraph_before(text)
    styler(p)
    return p


doc = Document(str(SRC))

# Remove screenshot table block, from its intro paragraph to before defect summary table.
remove_between_body(doc, "真实测试截图建议围绕一条完整演示链路保留：管理员登录系统，张大爷在老人端以锦秋路地址下单，志愿者王佳明接单并触发导航，管理员和家属分别查看服务进度，最后补充 AI 陪聊与登录审计截图。这样可以证明系统不是单页面展示，而是多角色流程已经实际跑通。", "表7.8 缺陷汇总表")

anchor = None
for p in doc.paragraphs:
    if p.text.strip() == "表7.8 缺陷汇总表":
        anchor = p
        break
if anchor is None:
    raise ValueError("表7.8 缺陷汇总表")

insert_before(anchor, "为证明系统关键流程已经实际运行，本节选取一条完整演示链路进行截图记录。测试流程为：总管理员登录系统，张大爷在老人端使用锦秋路地址发起服务请求，志愿者王佳明接单并触发导航，管理员实时查看调度状态，家属端查看服务进度，最后补充 AI 陪聊与登录审计截图。", style_body)

items = [
    ("图7.3 总管理员登录成功页面", "该截图展示总管理员 admin 成功登录系统并进入后台首页，说明系统账号登录和角色跳转功能正常。"),
    ("图7.4 张大爷端普通下单页面", "该截图展示张大爷在老人端选择服务类型，并将服务地点设置为上海市宝山区锦秋路699弄8区1号楼101室，说明老人端普通服务申请流程可用。"),
    ("图7.5 志愿者王佳明接单页面", "该截图展示志愿者王佳明收到系统推荐订单并完成接单，说明智能推荐与志愿者接单流程可用。"),
    ("图7.6 接单后导航路线页面", "该截图展示接单后系统根据志愿者位置和订单服务地点生成路线、距离和预计时间，说明地图导航功能可用。"),
    ("图7.7 管理员实时调度查看页面", "该截图展示管理员在调度看板中查看订单服务点、志愿者状态和服务进度，说明后台调度监控功能可用。"),
    ("图7.8 家属端实时守护页面", "该截图展示家属张三查看张大爷订单进度、服务地点和志愿者状态，说明家属端可以跟踪服务过程。"),
    ("图7.9 AI 智能陪聊页面", "该截图展示张大爷向 AI 陪聊提问并获得回复，说明系统能够结合老人信息提供智能陪伴服务。"),
    ("图7.10 登录审计与 IP 记录页面", "该截图展示总管理员查看登录时间、账号、角色、完整 IP、脱敏 IP 和登录结果，说明安全审计功能可用。"),
]

for title, desc in items:
    insert_before(anchor, title, style_fig_caption)
    insert_before(anchor, "（此处插入对应系统截图）", style_fig_caption)
    insert_before(anchor, desc, style_body)

insert_before(anchor, "上述截图能够覆盖老人端、志愿者端、管理员端、家属端和 AI 功能，形成“下单—接单—导航—监管—家属查看—安全审计”的完整证据链。", style_body)

anchor.text = "表7.11 缺陷汇总表"
style_fig_caption(anchor)

doc.save(str(OUT))
print(OUT)

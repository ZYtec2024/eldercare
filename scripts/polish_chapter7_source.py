from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(r"C:\Users\86191\eldercare")
SRC = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_源文件格式修正版.docx"
OUT = ROOT / "2026计算机应用大型作业_xxx题目_xxx组_源文件格式修正版_补说明版.docx"
ASSET = ROOT / "chapter7_assets"
ASSET.mkdir(exist_ok=True)


def font(size, bold=False):
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def center(draw, box, text, fnt, fill="#111827"):
    x1, y1, x2, y2 = box
    lines = text.split("\n")
    lh = fnt.size + 6
    y = y1 + (y2 - y1 - len(lines) * lh) / 2
    for line in lines:
        bb = draw.textbbox((0, 0), line, font=fnt)
        x = x1 + (x2 - x1 - (bb[2] - bb[0])) / 2
        draw.text((x, y), line, font=fnt, fill=fill)
        y += lh


def node(draw, xy, text):
    draw.rounded_rectangle(xy, radius=16, fill="#FFFFFF", outline="#2563EB", width=3)
    center(draw, xy, text, font(28, True))


def arrow(draw, a, b, color="#475569"):
    draw.line((a, b), fill=color, width=4)
    x1, y1 = a
    x2, y2 = b
    pts = [(x2, y2), (x2 - 13, y2 - 8), (x2 - 13, y2 + 8)]
    draw.polygon(pts, fill=color)


def make_flow(path):
    img = Image.new("RGB", (1300, 300), "#FFFFFF")
    d = ImageDraw.Draw(img)
    boxes = [
        (45, 90, 205, 180, "环境\n准备"),
        (305, 90, 465, 180, "账号\n数据"),
        (565, 90, 725, 180, "执行\n用例"),
        (825, 90, 985, 180, "多端\n观察"),
        (1085, 90, 1245, 180, "缺陷\n回归"),
    ]
    for i, (x1, y1, x2, y2, t) in enumerate(boxes):
        node(d, (x1, y1, x2, y2), t)
        if i < len(boxes) - 1:
            arrow(d, (x2 + 15, 135), (boxes[i + 1][0] - 15, 135))
    d.text((45, 230), "按业务流程测试，再从多端状态同步和数据库记录进行回归验证。", font=font(24), fill="#334155")
    img.save(path)


def make_dispatch(path):
    img = Image.new("RGB", (1300, 320), "#FFFFFF")
    d = ImageDraw.Draw(img)
    node(d, (45, 80, 195, 165), "普通\n订单")
    node(d, (45, 210, 195, 285), "SOS\n订单")
    node(d, (300, 80, 490, 165), "技能\n硬性匹配")
    node(d, (590, 80, 780, 165), "综合分\n排序")
    node(d, (880, 35, 1035, 115), "Top1\n8秒")
    node(d, (880, 150, 1035, 230), "Top3/10\n20秒")
    node(d, (1125, 92, 1270, 185), "兜底\n35秒")
    arrow(d, (195, 122), (300, 122))
    arrow(d, (490, 122), (590, 122))
    arrow(d, (780, 122), (880, 75))
    arrow(d, (958, 115), (958, 150))
    arrow(d, (1035, 190), (1125, 138))
    d.line((195, 248, 590, 122), fill="#DC2626", width=4)
    d.polygon([(590, 122), (573, 121), (583, 137)], fill="#DC2626")
    d.text((275, 245), "SOS 跳过等待，优先处理", font=font(24, True), fill="#B91C1C")
    img.save(path)


def make_defect(path):
    img = Image.new("RGB", (1300, 300), "#FFFFFF")
    d = ImageDraw.Draw(img)
    data = [("派单", 2), ("移动端", 2), ("地图", 1), ("消息", 1), ("安全", 1), ("AI", 1)]
    base = 220
    d.line((55, base, 1245, base), fill="#9CA3AF", width=3)
    for i, (label, val) in enumerate(data):
        x = 100 + i * 195
        h = val * 58
        d.rectangle((x, base - h, x + 105, base), fill="#DBEAFE", outline="#2563EB", width=2)
        center(d, (x, base - h - 35, x + 105, base - h), str(val), font(25, True))
        center(d, (x - 20, base + 18, x + 125, base + 60), label, font(23))
    d.text((55, 35), "缺陷主要集中在派单时序、移动端适配和地图加载体验。", font=font(25), fill="#334155")
    img.save(path)


def set_run(run, size=12, bold=False, east="宋体", ascii_font="Times New Roman"):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east)
    run._element.rPr.rFonts.set(qn("w:ascii"), ascii_font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), ascii_font)
    run.font.size = Pt(size)
    run.bold = bold


def format_body(p):
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.space_after = Pt(0)
    for r in p.runs:
        set_run(r, 12, False, "宋体")


def insert_para_after(paragraph, text):
    p = paragraph.insert_paragraph_before(text)
    paragraph._p.addprevious(p._p)
    # the API inserts before; move to after anchor
    paragraph._p.addnext(p._p)
    format_body(p)
    return p


def insert_before(paragraph, text):
    p = paragraph.insert_paragraph_before(text)
    format_body(p)
    return p


def replace_text_in_tables(doc, old, new):
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if old in cell.text:
                    for p in cell.paragraphs:
                        if old in p.text:
                            p.text = p.text.replace(old, new)
                            for r in p.runs:
                                set_run(r, 10.5, False, "宋体")


def find_para(doc, text):
    for p in doc.paragraphs:
        if p.text.strip() == text:
            return p
    raise ValueError(text)


def remove_next_image(doc, caption):
    paras = list(doc.paragraphs)
    for i, p in enumerate(paras):
        if p.text.strip() == caption:
            removed = False
            for nxt in paras[i + 1 : i + 6]:
                if nxt._p.xpath(".//w:drawing"):
                    nxt._element.getparent().remove(nxt._element)
                    removed = True
            if removed:
                return p
            return p
    raise ValueError(caption)


def add_image_after(caption_p, img, width=13.6):
    p = caption_p.insert_paragraph_before("")
    caption_p._p.addnext(p._p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(img), width=Cm(width))


make_flow(ASSET / "simple-flow.png")
make_dispatch(ASSET / "simple-dispatch.png")
make_defect(ASSET / "simple-defect.png")

doc = Document(str(SRC))

replace_text_in_tables(
    doc,
    "老人访问管理员路径，家属访问未绑定老人数据。",
    "老人尝试进入管理员后台，家属尝试查看未绑定长辈的信息。",
)

insert_before(find_para(doc, "表7.2 账号、权限与绑定测试"), "本组用例用于验证不同角色只能访问自身权限范围内的功能，重点检查登录后页面跳转、家属绑定关系以及越权访问拦截。")
insert_before(find_para(doc, "表7.3 服务下单与状态流转测试"), "本组用例覆盖老人、家属和管理员三种发起服务的方式，同时检查订单创建、预约、取消、重派等状态流转是否正确。")
insert_before(find_para(doc, "表7.4 SOS、队列与智能派单测试"), "本组用例重点验证系统调度逻辑，包括 SOS 优先级、普通订单三级扩散、系统兜底、技能硬性匹配和管理员负载均衡。")
insert_before(find_para(doc, "图7.2 智能派单与优先级流程图"), "图7.2 展示普通订单和 SOS 订单在派单策略上的差异。普通订单需要经过人工接单窗口和逐步扩散，SOS 订单则跳过等待并优先进入匹配流程。")
insert_before(find_para(doc, "表7.5 地图、定位与导航测试"), "本组用例用于验证地图相关能力，重点检查地址解析、实时定位、人单分离、导航路线和家属实时守护页面是否能正确展示。")
insert_before(find_para(doc, "表7.6 健康管理、AI 与消息测试"), "本组用例用于验证健康数据和 AI 能力，包括健康打卡、异常提醒、消息已读删除、智能周报和智能陪聊等功能。")
insert_before(find_para(doc, "表7.7 接口、性能与安全测试"), "本节从系统稳定性角度补充接口、性能与安全测试，重点关注接口权限、页面加载、数据持久化、登录审计和 IP 封禁。")
insert_before(find_para(doc, "表7.8 缺陷汇总表"), "缺陷汇总用于记录开发和测试过程中发现的问题及其回归结果。保留该部分可以体现系统经过了发现问题、修复问题和再次验证的过程。")
insert_before(find_para(doc, "图7.3 缺陷分布图"), "图7.3 对缺陷所属模块进行统计，可以直观看出问题主要集中在派单时序、移动端界面和地图加载体验等方面。")
insert_before(find_para(doc, "图7.1 测试流程图"), "图7.1 概括了本章的整体测试过程。测试不是单端验证，而是先执行主要业务流程，再观察不同角色页面和数据库记录是否一致。")

for cap, img in [
    ("图7.1 测试流程图", ASSET / "simple-flow.png"),
    ("图7.2 智能派单与优先级流程图", ASSET / "simple-dispatch.png"),
    ("图7.3 缺陷分布图", ASSET / "simple-defect.png"),
]:
    p = remove_next_image(doc, cap)
    add_image_after(p, img, 13.6)

doc.save(str(OUT))
print(OUT)

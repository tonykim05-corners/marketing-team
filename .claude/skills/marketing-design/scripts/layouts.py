"""본문 변형 슬라이드(차트·카드·KPI)를 그리는 공용 코드.

fill_template.py(실행 시)와 build_template.py(템플릿에 견본 슬라이드를 추가할 때)가 함께 쓴다.
색은 템플릿 본문 슬라이드의 값을 따른다: 남색 053988, 파랑 189AF7, 청록 1EB2B2, 주황 FA683C, 회색 63778E,
카드 배경 F5F9FD, 테두리 B5CCED, 본문 글자 374151, 보조 글자 6B7280.
"""
import copy
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt
from lxml import etree

SAMPLE = "SAMPLE-"          # 견본 도형 이름 접두사. 실행 시 복제하지 않고 새로 그린다.
NAVY, BLUE, TEAL, ORANGE, SLATE = "053988", "189AF7", "1EB2B2", "FA683C", "63778E"
PALETTE = [NAVY, BLUE, TEAL, ORANGE, SLATE]
CARD_FILL, CARD_LINE, TEXT, MUTED, INK = "F5F9FD", "B5CCED", "374151", "6B7280", "131517"
FONT = "Pretendard"

# 본문 영역(EMU). 위: 제목 띠 아래, 아래: 강조 인용 상자 위
X, W = 594360, 11000232
TOP, BOTTOM = 1400000, 5200000


def rgb(h):
    return RGBColor.from_string(h)


def _font(run_or_font, size, color, bold=False):
    f = run_or_font.font if hasattr(run_or_font, "font") else run_or_font
    f.size, f.bold = Pt(size), bold
    f.color.rgb = rgb(color)
    f.name = FONT
    rPr = f._element if hasattr(f, "_element") else f._rPr
    for tag in ("a:ea", "a:cs"):
        if rPr.find(qn(tag)) is None:
            el = etree.SubElement(rPr, qn(tag))
            el.set("typeface", FONT)


def _para(tf, first, text, size, color, bold=False, space_after=0, line=None):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = PP_ALIGN.LEFT
    p.space_after = Pt(space_after)
    if line:
        p.line_spacing = line
    r = p.add_run()
    r.text = text
    _font(r, size, color, bold)
    return p


def _tile(slide, x, y, w, h, name):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Emu(x), Emu(y), Emu(w), Emu(h))
    s.name = name
    s.adjustments[0] = 0.04
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(CARD_FILL)
    s.line.color.rgb = rgb(CARD_LINE)
    s.line.width = Pt(0.75)
    s.shadow.inherit = False
    tf = s.text_frame
    tf.word_wrap = True
    pad = 228600
    tf.margin_left = tf.margin_right = Emu(pad)
    tf.margin_top = tf.margin_bottom = Emu(pad)
    return s, tf


def _row(n, gap=228600):
    w = (W - gap * (n - 1)) // n
    return [(X + i * (w + gap), w) for i in range(n)]


def add_cards(slide, cards, prefix=""):
    """cards: [{"title","body"}] 2~4개. 제목 20pt 굵게, 본문 16pt."""
    for i, ((x, w), c) in enumerate(zip(_row(len(cards)), cards), 1):
        s, tf = _tile(slide, x, TOP, w, 2900000, f"{prefix}card-{i}")
        tf.vertical_anchor = MSO_ANCHOR.TOP
        _para(tf, True, c["title"], 20, NAVY, bold=True, space_after=10)
        _para(tf, False, c["body"], 16, TEXT, line=1.3)


def add_kpis(slide, kpis, prefix=""):
    """kpis: [{"value","label","basis"}] 2~4개. 값 44pt, 설명 18pt, 기준 12pt."""
    for i, ((x, w), k) in enumerate(zip(_row(len(kpis)), kpis), 1):
        s, tf = _tile(slide, x, TOP + 300000, w, 2800000, f"{prefix}kpi-{i}")
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        _para(tf, True, k["value"], 44, NAVY, bold=True, space_after=6)
        _para(tf, False, k["label"], 18, INK, bold=True, space_after=8)
        _para(tf, False, k["basis"], 12, MUTED, line=1.2)


CHART_TYPES = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "stacked": XL_CHART_TYPE.COLUMN_STACKED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
}


def add_chart(slide, spec, alt="", prefix=""):
    """spec: {"type","unit","basis","categories":[...],"series":[{"name","values":[...]}]}
    차트 아래에 '단위 · 기준' 줄을 둔다. 제목은 슬라이드 제목(핵심 메시지)이 맡으므로 차트 제목은 없다."""
    kind = spec["type"]
    data = CategoryChartData()
    data.categories = spec["categories"]
    for s in spec["series"]:
        data.add_series(s["name"], s["values"])
    frame = slide.shapes.add_chart(CHART_TYPES[kind], Emu(X), Emu(TOP - 100000), Emu(W), Emu(3500000), data)
    frame.name = f"{prefix}chart"
    frame._element.nvGraphicFramePr.cNvPr.set("descr", alt or "차트")
    ch = frame.chart
    ch.has_title = False
    ch.font.size = Pt(12)
    ch.font.color.rgb = rgb(TEXT)
    ch.font.name = FONT
    d = ch.font._element
    for tag in ("a:ea", "a:cs"):
        if d.find(qn(tag)) is None:
            etree.SubElement(d, qn(tag)).set("typeface", FONT)
    multi = len(spec["series"]) > 1
    ch.has_legend = multi or kind == "pie"
    if ch.has_legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM if kind != "pie" else XL_LEGEND_POSITION.RIGHT
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
    plot = ch.plots[0]
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size = Pt(12)
    dl.font.name = FONT
    dl.number_format = "#,##0.##"
    dl.number_format_is_linked = False
    if kind == "pie":
        dl.show_percentage = False
        dl.show_value = True
        dl.show_category_name = False
        dl.position = XL_LABEL_POSITION.OUTSIDE_END
        for i, pt in enumerate(plot.series[0].points):
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = rgb(PALETTE[i % len(PALETTE)])
    else:
        dl.position = {"column": XL_LABEL_POSITION.OUTSIDE_END, "bar": XL_LABEL_POSITION.OUTSIDE_END,
                       "line": XL_LABEL_POSITION.ABOVE, "stacked": XL_LABEL_POSITION.CENTER}[kind]
        for i, s in enumerate(plot.series):
            col = rgb(PALETTE[i % len(PALETTE)])
            if kind == "line":
                s.format.line.color.rgb = col
                s.format.line.width = Pt(2.5)
                s.marker.format.fill.solid()
                s.marker.format.fill.fore_color.rgb = col
                s.smooth = False
            else:
                s.format.fill.solid()
                s.format.fill.fore_color.rgb = col
        if kind in ("column", "bar", "stacked"):
            plot.gap_width = 80
        if kind == "stacked":
            plot.overlap = 100
            dl.font.color.rgb = rgb("FFFFFF")
        va = ch.value_axis
        # 막대·누적은 0에서 시작(길이가 값을 뜻하므로 축을 자르지 않는다)
        if kind != "line" and min(v for s in spec["series"] for v in s["values"]) >= 0:
            va.minimum_scale = 0
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = rgb("E5E7EB")
        va.format.line.fill.background()
        va.tick_labels.font.size = Pt(12)
        ch.category_axis.tick_labels.font.size = Pt(12)
        from pptx.enum.chart import XL_TICK_LABEL_POSITION
        ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW  # 음수 막대와 라벨이 겹치지 않게 한다
        ch.category_axis.format.line.color.rgb = rgb("9CA3AF")
    cap = slide.shapes.add_textbox(Emu(X), Emu(TOP + 3450000), Emu(W), Emu(280000))
    cap.name = f"{prefix}chart-basis"
    tf = cap.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    _para(tf, True, f"단위: {spec['unit']}  |  기준: {spec['basis']}", 12, MUTED)


def clone_slide(prs, src, skip_prefix=SAMPLE):
    """src 슬라이드를 같은 레이아웃의 새 슬라이드로 복제한다. 이름이 skip_prefix로 시작하는 도형은 빼고,
    그림 등 관계(rId)는 새 슬라이드에서 다시 이어 붙인다."""
    new = prs.slides.add_slide(src.slide_layout)
    for sh in list(new.shapes):
        sh._element.getparent().remove(sh._element)
    rid_map = {}
    for rid, rel in src.part.rels.items():
        t = rel.reltype
        if any(k in t for k in ("notesSlide", "slideLayout", "/chart")):
            continue
        if rel.is_external:
            rid_map[rid] = new.part.rels.get_or_add_ext_rel(t, rel._target)
        else:
            rid_map[rid] = new.part.rels.get_or_add(t, rel._target)
    for sh in src.shapes:
        if sh.name.startswith(skip_prefix):
            continue
        el = copy.deepcopy(sh._element)
        for node in el.iter():
            for attr, val in list(node.attrib.items()):
                if attr.startswith("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}") and val in rid_map:
                    node.set(attr, rid_map[val])
        new.shapes._spTree.append(el)
    return new

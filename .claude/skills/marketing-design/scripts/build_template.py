#!/usr/bin/env python3
"""템플릿에 본문 변형 견본 슬라이드(6 차트, 7 카드, 8 KPI)를 추가한다. 여러 번 실행해도 같은 결과가 된다.

사용법: build_template.py
슬라이드 3(본문)의 제목·강조 인용·출처·슬라이드 번호를 그대로 복제하고, 표 자리에 견본 도형(이름 SAMPLE-*)을 둔다.
견본은 실행 시 fill_template.py가 복제하지 않고 실제 값으로 새로 그린다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pptx import Presentation
import layouts

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "marketing-template.pptx"
BASE_SLIDES = 5

prs = Presentation(TEMPLATE)
ids = prs.slides._sldIdLst
for sld in list(ids)[BASE_SLIDES:]:       # 이전 실행의 견본 제거
    prs.part.drop_rel(sld.rId)
    ids.remove(sld)

body = list(prs.slides)[2]                 # 슬라이드 3: 본문(표형)
tbl = lambda s: any(getattr(sh, "has_table", False) and sh.has_table for sh in [s])


def sample_slide(draw):
    new = layouts.clone_slide(prs, body, skip_prefix="__none__")
    for sh in list(new.shapes):            # 표는 빼고 나머지(제목, 인용, 출처, 번호)만 남긴다
        if getattr(sh, "has_table", False) and sh.has_table:
            sh._element.getparent().remove(sh._element)
    draw(new)
    return new


sample_slide(lambda s: layouts.add_chart(s, {
    "type": "column", "unit": "단위", "basis": "기간·범위·표본을 쓰는 영역",
    "categories": ["항목 A", "항목 B", "항목 C", "항목 D"],
    "series": [{"name": "계열", "values": [30, 45, 60, 80]}]}, alt="차트 견본", prefix=layouts.SAMPLE))
sample_slide(lambda s: layouts.add_cards(s, [
    {"title": "카드 제목", "body": "카드 본문을 두세 문장 이내로 쓰는 영역"} for _ in range(3)], prefix=layouts.SAMPLE))
sample_slide(lambda s: layouts.add_kpis(s, [
    {"value": "00%", "label": "지표 이름", "basis": "기간·범위·산출 방식"} for _ in range(3)], prefix=layouts.SAMPLE))
prs.save(TEMPLATE)
print("견본 슬라이드 추가:", len(prs.slides), "장")

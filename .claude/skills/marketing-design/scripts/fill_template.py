#!/usr/bin/env python3
"""템플릿 슬라이드를 복제하고 텍스트를 채워 PPTX를 만든다.

사용법: fill_template.py <spec.json> <out.pptx>
spec.json 예:
{"slides": [
  {"src": 1, "texts": {"프레젠테이션 제목": "2027 마케팅 전략", "부제 · 기준 시점": "2026.12", "CATEGORY": "전략"}},
  {"src": 3, "texts": {"01. 슬라이드 소제목": "시장 현황", "핵심 메시지를 한 문장으로 쓰는 영역": "...", "※ 출처: 기관명(날짜), 매체명(날짜)": "※ 출처: ..."}}
]}
src는 템플릿 슬라이드 번호(1 표지, 2 섹션, 3 본문, 4 참고자료, 5 마무리).
texts의 키는 템플릿의 기존 문구이며, 값으로 바꾼다. 서식(run)은 유지한다.
table(선택)은 표 셀을 위치로 채운다: "table": [["헤더1","헤더2"],["행1열1","행1열2"]]. 값이 null이면 그 셀은 그대로 둔다.
템플릿의 정확한 문구와 표 크기는 `fill_template.py --list`로 확인한다.
"""
import copy, json, sys
from pathlib import Path
from pptx import Presentation

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "marketing-template.pptx"

def replace_in_frame(tf, mapping):
    for p in tf.paragraphs:
        full = "".join(r.text for r in p.runs)
        if full in mapping and p.runs:
            p.runs[0].text = mapping[full]
            for r in p.runs[1:]:
                r.text = ""

def replace_text(shape, mapping):
    if shape.has_text_frame:
        replace_in_frame(shape.text_frame, mapping)
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            for cell in row.cells:
                replace_in_frame(cell.text_frame, mapping)

def fill_table(shape, rows):
    if not (getattr(shape, "has_table", False) and shape.has_table):
        return
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            if val is None or r >= len(shape.table.rows) or c >= len(shape.table.columns):
                continue
            tf = shape.table.cell(r, c).text_frame
            p = tf.paragraphs[0]
            if p.runs:
                p.runs[0].text = val
                for extra in p.runs[1:]:
                    extra.text = ""

def list_template():
    prs = Presentation(TEMPLATE)
    for i, s in enumerate(prs.slides, 1):
        print(f"--- src={i} ({s.slide_layout.name})")
        for sh in s.shapes:
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    t = "".join(r.text for r in p.runs)
                    if t:
                        print(f"  {t!r}")
            if getattr(sh, "has_table", False) and sh.has_table:
                print(f"  [표 {len(sh.table.rows)}행 x {len(sh.table.columns)}열]")

def main(spec_path, out_path):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    prs = Presentation(TEMPLATE)
    src_slides = list(prs.slides)
    ids = prs.slides._sldIdLst
    order = []
    for item in spec["slides"]:
        src = src_slides[item["src"] - 1]
        new = prs.slides.add_slide(src.slide_layout)
        for sh in list(new.shapes):
            sh._element.getparent().remove(sh._element)
        for sh in src.shapes:
            new.shapes._spTree.append(copy.deepcopy(sh._element))
        for rel in src.part.rels.values():
            if "notesSlide" in rel.reltype:
                continue
            if rel.is_external:
                new.part.rels.get_or_add_ext_rel(rel.reltype, rel._target)
            else:
                new.part.rels.get_or_add(rel.reltype, rel._target)
        for sh in new.shapes:
            replace_text(sh, item.get("texts", {}))
            if "table" in item:
                fill_table(sh, item["table"])
        order.append(new.slide_id)
    # 원본 5장을 제거하고 새 슬라이드만 남긴다
    for sld in list(ids)[:len(src_slides)]:
        prs.part.drop_rel(sld.rId)
        ids.remove(sld)
    prs.save(out_path)

if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        list_template(); sys.exit()
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])

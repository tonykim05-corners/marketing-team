#!/usr/bin/env python3
"""템플릿 슬라이드를 복제하고 내용을 채워 PPTX를 만든다.

사용법:
  fill_template.py --list                 템플릿의 문구·표 크기 출력
  fill_template.py <spec.json> <out.pptx> 덱 생성

spec.json:
{"slides": [
  {"src": 1,
   "texts": {"프레젠테이션 제목": "새 제목"},          # 기존 문구 -> 새 문구 (서식 유지)
   "lists": [{"anchor": "출처 1 — 기관명(날짜)",       # 이 문구가 든 칸의 문단을 items 개수만큼 복제
              "items": ["A", "B", "C"]}],
   "table": [["헤더1", "헤더2", "헤더3"], ["a", "b", "c"]]}   # 위치로 채움. 쓰지 않은 아래 행은 삭제
]}
src: 1 표지, 2 섹션, 3 본문(표형), 4 참고자료, 5 마무리, 6 본문(차트), 7 본문(카드), 8 본문(KPI).
추가 키: "cards": [{"title","body"}], "kpis": [{"value","label","basis"}],
        "chart": {"type": column|bar|stacked|line|pie, "unit", "basis", "categories": [], "series": [{"name","values":[]}]}, "alt": "차트 설명"
"""
import copy, json, sys
from pathlib import Path
from pptx import Presentation
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layouts

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "marketing-template.pptx"


def _set_para_text(p, text):
    """문단의 첫 run에 텍스트를 넣고 나머지 run은 비운다. run이 없는 문단(필드 등)은 건드리지 않는다."""
    runs = p.runs
    if not runs:
        return
    runs[0].text = text
    for r in runs[1:]:
        r.text = ""


def _replace_in_frame(tf, mapping):
    for p in tf.paragraphs:
        full = "".join(r.text for r in p.runs)
        if full in mapping:
            _set_para_text(p, mapping[full])


def _replace_text(shape, mapping):
    if shape.has_text_frame:
        _replace_in_frame(shape.text_frame, mapping)
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            for cell in row.cells:
                _replace_in_frame(cell.text_frame, mapping)


def _fill_list(slide, anchor, items):
    for sh in slide.shapes:
        if not sh.has_text_frame:
            continue
        paras = sh.text_frame.paragraphs
        match = [p for p in paras if "".join(r.text for r in p.runs) == anchor]
        if not match:
            continue
        proto = match[0]._p
        parent = proto.getparent()
        anchor_pos = list(parent).index(proto)
        if len(items) > 12:  # 출처가 많으면 한 줄에 둘씩 묶는다
            items = ["  ·  ".join(items[i:i + 2]) for i in range(0, len(items), 2)]
        clones = []
        for text in items:
            c = copy.deepcopy(proto)
            clones.append(c)
        for p in paras:
            parent.remove(p._p)
        for i, c in enumerate(clones):
            parent.insert(anchor_pos + i, c)
        for c, text in zip(clones, items):
            from pptx.text.text import _Paragraph
            _set_para_text(_Paragraph(c, sh.text_frame), text)
        if len(items) > 9:  # 항목이 많으면 글자와 간격을 줄여 상자 안에 넣는다
            sz = "1000" if len(items) <= 14 else "900"
            for c in clones:
                for e in c.iter(qn("a:rPr"), qn("a:endParaRPr")):
                    e.set("sz", sz)
                for e in c.iter(qn("a:spcPts")):
                    e.set("val", "300")
        return
    raise SystemExit(f"lists.anchor를 찾지 못했다: {anchor!r}")


def _fill_table(shape, rows):
    tbl = shape.table
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            if val is None or r >= len(tbl.rows) or c >= len(tbl.columns):
                continue
            _set_para_text(tbl.cell(r, c).text_frame.paragraphs[0], val)
    # 쓰지 않은 아래 행 삭제
    tr_list = tbl._tbl.findall(qn("a:tr"))
    for tr in tr_list[len(rows):]:
        tbl._tbl.remove(tr)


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


def build(spec, out_path):
    prs = Presentation(TEMPLATE)
    src_slides = list(prs.slides)
    ids = prs.slides._sldIdLst
    for item in spec["slides"]:
        new = layouts.clone_slide(prs, src_slides[item["src"] - 1])
        for sh in new.shapes:
            _replace_text(sh, item.get("texts", {}))
            if "table" in item and getattr(sh, "has_table", False) and sh.has_table:
                _fill_table(sh, item["table"])
        for lst in item.get("lists", []):
            _fill_list(new, lst["anchor"], lst["items"])
        if "cards" in item:
            layouts.add_cards(new, item["cards"])
        if "kpis" in item:
            layouts.add_kpis(new, item["kpis"])
        if "chart" in item:
            layouts.add_chart(new, item["chart"], alt=item.get("alt", ""))
    for sld in list(ids)[:len(src_slides)]:
        prs.part.drop_rel(sld.rId)
        ids.remove(sld)
    prs.save(out_path)


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        list_template()
    elif len(sys.argv) == 3:
        build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2])
    else:
        sys.exit(__doc__)

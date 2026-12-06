---
name: marketing-design
description: 마케팅 콘텐츠(content/*.md)를 marketing-template.pptx 템플릿과 Pretendard 폰트로 PPTX 발표 자료로 만든다. 슬라이드, 덱, 발표 자료, PPTX 제작·수정 요청에 사용한다.
---

# 마케팅 PPTX 디자인 (Designer)

`content/<주제>.md`를 `output/<주제>.pptx`로 만든다. 새 덱을 처음부터 그리지 않고 템플릿 슬라이드를 복제해 채운다. 공식 `pptx` 스킬의 원칙(구조 작업 후 내용 편집, 검증, 시각 QA)과 `frontend-design` 스킬의 원칙(내용에 맞춘 선택, 기본값 회피)을 따른다.

## 템플릿 칸
템플릿: `${CLAUDE_SKILL_DIR}/assets/marketing-template.pptx` (16:9, 슬라이드 5장)

| src | 유형 | 칸(템플릿 기존 문구) |
|---|---|---|
| 1 | 표지 | `프레젠테이션 제목`, `부제 · 기준 시점`, `CATEGORY` |
| 2 | 섹션 | `I.  섹션 제목`, `01. 소주제 하나`, `02. 소주제 둘` |
| 3 | 본문(표형) | `01. 슬라이드 소제목`, `핵심 메시지를 한 문장으로 쓰는 영역`, 표 6행×3열, `“ 강조할 인용 또는 핵심 한 줄 ”`, `※ 출처: 기관명(날짜), 매체명(날짜)` |
| 4 | 참고자료 | `주요 출처`·`확인 한계` 두 상자, 하단 `※ 전체 출처·URL: research/파일명.md` |
| 5 | 마무리 | `감사합니다.`, `SUBTITLE`, `BRAND` |

정확한 문구와 표 크기는 `python3 ${CLAUDE_SKILL_DIR}/scripts/fill_template.py --list`로 확인한다.

## 작업 순서
1. `content/<주제>.md`를 읽고 슬라이드마다 src 번호를 정한다. 본문(src 3)을 반복 사용하고, 섹션이 바뀔 때 src 2를 넣는다. 구성은 표지 → (섹션 → 본문…) → 참고자료 → 마무리.
2. `spec.json`을 쓴다. 형식은 `fill_template.py`의 docstring을 따른다. `texts`는 문구 교체, `table`은 표 셀을 위치로 채운다.
3. 실행: `python3 ${CLAUDE_SKILL_DIR}/scripts/fill_template.py spec.json output/<주제>.pptx`
4. 시각 검수: `bash ${CLAUDE_SKILL_DIR}/scripts/render.sh output/<주제>.pptx /tmp/<주제>-qa` 후 슬라이드 이미지를 모두 열어 본다.
5. 문제를 고치고 3~4를 반복한다. 끝나면 `marketing-publish` 스킬로 넘긴다.

## 디자인 규칙
- 색과 서체는 템플릿 테마를 쓴다. 주 색 `007FF4`, 보조 `1EB2B2`, 강조 `FA683C`, 본문 `131517`, 연한 배경 `F5F9FD`. 새 색을 추가하지 않는다.
- 폰트는 Pretendard만 쓴다. 첨부는 Light, Bold, Black 세 가지다. 제목 Bold, 본문 Light, 표지 강조 Black. 다른 굵기를 지정하지 않는다.
- 슬라이드 한 장에 메시지 하나. 제목 끝에 마침표를 쓰지 않는다.
- 표의 빈 칸이나 남는 행은 지운다. 값이 없는 칸에 "내용"을 남기지 않는다.
- 번호 표기(01, 02)는 실제 순서가 있는 내용에만 쓴다.
- 칸을 늘리거나 글자 크기를 줄여 억지로 맞추지 말고, 문장을 줄이거나 슬라이드를 나눈다.

## 검수 기준
- 글자가 상자 밖으로 넘치거나 잘리지 않는다.
- 템플릿 문구(`내용`, `기관명`, `SUBTITLE`, `BRAND`, `CATEGORY` 등)가 남아 있지 않다.
  확인: `python3 -c "from pptx import Presentation;import sys;[print(i,t) for i,s in enumerate(Presentation(sys.argv[1]).slides,1) for sh in s.shapes if sh.has_text_frame for t in [sh.text_frame.text] if any(k in t for k in ('내용','기관명','SUBTITLE','BRAND','CATEGORY','소주제','섹션 제목'))]" output/<주제>.pptx`
- 같은 유형 슬라이드에서 제목 위치가 같다.
- 슬라이드 번호 칸이 실제 순서와 맞다(템플릿에는 5, 20처럼 고정 숫자가 있다. 순서와 다르면 고친다).

---
name: marketing-design
description: 마케팅 콘텐츠(content/*.md)를 marketing-template.pptx 템플릿과 Pretendard 폰트로 PPTX 발표 자료로 만든다. 슬라이드, 덱, 발표 자료, PPTX 제작·수정 요청에 사용한다.
---

# 마케팅 PPTX 디자인 (Designer)

`content/<slug>.md`를 `output/<slug>.pptx`로 만든다. 새 덱을 처음부터 그리지 않고 템플릿 슬라이드를 복제해 채운다. 공식 `pptx` 스킬의 원칙(구조 작업 후 내용 편집, 검증, 시각 QA)과 `frontend-design` 스킬의 원칙(내용에 맞춘 선택, 기본값 회피)을 따른다.

## 템플릿 칸
템플릿: `${CLAUDE_SKILL_DIR}/assets/marketing-template.pptx` (16:9, 슬라이드 8장)

| src | 유형 | 칸(템플릿 기존 문구) |
|---|---|---|
| 1 | 표지 | `프레젠테이션 제목`, `부제 · 기준 시점`, `CATEGORY` |
| 2 | 섹션 | `I.  섹션 제목`, `01. 소주제 하나`, `02. 소주제 둘` |
| 3 | 본문(표형) | `01. 슬라이드 소제목`, `핵심 메시지를 한 문장으로 쓰는 영역`, 표 6행×3열, `“ 강조할 인용 또는 핵심 한 줄 ”`, `※ 출처: 기관명(날짜), 매체명(날짜)` |
| 4 | 참고자료 | `주요 출처`·`확인 한계` 두 상자, 하단 `※ 전체 출처·URL: research/파일명.md` |
| 5 | 마무리 | `감사합니다.`, `SUBTITLE`, `BRAND` |
| 6 | 본문(차트) | 본문과 같은 제목·인용·출처 칸 + 네이티브 차트(막대·가로막대·누적·선·원) + `단위 \| 기준` 줄 |
| 7 | 본문(카드) | 본문과 같은 칸 + 카드 2~4개(제목·본문). `summary`(핵심 요약)도 이 슬라이드를 쓴다 |
| 8 | 본문(KPI) | 본문과 같은 칸 + KPI 2~4개(값·지표 이름·기준) |

6~8번의 차트·카드·KPI는 `layouts.py`가 값에 맞춰 그린다(템플릿의 `SAMPLE-` 도형은 견본이라 복제되지 않는다). 견본을 고치려면 `layouts.py`를 수정하고 `build_template.py`를 다시 실행한다.

정확한 문구와 표 크기는 `python3 ${CLAUDE_SKILL_DIR}/scripts/fill_template.py --list`로 확인한다.

## 작업 순서
입력은 `content/<slug>.md` 하나다. 이 파일은 writer가 정해진 형식으로 썼으므로 spec을 손으로 쓰지 않는다.

1. 빌드: `python3 scripts/pipeline.py build <slug>`
   - content 검사를 먼저 하고, 실패하면 오류 목록만 출력한다. 오류는 content를 고쳐야 한다(writer에게 돌려보낸다). 디자이너가 내용을 고치지 않는다.
   - 통과하면 `output/<slug>.spec.json`과 `output/<slug>.pptx`를 만든다.
2. 잔존 문구 검사: `python3 scripts/pipeline.py check-deck <slug>` (`OK`여야 한다)
3. 시각 검수: `bash ${CLAUDE_SKILL_DIR}/scripts/render.sh output/<slug>.pptx /tmp/<slug>-qa` 후 슬라이드 이미지를 모두 열어 본다.
4. 차트는 값 레이블, 범례, 단위·기준 줄이 읽히는지 본다. 글자 넘침이나 잘림이 있으면 content의 문장을 줄여야 한다. 문장 수정은 writer 몫이므로 `content/<slug>.md`와 문제 슬라이드 번호를 알리고 돌려보낸다. 1~3을 다시 한다.
5. 통과하면 `marketing-publish`로 넘긴다.

템플릿에 없는 레이아웃(차트, 카드 등)이 필요하면 `fill_template.py`의 spec 형식(`texts`, `lists`, `table`)을 직접 써서 확장한다. 그 경우 `.claude/skills/marketing-design/assets/`의 템플릿에 슬라이드를 추가하고 이 문서의 표를 갱신한다.

## 디자인 규칙
- 색과 서체는 템플릿 테마를 쓴다. 주 색 `007FF4`, 보조 `1EB2B2`, 강조 `FA683C`, 본문 `131517`, 연한 배경 `F5F9FD`. 새 색을 추가하지 않는다.
- 폰트는 Pretendard만 쓴다. 첨부는 Light, Bold, Black 세 가지뿐이므로 다른 굵기를 지정하지 않는다. 템플릿이 정한 굵기를 그대로 둔다.
- 차트: 제목은 슬라이드 제목(주장)이 맡고, 단위와 기준은 차트 아래 줄에 둔다. 막대·누적은 0에서 시작하며 축을 자르지 않는다. 색은 템플릿 팔레트 순서이고 계열은 4개 이하다.
- 슬라이드 한 장에 메시지 하나. 제목 끝에 마침표를 쓰지 않는다.
- 표는 쓰지 않은 아래 행을 자동으로 지운다. "내용" 같은 자리표시 문구를 남기지 않는다.
- 번호 표기(01, 02)는 실제 순서가 있는 내용에만 쓴다.
- 칸을 늘리거나 글자 크기를 줄여 억지로 맞추지 말고, 문장을 줄이거나 슬라이드를 나눈다.

## 검수 기준
- 글자가 상자 밖으로 넘치거나 잘리지 않는다.
- 템플릿 문구(`기관명`, `SUBTITLE`, `BRAND`, `CATEGORY`, `소주제` 등)가 남아 있지 않다. `check-deck`이 검사한다.
- 같은 유형 슬라이드에서 제목 위치가 같다.
- 슬라이드 번호는 자동 필드라 순서대로 표시된다(검수 이미지에서 확인).
- 본문 슬라이드 아래쪽이 크게 비지 않는다(표 데이터 3~5행).

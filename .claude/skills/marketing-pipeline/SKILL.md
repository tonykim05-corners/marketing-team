---
name: marketing-pipeline
description: 주제를 받아 리서치, 구조 설계, 작성, PPTX 디자인, PDF 발행까지 마케팅 문서 제작 5단계를 순서대로 실행한다. "마케팅 자료 만들어줘", "발표 자료 만들어줘", "/marketing-pipeline 주제" 요청에 사용한다.
argument-hint: <주제>
---

# 마케팅 파이프라인 실행

규칙의 원본은 `CLAUDE.md`의 "Workflow"와 "Handoff contract"다. 이 스킬은 그 순서를 실행하는 체크리스트다. 인자: `$ARGUMENTS`

## 0. 준비
1. 주제, 대상 독자, 목적, 기준 시점(YYYY.MM), 브랜드를 정한다. 사용자가 말하지 않은 값은 합리적으로 정하되 마지막에 알린다. 정할 수 없고 결과가 크게 달라지면 사용자에게 묻는다.
2. `slug`를 `YYYYMM-영문-하이픈` 형식으로 만든다(예: `202701-sns-trend`).
3. 폰트 확인: `fc-list | grep -qi pretendard || (mkdir -p ~/.fonts && cp assets/fonts/*.ttf ~/.fonts/ && fc-cache -f)`
4. 이어서 하는 작업이면 `python3 scripts/pipeline.py status <slug>`로 마지막 통과 단계를 찾아 그 다음부터 한다.

## 1~3. 서브에이전트 (한 번에 하나씩, 순서대로)
각 단계: 서브에이전트 호출 → `python3 scripts/pipeline.py check <단계> <slug>` 직접 실행 → `OK`면 다음 단계.
- `researcher`: `slug`, `topic`, `audience`, `purpose`, `base_date`, `brand`를 프롬프트에 모두 적는다.
- `organizer`: `slug`만 전달.
- `writer`: `slug`만 전달.
검사 출력의 `FAIL`은 오류, `~ 경고`는 품질 경고다. 경고는 에이전트가 해소하거나 최종 응답에 이유를 적게 하고, 메인 세션은 남은 경고를 모아 두었다가 마지막에 보고한다.
`FAIL`이면 같은 에이전트를 다시 호출하되 프롬프트에 FAIL 출력 전체를 붙인다. 같은 단계에서 두 번 실패하면 멈추고 사용자에게 상황을 알린다.

## 4. Designer
`marketing-design` 스킬을 따른다. 빌드 오류는 content 문제이므로 writer를 FAIL 출력과 함께 다시 호출한다.

## 5. Publisher
`marketing-publish` 스킬을 따른다. 시작할 때 `python3 scripts/pipeline.py quality <slug>`로 전 단계를 한 번 더 검사하고, 출력된 스토리라인과 근거 추적 통계를 읽는다.

## 끝
`output/<slug>.pdf`(최종), `output/<slug>.pptx`를 알리고, 사용자가 말하지 않아 내가 정한 값(대상 독자, 기준 시점, 브랜드 등)과 research의 `확인 한계` 핵심을 함께 보고한다.

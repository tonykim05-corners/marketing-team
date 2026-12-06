# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

마케팅 문서·발표 자료를 만드는 5단계 에이전트 파이프라인이다. 소스 코드 빌드나 테스트는 없고, 서브에이전트 3개와 스킬 3개(`marketing-pipeline`, `marketing-design`, `marketing-publish`)가 `.claude/` 아래에 정의돼 있다. 문서는 한국어로 쓴다.

## Workflow

메인 세션이 오케스트레이터다. 서브에이전트끼리는 서로 호출하지 않고, 메인 세션이 한 단계씩 순서대로 호출한다. 사용자 요청이 "마케팅 자료 만들기"이면 `/marketing-pipeline <slug>` 스킬을 따른다.

| 단계 | 구성 | 모델 | 읽는 파일 → 쓰는 파일 | 통과 검사 |
|---|---|---|---|---|
| 1 Researcher | 서브에이전트 `researcher` | sonnet | (프롬프트) → `research/<slug>.md` | `pipeline.py check research <slug>` |
| 2 Organizer | 서브에이전트 `organizer` | sonnet | research → `outline/<slug>.md` | `pipeline.py check outline <slug>` |
| 3 Writer | 서브에이전트 `writer` | opus | outline + research → `content/<slug>.md` | `pipeline.py check content <slug>` |
| 4 Designer | 스킬 `marketing-design` | - | content → `output/<slug>.pptx` | `pipeline.py build <slug>`, `check-deck <slug>`, 시각 검수 |
| 5 Publisher | 스킬 `marketing-publish` | - | pptx → `output/<slug>.pdf` | `pipeline.py quality <slug>`, `publish.sh` (페이지 수, Pretendard 임베드, PDF 메타데이터) |

규칙:
1. **slug**: `YYYYMM-영문-하이픈`(예: `202701-sns-trend`). 모든 단계의 파일명이 같은 slug를 쓴다.
2. **게이트**: 단계의 검사가 `OK`가 아니면 다음 단계로 가지 않는다. 검사는 서브에이전트가 끝내기 전에 한 번 돌리고, 메인 세션이 호출 직후 다시 돌려 확인한다.
3. **서브에이전트는 대화 기록을 보지 못한다.** 프롬프트에는 slug와 필요한 값만 적고, 나머지는 앞 단계 파일에서 읽게 한다. 값을 프롬프트로만 전달하지 않는다(재개할 때 사라진다).
4. **실패 처리**: 검사가 `FAIL`이면 같은 에이전트를 다시 호출하며 FAIL 출력 전체를 붙인다. 같은 단계에서 두 번 실패하면 멈추고 사용자에게 알린다.
5. **역류**: 문제의 원인이 앞 단계에 있으면 그 단계로 돌아간다(글자 넘침 → writer가 content를 줄인다, 근거 부족 → researcher). 뒤 단계가 앞 단계 파일을 직접 고치지 않는다.
6. **재개**: `python3 scripts/pipeline.py status <slug>`로 어디까지 통과했는지 보고 이어서 한다.
7. **최종 응답**: 서브에이전트는 `DONE <경로>` 한 줄과 3줄 이내의 메모만 돌려준다. 산출물 내용은 파일에 있다.

## Handoff contract

각 파일의 형식은 서브에이전트 정의(`.claude/agents/*.md`)에 있고, `scripts/pipeline.py`가 이 형식을 검사한다. 형식을 바꿀 때는 에이전트 정의, `pipeline.py`, 이 문서를 함께 고친다.

| 파일 | 필수 구조 | 다음 단계가 의존하는 것 |
|---|---|---|
| `research/<slug>.md` | frontmatter(`topic, slug, base_date, audience, purpose, brand`), 섹션 `핵심 발견`(번호 목록, 각 `(출처: 기관명, 날짜)`), `트렌드 분석`(`변화 → 근거 → 시사점`), `출처`(`- [1차\|2차\|3차] 기관명(YYYY.MM) — URL (접속 YYYY.MM)`), `확인 한계` | audience·purpose·base_date·brand는 이후 단계의 유일한 원본이다. 수치는 이 파일에 있어야 content에 쓸 수 있다 |
| `outline/<slug>.md` | frontmatter(`topic, slug, tone`), `## S1 \| cover` ... `## S<N> \| closing`. 마지막 앞은 `references`. 본문류는 `title, message, evidence` | 슬라이드 순서·유형이 content의 뼈대다 |
| `content/<slug>.md` | frontmatter(`topic, slug, category, brand, author, version, tone, keywords`), outline과 같은 `## S<n> \| <유형>` 섹션, 유형별 키 | `build`가 키 이름으로 템플릿 칸을 채운다 |

슬라이드 유형(템플릿 슬라이드와 1:1). 제한을 넘으면 검사가 실패한다.

| 유형 | 템플릿 | 키 | 제한 |
|---|---|---|---|
| cover | 1 | `title`, `subtitle` (+ frontmatter `category`) | 제목 28자 |
| summary | 7 | `message`, `cards:`, `quote` (결론을 먼저 말한다. label은 자동으로 "핵심 요약") | 카드 3~4개 |
| section | 2 | `title`, `items:` | 항목 1~4개 |
| body | 3 | `label`, `message`, `table`, `quote`, `source` | 표 3열, 데이터 3~5행, 칸 30자 |
| chart | 6 | `label`, `message`, `chart`(column/bar/stacked/line/pie), `unit`, `basis`, `categories`(`a \| b`), `series:`(`- 이름 \| 값 \| 값`), `quote`, `source` | 범주 2~8(pie 2~6), 계열 4개 이하, 값은 숫자 |
| cards | 7 | `label`, `message`, `cards:`(`- 제목 \| 본문`), `quote`, `source` | 카드 2~4개, 제목 16자, 본문 70자 |
| kpi | 8 | `label`, `message`, `kpis:`(`- 값 \| 지표 이름 \| 기준`), `quote`, `source` | 2~4개, 이름 16자, 기준 40자 |
| references | 4 | `subtitle`, `sources:`, `limits:`, `quote` | sources 3개+, limits 2개+ |
| closing | 5 | `title`, `subtitle` (+ frontmatter `brand`) | |

공통: message는 60자 이내의 완결된 주장 문장이고 outline의 `tone`으로 끝난다. quote는 45자 이내. 제목·label·message 끝에 마침표를 쓰지 않는다. 본문류가 3장 이상이면 S2는 `summary`다.

## Quality standards

학술 출판과 전문가 발표에서 쓰는 기준을 기계가 확인할 수 있는 규칙으로 옮긴 것이다. 오류(E)는 다음 단계로 못 넘어가고, 경고(W)는 해소하거나 최종 보고에 이유를 적는다. 규칙 번호는 `pipeline.py` 출력과 같다. 기준값은 `pipeline.py`의 `LIM`에 있다.

| 분야 | 규칙 | 수준 | 내용 |
|---|---|---|---|
| 출처 | R2, R3 | E | 발견마다 출처를 달고, 인용한 기관은 `출처` 목록에 있어야 한다. 출처 5개 이상, 그중 `[1차]`(공식 통계, 논문, 기관 보고서) 2개 이상, URL 중복 없음 |
| 출처 | R4, R7 | W | 기준 시점보다 3년 넘은 자료, `[3차]` 30% 초과, 접속일 없음, 수치를 `[3차]`에만 의존 |
| 삼각 검증 | R5, R6 | E | 확인 한계 2개 이상. 트렌드는 `변화 → 근거 → 시사점` 세 부분 |
| 근거 추적 | C3 | E | 슬라이드 출처는 research `출처`와 references에 모두 있어야 한다(없는 인용, 유령 참고문헌 금지). `[3차]` 인용은 경고(C18), 본문에서 인용 안 된 참고문헌은 경고(C16) |
| 수치 추적 | C4 | E | 단위·소수점·세 자리 이상 수치(차트 값, KPI 포함)는 research에 있어야 한다. 직접 계산·추정한 값은 칸 또는 `basis`에 `자체 계산`/`추정`/`가정`/`예시`를 쓴다 |
| 구조 | O2, O3 | E | 슬라이드마다 message와 근거 번호(`핵심 발견 #n`, research에 있는 번호). 본문 3장 이상이면 결론 먼저(S2 summary). 빈 섹션 금지. 본문 6장 이상이면 섹션 2개 이상 |
| 구조 | O4, O6, O8 | W | research 발견의 60% 미만만 근거로 쓰임, 같은 유형 4장 연속, 표형 60% 초과, 본문 5~25장 범위 밖 |
| 문장 | C2, C12 | E | message는 주장 문장이고 문체 통일. message 중복·label과 동일 금지 |
| 문장 | C5 | E/W | 근거 없는 과장어(`혁신적`, `압도적`, `완벽`, `반드시` 등)는 오류. 최상급(`최고`, `최대`, `1위`)은 출처 없으면 경고 |
| 문장 | C6, C7, C13, C14 | W | 수치 없는 모호어(`많은`, `대부분`, `크게`), 인과·입증 표현(`때문입니다`, `입증`), 약어 첫 사용 미정의, label 번호 순서 |
| 차트 | C8 | E | 단위(`unit`)와 기간·범위(`basis`, 연도 포함) 필수. 값 개수 일치, 숫자만, pie는 1계열이고 %면 합 100, line은 시점 3개 이상, stacked는 2계열 이상. 막대·누적은 0에서 시작(자동). 대체 텍스트 자동 생성 |
| KPI | C9 | E | 값에 숫자, 기준에 기간 또는 산출 방식 |
| 부하 | C10, C11 | E/W | 칸별 글자 수 제한은 오류, 한 장 420자 초과는 경고 |
| 출판 메타 | C19 | E/W | `author`, `version` 필수, `keywords` 권장. publish 단계에서 PDF 제목·저자·키워드·언어(ko-KR)와 슬라이드별 책갈피로 기록 |
| 산출물 | D1~D3 | E/W | 템플릿 문구 잔존(E), 표가 아래로 넘침(E), 차트 대체 텍스트 없음(E), 글자가 상자를 넘을 가능성(W, 이미지로 확인) |

기준을 직접 적용하는 사람이 알아야 할 점:
- 이 검사는 형식과 추적 가능성만 본다. 주장이 맞는지, 출처가 믿을 만한지는 사람이나 reviewer가 판단한다. `quality` 출력의 스토리라인(제목만 이어 읽기)과 근거 추적 통계로 마지막에 한 번 읽는다.
- 한국어 문장 검사는 어미와 어휘 목록 기반이라 완전하지 않다. 목록은 `pipeline.py` 상단(`HYPE_ERR`, `VAGUE`, `CAUSAL`)에 있다.

## Commands

```bash
# 템플릿의 정확한 문구·표 크기 확인
python3 .claude/skills/marketing-design/scripts/fill_template.py --list
# 단계별 산출물 검사 / 진행 상태 / 빌드 / 잔존 문구 검사
python3 scripts/pipeline.py check research|outline|content <slug> [--strict]
python3 scripts/pipeline.py status <slug>
python3 scripts/pipeline.py build <slug>
python3 scripts/pipeline.py check-deck <slug>
# 전 단계 검사 + 스토리라인 + 근거 추적 통계 (발행 직전에 실행)
python3 scripts/pipeline.py quality <slug>
# 템플릿에 본문 변형 견본 슬라이드(6 차트, 7 카드, 8 KPI) 다시 만들기
python3 .claude/skills/marketing-design/scripts/build_template.py
# PPTX 시각 검수용 이미지 생성
bash .claude/skills/marketing-design/scripts/render.sh output/<slug>.pptx /tmp/<slug>-qa
# PDF 변환과 검수(페이지 수, Pretendard 임베드)
bash .claude/skills/marketing-publish/scripts/publish.sh output/<slug>.pptx
```

필요한 도구: python-pptx, pypdf, pdfplumber, LibreOffice(`soffice`), poppler(`pdftoppm`, `pdffonts`).

## Things to know

- PPTX는 처음부터 그리지 않고 `.claude/skills/marketing-design/assets/marketing-template.pptx`(슬라이드 5장: 표지, 섹션, 본문(표형), 참고자료, 마무리)를 복제해 채운다.
- 폰트는 Pretendard(Light, Bold, Black 세 가지만 있음). 원본은 `assets/fonts/`에 있고, 새 환경에서는 `mkdir -p ~/.fonts && cp assets/fonts/*.ttf ~/.fonts/ && fc-cache -f`로 설치해야 PDF에 임베드된다. 설치가 안 되면 `publish.sh`가 실패한다.
- PPTX에는 폰트가 임베드되지 않으므로 최종 배포본은 PDF다.
- 템플릿의 고정 문구(`기관명`, `SUBTITLE`, `BRAND` 등)가 남으면 `check-deck`이 실패한다. 슬라이드 번호는 자동 필드다.
- 본문 변형은 표(3), 차트(6), 카드(7), KPI(8)다. 템플릿의 6~8번 슬라이드는 `build_template.py`가 만든 견본이며, `SAMPLE-` 도형은 빌드할 때 복제하지 않고 `layouts.py`가 실제 값으로 새로 그린다. 새 변형은 `layouts.py`에 함수를 추가하고 `build_template.py`, `fill_template.py`, `pipeline.py`(`TYPES`, `SRC`, `to_spec`, 검사)를 함께 확장한다.
- 차트는 PowerPoint 네이티브 차트라 PPTX에서 데이터를 편집할 수 있다. 색은 템플릿 팔레트(남색, 파랑, 청록, 주황, 회색) 순서다.
- 출처는 `research/<slug>.md`에 기록하고 참고자료 슬라이드가 그 경로를 가리킨다(`build`가 자동으로 채운다).
- `output/<slug>.spec.json`은 `build`가 만드는 중간 파일이다. 직접 고치지 않는다.

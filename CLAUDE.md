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
| 5 Publisher | 스킬 `marketing-publish` | - | pptx → `output/<slug>.pdf` | `publish.sh` (페이지 수, Pretendard 임베드) |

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
| `research/<slug>.md` | frontmatter(`topic, slug, base_date, audience, purpose, brand`), 섹션 `핵심 발견`(번호 목록 5개+, 각 `(출처: ...)`), `트렌드 분석`, `출처`(`- 기관명(날짜) — URL` 3개+), `확인 한계` | audience·purpose·base_date·brand는 이후 단계의 유일한 원본이다 |
| `outline/<slug>.md` | frontmatter(`topic, slug, tone`), `## S1 | cover` ... `## S<N> | closing`. 마지막 앞은 `references`. body는 `title, message, evidence, format` | 슬라이드 순서·유형이 content의 뼈대다 |
| `content/<slug>.md` | frontmatter(`topic, slug, category, brand, tone`), outline과 같은 `## S<n> | <유형>` 섹션, 유형별 키 | `build`가 키 이름으로 템플릿 칸을 채운다 |

슬라이드 유형별 content 키(템플릿 칸과 1:1):

| 유형 | 템플릿 | 키 | 제한 |
|---|---|---|---|
| cover | 슬라이드 1 | `title`, `subtitle` (+ frontmatter `category`) | 제목 28자 이내 |
| section | 슬라이드 2 | `title`, `items:` 목록 | 항목 1~4개 |
| body | 슬라이드 3 | `label`, `message`, `table`, `quote`, `source` | 표 3열, 데이터 3~5행, message 60자 이내, source는 `※ 출처:`로 시작 |
| references | 슬라이드 4 | `subtitle`, `sources:`, `limits:`, `quote` | sources 3개+, limits 1개+ |
| closing | 슬라이드 5 | `title`, `subtitle` (+ frontmatter `brand`) | |

## Commands

```bash
# 템플릿의 정확한 문구·표 크기 확인
python3 .claude/skills/marketing-design/scripts/fill_template.py --list
# 단계별 산출물 검사 / 진행 상태 / 빌드 / 잔존 문구 검사
python3 scripts/pipeline.py check research|outline|content <slug>
python3 scripts/pipeline.py status <slug>
python3 scripts/pipeline.py build <slug>
python3 scripts/pipeline.py check-deck <slug>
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
- 본문 슬라이드는 표 하나(3열)만 지원한다. 차트·카드형이 필요하면 템플릿에 슬라이드를 추가하고 `fill_template.py`/`pipeline.py`의 `to_spec`을 확장한다.
- 출처는 `research/<slug>.md`에 기록하고 참고자료 슬라이드가 그 경로를 가리킨다(`build`가 자동으로 채운다).
- `output/<slug>.spec.json`은 `build`가 만드는 중간 파일이다. 직접 고치지 않는다.

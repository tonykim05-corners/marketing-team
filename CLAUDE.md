# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

마케팅 문서·발표 자료를 만드는 5단계 에이전트 파이프라인이다. 소스 코드 빌드나 테스트는 없고, 서브에이전트 3개와 스킬 2개가 `.claude/` 아래에 정의돼 있다. 문서는 한국어로 쓴다.

## Pipeline

메인 세션이 아래 순서로 호출한다. 단계 사이의 인계는 파일로 한다. 단계를 건너뛰지 않는다.

| 단계 | 구성 | 모델 | 입력 → 출력 |
|---|---|---|---|
| 1 Researcher | 서브에이전트 `researcher` | sonnet | 주제 → `research/<주제>.md` |
| 2 Organizer | 서브에이전트 `organizer` | sonnet | research → `outline/<주제>.md` |
| 3 Writer | 서브에이전트 `writer` | opus | outline + research → `content/<주제>.md` |
| 4 Designer | 스킬 `marketing-design` | - | content → `output/<주제>.pptx` |
| 5 Publisher | 스킬 `marketing-publish` | - | pptx → `output/<주제>.pdf` (최종 배포본) |

## Commands

```bash
# 템플릿의 정확한 문구·표 크기 확인
python3 .claude/skills/marketing-design/scripts/fill_template.py --list
# spec.json으로 PPTX 생성
python3 .claude/skills/marketing-design/scripts/fill_template.py spec.json output/<주제>.pptx
# PPTX 시각 검수용 이미지 생성
bash .claude/skills/marketing-design/scripts/render.sh output/<주제>.pptx /tmp/<주제>-qa
# PDF 변환과 검수(페이지 수, Pretendard 임베드)
bash .claude/skills/marketing-publish/scripts/publish.sh output/<주제>.pptx
```

필요한 도구: python-pptx, pypdf, pdfplumber, LibreOffice(`soffice`), poppler(`pdftoppm`, `pdffonts`).

## Things to know

- PPTX는 처음부터 그리지 않고 `.claude/skills/marketing-design/assets/marketing-template.pptx`(슬라이드 5장: 표지, 섹션, 본문(표형), 참고자료, 마무리)를 복제해 채운다.
- 폰트는 Pretendard(Light, Bold, Black 세 가지만 있음). 원본은 `assets/fonts/`에 있고, 새 환경에서는 `mkdir -p ~/.fonts && cp assets/fonts/*.ttf ~/.fonts/ && fc-cache -f`로 설치해야 PDF에 임베드된다. 설치가 안 되면 `publish.sh`가 실패한다.
- PPTX에는 폰트가 임베드되지 않으므로 최종 배포본은 PDF다.
- 템플릿에는 고정 문구(`내용`, `기관명`, 슬라이드 번호 숫자 등)가 있어 채운 뒤 남아 있지 않은지 확인해야 한다.
- 출처는 `research/` 파일에 기록하고 참고자료 슬라이드에서 그 경로를 가리킨다.

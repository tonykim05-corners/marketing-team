# Marketing Team

마케팅 캠페인 기획·실행 자료를 만드는 에이전트 팀 작업 폴더입니다.

## 파이프라인
Researcher → Organizer → Writer → Designer → Publisher

| 단계 | 역할 | 구성 |
|---|---|---|
| 1 Researcher | 웹 검색, 자료 수집, 트렌드 분석 | 서브에이전트(Sonnet) |
| 2 Organizer | 구조 설계, 목차, MECE 적용 | 서브에이전트(Sonnet) |
| 3 Writer | 콘텐츠 작성, 문체 통일, 가독성 | 서브에이전트(Opus) |
| 4 Designer | 레이아웃, 비주얼, 브랜딩 (PPTX) | 스킬 `marketing-design` |
| 5 Publisher | PDF 변환, 품질 검수, 배포 준비 | 스킬 `marketing-publish` |

## 폴더 구조
```
.claude/agents/     researcher, organizer, writer
.claude/skills/     marketing-pipeline (전체 실행), marketing-design (템플릿 포함), marketing-publish
scripts/pipeline.py 단계 사이 인계 검사, PPTX 빌드
assets/fonts/       Pretendard Light, Bold, Black
research/           1단계 산출물
outline/            2단계 산출물
content/            3단계 산출물
output/             PPTX, PDF 최종 산출물
```

## 사용법
Claude Code에서 이 폴더를 열고 `/marketing-pipeline <주제>`를 실행하거나 "2027년 상반기 SNS 마케팅 트렌드 발표 자료를 만들어줘"처럼 요청하면 위 순서대로 진행합니다. 각 단계는 파일로 인계되고, 형식 검사를 통과해야 다음 단계로 넘어갑니다.
상세 규칙은 `CLAUDE.md`를 참고하세요.

## 담당자
(추후 작성)

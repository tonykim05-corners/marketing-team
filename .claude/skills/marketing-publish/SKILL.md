---
name: marketing-publish
description: 완성된 마케팅 PPTX를 PDF로 변환하고 폰트·페이지·텍스트 품질을 검수해 배포 가능한 상태로 만든다. PDF 변환, 최종 배포본, 품질 검수 요청에 사용한다.
---

# 마케팅 PDF 발행 (Publisher)

`output/<주제>.pptx`를 `output/<주제>.pdf`로 변환하고 검수한다. PDF 처리 도구와 검수 방식은 공식 `pdf` 스킬(pypdf, pdfplumber, poppler)을 따른다.

## 작업 순서
1. 변환·검수: `bash ${CLAUDE_SKILL_DIR}/scripts/publish.sh output/<주제>.pptx`
   - 같은 폴더에 PDF를 만들고, 폰트 임베드와 페이지 수를 확인한다. 실패하면 이유를 출력하고 비정상 종료한다.
2. 시각 확인: 스크립트가 만든 `output/<주제>-preview/slide-*.jpg`를 모두 열어 본다. 글자 잘림, 겹침, 깨진 글자를 찾는다.
3. 텍스트 확인: `python3 -c "import pdfplumber,sys;[print(i,p.extract_text()) for i,p in enumerate(pdfplumber.open(sys.argv[1]).pages,1)]" output/<주제>.pdf` 로 오탈자와 템플릿 문구 잔존을 확인한다.
4. 문제가 있으면 `marketing-design`으로 돌려보내 PPTX를 고친 뒤 1부터 다시 한다. PDF를 직접 고치지 않는다.
5. 통과하면 `output/<주제>.pdf`를 최종 배포본으로 알린다.

## 통과 기준
- 페이지 수가 PPTX 슬라이드 수와 같다.
- `pdffonts`에 Pretendard가 임베드(emb=yes)로 나온다. 다른 서체로 대체되면 폰트 설치(`~/.fonts`, `fc-cache -f`)를 확인한다.
- 미리보기 이미지에 잘림·겹침·깨진 글자가 없다.
- 템플릿 문구와 `TODO`가 남아 있지 않다.
- PDF 파일명은 `<주제>.pdf`, 발행일은 파일 속성 대신 본문이나 커버 부제에 적는다.

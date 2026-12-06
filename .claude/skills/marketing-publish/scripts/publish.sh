#!/usr/bin/env bash
# 사용법: publish.sh <deck.pptx>
# PPTX -> PDF 변환 후 페이지 수·폰트 임베드를 검사하고 슬라이드 미리보기 JPG를 만든다.
set -euo pipefail
deck="$1"
dir="$(dirname "$deck")"; base="$(basename "${deck%.*}")"
pdf="$dir/$base.pdf"; prev="$dir/$base-preview"

timeout 180 soffice --headless --convert-to pdf --outdir "$dir" "$deck" >/dev/null 2>&1 || { echo "FAIL: PDF 변환 실패"; exit 1; }
[ -s "$pdf" ] || { echo "FAIL: PDF가 만들어지지 않음"; exit 1; }

slides=$(python3 -c "from pptx import Presentation;import sys;print(len(Presentation(sys.argv[1]).slides))" "$deck")
pages=$(python3 -c "from pypdf import PdfReader;import sys;print(len(PdfReader(sys.argv[1]).pages))" "$pdf")
[ "$slides" = "$pages" ] || { echo "FAIL: 슬라이드 $slides장, PDF $pages쪽"; exit 1; }

fonts=$(pdffonts "$pdf" | tail -n +3)
echo "$fonts"
echo "$fonts" | grep -qi pretendard || { echo "FAIL: Pretendard 미임베드. ~/.fonts 설치와 fc-cache -f 확인"; exit 1; }
echo "$fonts" | grep -i pretendard | grep -qv ' yes ' && { echo "FAIL: Pretendard 임베드 안 됨"; exit 1; } || true

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
if [ -f "$ROOT/content/$base.md" ]; then python3 "$ROOT/scripts/pipeline.py" pdf-meta "$base" || { echo "FAIL: PDF 메타데이터 기록 실패"; exit 1; }; fi

rm -rf "$prev"; mkdir -p "$prev"
pdftoppm -jpeg -r 100 "$pdf" "$prev/slide"
echo "OK: $pdf ($pages쪽), 미리보기: $prev"

#!/usr/bin/env bash
# 사용법: render.sh <deck.pptx> [출력 폴더]
# PPTX를 PDF로 변환하고 슬라이드별 JPG를 만든다. 시각 검수용.
set -euo pipefail
deck="$1"; out="${2:-$(dirname "$deck")}"
mkdir -p "$out"
timeout 180 soffice --headless --convert-to pdf --outdir "$out" "$deck" >/dev/null 2>&1
pdf="$out/$(basename "${deck%.*}").pdf"
rm -f "$out"/slide-*.jpg
pdftoppm -jpeg -r 100 "$pdf" "$out/slide"
ls -1 "$out"/slide-*.jpg

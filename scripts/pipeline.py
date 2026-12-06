#!/usr/bin/env python3
"""마케팅 에이전트 파이프라인의 인계(handoff) 검사기와 PPTX 빌더.

  pipeline.py check research|outline|content <slug>   단계 산출물이 다음 단계에 넘길 수 있는 형식인지 검사
  pipeline.py build <slug>                            content/<slug>.md -> output/<slug>.pptx
  pipeline.py check-deck <slug>                       output/<slug>.pptx에 템플릿 문구가 남았는지 검사
  pipeline.py status <slug>                           단계별 산출물 존재·검사 결과 (이어서 작업할 때)

검사에 통과하면 종료 코드 0, 실패하면 오류 목록을 출력하고 1.
산출물 형식은 CLAUDE.md의 "Handoff contract"를 따른다.
"""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TYPES = ["cover", "section", "body", "references", "closing"]
SRC = {"cover": 1, "section": 2, "body": 3, "references": 4, "closing": 5}
TEMPLATE_LEFTOVERS = ["기관명", "SUBTITLE", "BRAND", "CATEGORY", "소주제", "섹션 제목",
                      "슬라이드 소제목", "프레젠테이션 제목", "강조할 인용", "확인 한계 1", "출처 1 —", "파일명",
                      "한 문장으로 쓰는 영역", "TODO", "lorem"]
EXACT_LEFTOVERS = {"내용"}  # 일반 단어라 칸 전체가 이 문구일 때만 잔존으로 본다
MIN_TABLE_DATA_ROWS, MAX_TABLE_DATA_ROWS, TABLE_COLS, MAX_SECTION_ITEMS = 3, 5, 3, 4


def path(stage, slug):
    return ROOT / stage / f"{slug}.md"


def parse_frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip()
    return fm, text[m.end():]


def split_sections(body):
    """'## 제목' 단위로 {제목: 내용} (순서 유지)."""
    out, cur = {}, None
    for line in body.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def load(stage, slug, errs):
    p = path(stage, slug)
    if not p.exists():
        errs.append(f"{p.relative_to(ROOT)} 파일이 없다")
        return None, None
    return parse_frontmatter(p.read_text(encoding="utf-8"))


def need_fm(fm, keys, errs):
    for k in keys:
        if not fm.get(k):
            errs.append(f"frontmatter `{k}`가 비어 있거나 없다")


# ---------- 1. research ----------
def check_research(slug):
    errs = []
    fm, body = load("research", slug, errs)
    if fm is None:
        return errs
    need_fm(fm, ["topic", "slug", "base_date", "audience", "purpose", "brand"], errs)
    if fm.get("slug") and fm["slug"] != slug:
        errs.append(f"frontmatter slug({fm['slug']})와 파일명({slug})이 다르다")
    sec = split_sections(body)
    for name in ["핵심 발견", "트렌드 분석", "출처", "확인 한계"]:
        if not sec.get(name):
            errs.append(f"`## {name}` 섹션이 없거나 비어 있다")
    findings = re.findall(r"^\d+\.\s+.+", sec.get("핵심 발견", ""), re.M)
    if len(findings) < 5:
        errs.append(f"핵심 발견은 번호 목록('1. ...') 5개 이상 필요하다 (현재 {len(findings)}개)")
    for f in findings:
        if "출처" not in f:
            errs.append(f"핵심 발견에 '(출처: ...)'가 없다: {f[:40]}")
    srcs = re.findall(r"^-\s+.+https?://\S+", sec.get("출처", ""), re.M)
    if len(srcs) < 3:
        errs.append(f"출처는 '- 기관명(날짜) — URL' 형식 3개 이상 필요하다 (현재 {len(srcs)}개)")
    return errs


# ---------- 2. outline ----------
def parse_slides(sec_map, errs, need):
    """'S1 | cover' 형식 섹션을 슬라이드 목록으로. need: 유형별 필수 키."""
    slides = []
    for head, body in sec_map.items():
        m = re.match(r"^S(\d+)\s*\|\s*(\w+)$", head)
        if not m:
            errs.append(f"섹션 제목 형식 오류: '## {head}' (예: '## S3 | body')")
            continue
        n, typ = int(m.group(1)), m.group(2)
        if typ not in TYPES:
            errs.append(f"S{n}: 알 수 없는 유형 '{typ}' (cover/section/body/references/closing)")
            continue
        slides.append({"n": n, "type": typ, "body": body})
    for i, s in enumerate(slides, 1):
        if s["n"] != i:
            errs.append(f"슬라이드 번호가 S{i}부터 1씩 증가해야 한다 (S{s['n']} 발견)")
            break
    if slides:
        if slides[0]["type"] != "cover":
            errs.append("첫 슬라이드는 cover여야 한다")
        if slides[-1]["type"] != "closing":
            errs.append("마지막 슬라이드는 closing이어야 한다")
        if len(slides) >= 2 and slides[-2]["type"] != "references":
            errs.append("마지막 앞 슬라이드는 references여야 한다")
    return slides


def get_keys(body):
    """'- key: value' / 'key: value' 줄 추출."""
    keys = {}
    for line in body.splitlines():
        m = re.match(r"^\s*-?\s*([a-z_]+):\s*(.*)$", line)
        if m:
            keys[m.group(1)] = m.group(2).strip()
    return keys


def check_outline(slug):
    errs = []
    fm, body = load("outline", slug, errs)
    if fm is None:
        return errs
    need_fm(fm, ["topic", "slug", "tone"], errs)
    if fm.get("tone") and fm["tone"] not in ("합니다", "이다"):
        errs.append("tone은 '합니다' 또는 '이다' 중 하나여야 한다")
    slides = parse_slides(split_sections(body), errs, None)
    for s in slides:
        k = get_keys(s["body"])
        if not k.get("title"):
            errs.append(f"S{s['n']}: `title:`이 없다")
        if s["type"] == "body":
            for key in ("message", "evidence", "format"):
                if not k.get(key):
                    errs.append(f"S{s['n']}: body 슬라이드에 `{key}:`가 없다")
            if k.get("format") and k["format"] not in ("table", "compare", "quote"):
                errs.append(f"S{s['n']}: format은 table/compare/quote 중 하나")
    if not any(s["type"] == "body" for s in slides):
        errs.append("body 슬라이드가 하나도 없다")
    r = ROOT / "research" / f"{slug}.md"
    if not r.exists():
        errs.append("research 산출물이 없다 (이전 단계 미완료)")
    return errs


# ---------- 3. content ----------
def parse_table(body):
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", line):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def parse_list(body, key):
    """'key:' 다음 줄들의 '- 항목'."""
    out, on = [], False
    for line in body.splitlines():
        if re.match(rf"^{key}:\s*$", line):
            on = True
            continue
        if on:
            m = re.match(r"^\s*-\s+(.*)$", line)
            if m:
                out.append(m.group(1).strip())
            elif line.strip() and not line.startswith(" "):
                break
    return out


def parse_content(slug, errs):
    fm, body = load("content", slug, errs)
    if fm is None:
        return None, []
    slides = parse_slides(split_sections(body), errs, None)
    for s in slides:
        s["k"] = get_keys(s["body"])
        s["table"] = parse_table(s["body"])
        s["sources"] = parse_list(s["body"], "sources")
        s["limits"] = parse_list(s["body"], "limits")
        s["items"] = parse_list(s["body"], "items")
    return fm, slides


def check_content(slug):
    errs = []
    fm, slides = parse_content(slug, errs)
    if fm is None:
        return errs
    need_fm(fm, ["topic", "slug", "category", "brand"], errs)
    o = path("outline", slug)
    if o.exists():
        oe = []
        os_ = parse_slides(split_sections(parse_frontmatter(o.read_text(encoding="utf-8"))[1]), oe, None)
        if [s["type"] for s in os_] != [s["type"] for s in slides]:
            errs.append("content의 슬라이드 순서·유형이 outline과 다르다")
    else:
        errs.append("outline 산출물이 없다 (이전 단계 미완료)")
    for s in slides:
        k, n, t = s["k"], s["n"], s["type"]
        req = {"cover": ["title", "subtitle"], "section": ["title"], "body": ["label", "message", "quote", "source"],
               "references": ["subtitle", "quote"], "closing": ["title", "subtitle"]}[t]
        for key in req:
            if not k.get(key):
                errs.append(f"S{n}({t}): `{key}:`가 비어 있거나 없다")
        for key in ("title", "label", "message"):
            if k.get(key, "").endswith("."):
                errs.append(f"S{n}: {key} 끝에 마침표를 쓰지 않는다")
        if t == "section":
            if not 1 <= len(s["items"]) <= MAX_SECTION_ITEMS:
                errs.append(f"S{n}: section `items:`는 1~{MAX_SECTION_ITEMS}개")
        if t == "body":
            if len(s["table"]) - 1 < MIN_TABLE_DATA_ROWS:
                errs.append(f"S{n}: 표 데이터 행은 {MIN_TABLE_DATA_ROWS}개 이상 (현재 {max(len(s['table'])-1, 0)}). 슬라이드 아래가 비어 보이지 않게 한다")
            if len(s["table"]) - 1 > MAX_TABLE_DATA_ROWS:
                errs.append(f"S{n}: 표 데이터 행은 {MAX_TABLE_DATA_ROWS}개 이하 (현재 {len(s['table'])-1})")
            for r in s["table"]:
                if len(r) != TABLE_COLS:
                    errs.append(f"S{n}: 표는 {TABLE_COLS}열이어야 한다: {r}")
                if any(not c for c in r):
                    errs.append(f"S{n}: 표에 빈 칸이 있다: {r}")
            if k.get("source") and not k["source"].startswith("※"):
                errs.append(f"S{n}: source는 '※ 출처: ...'로 시작한다")
        if t == "references":
            if len(s["sources"]) < 3:
                errs.append(f"S{n}: references `sources:` 3개 이상")
            if not s["limits"]:
                errs.append(f"S{n}: references `limits:` 1개 이상")
        if t == "cover" and len(k.get("title", "")) > 28:
            errs.append(f"S{n}: 표지 제목이 28자를 넘는다 (한 줄에 들어가야 한다)")
        if t in ("body",) and len(k.get("message", "")) > 60:
            errs.append(f"S{n}: message가 60자를 넘는다 (한 문장, 한두 줄)")
    text = path("content", slug).read_text(encoding="utf-8")
    for w in TEMPLATE_LEFTOVERS:
        if w in text:
            errs.append(f"템플릿/자리표시 문구 '{w}'가 남아 있다")
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else [line.strip()]
        if any(c in EXACT_LEFTOVERS for c in cells):
            errs.append(f"자리표시 문구 '내용'이 칸에 그대로 남아 있다: {line.strip()[:40]}")
    return errs


# ---------- 4. build ----------
def to_spec(fm, slides):
    out = []
    for s in slides:
        k, t = s["k"], s["type"]
        item = {"src": SRC[t], "texts": {}, "lists": []}
        tx = item["texts"]
        if t == "cover":
            tx.update({"프레젠테이션 제목": k["title"], "부제 · 기준 시점": k["subtitle"], "CATEGORY": fm["category"]})
        elif t == "section":
            tx["I.  섹션 제목"] = k["title"]
            item["lists"].append({"anchor": "01. 소주제 하나", "items": s["items"]})
        elif t == "body":
            tx.update({"01. 슬라이드 소제목": k["label"], "핵심 메시지를 한 문장으로 쓰는 영역": k["message"],
                       "“ 강조할 인용 또는 핵심 한 줄 ”": f"“ {k['quote']} ”",
                       "※ 출처: 기관명(날짜), 매체명(날짜)": k["source"]})
            item["table"] = s["table"]
        elif t == "references":
            tx.update({"주요 출처 및 확인 한계 — 기준 시점": k["subtitle"],
                       "“ 인용 시 원문 재확인 권장 ”": f"“ {k['quote']} ”",
                       "※ 전체 출처·URL: research/파일명.md": f"※ 전체 출처·URL: research/{fm['slug']}.md"})
            item["lists"] += [{"anchor": "출처 1 — 기관명(날짜)", "items": s["sources"]},
                              {"anchor": "확인 한계 1", "items": s["limits"]}]
            tx["참고 자료"] = k.get("title") or "참고 자료"
        elif t == "closing":
            tx.update({"감사합니다.": k["title"], "SUBTITLE": k["subtitle"], "BRAND": fm["brand"]})
        out.append(item)
    return {"slides": out}


def build(slug):
    errs = check_content(slug)
    if errs:
        return errs
    errs = []
    fm, slides = parse_content(slug, errs)
    spec = to_spec(fm, slides)
    outdir = ROOT / "output"
    outdir.mkdir(exist_ok=True)
    spec_path = outdir / f"{slug}.spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.path.insert(0, str(ROOT / ".claude/skills/marketing-design/scripts"))
    import fill_template
    out = outdir / f"{slug}.pptx"
    fill_template.build(spec, out)
    print(f"생성: {out.relative_to(ROOT)} ({len(spec['slides'])}장)")
    return []


def check_deck(slug):
    from pptx import Presentation
    p = ROOT / "output" / f"{slug}.pptx"
    if not p.exists():
        return [f"{p.relative_to(ROOT)} 파일이 없다"]
    errs = []
    for i, s in enumerate(Presentation(p).slides, 1):
        texts = []
        for sh in s.shapes:
            if sh.has_text_frame:
                texts.append(sh.text_frame.text)
            if getattr(sh, "has_table", False) and sh.has_table:
                texts += [c.text for r in sh.table.rows for c in r.cells]
        joined = "\n".join(texts)
        for w in TEMPLATE_LEFTOVERS:
            if w in joined:
                errs.append(f"슬라이드 {i}: 템플릿 문구 '{w}'가 남아 있다")
        if any(line.strip() in EXACT_LEFTOVERS for line in joined.splitlines()):
            errs.append(f"슬라이드 {i}: 자리표시 문구 '내용'이 칸에 남아 있다")
    return errs


CHECKS = {"research": check_research, "outline": check_outline, "content": check_content}


def status(slug):
    for stage in ("research", "outline", "content"):
        if not path(stage, slug).exists():
            print(f"{stage:9} 없음")
            continue
        e = CHECKS[stage](slug)
        print(f"{stage:9} {'OK' if not e else f'오류 {len(e)}건'}")
    for ext in ("pptx", "pdf"):
        print(f"{ext:9} {'있음' if (ROOT/'output'/f'{slug}.{ext}').exists() else '없음'}")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd = argv[1]
    if cmd == "check" and len(argv) == 4 and argv[2] in CHECKS:
        slug, errs = argv[3], None
        if not SLUG_RE.match(slug):
            errs = ["slug는 영문 소문자·숫자·하이픈만 쓴다 (예: 202701-sns-trend)"]
        errs = errs or CHECKS[argv[2]](slug)
    elif cmd == "build" and len(argv) == 3:
        errs = build(argv[2])
    elif cmd == "check-deck" and len(argv) == 3:
        errs = check_deck(argv[2])
    elif cmd == "status" and len(argv) == 3:
        status(argv[2]); return 0
    else:
        sys.exit(__doc__)
    if errs:
        print("FAIL")
        for e in errs:
            print(" -", e)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

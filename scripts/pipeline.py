#!/usr/bin/env python3
"""마케팅 에이전트 파이프라인: 단계 사이 인계 검사, 품질 기준 검사, PPTX 빌드, PDF 메타데이터.

  pipeline.py check research|outline|content <slug> [--strict]
  pipeline.py build <slug>            content/<slug>.md -> output/<slug>.pptx
  pipeline.py check-deck <slug>       output/<slug>.pptx: 잔존 문구, 표 넘침, 텍스트 넘침 추정, 차트 대체 텍스트
  pipeline.py quality <slug> [--strict]  전 단계 검사 + 스토리라인 + 근거 추적 통계
  pipeline.py pdf-meta <slug>         output/<slug>.pdf에 제목·저자·키워드·언어와 슬라이드 책갈피를 넣는다
  pipeline.py status <slug>

종료 코드: 오류가 있으면 1. --strict이면 경고도 실패로 본다.
규칙 번호(R1, O1, C1, D1)는 CLAUDE.md의 "Quality standards" 표와 같다.
"""
import json, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# ---------------------------------------------------------------- 슬라이드 유형
CONTENT_TYPES = ["summary", "body", "chart", "cards", "kpi"]          # 메시지를 담는 장
TYPES = ["cover", "section", "references", "closing"] + CONTENT_TYPES
SRC = {"cover": 1, "section": 2, "body": 3, "references": 4, "closing": 5, "chart": 6, "cards": 7, "summary": 7, "kpi": 8}
CHART_KINDS = ["column", "bar", "stacked", "line", "pie"]

# ---------------------------------------------------------------- 기준값
LIM = dict(
    cover_title=28, label=24, message=60, quote=45, cell=30, card_title=16, card_body=70,
    kpi_label=16, kpi_basis=40, series_name=12, category=10, slide_chars=420,
    section_items=(1, 4), table_rows=(3, 5), table_cols=3, cards=(2, 4), summary_cards=(3, 4), kpis=(2, 4),
    chart_cats=(2, 8), pie_cats=(2, 6), chart_series=4,
    findings=5, sources=5, primary_sources=2, limits=2, trends=3, content_slides=(5, 25),
    stale_years=3, tertiary_ratio=0.3, evidence_coverage=0.6,
)
HYPE_ERR = ["혁신적", "획기적", "압도적", "완벽", "무조건", "독보적", "역대급", "폭발적", "최강", "반드시"]
HYPE_WARN = ["최고", "최초", "최대", "1위", "유일"]
VAGUE = ["많은", "다수", "대부분", "상당수", "크게", "급격", "매우", "훨씬", "다양한"]
CAUSAL = ["때문입니다", "때문이다", "입증", "증명", "결과입니다", "원인입니다"]
DERIVED = re.compile(r"자체\s*(계산|산출)|추정|가정|예시")
LEFTOVERS = ["기관명", "SUBTITLE", "BRAND", "CATEGORY", "소주제", "섹션 제목", "슬라이드 소제목", "프레젠테이션 제목",
             "강조할 인용", "확인 한계 1", "출처 1 —", "파일명", "한 문장으로 쓰는 영역", "TODO", "lorem", "카드 제목", "지표 이름"]
EXACT_LEFTOVERS = {"내용", "00%"}
VALUE_UNIT = r"(?:%p|%|pp|배|억|조|만|원|달러)"


# ---------------------------------------------------------------- 보고서
class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, rule, msg):
        self.errors.append(f"[{rule}] {msg}")

    def warn(self, rule, msg):
        self.warnings.append(f"[{rule}] {msg}")

    def extend(self, other):
        self.errors += other.errors
        self.warnings += other.warnings

    def show(self, strict=False):
        fail = bool(self.errors) or (strict and bool(self.warnings))
        print("FAIL" if fail else "OK")
        for e in self.errors:
            print(" -", e)
        for w in self.warnings:
            print(" ~ 경고", w)
        if not fail and self.warnings:
            print(f"(경고 {len(self.warnings)}건: 가능하면 해소하고, 남기면 이유를 보고한다)")
        return 1 if fail else 0


# ---------------------------------------------------------------- 파싱 도구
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
            fm[k.strip()] = v.split("   #")[0].strip()
    return fm, text[m.end():]


def split_sections(body):
    out, cur = {}, None
    for line in body.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def get_keys(body):
    keys = {}
    for line in body.splitlines():
        m = re.match(r"^\s*-?\s*([a-z_]+):\s*(.*)$", line)
        if m and m.group(1) not in keys:
            keys[m.group(1)] = m.group(2).strip()
    return keys


def parse_list(body, key):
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


def parse_table(body):
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", line):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def split_pipe(s):
    return [c.strip() for c in s.split("|")]


def load(stage, slug, rep):
    p = path(stage, slug)
    if not p.exists():
        rep.err("F0", f"{p.relative_to(ROOT)} 파일이 없다")
        return None, None
    return parse_frontmatter(p.read_text(encoding="utf-8"))


def need_fm(fm, keys, rep, rule):
    for k in keys:
        if not fm.get(k):
            rep.err(rule, f"frontmatter `{k}`가 비어 있거나 없다")


def norm(s):
    return re.sub(r"[\s·,.()\[\]]", "", s).lower()


def org_match(a, b):
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a in b or b in a)


def org_in(org, orgs):
    return any(org_match(org, o) for o in orgs)


def tone_ok(text, tone):
    t = text.strip().rstrip(".!?”\" ")
    return t.endswith("니다") if tone == "합니다" else (t.endswith("다") and not t.endswith("니다"))


SRC_RE = re.compile(r"^-\s+\[(1차|2차|3차)\]\s+(.+?)\((\d{4}(?:\.\d{2})?)\)\s+—\s+(https?://\S+?)(?:\s+\(접속\s+(\d{4}\.\d{2})\))?\s*$")
CITE_RE = re.compile(r"([^,();]+?)\((\d{4}(?:\.\d{2})?)\)")


def research_sources(sec):
    """'출처' 섹션 -> [{tier, org, date, url, access}]"""
    out = []
    for line in sec.get("출처", "").splitlines():
        m = SRC_RE.match(line.strip())
        if m:
            out.append(dict(tier=m.group(1), org=m.group(2).strip(), date=m.group(3), url=m.group(4), access=m.group(5)))
    return out


def load_research(slug):
    p = path("research", slug)
    if not p.exists():
        return None
    fm, body = parse_frontmatter(p.read_text(encoding="utf-8"))
    sec = split_sections(body)
    return dict(fm=fm, sec=sec, sources=research_sources(sec),
                facts="\n".join(sec.get(k, "") for k in ("핵심 발견", "트렌드 분석", "확인 한계")))


# ---------------------------------------------------------------- 숫자 추적
def num_norm(tok):
    tok = tok.replace(",", "")
    if "." in tok:
        tok = tok.rstrip("0").rstrip(".")
    return tok


def strip_noise(text):
    """연도·날짜·번호 매김처럼 근거 추적 대상이 아닌 숫자를 지운다."""
    t = re.sub(r"\d{4}\.\d{1,2}", " ", text)
    t = re.sub(r"\d{4}\s*[~\-–]\s*\d{4}", " ", t)
    t = re.sub(r"\d{4}\s*년|\d{1,2}\s*월|\d{1,2}\s*분기|Q[1-4]|\d{1,2}\s*일", " ", t)
    t = re.sub(r"^\s*[-\d]+\.\s", " ", t, flags=re.M)
    return t


def checkable_numbers(text):
    """단위가 붙었거나, 소수점·천 단위 구분이 있거나, 3자리 이상인 숫자만 근거 추적 대상으로 본다."""
    found = []
    for m in re.finditer(rf"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?({VALUE_UNIT})?", strip_noise(text)):
        tok, unit = m.group(1), m.group(2)
        if unit or "," in tok or "." in tok or len(tok.replace(",", "")) >= 3:
            found.append(num_norm(tok))
    return found


def research_numbers(res):
    return {num_norm(m.group(1)) for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)", strip_noise(res["facts"]))}


# ================================================================ 1. research
def check_research(slug):
    rep = Report()
    fm, body = load("research", slug, rep)
    if fm is None:
        return rep
    need_fm(fm, ["topic", "slug", "base_date", "audience", "purpose", "brand"], rep, "R1")
    if fm.get("slug") and fm["slug"] != slug:
        rep.err("R1", f"frontmatter slug({fm['slug']})와 파일명({slug})이 다르다")
    if fm.get("base_date") and not re.match(r"^\d{4}\.\d{2}$", fm["base_date"]):
        rep.err("R1", "base_date는 YYYY.MM 형식이다")
    sec = split_sections(body)
    for name in ["핵심 발견", "트렌드 분석", "출처", "확인 한계"]:
        if not sec.get(name):
            rep.err("R1", f"`## {name}` 섹션이 없거나 비어 있다")
    srcs = research_sources(sec)
    bad = [l for l in sec.get("출처", "").splitlines() if l.strip().startswith("-") and not SRC_RE.match(l.strip())]
    for l in bad:
        rep.err("R3", f"출처 형식 오류(`- [1차|2차|3차] 기관명(YYYY.MM) — https://URL (접속 YYYY.MM)`): {l.strip()[:50]}")
    if len(srcs) < LIM["sources"]:
        rep.err("R3", f"출처는 {LIM['sources']}개 이상 필요하다 (현재 {len(srcs)}개). 한 곳에 기대지 않고 교차 확인한다")
    if sum(s["tier"] == "1차" for s in srcs) < LIM["primary_sources"]:
        rep.err("R3", f"[1차] 출처(공식 통계, 논문, 기관 보고서)가 {LIM['primary_sources']}개 이상 필요하다")
    urls = [s["url"] for s in srcs]
    if len(set(urls)) != len(urls):
        rep.err("R3", "같은 URL이 중복되어 있다")
    findings = re.findall(r"^\d+\.\s+.+", sec.get("핵심 발견", ""), re.M)
    if len(findings) < LIM["findings"]:
        rep.err("R2", f"핵심 발견은 번호 목록 {LIM['findings']}개 이상 필요하다 (현재 {len(findings)}개)")
    orgs = [s["org"] for s in srcs]
    for f in findings:
        m = re.search(r"\(출처:\s*([^)]+)\)", f)
        if not m:
            rep.err("R2", f"핵심 발견에 '(출처: 기관명, 날짜)'가 없다: {f[:40]}")
            continue
        for part in m.group(1).split(";"):
            org = part.split(",")[0].strip()
            if srcs and not org_in(org, orgs):
                rep.err("R2", f"발견이 인용한 '{org}'가 `출처` 목록에 없다")
        if re.search(r"\d", re.sub(r"\(출처:[^)]*\)", "", f)):
            tiers = [s["tier"] for s in srcs if org_in(m.group(1).split(",")[0].strip(), [s["org"]])]
            if tiers and all(t == "3차" for t in tiers):
                rep.warn("R7", f"수치가 있는 발견이 [3차] 출처에만 기댄다: {f[:40]}")
    trends = [l for l in sec.get("트렌드 분석", "").splitlines() if l.strip().startswith("-")]
    if len(trends) < LIM["trends"]:
        rep.err("R6", f"트렌드 분석은 '- 변화 → 근거 → 시사점' 항목 {LIM['trends']}개 이상 필요하다")
    for t in trends:
        if t.count("→") < 2:
            rep.err("R6", f"트렌드 항목은 '변화 → 근거 → 시사점' 세 부분이어야 한다: {t.strip()[:40]}")
    limits = [l for l in sec.get("확인 한계", "").splitlines() if l.strip().startswith("-")]
    if len(limits) < LIM["limits"]:
        rep.err("R5", f"확인 한계는 {LIM['limits']}개 이상 쓴다(자료의 기간·범위·표본의 한계, 상충하는 수치)")
    base = fm.get("base_date", "")[:4]
    if base.isdigit():
        for s in srcs:
            if int(base) - int(s["date"][:4]) > LIM["stale_years"]:
                rep.warn("R4", f"출처 '{s['org']}({s['date']})'가 기준 시점보다 {LIM['stale_years']}년 넘게 오래됐다. 최신 자료가 있는지 확인한다")
    if srcs and sum(s["tier"] == "3차" for s in srcs) / len(srcs) > LIM["tertiary_ratio"]:
        rep.warn("R4", f"[3차] 출처 비율이 {int(LIM['tertiary_ratio']*100)}%를 넘는다")
    for s in srcs:
        if not s["access"]:
            rep.warn("R4", f"'{s['org']}'에 접속일 `(접속 YYYY.MM)`이 없다 (웹 자료는 접속일을 남긴다)")
    return rep


# ================================================================ 2. outline
def parse_slides(sec_map, rep, rule):
    slides = []
    for head, body in sec_map.items():
        m = re.match(r"^S(\d+)\s*\|\s*(\w+)$", head)
        if not m:
            rep.err(rule, f"섹션 제목 형식 오류: '## {head}' (예: '## S3 | chart')")
            continue
        n, typ = int(m.group(1)), m.group(2)
        if typ not in TYPES:
            rep.err(rule, f"S{n}: 알 수 없는 유형 '{typ}' ({'/'.join(TYPES)})")
            continue
        slides.append({"n": n, "type": typ, "body": body})
    for i, s in enumerate(slides, 1):
        if s["n"] != i:
            rep.err(rule, f"슬라이드 번호는 S1부터 1씩 증가해야 한다 (S{s['n']} 발견)")
            break
    if slides:
        if slides[0]["type"] != "cover":
            rep.err(rule, "첫 슬라이드는 cover여야 한다")
        if slides[-1]["type"] != "closing":
            rep.err(rule, "마지막 슬라이드는 closing이어야 한다")
        if len(slides) >= 2 and slides[-2]["type"] != "references":
            rep.err(rule, "마지막 앞 슬라이드는 references여야 한다")
    return slides


def check_outline(slug):
    rep = Report()
    fm, body = load("outline", slug, rep)
    if fm is None:
        return rep
    need_fm(fm, ["topic", "slug", "tone"], rep, "O1")
    if fm.get("tone") and fm["tone"] not in ("합니다", "이다"):
        rep.err("O1", "tone은 '합니다' 또는 '이다' 중 하나여야 한다")
    slides = parse_slides(split_sections(body), rep, "O1")
    res = load_research(slug)
    if res is None:
        rep.err("F0", "research 산출물이 없다 (이전 단계 미완료)")
    n_find = len(re.findall(r"^\d+\.\s", res["sec"].get("핵심 발견", ""), re.M)) if res else 0
    used, msgs, content = set(), {}, [s for s in slides if s["type"] in CONTENT_TYPES]
    for s in slides:
        k = get_keys(s["body"])
        s["k"] = k
        if not k.get("title"):
            rep.err("O2", f"S{s['n']}: `title:`이 없다")
        if s["type"] in CONTENT_TYPES:
            for key in ("message", "evidence"):
                if not k.get(key):
                    rep.err("O2", f"S{s['n']}: `{key}:`가 없다")
            msg = k.get("message", "")
            if msg:
                if len(msg) > LIM["message"]:
                    rep.err("O2", f"S{s['n']}: message가 {LIM['message']}자를 넘는다")
                if fm.get("tone") in ("합니다", "이다") and not tone_ok(msg, fm["tone"]):
                    rep.err("O2", f"S{s['n']}: message는 주장 문장이다(문체 '{fm['tone']}'로 끝낸다): '{msg}'")
                if norm(msg) in msgs:
                    rep.err("O5", f"S{s['n']}: message가 S{msgs[norm(msg)]}과 같다")
                msgs[norm(msg)] = s["n"]
            nums = [int(x) for x in re.findall(r"#(\d+)", k.get("evidence", ""))]
            if k.get("evidence") and not nums and s["type"] != "summary":
                rep.err("O2", f"S{s['n']}: evidence는 '핵심 발견 #1, #3'처럼 research의 번호로 쓴다")
            for x in nums:
                if x < 1 or x > n_find:
                    rep.err("O2", f"S{s['n']}: evidence #{x}가 research 핵심 발견({n_find}개)에 없다")
                used.add(x)
    # 구조(O3): 피라미드 원칙의 결론 우선, 섹션마다 본문
    if len(content) >= 3 and len(slides) > 1 and slides[1]["type"] != "summary":
        rep.err("O3", "본문이 3장 이상이면 S2는 결론을 먼저 말하는 `summary`여야 한다(피라미드 원칙)")
    if sum(s["type"] == "summary" for s in slides) > 1:
        rep.err("O3", "summary는 한 장만 둔다")
    sections = [i for i, s in enumerate(slides) if s["type"] == "section"]
    for i in sections:
        nxt = slides[i + 1]["type"] if i + 1 < len(slides) else None
        if nxt not in CONTENT_TYPES:
            rep.err("O3", f"S{slides[i]['n']}: section 뒤에 본문 슬라이드가 없다(빈 섹션)")
    body_like = [s for s in content if s["type"] != "summary"]
    if len(body_like) >= 6 and len(sections) < 2:
        rep.err("O3", "본문 6장 이상이면 section을 2개 이상 두어 MECE로 나눈다")
    if not body_like:
        rep.err("O3", "본문(body/chart/cards/kpi) 슬라이드가 없다")
    lo, hi = LIM["content_slides"]
    if body_like and not (lo <= len(body_like) + 0 <= hi) and len(slides) > 8:
        rep.warn("O8", f"본문 슬라이드가 {len(body_like)}장이다. 일반적으로 {lo}~{hi}장 범위가 읽힌다")
    if n_find and len(used) / n_find < LIM["evidence_coverage"]:
        rep.warn("O4", f"research 핵심 발견 {n_find}개 중 {len(used)}개만 근거로 쓰였다. 쓰지 않는 발견은 빼거나 구조를 보강한다")
    kinds = [s["type"] for s in body_like]
    for i in range(len(kinds) - 3):
        if len(set(kinds[i:i + 4])) == 1:
            rep.warn("O6", f"같은 유형({kinds[i]})이 4장 연속이다. 차트·카드·KPI로 변화를 준다")
            break
    if len(kinds) >= 5 and kinds.count("body") / len(kinds) > 0.6:
        rep.warn("O6", "본문이 대부분 표형이다. 수치는 chart, 비교·제안은 cards, 핵심 수치는 kpi가 더 읽힌다")
    return rep


# ================================================================ 3. content
def parse_content(slug, rep):
    fm, body = load("content", slug, rep)
    if fm is None:
        return None, []
    slides = parse_slides(split_sections(body), rep, "C1")
    for s in slides:
        b = s["body"]
        s.update(k=get_keys(b), table=parse_table(b), items=parse_list(b, "items"), sources=parse_list(b, "sources"),
                 limits=parse_list(b, "limits"), cards=[split_pipe(x) for x in parse_list(b, "cards")],
                 kpis=[split_pipe(x) for x in parse_list(b, "kpis")], series=[split_pipe(x) for x in parse_list(b, "series")])
    return fm, slides


def slide_texts(s):
    """근거 추적과 문체 검사를 위한 슬라이드별 본문 조각 [(필드, 텍스트)]."""
    k, out = s["k"], []
    for key in ("message", "quote"):
        if k.get(key):
            out.append((key, k[key]))
    for r in s["table"][1:]:
        out += [("table", c) for c in r]
    for c in s["cards"]:
        out += [("cards", " ".join(c))]
    for kp in s["kpis"]:
        out += [("kpis", " ".join(kp))]
    return out


def chart_of(s, rep=None):
    k = s["k"]
    cats = split_pipe(k.get("categories", ""))
    series = []
    for row in s["series"]:
        vals = []
        for v in row[1:]:
            try:
                vals.append(float(v.replace(",", "")))
            except ValueError:
                vals.append(None)
        series.append({"name": row[0], "values": vals})
    return {"type": k.get("chart", ""), "unit": k.get("unit", ""), "basis": k.get("basis", ""), "categories": cats, "series": series}


def check_chart(s, rep):
    n, k, c = s["n"], s["k"], chart_of(s)
    if c["type"] not in CHART_KINDS:
        rep.err("C8", f"S{n}: chart는 {'/'.join(CHART_KINDS)} 중 하나")
        return
    for key in ("unit", "basis"):
        if not k.get(key):
            rep.err("C8", f"S{n}: `{key}:`가 없다(단위와 기준 기간·범위를 밝힌다)")
    if k.get("basis") and not re.search(r"\d{4}|분기|상반기|하반기", k["basis"]):
        rep.err("C8", f"S{n}: basis에 기간(연도 등)을 쓴다: '{k['basis']}'")
    lo, hi = LIM["pie_cats"] if c["type"] == "pie" else LIM["chart_cats"]
    if not lo <= len(c["categories"]) <= hi:
        rep.err("C8", f"S{n}: {c['type']} 범주는 {lo}~{hi}개 (현재 {len(c['categories'])})")
    if c["type"] == "line" and len(c["categories"]) < 3:
        rep.err("C8", f"S{n}: line은 시점 3개 이상")
    for cat in c["categories"]:
        if len(cat) > LIM["category"]:
            rep.err("C8", f"S{n}: 범주 이름 '{cat}'이 {LIM['category']}자를 넘는다")
    if not c["series"]:
        rep.err("C8", f"S{n}: `series:` 목록이 없다")
    if c["type"] == "pie" and len(c["series"]) != 1:
        rep.err("C8", f"S{n}: pie는 계열 1개")
    if c["type"] == "stacked" and len(c["series"]) < 2:
        rep.err("C8", f"S{n}: stacked는 계열 2개 이상")
    if len(c["series"]) > LIM["chart_series"]:
        rep.err("C8", f"S{n}: 계열은 {LIM['chart_series']}개 이하(읽을 수 있는 색의 수)")
    for sr in c["series"]:
        if len(sr["name"]) > LIM["series_name"]:
            rep.err("C8", f"S{n}: 계열 이름 '{sr['name']}'이 {LIM['series_name']}자를 넘는다")
        if None in sr["values"]:
            rep.err("C8", f"S{n}: 계열 '{sr['name']}'에 숫자가 아닌 값이 있다")
        elif len(sr["values"]) != len(c["categories"]):
            rep.err("C8", f"S{n}: 계열 '{sr['name']}'의 값 {len(sr['values'])}개와 범주 {len(c['categories'])}개가 다르다")
        elif c["type"] in ("stacked", "pie") and min(sr["values"]) < 0:
            rep.warn("C8", f"S{n}: 음수가 있는 누적·원 차트는 읽기 어렵다. column/bar/line을 고려한다")
    if c["type"] == "pie" and len(c["series"]) == 1 and None not in c["series"][0]["values"] and "%" in c["unit"]:
        tot = sum(c["series"][0]["values"])
        if not 99 <= tot <= 101:
            rep.err("C8", f"S{n}: 비율 원 차트의 합이 100이 아니다 ({tot:g})")


def check_content(slug):
    rep = Report()
    fm, slides = parse_content(slug, rep)
    if fm is None:
        return rep
    need_fm(fm, ["topic", "slug", "category", "brand", "tone", "author", "version"], rep, "C19")
    if not fm.get("keywords"):
        rep.warn("C19", "frontmatter `keywords:`(3~7개, 쉼표 구분)가 없다. PDF 메타데이터에 쓴다")
    tone = fm.get("tone", "합니다")
    res = load_research(slug)
    o = path("outline", slug)
    if o.exists():
        orep = Report()
        osl = parse_slides(split_sections(parse_frontmatter(o.read_text(encoding="utf-8"))[1]), orep, "O1")
        if [s["type"] for s in osl] != [s["type"] for s in slides]:
            rep.err("C1", "content의 슬라이드 순서·유형이 outline과 다르다")
    else:
        rep.err("F0", "outline 산출물이 없다 (이전 단계 미완료)")
    if res is None:
        rep.err("F0", "research 산출물이 없다")
    nums_ok = research_numbers(res) if res else set()
    orgs_res = [s["org"] for s in res["sources"]] if res else []
    tier = {norm(s["org"]): s["tier"] for s in res["sources"]} if res else {}
    cited, msgs = [], {}
    all_text = path("content", slug).read_text(encoding="utf-8")
    ref = next((s for s in slides if s["type"] == "references"), None)

    for s in slides:
        k, n, t = s["k"], s["n"], s["type"]
        req = {"cover": ["title", "subtitle"], "section": ["title"], "closing": ["title", "subtitle"],
               "references": ["subtitle", "quote"], "body": ["label", "message", "quote", "source"],
               "chart": ["label", "message", "chart", "quote", "source"], "cards": ["label", "message", "quote", "source"],
               "kpi": ["label", "message", "quote", "source"], "summary": ["message", "quote"]}[t]
        for key in req:
            if not k.get(key):
                rep.err("C1", f"S{n}({t}): `{key}:`가 비어 있거나 없다")
        for key in ("title", "label", "message"):
            if k.get(key, "").endswith("."):
                rep.err("C1", f"S{n}: {key} 끝에 마침표를 쓰지 않는다")
        if t == "cover" and len(k.get("title", "")) > LIM["cover_title"]:
            rep.err("C11", f"S{n}: 표지 제목이 {LIM['cover_title']}자를 넘는다")
        if len(k.get("label", "")) > LIM["label"]:
            rep.err("C11", f"S{n}: label이 {LIM['label']}자를 넘는다")
        if t in CONTENT_TYPES:
            msg = k.get("message", "")
            if len(msg) > LIM["message"]:
                rep.err("C11", f"S{n}: message가 {LIM['message']}자를 넘는다 ({len(msg)}자)")
            if msg and not tone_ok(msg, tone):
                rep.err("C2", f"S{n}: message는 완결된 주장 문장이고 문체 '{tone}'로 끝나야 한다: '{msg}'")
            if msg and norm(msg) in msgs:
                rep.err("C12", f"S{n}: message가 S{msgs[norm(msg)]}과 같다")
            msgs[norm(msg)] = n
            if msg and k.get("label") and norm(msg) == norm(k["label"]):
                rep.err("C12", f"S{n}: label과 message가 같다")
            if len(k.get("quote", "")) > LIM["quote"]:
                rep.err("C11", f"S{n}: quote가 {LIM['quote']}자를 넘는다 (한 줄)")
            if k.get("quote") and not tone_ok(k["quote"], tone) and len(k["quote"]) > 12:
                rep.warn("C2", f"S{n}: quote가 문체 '{tone}'와 다르게 끝난다: '{k['quote']}'")
        # 유형별 구조
        if t == "section":
            lo, hi = LIM["section_items"]
            if not lo <= len(s["items"]) <= hi:
                rep.err("C1", f"S{n}: section `items:`는 {lo}~{hi}개")
        if t == "body":
            lo, hi = LIM["table_rows"]
            if not lo <= len(s["table"]) - 1 <= hi:
                rep.err("C1", f"S{n}: 표 데이터 행은 {lo}~{hi}개 (현재 {max(len(s['table'])-1, 0)})")
            for r in s["table"]:
                if len(r) != LIM["table_cols"]:
                    rep.err("C1", f"S{n}: 표는 {LIM['table_cols']}열이어야 한다: {r}")
                for cell in r:
                    if not cell:
                        rep.err("C1", f"S{n}: 표에 빈 칸이 있다")
                    elif len(cell) > LIM["cell"]:
                        rep.err("C11", f"S{n}: 표 칸이 {LIM['cell']}자를 넘는다: '{cell[:20]}…'")
        if t in ("cards", "summary"):
            lo, hi = LIM["summary_cards"] if t == "summary" else LIM["cards"]
            if not lo <= len(s["cards"]) <= hi:
                rep.err("C10", f"S{n}: `cards:`는 {lo}~{hi}개 (현재 {len(s['cards'])})")
            for c in s["cards"]:
                if len(c) != 2 or not all(c):
                    rep.err("C10", f"S{n}: 카드는 '- 제목 | 본문' 형식이다: {c}")
                    continue
                if len(c[0]) > LIM["card_title"]:
                    rep.err("C10", f"S{n}: 카드 제목이 {LIM['card_title']}자를 넘는다: '{c[0]}'")
                if len(c[1]) > LIM["card_body"]:
                    rep.err("C10", f"S{n}: 카드 본문이 {LIM['card_body']}자를 넘는다 ({len(c[1])}자)")
                if len(c[1]) > 12 and not tone_ok(c[1], tone):
                    rep.warn("C2", f"S{n}: 카드 본문이 문체 '{tone}'와 다르게 끝난다: '{c[1][:20]}…'")
        if t == "kpi":
            lo, hi = LIM["kpis"]
            if not lo <= len(s["kpis"]) <= hi:
                rep.err("C9", f"S{n}: `kpis:`는 {lo}~{hi}개")
            for kp in s["kpis"]:
                if len(kp) != 3 or not all(kp):
                    rep.err("C9", f"S{n}: KPI는 '- 값 | 지표 이름 | 기준(기간·범위·산출 방식)' 형식이다: {kp}")
                    continue
                if not re.search(r"\d", kp[0]):
                    rep.err("C9", f"S{n}: KPI 값에 숫자가 없다: '{kp[0]}'")
                if len(kp[1]) > LIM["kpi_label"] or len(kp[2]) > LIM["kpi_basis"]:
                    rep.err("C9", f"S{n}: KPI 이름은 {LIM['kpi_label']}자, 기준은 {LIM['kpi_basis']}자 이하")
                if not re.search(r"\d{4}|분기|상반기|하반기|자체|추정", kp[2]):
                    rep.err("C9", f"S{n}: KPI 기준에 기간 또는 산출 방식을 쓴다: '{kp[2]}'")
        if t == "chart":
            check_chart(s, rep)
        # 출처 정합성
        if t in ("body", "chart", "cards", "kpi") or (t == "summary" and k.get("source")):
            src = k.get("source", "")
            if t != "summary" and not src.startswith("※ 출처:"):
                rep.err("C3", f"S{n}: source는 '※ 출처: 기관명(YYYY.MM), ...'로 시작한다")
            cites = CITE_RE.findall(src.replace("※ 출처:", ""))
            if src.startswith("※ 출처:") and not cites and "본문" not in src:
                rep.err("C3", f"S{n}: source에 '기관명(YYYY.MM)' 형식의 출처가 없다")
            for org, date in cites:
                org = org.strip()
                cited.append(org)
                if res and not org_in(org, orgs_res):
                    rep.err("C3", f"S{n}: 출처 '{org}'가 research `출처`에 없다(근거 없는 인용)")
                if ref and not any(org_match(org, CITE_RE.findall(r)[0][0]) for r in ref["sources"] if CITE_RE.findall(r)):
                    rep.err("C3", f"S{n}: 출처 '{org}'가 references `sources:`에 없다")
                if tier.get(norm(org)) == "3차" or any(org_match(org, o) and tier[o] == "3차" for o in tier):
                    rep.warn("C18", f"S{n}: [3차] 출처 '{org}'를 인용했다. 1차·2차 출처로 교차 확인한다")
        # 수치 추적
        derived_slide = bool(DERIVED.search(k.get("basis", "")))
        for field, text in slide_texts(s):
            if DERIVED.search(text) or derived_slide:
                continue
            for tok in checkable_numbers(text):
                if tok not in nums_ok:
                    rep.err("C4", f"S{n}: 수치 '{tok}'가 research에 없다. 근거를 찾아 쓰거나 '자체 계산'/'추정'을 표시한다 ({field}: {text[:30]})")
        if t == "chart" and not derived_slide:
            for sr in chart_of(s)["series"]:
                for v in sr["values"]:
                    if v is not None and num_norm(f"{abs(v):g}") not in nums_ok:
                        rep.err("C4", f"S{n}: 차트 값 {v:g}이 research에 없다. basis에 '자체 계산'/'추정'을 쓰거나 근거를 추가한다")
                        break
        if t == "kpi":
            for kp in s["kpis"]:
                if len(kp) == 3 and not DERIVED.search(kp[2]):
                    for tok in checkable_numbers(kp[0]):
                        if tok not in nums_ok:
                            rep.err("C4", f"S{n}: KPI 값 '{kp[0]}'가 research에 없다. 기준에 '자체 계산'/'추정'을 쓰거나 근거를 추가한다")
        # 어휘
        fields = " ".join(t_ for _, t_ in slide_texts(s)) + " " + k.get("title", "") + " " + k.get("label", "")
        for w in HYPE_ERR:
            if w in fields:
                rep.err("C5", f"S{n}: 근거 없는 과장 표현 '{w}'. 수치나 출처로 바꾼다")
        for w in HYPE_WARN:
            if w in fields and not k.get("source", "").startswith("※ 출처:"):
                rep.warn("C5", f"S{n}: 최상급 표현 '{w}'는 출처가 있어야 한다")
        if t in CONTENT_TYPES:
            vague = [w for w in VAGUE if w in fields]
            if vague and not re.search(r"\d", fields):
                rep.warn("C6", f"S{n}: 모호한 정도 표현({', '.join(vague)}). 수치나 범위로 바꾼다")
            hit = [w for w in CAUSAL if w in fields]
            if hit:
                rep.warn("C7", f"S{n}: 인과·입증 표현({', '.join(hit)}). 근거 유형(상관, 사례, 실험)을 밝히거나 '시사한다'로 낮춘다")
            total = sum(len(t_) for _, t_ in slide_texts(s)) + len(k.get("label", ""))
            if total > LIM["slide_chars"]:
                rep.warn("C11", f"S{n}: 한 장의 글자 수가 {total}자다(권장 {LIM['slide_chars']}자 이하). 나누거나 줄인다")
        if t == "references":
            if len(s["sources"]) < 3:
                rep.err("C16", f"S{n}: references `sources:` 3개 이상")
            for r in s["sources"]:
                if not CITE_RE.search(r):
                    rep.err("C16", f"S{n}: 참고문헌은 '기관명(YYYY.MM)' 형식이다: '{r}'")
                elif res and not org_in(CITE_RE.findall(r)[0][0], orgs_res):
                    rep.err("C16", f"S{n}: 참고문헌 '{r}'가 research `출처`에 없다")
            if len(s["limits"]) < LIM["limits"]:
                rep.err("C16", f"S{n}: references `limits:` {LIM['limits']}개 이상(research `확인 한계`를 옮긴다)")
    if ref:
        used = [CITE_RE.findall(r)[0][0] for r in ref["sources"] if CITE_RE.findall(r)]
        for r in used:
            if not org_in(r, cited):
                rep.warn("C16", f"참고문헌 '{r}'가 본문에서 인용되지 않는다. 인용하거나 목록에서 뺀다")
    # 약어 첫 사용 정의
    seen = set()
    prose = re.sub(r"^## S\d+ \|.*$|^[a-z_]+:\s*(?:column|bar|stacked|line|pie)$", "", all_text.split("---", 2)[-1], flags=re.M)
    prose = re.sub(r"https?://\S+", "", prose)
    org_acr = {a for o in orgs_res for a in re.findall(r"[A-Z][A-Z0-9]{1,5}", o)}   # 기관 고유 이름은 풀이 대상이 아니다
    for m in re.finditer(r"\b([A-Z][A-Z0-9]{1,5})\b", prose):
        a = m.group(1)
        if a in seen or a in ("PDF", "PPT", "KPI", "SNS", "AI") or a in org_acr or re.fullmatch(r"[IVX]+", a):
            continue
        seen.add(a)
        pre = prose[max(0, m.start() - 40):m.end() + 1]
        if f"({a})" not in pre and f"({a}" not in pre:
            rep.warn("C13", f"약어 '{a}'를 처음 쓸 때 '한글 이름(약어)'로 풀어 쓴다")
    # 번호 매김
    for sec_slides in _runs(slides):
        want = 1
        for s in sec_slides:
            m = re.match(r"^(\d+)\.", s["k"].get("label", ""))
            if m and int(m.group(1)) != want:
                rep.warn("C14", f"S{s['n']}: label 번호가 '{want:02d}.' 순서가 아니다 ('{s['k']['label'][:8]}')")
            want += 1
    # 템플릿 잔존
    for w in LEFTOVERS:
        if w in all_text:
            rep.err("C17", f"템플릿/자리표시 문구 '{w}'가 남아 있다")
    for line in all_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else [line.strip()]
        if any(c in EXACT_LEFTOVERS for c in cells):
            rep.err("C17", f"자리표시 문구가 칸에 남아 있다: {line.strip()[:40]}")
    return rep


def _runs(slides):
    """section을 기준으로 본문 슬라이드를 묶는다."""
    run = []
    for s in slides:
        if s["type"] == "section":
            if run:
                yield run
            run = []
        elif s["type"] in ("body", "chart", "cards", "kpi"):
            run.append(s)
    if run:
        yield run


# ================================================================ 4. build
def chrome(fm, s):
    k = s["k"]
    return {"01. 슬라이드 소제목": k.get("label", ""), "핵심 메시지를 한 문장으로 쓰는 영역": k.get("message", ""),
            "“ 강조할 인용 또는 핵심 한 줄 ”": f"“ {k.get('quote', '')} ”",
            "※ 출처: 기관명(날짜), 매체명(날짜)": k.get("source") or "※ 출처: 본문 각 슬라이드 참조"}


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
            tx.update(chrome(fm, s))
            item["table"] = s["table"]
        elif t == "chart":
            tx.update(chrome(fm, s))
            c = chart_of(s)
            item["chart"] = c
            item["alt"] = f"{k['message']} ({c['type']} 차트, 단위 {c['unit']}, {c['basis']}): " + "; ".join(
                f"{sr['name']} " + ", ".join(f"{cat} {v:g}" for cat, v in zip(c["categories"], sr["values"])) for sr in c["series"])
        elif t in ("cards", "summary"):
            if t == "summary":
                k.setdefault("label", "핵심 요약")
            tx.update(chrome(fm, s))
            item["cards"] = [{"title": c[0], "body": c[1]} for c in s["cards"]]
        elif t == "kpi":
            tx.update(chrome(fm, s))
            item["kpis"] = [{"value": c[0], "label": c[1], "basis": c[2]} for c in s["kpis"]]
        elif t == "references":
            tx.update({"주요 출처 및 확인 한계 — 기준 시점": k["subtitle"], "“ 인용 시 원문 재확인 권장 ”": f"“ {k['quote']} ”",
                       "※ 전체 출처·URL: research/파일명.md": f"※ 전체 출처·URL: research/{fm['slug']}.md",
                       "참고 자료": k.get("title") or "참고 자료"})
            item["lists"] += [{"anchor": "출처 1 — 기관명(날짜)", "items": s["sources"]},
                              {"anchor": "확인 한계 1", "items": s["limits"]}]
        elif t == "closing":
            tx.update({"감사합니다.": k["title"], "SUBTITLE": k["subtitle"], "BRAND": fm["brand"]})
        out.append(item)
    return {"slides": out}


def build(slug):
    rep = check_content(slug)
    if rep.errors:
        return rep, False
    fm, slides = parse_content(slug, Report())
    spec = to_spec(fm, slides)
    outdir = ROOT / "output"
    outdir.mkdir(exist_ok=True)
    (outdir / f"{slug}.spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.path.insert(0, str(ROOT / ".claude/skills/marketing-design/scripts"))
    import fill_template
    fill_template.build(spec, outdir / f"{slug}.pptx")
    print(f"생성: output/{slug}.pptx ({len(spec['slides'])}장)")
    return rep, True


# ================================================================ 5. deck 검사
def est_lines(text, size_pt, width_px):
    em = size_pt * 96 / 72
    w = sum(em if ord(ch) >= 0x1100 else (em * 0.3 if ch == " " else em * 0.56) for ch in text)
    return max(1, math.ceil(w / max(width_px, 1)))


def para_size(p, default=12.0):
    for r in p.runs:
        if r.font.size:
            return r.font.size.pt
    return default


def text_height(sh):
    """도형 안 글자가 차지할 높이(px)를 추정한다. 한글은 1em, 영문·숫자는 0.56em 폭으로 본다."""
    tf = sh.text_frame
    wpx = sh.width / 9525 - (tf.margin_left + tf.margin_right) / 9525
    hpx = sh.height / 9525 - (tf.margin_top + tf.margin_bottom) / 9525
    need = 0.0
    for para in tf.paragraphs:
        size = para_size(para)
        marl = int(para._p.pPr.get("marL", 0)) / 9525 if para._p.pPr is not None else 0
        ls = para.line_spacing if isinstance(para.line_spacing, float) else 1.2
        need += est_lines("".join(r.text for r in para.runs), size, wpx - marl) * size * 96 / 72 * ls
        if para.space_after:
            need += para.space_after.pt * 96 / 72
    return need, hpx


def check_deck(slug):
    from pptx import Presentation
    rep = Report()
    p = ROOT / "output" / f"{slug}.pptx"
    if not p.exists():
        rep.err("F0", f"output/{slug}.pptx 파일이 없다")
        return rep
    prs = Presentation(p)
    for i, s in enumerate(prs.slides, 1):
        texts = []
        for sh in s.shapes:
            if sh.has_text_frame:
                texts.append(sh.text_frame.text)
                if "Number" not in sh.name and sh.text_frame.text.strip() and sh.height:
                    need, hpx = text_height(sh)
                    if hpx > 0 and need > hpx * 1.15:
                        rep.warn("D2", f"슬라이드 {i} '{sh.name}': 글자가 상자보다 길 수 있다(추정 {need:.0f}px > {hpx:.0f}px). 렌더링 이미지로 확인한다")
            if getattr(sh, "has_table", False) and sh.has_table:
                tbl, total = sh.table, 0
                for r in tbl.rows:
                    h = r.height / 9525
                    for ci, c in enumerate(r.cells):
                        w = tbl.columns[ci].width / 9525 - 20
                        for para in c.text_frame.paragraphs:
                            txt = "".join(x.text for x in para.runs)
                            h = max(h, est_lines(txt, para_size(para, 11.5), w) * para_size(para, 11.5) * 96 / 72 * 1.3 + 16)
                    total += h
                bottom = sh.top / 9525 + total
                if bottom > 548:
                    rep.err("D2", f"슬라이드 {i}: 표가 아래로 넘쳐 인용 상자와 겹친다(추정 하단 {bottom:.0f}px). 글자를 줄이거나 행을 나눈다")
                texts += [c.text for r in tbl.rows for c in r.cells]
            if getattr(sh, "has_chart", False):
                d = sh._element.nvGraphicFramePr.cNvPr.get("descr", "")
                if len(d) < 15:
                    rep.err("D3", f"슬라이드 {i}: 차트에 대체 텍스트(descr)가 없다")
        joined = "\n".join(texts)
        for w in LEFTOVERS:
            if w in joined:
                rep.err("D1", f"슬라이드 {i}: 템플릿 문구 '{w}'가 남아 있다")
        if any(line.strip() in EXACT_LEFTOVERS for line in joined.splitlines()):
            rep.err("D1", f"슬라이드 {i}: 자리표시 문구가 칸에 남아 있다")
    return rep


# ================================================================ 6. 품질 보고, PDF 메타, 상태
CHECKS = {"research": check_research, "outline": check_outline, "content": check_content}


def quality(slug):
    rep = Report()
    for st in ("research", "outline", "content"):
        r = CHECKS[st](slug)
        rep.errors += [f"{st} {e}" for e in r.errors]
        rep.warnings += [f"{st} {w}" for w in r.warnings]
    r = Report()
    fm, slides = parse_content(slug, r)
    res = load_research(slug)
    if slides:
        print("== 스토리라인 (제목만 읽어도 결론이 이어져야 한다)")
        for s in slides:
            k = s["k"]
            print(f"  S{s['n']:<2} {s['type']:<10} {k.get('message') or k.get('title') or k.get('subtitle') or ''}")
        by = {}
        for s in slides:
            by[s["type"]] = by.get(s["type"], 0) + 1
        print("== 유형:", ", ".join(f"{k} {v}" for k, v in by.items()))
        nums_ok = research_numbers(res) if res else set()
        tot = ok = 0
        for s in slides:
            for _, t in slide_texts(s):
                for tok in checkable_numbers(t):
                    tot += 1
                    ok += tok in nums_ok or bool(DERIVED.search(t))
        print(f"== 수치 추적: 대상 {tot}개 중 research에서 확인 {ok}개")
    if res:
        c = {}
        for s in res["sources"]:
            c[s["tier"]] = c.get(s["tier"], 0) + 1
        print("== 출처 등급:", ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    if (ROOT / "output" / f"{slug}.pptx").exists():
        d = check_deck(slug)
        rep.errors += [f"deck {e}" for e in d.errors]
        rep.warnings += [f"deck {w}" for w in d.warnings]
    return rep


def pdf_meta(slug):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, TextStringObject, BooleanObject, DictionaryObject
    pdf = ROOT / "output" / f"{slug}.pdf"
    rep = Report()
    fm, slides = parse_content(slug, rep)
    if not pdf.exists() or fm is None:
        print("PDF 또는 content가 없어 메타데이터를 건너뛴다")
        return 1
    res = load_research(slug)
    reader = PdfReader(pdf)
    w = PdfWriter()
    w.append(reader, import_outline=False)
    w.add_metadata({"/Title": fm["topic"], "/Author": fm.get("author", fm["brand"]), "/Subject": (res["fm"].get("purpose") if res else "") or fm["topic"],
                    "/Keywords": fm.get("keywords", ""), "/Creator": fm["brand"], "/Producer": "marketing-team pipeline"})
    w._root_object[NameObject("/Lang")] = TextStringObject("ko-KR")
    vp = DictionaryObject({NameObject("/DisplayDocTitle"): BooleanObject(True)})
    w._root_object[NameObject("/ViewerPreferences")] = vp
    for i, s in enumerate(slides):
        title = s["k"].get("message") or s["k"].get("title") or ("참고 자료" if s["type"] == "references" else s["type"])
        w.add_outline_item(f"{s['n']}. {title}"[:80], i)
    tmp = pdf.with_suffix(".tmp.pdf")
    with open(tmp, "wb") as f:
        w.write(f)
    tmp.replace(pdf)
    print(f"PDF 메타데이터와 책갈피 {len(slides)}개 기록: {pdf.relative_to(ROOT)}")
    return 0


def status(slug):
    for stage in ("research", "outline", "content"):
        if not path(stage, slug).exists():
            print(f"{stage:9} 없음")
            continue
        r = CHECKS[stage](slug)
        print(f"{stage:9} {'OK' if not r.errors else f'오류 {len(r.errors)}건'}" + (f" (경고 {len(r.warnings)}건)" if r.warnings else ""))
    for ext in ("pptx", "pdf"):
        print(f"{ext:9} {'있음' if (ROOT/'output'/f'{slug}.{ext}').exists() else '없음'}")


def main(argv):
    args = [a for a in argv[1:] if a != "--strict"]
    strict = "--strict" in argv
    if not args:
        sys.exit(__doc__)
    cmd = args[0]
    if cmd == "check" and len(args) == 3 and args[1] in CHECKS:
        if not SLUG_RE.match(args[2]):
            print("FAIL\n - slug는 영문 소문자·숫자·하이픈만 쓴다 (예: 202701-sns-trend)")
            return 1
        return CHECKS[args[1]](args[2]).show(strict)
    if cmd == "build" and len(args) == 2:
        rep, _ = build(args[1])
        return rep.show(strict)
    if cmd == "check-deck" and len(args) == 2:
        return check_deck(args[1]).show(strict)
    if cmd == "quality" and len(args) == 2:
        return quality(args[1]).show(strict)
    if cmd == "pdf-meta" and len(args) == 2:
        return pdf_meta(args[1])
    if cmd == "status" and len(args) == 2:
        status(args[1])
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

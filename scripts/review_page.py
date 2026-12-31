"""전체 대조표는 정적 HTML, 각 글의 짧은 보충 설명은 같은 자료의 JSON으로 만든다."""
from html import escape
from hashlib import sha256


def delta(row):
    if "before" not in row:
        return ""
    old = row["before"]
    message = []
    if "listed" in row:
        before, after = old["listed"], row["listed"]
        for label, codes in [("새로 일치", after.keys() - before.keys()),
                             ("이전 대조에서만 일치", before.keys() - after.keys()),
                             ("등재일 변경", {c for c in after.keys() & before if after[c] != before[c]})]:
            if codes:
                message.append(label + " " + ", ".join(sorted(codes)))
    if old["summary"] != row["summary"]:
        message.append("이전 기록 · " + old["summary"])
    if not message:
        message.append("자료 내용이 바뀌어 분석에 미치는 영향을 확인해야 합니다.")
    return row["since"] + " 변경 감지 · " + " / ".join(message)


def since_publication(article, row):
    if "listed" not in row:
        return ""
    items = []
    for cve, original in sorted(article.get("recorded", {}).items()):
        if not original and cve in row["listed"]:
            items.append(f'{cve} 추가 등재 {row["listed"][cve]}')
        elif original and cve not in row["listed"]:
            items.append(f"{cve} 현재 목록에서 찾을 수 없음")
    return " · ".join(items)


def evidence(key, label, row, catalog, article):
    link = key.split("#")[0]
    body = f'<a href="{escape(link)}">{escape(label)} ↗</a>'
    if row.get("failed"):
        body += '<b>다시 확인할 자료</b>'
    if "checked" not in row:
        return f"<li>{body}<p>아직 대조하지 못했습니다.</p></li>"
    extra = " · 마지막 성공 " + row["checked"] if row.get("failed") else ""
    body += f'<p>{escape(row["summary"] + extra)}</p>'
    if note := delta(row):
        body += f'<p class="warn">{escape(note)}</p>'
    if "listed" in row:
        if change := since_publication(article, row):
            body += f'<p class="warn">발행 당시 기록과 달라진 점 · {escape(change)}</p>'
        body += f'<p>목록 기준 {escape(catalog["release"])} · 본문 전체를 대조해 발행 당시의 주간 신규 집계와 다를 수 있습니다.</p>'
        if row["listed"]:
            body += '<p>CVE 번호와 CISA 등재일</p><div class="matches">'
            for cve, day in sorted(row["listed"].items(), key=lambda item: (item[1], item[0]), reverse=True):
                body += f'<span>{escape(cve)} <time>{escape(day)}</time></span>'
            body += '</div>'
    return "<li>" + body + "</li>"


def describe(article, sources):
    records = [sources[k] for k in article["refs"]]
    pending = sum("before" in s for s in records)
    failures = sum(bool(s.get("failed")) for s in records)
    flags = []
    if pending:
        flags.append(f"변경 {pending}건 검토 필요")
    if failures:
        flags.append(f"{failures}건 재확인 중")
    if not records:
        flags.append("출처 등록 대기")
    facts = []
    laws = set()
    for key, (kind, label) in article["refs"].items():
        s = sources[key]
        if s.get("failed"):
            continue
        if kind == "kev":
            facts.append(s["summary"])
            if change := since_publication(article, s):
                facts.append(change if len(change) < 90 else "발행 후 등재 내역 변경")
        if kind == "law":
            law = label.split(" 제")[0]
            laws.add(law + " " + s["summary"].split(" · ")[0].replace("법령 시행 ", ""))
    if laws:
        facts.append("현행판 시행일 · " + " · ".join(sorted(laws)) if len(laws) <= 2
                     else f"현행 법령 {len(laws)}종의 관련 조문 대조")
    if not facts:
        facts.append(f"공식 자료 {len(records) - failures}건 대조")
    # 해당 권고가 근거로 삼은 원문 또는 관련 조문이 바뀌면 재검토 전까지 추천을 보류한다.
    changed = [k for k in article["refs"] if "before" in sources[k]]
    return {"id": "r-" + sha256(article["path"].encode()).hexdigest()[:12],
            "hold": [k for k in changed if article["refs"][k][0] == "agency"],
            "lawChanged": any(article["refs"][k][0] == "law" for k in changed),
            "fact": " · ".join(facts), "warning": " · ".join(flags)}


def card(a, item, state):
    refs = a["refs"]
    sources = state["sources"]
    def order(key):
        row = sources[key]
        return (not (row.get("failed") or "before" in row), refs[key][0] == "agency")
    rows = "\n".join(evidence(k, refs[k][1], sources[k], state.get("catalog"), a) for k in sorted(refs, key=order))
    category = "KISA 주간" if a["path"].startswith("kisa-cert/") else "법령·제도"
    status = f'<b>{escape(item["warning"])}</b>' if item["warning"] else ""
    detail = ""
    if rows:
        opened = " open" if item["warning"] else ""
        detail = (f'<details{opened}><summary>공식 근거 {len(refs)}건 보기</summary>'
                  f'<ul>{rows}</ul></details>')
    return f"""<article id="{item['id']}">
<div class="meta">{category} · {escape(a['published'])} 발행 {status}</div>
<h2><a href="../{escape(a['path'])}">{escape(a['title'])}</a></h2>
<p>{escape(item['fact'])}</p>
{detail}
</article>"""


def render(state, articles):
    data = {a["path"]: describe(a, state["sources"]) for a in articles}
    flagged = sum(bool(s["warning"]) for s in data.values())
    blocks = "\n".join(card(a, data[a["path"]], state) for a in sorted(
        articles, key=lambda a: not data[a["path"]]["warning"]))
    page = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<title>분석 자료의 변경 사항 | SecNews</title>
<meta name="description" content="분석 글별로 공식 보안공지, 실제 악용 취약점 등재 현황과 현행 조문을 대조한 결과입니다.">
<link rel="icon" href="../assets/mark.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/style.css">
<link rel="stylesheet" href="../assets/reviews.css">
<script src="../assets/site-nav.js" defer data-site-nav></script>
</head>
<body><div class="wrap">
<header class="site">
<p class="brand">공식 자료 자동 대조</p>
<h1>분석 자료의 변경 사항</h1>
<p class="meta">한국 시간 <time id="as-of">{state["date"]}</time> 점검 · 분석 {len(data)}건 · 추가 확인이 필요한 글 {flagged}건</p>
<p class="guide">발행 당시 분석은 그대로 두고, 이후 확인한 공식 자료를 보여 드립니다. 글 제목을 누르면 원문으로 이동합니다.</p>
<details class="guide"><summary>확인 범위와 읽는 법</summary>
<p>보호나라와 개인정보위 게시물의 본문과 첨부파일 이름, 지정한 현행 조문, PostgreSQL 지원표를 비교합니다. 첨부파일 내용과 법적 판단은 별도 확인이 필요합니다. 법령 시행일은 해당 법령판 기준입니다.</p>
<p>실제 악용 취약점 목록(KEV)은 분석 본문과 호별 원본에 명시된 고유 CVE 번호를 CISA 목록과 대조합니다. 과거 주간 신규 집계와 범위가 다릅니다. 목록에 없어도 안전하다는 뜻은 아닙니다.</p>
<p>매일 한국 시간 13시 27분에 점검을 예약합니다. 출처에 접근할 수 없으면 마지막 성공 기록을 유지합니다. 변경 표시는 본문 정정이나 권고 철회를 뜻하지 않습니다.</p>
</details>
</header>
<main>{blocks}</main>
<footer class="site"><a href="../kisa-cert/">KISA 주간</a> · <a href="../law/">법령·제도</a> · <a href="../">홈으로</a></footer>
</div></body></html>
"""
    return {"version": 1, "date": state["date"], "reports": data}, page

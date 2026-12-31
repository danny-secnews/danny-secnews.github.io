"""수집 결과를 정적 사이트(HTML + RSS)로 렌더링."""
from __future__ import annotations

import html
import json
import os
import sys
from datetime import date as calendar_date, datetime
from email.utils import format_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect import KST, collect, strip_internal  # noqa: E402
from news_quality import LABEL, sort_key  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
# 포털 개편: 데일리 최신호(index.html)와 개별 호는 docs/daily/에 쓴다.
# docs/index.html은 포털 페이지라 여기서 건드리지 않는다. (개편 전: docs/index.html + docs/posts/)
DAILY_DIR = os.path.join(DOCS, "daily")
E = html.escape


def fmt_time(iso: str | None, source: str = "") -> str:
    if not iso:
        return ""
    try:
        stamp = datetime.fromisoformat(iso).astimezone(KST)
        # 날짜 전용 공지의 수집 마감값(23:59)은 실제 게시 시각이 아니다.
        if source in {"KISA 보안공지", "KISA 보고서·가이드", "개인정보보호위원회 보도자료"} and (stamp.hour, stamp.minute) == (23, 59):
            return stamp.strftime("%m/%d")
        return stamp.strftime("%m/%d %H:%M")
    except Exception:  # noqa: BLE001
        return ""


def kdate(date_str: str) -> str:
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    days = ["월", "화", "수", "목", "금", "토", "일"]
    return f"{dt.year}년 {dt.month}월 {dt.day}일 ({days[dt.weekday()]})"


def top_item(data: dict) -> dict | None:
    """발행 분야 순서와 무관하게 대표 기사를 고른다. 옛 호의 주요 표시는 유지한다."""
    def rank(item):
        if item.get("priority") not in LABEL:
            return (int(bool(item.get("highlight"))), False, False, "")
        return sort_key({"official": False, "state": "new", **item})

    return max((item for cat in data["categories"] for item in cat["items"]), key=rank, default=None)


def previous_link(item: dict) -> str:
    stamp = item.get("previous")
    try:
        if calendar_date.fromisoformat(stamp).isoformat() != stamp:
            return ""
    except (ValueError, TypeError):
        return ""
    return f'<a class="prior-day" href="{stamp}.html">이전 수록 {stamp}</a>'


def render_items(items: list[dict], *, repeated: bool = False) -> str:
    if not items:
        return '<p class="empty">신규 항목이 없습니다.</p>'
    rows = []
    for it in items:
        badges, context = [], []
        level = it.get("priority")
        if not repeated:
            if level in LABEL:
                context.append(f'<span class="badge {level}">{LABEL[level]}</span>')
                if it.get("reason"):
                    context.append(f'<span class="priority-reason">{E(it["reason"])}</span>')
            elif level not in LABEL and it.get("highlight"):
                badges.append('<span class="badge hot">주요</span>')
        if it.get("official"):
            badges.append('<span class="badge">공식 기관</span>')
        for cve in it.get("cves", []):
            badges.append(f'<span class="badge">{E(cve)}</span>')
        if it.get("state") == "updated":
            badges.append('<span class="badge">제목 또는 CVE 변경</span>')
        if repeated or it.get("state") == "updated":
            badges.append(previous_link(it))
        context_html = f'<div class="priority-info">{"".join(context)}</div>' if context else ""
        badge_html = f'<div class="badges">{"".join(badges)}</div>' if badges else ""
        when = fmt_time(it.get("published"), it["source"])
        sub = E(it["source"]) + (" · " + when if when else "")
        # 지난 호의 동일 기사는 본문 건수(class="t")와 분리한다. RSS 발췌문은 싣지 않는다.
        link_class = "repeat-title" if repeated else "t"
        rows.append(
            f'<li>{context_html}'
            f'<a class="{link_class}" href="{E(it["link"])}" target="_blank" rel="noopener noreferrer">{E(it["title"])}</a>'
            f'<div class="sub">{sub}</div>'
            f"{badge_html}</li>"
        )
    return f'<ul class="items">{"".join(rows)}</ul>'


def render_body(data: dict, site: dict, page_url: str) -> str:
    items = [i for c in data["categories"] for i in c["items"]]
    urgent = sum(i.get("priority") == "urgent" for i in items)
    important = sum(i.get("priority") == "important" for i in items)
    normal = sum(i.get("priority") == "normal" for i in items)
    legacy = sum(1 for i in items if i.get("priority") not in LABEL and i.get("highlight"))
    hot = urgent + important + legacy
    details = ""
    if "repeated" in data or any(i.get("priority") in LABEL for i in items):
        publishers = {i.get("publisher") or i["source"] for i in items}
        details = (
            '<div class="issue-counts">'
            f'<span>발행처 {len(publishers)}곳</span><span>긴급 {urgent}건</span>'
            f'<span>중요 {important}건</span><span>일반 {normal}건</span></div>'
            '<p class="issue-rule">제목·출처·CVE를 바탕으로 읽을 순서를 자동 분류합니다.</p>'
        )
        top = top_item(data)
        if top and top.get("priority") in {"urgent", "important"}:
            details += (
                '<p class="issue-lead"><strong>먼저 읽기</strong>'
                f'<a href="{E(top["link"])}" target="_blank" rel="noopener noreferrer">{E(top["title"])}</a></p>'
            )
    parts = [
        '<div class="summary">이번 호에 실린 기사 <strong>총 '
        f'{data["total"]}건</strong> 중 주요 이슈는 '
        f"<strong>{hot}건</strong>입니다.{details}</div>",
        f'<button class="share" onclick="copyLink(this)" data-url="{E(page_url)}">'
        "🔗 카카오톡 공유용 링크 복사</button>",
    ]
    for cat in data["categories"]:
        parts.append(
            f'<section class="cat"><h2>{cat["emoji"]} {E(cat["name"])} '
            f'<span class="count">{len(cat["items"])}</span></h2>'
            f'{render_items(cat["items"])}</section>'
        )
    if data.get("repeated"):
        parts.append(
            '<details class="cat repeat-list"><summary>지난 7일에 이미 실린 기사 '
            f'<span class="count">{len(data["repeated"])}건</span></summary>'
            '<p class="issue-rule">같은 원문에서 제목과 CVE 목록에 변화가 없어 이번 호 집계에서 제외했습니다.</p>'
            f'{render_items(data["repeated"], repeated=True)}</details>'
        )
    return "\n".join(parts)


PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta property="og:type" content="article">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="{site_title}">
<meta name="twitter:card" content="summary">
<link rel="canonical" href="{url}">
<link rel="icon" href="{assets}/mark.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{site_title}" href="{base}/rss.xml">
<link rel="stylesheet" href="{assets}/style.css?v=quality1">
<script src="{assets}/site-nav.js" defer data-site-nav></script>
</head>
<body>
<div class="wrap">
{nav}
<header class="site">
  <p class="brand">{site_title}</p>
  <h1>{heading}</h1>
  <p class="meta">{meta}</p>
</header>
{body}
{extra}
<footer class="site">
  <p>본 페이지는 공개된 RSS 피드를 수집해 매일 자동 생성됩니다. 각 항목의 제목을 누르면 원문으로 이동합니다.</p>
  <p>구독: <a href="{base}/rss.xml">RSS</a> · 정리 {author}</p>
</footer>
</div>
<script>
function copyLink(btn) {{
  var url = btn.getAttribute('data-url');
  var text = document.title + '\\n' + url;
  function done() {{ var o = btn.textContent; btn.textContent = '✅ 복사했습니다'; setTimeout(function(){{ btn.textContent = o; }}, 1800); }}
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(done, function(){{ window.prompt('아래 내용을 복사하세요', text); }});
  }} else {{ window.prompt('아래 내용을 복사하세요', text); }}
}}
</script>
</body>
</html>
"""


def write_page(path: str, **kw) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kw["desc"] = E(kw["desc"])
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(PAGE.format(**kw))


def load_archive() -> list[dict]:
    path = os.path.join(DOCS, "data", "archive.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    return []


def loses_coverage(path: str, data: dict) -> bool:
    """자동 보강으로 기존 호의 분야가 사라지거나 건수가 절반 미만으로 줄면 중단한다."""
    try:
        with open(path, encoding="utf-8") as fp:
            old = json.load(fp)
        if old["date"] != data["date"]:
            return False
        old_ids = {c["id"] for c in old["categories"] if c["items"]}
        old_total = sum(len(c["items"]) for c in old["categories"])
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        # 미발행 또는 손상된 호는 새 수집 결과로 복구할 수 있다.
        return False
    new_ids = {c["id"] for c in data["categories"] if c["items"]}
    return not old_ids.issubset(new_ids) or data["total"] * 2 < old_total


def build_rss(archive: list[dict], site: dict, base: str) -> None:
    now = datetime.now(KST)
    items = []
    for entry in archive[:40]:
        url = f'{base}/daily/{entry["date"]}.html'
        # guid는 예전 주소 형식 그대로 둔다. 값이 바뀌면 구독자 RSS 리더에 지난 호가 새 글로 다시 뜬다.
        # 저장소를 옮겨 base가 바뀌면 guid도 바뀌므로, 그때는 base 대신 옛 주소 문자열로 고정할 것.
        guid = f'{base}/posts/{entry["date"]}.html'
        if entry.get("published_at"):
            pub = datetime.fromisoformat(entry["published_at"]).astimezone(KST)
        else:
            # 최초 생성 시각을 기록하기 전의 호는 기존 RSS 시각을 유지한다.
            pub = datetime.strptime(entry["date"], "%Y-%m-%d").replace(hour=9, tzinfo=KST)
        items.append(
            "<item>"
            f'<title>{E(site["title"])} — {E(kdate(entry["date"]))}</title>'
            f"<link>{E(url)}</link><guid isPermaLink=\"false\">{E(guid)}</guid>"
            f'<description>{E(entry.get("headline", ""))}</description>'
            f"<pubDate>{format_datetime(pub)}</pubDate>"
            "</item>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f'<title>{E(site["title"])}</title><link>{E(base)}/daily/</link>'
        f'<description>{E(site["subtitle"])}</description>'
        "<language>ko</language>"
        f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>"
        f'{"".join(items)}</channel></rss>'
    )
    with open(os.path.join(DOCS, "rss.xml"), "w", encoding="utf-8") as fp:
        fp.write(xml)


def main() -> int:
    with open(os.path.join(ROOT, "feeds.json"), encoding="utf-8") as fp:
        config = json.load(fp)
    site = config["site"]
    base = site["base_url"].rstrip("/")
    # On GitHub Actions, derive base_url from the repository name.
    # A custom domain in feeds.json (no "github.io") is left untouched.
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if repo and "github.io" in base:
        owner, name = repo.split("/", 1)
        owner = owner.lower()
        if name.lower() == f"{owner}.github.io":
            base = f"https://{owner}.github.io"          # root site (no path)
        else:
            base = f"https://{owner}.github.io/{name}"   # project site
        print(f"    base_url 자동 설정: {base}")

    now = datetime.now(KST)
    if "--date" in sys.argv:
        now = datetime.strptime(sys.argv[sys.argv.index("--date") + 1], "%Y-%m-%d").replace(
            hour=9, tzinfo=KST
        )

    if "--mock" in sys.argv:
        with open(os.path.join(ROOT, "scripts", "mock.json"), encoding="utf-8") as fp:
            data = json.load(fp)
        data["date"] = now.strftime("%Y-%m-%d")
        data["generated_at"] = now.isoformat()
    else:
        print(f"[1/3] 피드 수집 ({now:%Y-%m-%d %H:%M} KST)")
        data = collect(config, now=now, data_dir=os.path.join(DOCS, "data"))

    # 게시 경계: mock 등 어느 경로로 들어온 데이터든 JSON·HTML로 쓰기 전에 내부 전용 필드를 뺀다.
    strip_internal(data)

    # 게시 JSON과 분리하고, 0건/보강 거절 때도 수집원 진단은 러너에 남긴다.
    sources = data.pop("sources", [])
    if "--report" in sys.argv:
        path = sys.argv[sys.argv.index("--report") + 1]
        with open(path, "w", encoding="utf-8") as report:
            json.dump({"generated_at": data["generated_at"], "sources": sources},
                      report, ensure_ascii=False)
    if "--sources-only" in sys.argv:
        print(f"수집원 별도 점검 {len(sources)}곳 · 발행본 변경 없음")
        return 0 if any(s["status"] in ("ok", "empty") for s in sources) else 1

    date = data["date"]
    data_path = os.path.join(DOCS, "data", f"{date}.json")
    if data["total"] == 0 and "--allow-empty" not in sys.argv:
        print("[!] 수집 결과가 0건입니다. 페이지를 생성하지 않고 종료합니다.")
        return 1
    if "--protect-existing" in sys.argv and loses_coverage(data_path, data):
        print("[!] 기존 호의 분야가 누락되었거나 수집 건수가 절반 미만입니다. 기존 호를 유지합니다.")
        return 1

    archive = load_archive()
    previous = next((a for a in archive if a["date"] == date), None)
    # 보강 시에는 최초 발행 시각과 RSS 식별자를 유지한다.
    published_at = data["generated_at"] if previous is None else previous.get("published_at")

    print(f"[2/3] 페이지 생성 (총 {data['total']}건)")
    for sub in ("data", "daily", "assets"):
        os.makedirs(os.path.join(DOCS, sub), exist_ok=True)
    with open(data_path, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)

    top = top_item(data)
    headline = top["title"] if top else ""
    desc = f"{kdate(date)} · 총 {data['total']}건 · {headline}"[:180]

    post_url = f"{base}/daily/{date}.html"
    body = render_body(data, site, post_url)
    meta = f"{kdate(date)} · 자동 생성 {datetime.fromisoformat(data['generated_at']):%H:%M} KST"

    write_page(
        os.path.join(DAILY_DIR, f"{date}.html"),
        title=f"{site['title']} — {kdate(date)}",
        og_title=f"{site['title']} — {kdate(date)}",
        desc=desc, url=post_url, base=base, assets="../assets",
        site_title=site["title"], heading=kdate(date), meta=meta,
        nav='<p class="nav"><a href="./">← 전체 목록</a></p>',
        body=body, extra="", author=site["author"],
    )

    archive = [a for a in archive if a["date"] != date]
    entry = {"date": date, "total": data["total"], "headline": headline}
    if published_at:
        entry["published_at"] = published_at
    archive.append(entry)
    archive.sort(key=lambda a: a["date"], reverse=True)
    with open(os.path.join(DOCS, "data", "archive.json"), "w", encoding="utf-8") as fp:
        json.dump(archive, fp, ensure_ascii=False, indent=2)

    rows = "".join(
        f'<li><a href="{a["date"]}.html">{kdate(a["date"])}</a>'
        f'<span class="n">{a["total"]}건</span></li>'
        for a in archive[1:31]
    )
    extra = f'<div class="archive"><h2>지난 발행</h2><ul>{rows}</ul></div>' if rows else ""

    write_page(
        os.path.join(DAILY_DIR, "index.html"),
        title=f"{site['title']} — {kdate(date)}",
        og_title=site["title"], desc=desc, url=f"{base}/daily/", base=base, assets="../assets",
        site_title=site["title"], heading=kdate(date), meta=meta, nav="",
        body=body, extra=extra, author=site["author"],
    )

    print("[3/3] RSS 생성")
    build_rss(archive, site, base)
    open(os.path.join(DOCS, ".nojekyll"), "w").close()
    print(f"완료: {post_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

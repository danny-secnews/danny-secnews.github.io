"""주간 리포트의 발행 당시 기록과 이후 공식 자료 확인 결과를 구분한다."""
from __future__ import annotations

from datetime import date
from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "content/kisa-reviews.json"
LEGACY = {
    "2026-09-07": "kisa_weekly_2026-09-07_public_final.html",
    "2026-09-14": "kisa_weekly_2026-09-14_public.html",
    "2026-09-21": "kisa_weekly_2026-09-21_public.html",
}
START = "<!-- secnews-review-start -->"
END = "<!-- secnews-review-end -->"


def field(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("주간지 보완 내용이 비어 있습니다.")
    return escape(value.strip())


def source(label, link):
    parts = urlsplit(link)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or "\\" in link or any(c.isspace() for c in link)):
        raise ValueError("공식 원문 주소를 확인하세요.")
    return (f'<a data-report-field="source" href="{field(link)}" target="_blank" rel="noopener noreferrer"'
            f' style="display:inline-block;color:#1558a5;text-underline-offset:3px;padding:4px 0">{field(label)} ↗</a>')


def panel(item):
    reviewed = date.fromisoformat(item["reviewed"]).isoformat()
    if not item["rows"]:
        raise ValueError("공식 자료와 조치가 필요합니다.")
    rows = []
    for row in item["rows"]:
        if not row["links"]:
            raise ValueError("항목별 원문이 필요합니다.")
        links = ' &nbsp; '.join(source(*s) for s in row["links"])
        rows.append(f"""<div style="border-top:1px solid #d8e3f1;padding:12px 0 6px">
<strong style="color:#16365e">{field(row['name'])}</strong>
<div>{field(row['change'])}</div>
<div style="color:#34516a"><b>완료 확인</b> · {field(row['proof'])}</div>
<div style="font-size:13px">{links}</div></div>""")
    return f"""<section id="review" aria-labelledby="review-heading" style="background:#f3f8ff;border:1px solid #c9dcef;border-radius:12px;padding:clamp(12px,3vw,22px);margin:16px 0;color:#1c3553;font-size:14px;line-height:1.72;word-break:keep-all;overflow-wrap:anywhere">
<div style="color:#1457a2;font-size:13px;font-weight:700">원문 재확인 &nbsp; <time data-report-field="reviewed" datetime="{reviewed}">{reviewed}</time></div>
<h2 id="review-heading" style="font-size:19px;line-height:1.45;margin:6px 0 10px">{field(item['title'])}</h2>
<div data-report-field="target"><b>확인 대상</b> · {field(item['target'])}</div>
<p data-report-field="action" style="margin:10px 0">{field(item['action'])}</p>
<div data-report-field="evidence" style="background:white;border-radius:7px;padding:10px 12px"><b>남길 증빙</b> · {field(item['evidence'])}</div>
<details style="margin-top:12px" open>
<summary style="cursor:pointer;color:#114d95;font-weight:bold;padding-bottom:9px">항목별 확인과 공식 원문 · {len(rows)}개 항목</summary>
{chr(10).join(rows)}
</details>
<p style="margin:8px 0 0;border-top:1px solid #c9dcef;padding-top:12px;color:#405872;font-size:13px">
<b>아래는 발행 당시의 기록입니다.</b> 당시의 버전과 기한은 이력으로 보관합니다. 실제 적용 시 제조사의 최신 지원 범위를 확인하세요. 완료 증빙은 SecNews의 실무 제안입니다. 미국 CISA의 조치 기한을 국내 법정 기한으로 적용하지 마세요.</p>
</section>"""


def with_review(page, week):
    if week not in LEGACY and week != "2026-09-28":
        return page
    item = json.loads(DATA.read_bytes())[week]
    body = panel(item)
    if week != "2026-09-07":
        body = '<tr><td style="padding:0 clamp(10px,3vw,26px)">' + body + '</td></tr>'
    fragment = START + "\n" + body + "\n" + END
    if START in page or END in page:
        if page.count(START) != 1 or page.count(END) != 1 or page.index(END) < page.index(START):
            raise ValueError("중복 또는 손상된 보완 구간")
        return page[:page.index(START)] + fragment + page[page.index(END) + len(END):]
    title = page.index("1. 한눈에 보기")
    start = page.rindex("<h2" if week == "2026-09-07" else "<tr>", 0, title)
    return page[:start] + fragment + "\n" + page[start:]


if __name__ == "__main__":
    for week, filename in LEGACY.items():
        path = ROOT / "docs/kisa-cert" / filename
        old = path.read_text(encoding="utf-8")
        new = with_review(old, week)
        if new != old:
            path.write_text(new, encoding="utf-8", newline="\n")
            print(filename)

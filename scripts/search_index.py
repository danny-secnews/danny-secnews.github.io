"""발행일 기준 최근 365일의 기사·분석 자료를 월별 검색 파일로 만든다."""
from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from news_quality import annotate, feeds, remember

ROOT = Path(__file__).resolve().parents[1]
LABELS = {"domestic": "국내", "global": "해외", "privacy": "개인정보", "kisa": "KISA"}
SERIES = {"law": "법령·제도", "kisa-cert": "KISA 주간", "daily": "통합판"}
CVE = re.compile(r"(?<![a-zA-Z0-9])CVE-\d{4}-\d{4,}(?!\d)", re.I)


def read(path: Path):
    return json.loads(path.read_bytes())


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def safe_url(link: str) -> bool:
    try:
        parsed = urlsplit(link)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


class ReportText(HTMLParser):
    """공개된 분석 본문의 검색어만 추출한다. 태그 속성, 스크립트와 스타일은 제외한다."""

    EXCLUDE = {"head", "style", "script", "nav", "footer", "template"}

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in self.EXCLUDE:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.EXCLUDE:
            self.skip = max(self.skip - 1, 0)

    def handle_data(self, part):
        if not self.skip:
            self.text.append(part)


def report(item: dict, docs: Path, base: str) -> dict:
    url = item["url"]
    relative = Path(unquote(url))
    # 목록의 자료만 읽고 저장소 밖의 파일이나 외부 주소는 허용하지 않는다.
    if (len(relative.parts) != 2 or relative.parts[0] != item["cat"] or relative.suffix != ".html"
            or (docs / relative).resolve().parent != (docs / item["cat"]).resolve()):
        raise ValueError("분석 자료 경로가 올바르지 않습니다.")
    body = ReportText()
    body.feed((docs / relative).read_text(encoding="utf-8"))
    body.close()
    text = " ".join(body.text)
    codes = list(dict.fromkeys(c.upper() for c in CVE.findall(text)))
    # 문장·HTML을 복제하지 않고 제품명과 정책 용어를 검색할 수 있게 한다.
    terms = sorted(set(re.findall(r"[a-z0-9가-힣][a-z0-9가-힣.+-]*", CVE.sub("", text).lower())))
    return {"date": item["date"], "published": item["date"], "cat": "report", "label": "분석",
            "title": item["title"], "source": SERIES[item["cat"]], "link": f"{base}/{url}",
            "cves": codes, "terms": " ".join(t for t in terms if not t.isdecimal())}


def news(issue: dict, sources: dict, seen: dict):
    for category in issue["categories"]:
        key = category["id"]
        for article in category["items"]:
            if not safe_url(article["link"]):
                continue
            # RSS 본문과 요약을 복사하지 않으며 동일 URL의 발행일은 검색 범위에 따라 선택한다.
            yield {"date": issue["date"], "cat": key, "label": LABELS.get(key, category.get("name", key)),
                   "title": article["title"], "source": article["source"], "link": article["link"],
                   "published": article.get("published") or issue["date"], "cves": article.get("cves") or [],
                   **annotate(article, key, sources.get(article["source"], {}), seen, issue["date"])}


def build(docs: Path, base: str) -> dict[str, str]:
    if not safe_url(base):
        raise ValueError("사이트 기준 주소를 확인하세요.")
    data = docs / "data"
    days = {row["date"] for row in read(data / "archive.json")}
    manifest = read(data / "manifest.json")
    end = date.fromisoformat(max(days))
    # 오늘의 일반호가 나오기 전에 공개한 분석도 최신 검색에 포함한다.
    today = datetime.now(timezone(timedelta(hours=9))).date()
    if manifest.get("latest"):
        latest = date.fromisoformat(manifest["latest"])
        if end < latest <= today:
            end = latest
    start = end - timedelta(days=364)
    groups = {}
    sources = feeds(read(ROOT / "feeds.json"))
    seen = {}
    for day in sorted(days):
        if date.fromisoformat(day) < start - timedelta(days=7):
            continue
        issue = read(data / f"{day}.json")
        if issue["date"] != day:
            raise ValueError(f"일반호 발행일 불일치 {day}")
        if date.fromisoformat(day) >= start:
            groups.setdefault(day[:7], []).extend(news(issue, sources, seen))
        remember(seen, issue)
    for item in manifest["items"]:
        day = item["date"]
        if not start <= date.fromisoformat(day) <= end or item["cat"] not in SERIES:
            continue
        if item["url"] == f"daily/{day}.html":
            continue
        groups.setdefault(day[:7], []).append(report(item, docs, base.rstrip("/")))

    files, months = {}, []
    for key, items in sorted(groups.items()):
        items.sort(key=lambda row: (row["date"], row["link"]))
        # 한 줄에 한 건씩 기록하여 날짜가 바뀔 때 변경된 줄만 비교할 수 있다.
        files[key + ".json"] = "[\n" + ",\n".join(map(encode, items)) + "\n]\n"
        months.append({"month": key, "count": len(items)})
    oldest = min((r["date"] for rs in groups.values() for r in rs), default=end.isoformat())
    files["catalog.json"] = encode({"version": 1, "from": oldest,
                                   "to": end.isoformat(), "months": months}) + "\n"
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="파일을 바꾸지 않고 색인 일치 여부만 확인")
    args = parser.parse_args()
    docs = ROOT / "docs"
    files = build(docs, read(ROOT / "feeds.json")["site"]["base_url"])
    target = docs / "data" / "search"
    changed = []
    # --check 및 Windows에서 줄바꿈 차이로 불필요한 변경을 만들지 않는다.
    for name, body in files.items():
        path = target / name
        if not path.exists() or path.read_text(encoding="utf-8") != body:
            changed.append(name)
            if not args.check:
                target.mkdir(parents=True, exist_ok=True)
                path.write_text(body, encoding="utf-8", newline="\n")
    print(f"검색 색인 {len(files)-1}개월 · 변경 {', '.join(changed) or '없음'}")
    return int(args.check and bool(changed))


if __name__ == "__main__":
    raise SystemExit(main())

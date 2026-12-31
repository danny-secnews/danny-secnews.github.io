"""Compare public navigation links for editorial planning. No article extraction."""
import argparse
import hashlib
import json
import os
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qsl, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from news_quality import LABEL, annotate, feeds, history, remember

# Only 'page' and its origin's robots.txt are requested. Link targets are never visited.
# Label, fixed page, expected site marker in title, local labels mapped to menu links.
SITES = {
    "sharedit": ("쉐어드아이티", "https://www.sharedit.co.kr/", "SharedIT", {
        "보안 브리핑": "https://connect.sharedit.co.kr/boan",
        "장애 현황": "https://connect.sharedit.co.kr/status",
        "패치 현황": "https://connect.sharedit.co.kr/gonogo",
        "자료실": "/data_centers",
    }),
    "boannews": ("보안뉴스", "https://www.boannews.com/", "보안뉴스", {
        "긴급경보": "/news/articleList.html?sc_serial_code=SRN2",
        "보안 리포트": "/news/articleList.html?sc_serial_code=SRN3",
        "반론·정정": "/news/articleList.html?sc_serial_code=SRN16",
        "공공·정책": "/news/articleList.html?sc_section_code=S1N3",
    }),
    "dailysecu": ("데일리시큐", "https://www.dailysecu.com/", "데일리시큐", {
        "긴급속보": "/news/articleList.html?sc_sub_section_code=S2N4",
        "정책": "/news/articleList.html?sc_section_code=S1N4",
        "알림": "/news/articleList.html?sc_section_code=S1N13",
        "뉴스레터": "/com/newsletter.html",
    }),
    "est": ("이스트시큐리티", "https://www.estsecurity.com/public/security-info/newsletter", "이스트시큐리티", {
        "동향보고서": "/public/security-info/report",
        "공지사항": "/public/security-center/notice",
        "랜섬웨어": "/public/security-center/ransomware/trend",
        "구독": "#subscribe",
    }),
    "thn": ("The Hacker News", "https://thehackernews.com/", "The Hacker News", {
        "위협 정보": "/search/label/Threat%20Intelligence",
        "취약점": "/search/label/Vulnerability",
        "전문가 분석": "/expert-insights/",
        "이메일 알림": "#email-outer",
    }),
    "securityweek": ("SecurityWeek", "https://www.securityweek.com/", "SecurityWeek", {
        "침해 대응": "/category/incident-response/",
        "개인정보·준법": "/category/privacy-compliance/",
        "보안 책임자": "/category/ciso-strategy/",
        "취약점": "/category/vulnerabilities/",
    }),
    "hns": ("Help Net Security", "https://www.helpnetsecurity.com/", "Help Net Security", {
        "보안 책임자": "/tag/ciso/",
        "기획": "/view/features/",
        "리뷰": "/view/reviews/",
        "뉴스레터": "/newsletter/",
    }),
}
AGENT = "SecNews/1.0 (+https://danny-secnews.github.io/)"
KST = timezone(timedelta(hours=9))
DATA = Path(__file__).resolve().parents[1] / "docs" / "data"
FEEDS = Path(__file__).resolve().parents[1] / "feeds.json"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url):
    # Compare complete URLs before network I/O, including scheme, port and path.
    if not any(url in (page, urljoin(page, "/robots.txt")) for _, page, _, _ in SITES.values()):
        raise ValueError("unknown origin")
    policy = url.endswith("/robots.txt")
    limit = 128_000 if policy else 800_000
    with build_opener(NoRedirect).open(Request(url, headers={"User-Agent": AGENT}), timeout=10) as res:
        expected = "text/plain" if policy else "text/html"
        if res.status != 200 or res.headers.get_content_type() != expected:
            raise ValueError("unexpected response")
        data = res.read(limit + 1)
        size = res.headers.get("Content-Length")
        if not data or len(data) > limit or (size is not None and len(data) != int(size)):
            raise ValueError("length")
        return data.decode("utf-8-sig")


def link_key(page, href):
    target = urlsplit(urljoin(page, href))
    if target.scheme != "https":
        return None
    # Ignore display options and per-story parameters. Keep category identifiers.
    categories = tuple(sorted((k, v) for k, v in parse_qsl(target.query, max_num_fields=60)
                              if k in {"sc_section_code", "sc_serial_code", "sc_sub_section_code", "solution_field"}))
    return target.netloc, target.path.rstrip("/"), categories, target.fragment


class Menu(HTMLParser):
    def __init__(self, page, marker, labels):
        super().__init__()
        self.page = page
        self.marker = marker.casefold()
        self.in_title = self.identified = self.complete = False
        self.known = {link_key(page, path): label for label, path in labels.items()}
        self.found = set()
        self.nav_depth = 0
        self.routes = set()

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag == "nav":
            self.nav_depth += 1
        if tag == "a":
            href = dict(attrs).get("href")
            if href and len(href) < 1024 and not href.startswith("//"):
                try:
                    key = link_key(self.page, href)
                except ValueError:
                    return
                label = self.known.get(key)
                if label:
                    self.found.add(label)
                # Also spot new navigation paths outside the named sample. Never store the paths.
                if self.nav_depth and key and key[0] == urlsplit(self.page).netloc and not href.startswith("#"):
                    self.routes.add(key[1:3])

    def handle_data(self, data):
        if self.in_title and self.marker in data.casefold():
            self.identified = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "nav":
            self.nav_depth = max(0, self.nav_depth - 1)
        elif tag == "html":
            self.complete = True


def observe(site, fetch):
    _, page, marker, labels = site
    policy = RobotFileParser()
    policy.parse(fetch(urljoin(page, "/robots.txt")).splitlines())
    if not policy.can_fetch(AGENT, page) or policy.crawl_delay(AGENT):
        raise PermissionError("policy")
    menu = Menu(page, marker, labels)
    menu.feed(fetch(page))
    menu.close()
    if not menu.identified or not menu.complete or len(menu.found) < 2 or not menu.routes:
        raise ValueError("site layout unconfirmed")
    digest = hashlib.sha256(json.dumps(sorted(menu.routes)).encode()).hexdigest()
    return {"links": sorted(menu.found), "count": len(menu.routes), "nav": digest}


def review(previous, today, fetch=download):
    result = {}
    rows = []
    successes = 0
    for key, site in SITES.items():
        name, page, _, labels = site
        old = previous.get(key)
        if old is not None:
            # Do not publish arbitrary data from a restored state file.
            stamp = date.fromisoformat(old["date"]).isoformat()
            before = set(old["links"])
            if (stamp > today or not before.issubset(labels) or not re.fullmatch("[0-9a-f]{64}", old["nav"])
                    or type(old["count"]) is not int or not 0 < old["count"] <= 10000):
                raise ValueError("incompatible peer state")
        try:
            current = observe(site, fetch)
        except Exception as exc:
            if old:
                result[key] = {"date": stamp, "links": sorted(before), "count": old["count"], "nav": old["nav"]}
            status = "접근 정책 확인 필요" if isinstance(exc, PermissionError) else "응답·화면 확인 필요"
            detail = f"최근 성공 {stamp} 유지" if old else "첫 점검 대기"
        else:
            successes += 1
            result[key] = {"date": today, **current}
            status = " · ".join(current["links"])
            if old is None:
                detail = f"첫 기준 저장 · 탐색 경로 {current['count']}개"
            else:
                visible = set(current["links"])
                changes = [f"새로 확인된 링크 {label}" for label in sorted(visible - before)]
                changes += [f"보이지 않는 링크 {label}" for label in sorted(before - visible)]
                if old["nav"] != current["nav"]:
                    changes.append(f"탐색 경로 변경 · {old['count']}개 → {current['count']}개")
                detail = " / ".join(changes) or "동일"
        rows.append(f"| [{name}]({page}) | {status} | {detail} |")
    report = [
        f"## 유사 사이트 메뉴 점검 · {today} 한국 시간",
        "",
        f"{len(SITES)}곳 중 {successes}곳 확인. 지정한 링크와 탐색 메뉴의 경로 구성을 비교합니다.",
        "",
        "| 사이트 | 확인한 메뉴 | 직전 성공 결과와 비교 |",
        "|---|---|---|",
        *rows,
        "",
        "바뀐 링크는 직접 열어 확인하고 tools/peer-review.md의 평가 기준에 따라 검토합니다.",
        "주소만 달라져도 변경으로 잡힐 수 있습니다. 기사 내용이나 기능의 신설·종료를 판정하지 않습니다.",
        "",
    ]
    return result, "\n".join(report), successes


def own_summary(today, root=DATA):
    """Summarize completed Korean calendar days. Never print stored article data."""
    first, last = today - timedelta(days=30), today - timedelta(days=1)
    days = total = highlights = two_media = 0
    seen, repeated = set(), set()
    config = feeds(json.loads(FEEDS.read_bytes()))
    # 비교 기간 첫날에도 직전 7일분을 조회한다.
    prior = history(root, first.isoformat())
    levels, publishers = Counter(), Counter()
    month, week = Counter(), Counter()
    for offset in range(30):
        day = first + timedelta(days=offset)
        path = root / f"{day}.json"
        if not path.exists():
            continue
        issue = json.loads(path.read_bytes())
        if issue["date"] != day.isoformat():
            raise ValueError("issue date mismatch")
        days += 1
        links = set()
        folded = issue.get("repeated", [])
        if not isinstance(folded, list):
            raise ValueError("invalid folded items")
        periods = (month, week) if day >= today - timedelta(days=7) else (month,)
        for period in periods:
            period["folded"] += len(folded)
        for category in issue["categories"]:
            for item in category["items"]:
                total += 1
                highlights += item.get("highlight") is True
                links.add(item["link"])
                host = urlsplit(item["link"]).hostname
                two_media += host in {"www.dailysecu.com", "www.boannews.com"}
                # 당시 저장한 분류를 우선하고, 구형 발행본은 현재 수집 기준으로 보완한다.
                source = item.get("source") or host
                fields = annotate({**item, "source": source}, category.get("id", ""),
                                  config.get(source, {}), prior, issue["date"])
                priority = item.get("priority") or fields["priority"]
                state = item.get("state") or fields["state"]
                if priority not in LABEL or state not in {"new", "repeat", "updated"}:
                    raise ValueError("invalid published classification")
                levels[priority] += 1
                publishers[item.get("publisher") or fields["publisher"]] += 1
                for period in periods:
                    period[state] += 1
        remember(prior, issue)
        repeated.update(seen & links)
        seen.update(links)
    title = f"\n### SecNews 자체 점검 · {first} ~ {last}\n\n일반호 {days}/30일, 수록 {total:,}건. "
    if not total:
        return title + f"접힌 기사 {month['folded']:,}건. 발행 자료를 확인하세요.\n"
    urgency = ", ".join(f"{label} {levels[k]:,}건({levels[k]/total:.1%})" for k, label in LABEL.items())
    top = publishers.most_common(2)
    largest = top[0][1]
    pair = sum(n for _, n in top)

    def counts(period, values):
        return (f"- {period} · 신규 {values['new']:,}건, 재수록 {values['repeat']:,}건, "
                f"제목·CVE 변경 {values['updated']:,}건, 별도로 접힌 기사 {values['folded']:,}건\n")

    return (title + f"주요 표시 {highlights:,}건({highlights / total:.1%}), "
            f"보안뉴스와 데일리시큐 {two_media:,}건({two_media / total:.1%}). "
            f"고유 주소 {len(seen):,}개 중 {len(repeated):,}개가 서로 다른 날에 재등장했습니다.\n\n"
            f"- 수록 기사 분류 · {urgency}\n"
            f"- 발행처 {len(publishers):,}곳 · 최다 1곳 {largest:,}건({largest/total:.1%}), "
            f"상위 {len(top)}곳 합계 {pair:,}건({pair/total:.1%})\n"
            + counts("최근 30일", month) + counts("최근 7일", week)
            + "\n각 기사를 직전 7일의 수록분과 비교했습니다. 분류가 없는 과거 기사는 현재 기준으로 계산합니다. "
            "접힌 기사는 수록 건수와 비율에서 제외합니다. "
            "제목이나 수집한 CVE가 달라지면 변경으로 셉니다. 본문 수정 여부는 원문을 확인하세요.\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.state.resolve() == args.output.resolve():
        parser.error("use different paths for state and output")
    previous = json.loads(args.state.read_bytes()) if args.state.exists() else {}
    today = datetime.now(KST).date()
    state, report, count = review(previous, today.isoformat())
    try:
        report += own_summary(today)
    except (ValueError, TypeError, AttributeError, OSError, KeyError):
        report += "\nSecNews 일반호 집계를 건너뛰었습니다. 날짜별 자료를 확인하세요.\n"
    args.output.write_text(report, encoding="utf-8")
    if not count:
        return 1
    with NamedTemporaryFile("w", encoding="utf-8", dir=args.state.parent, delete=False) as temp:
        json.dump(state, temp, ensure_ascii=False, indent=2, sort_keys=True)
        temp.write("\n")
    os.replace(temp.name, args.state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

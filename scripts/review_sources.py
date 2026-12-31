"""공식 기관·공급사 자료만 읽는다. 네트워크 결과를 편집 지시나 HTML로 해석하지 않는다."""
from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
import json
import re
import time
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

KEV = "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json"
POSTGRES = "https://www.postgresql.org/support/versioning/"
HOSTS = {"www.boho.or.kr", "pipc.go.kr", "www.pipc.go.kr", "www.law.go.kr", "law.go.kr"}
CVE = re.compile(r"(?<![A-Z0-9])CVE-[0-9]{4}-[0-9]{4,10}(?![A-Z0-9])")
LIMIT = 6 * 1024 * 1024


def allow(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.fragment or "\\" in url
            or any(ord(c) <= 32 for c in url) or len(url) > 900
            or (parsed.netloc not in HOSTS and url not in (KEV, POSTGRES))):
        raise ValueError("공식 URL 확인 필요")
    return parsed.netloc


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if allow(newurl).removeprefix("www.") != allow(req.full_url).removeprefix("www."):
            raise ValueError("허용하지 않은 기관 이동")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def reader():
    opener = build_opener(Redirect)
    last = {}

    @lru_cache(maxsize=250)
    def fetch(url):
        host = allow(url).removeprefix("www.")
        for attempt in range(2):
            delay = last.get(host, 0) + 0.4 - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            last[host] = time.monotonic()
            request = Request(quote(url, safe=":/?=%&-_+.(),"), headers={
                "User-Agent": "SecNews/1.0 official reference check (+https://danny-secnews.github.io/)"})
            try:
                with opener.open(request, timeout=12) as response:
                    allow(response.geturl())
                    data = response.read(LIMIT + 1)
                    size = response.headers.get("Content-Length")
                    if (response.status != 200 or not 0 < len(data) <= LIMIT
                            or (size and int(size) != len(data))):
                        raise ValueError("불완전한 공식 응답")
                    return data
            except OSError as exc:
                if attempt or getattr(exc, "code", 500) < 500:
                    raise
                time.sleep(1)
        raise ValueError("수집 실패")

    return fetch


def parse_kev(data, today, previous_release="", previous_count=0):
    """작은 파일·중복·미래 날짜·이전 배포본으로 정상 자료를 덮지 않는다."""
    doc = json.loads(data)
    rows = doc["vulnerabilities"]
    if not isinstance(doc["dateReleased"], str):
        raise ValueError("KEV 배포일 오류")
    release = date.fromisoformat(doc["dateReleased"].split("T")[0])
    if (not isinstance(rows, list) or len(rows) != doc["count"]
            or len(rows) < max(1000, previous_count * .98)
            or str(release) < previous_release or release > today
            or not re.fullmatch(release.strftime("%Y[.]%m[.]%d") + r"(?:[.][0-9]+)?", doc["catalogVersion"])):
        raise ValueError("KEV 목록 무결성 오류")
    found = {}
    for item in rows:
        cve = item["cveID"]
        added = date.fromisoformat(item["dateAdded"])
        if not CVE.fullmatch(cve) or cve in found or added > release:
            raise ValueError("KEV 항목 확인 필요")
        found[cve] = str(added)
    return str(release), found


def postgres(data):
    body = data.decode("utf-8")
    versions = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S | re.I):
        cells = [v.strip() for v in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)]
        if len(cells) != 5 or not cells[0].isdigit() or int(cells[0]) < 14:
            continue
        major, release, supported, _, end = cells
        if (not re.fullmatch(major + r"\.[0-9]+", release) or supported not in ("Yes", "No")
                or int(major) in versions):
            raise ValueError("PostgreSQL 표 형식 변경")
        versions[int(major)] = (release, supported, datetime.strptime(end, "%B %d, %Y").date().isoformat())
    if not set(range(14, 19)).issubset(versions) or len(versions) > 25:
        raise ValueError("지원 버전표 확인 필요")
    active = [v[0] for _, v in sorted(versions.items(), reverse=True) if v[1] == "Yes"]
    if not active or versions[14][1] != "No":
        raise ValueError("지원 상태 확인 필요")
    return json.dumps(versions, sort_keys=True), "지원 중인 계열의 최신 버전 " + ", ".join(active) + " · 14 지원 종료 " + versions[14][2]

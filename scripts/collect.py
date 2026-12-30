"""RSS 수집 모듈 - 표준 라이브러리만 사용."""
from __future__ import annotations

import gzip
import hashlib
import html
import json
import re
import ssl
import urllib.error
import urllib.request
import zlib
from urllib.parse import urljoin
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

KST = timezone(timedelta(hours=9))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def fetch(url: str, timeout: int = 15, retries: int = 1, *, report: dict | None = None) -> bytes | None:
    """마지막 요청의 결과만 기록한다. URL, 응답 본문과 예외 문구는 출력하지 않는다."""
    if report is None:
        report = {}
    for attempt in range(1, retries + 2):
        report.update(attempts=attempt, http_status=None)
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept": "application/rss+xml, application/xml, text/xml, */*",
                    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as resp:
                report["http_status"] = resp.status
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                report["status"] = "ok"
                return raw
        except urllib.error.HTTPError as exc:
            report.update(status="http", http_status=exc.code)
            exc.close()
        except (gzip.BadGzipFile, EOFError, zlib.error):
            report["status"] = "parse"
        except Exception as exc:  # noqa: BLE001
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            report["status"] = "timeout" if isinstance(reason, TimeoutError) else "network"
    return None


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def clean_text(value: str | None, limit: int = 220) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    text = TAG_RE.sub(" ", text)
    text = WS_RE.sub(" ", text).strip()
    if len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return text


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except Exception:  # noqa: BLE001
        pass
    candidate = value.replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y.%m.%d"):
        try:
            dt = datetime.fromisoformat(candidate) if fmt is None else datetime.strptime(value, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=KST)
            # Date-only values (e.g. KISA's "2026-09-14") parse to midnight, which
            # pushes yesterday's notices outside the lookback window. Treat them as
            # end of day instead.
            if ":" not in value and (dt.hour, dt.minute, dt.second) == (0, 0, 0):
                dt = dt.replace(hour=23, minute=59)
            return dt.astimezone(KST)
        except Exception:  # noqa: BLE001
            continue
    return None


def _first(node, names):
    for child in node:
        if strip_ns(child.tag) in names:
            return child
    return None


DECL_RE = re.compile(rb"<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9_.\-]+)[\"']")


def to_text(raw: bytes) -> str | None:
    # Decode bytes to str. Handles EUC-KR / CP949 used by Korean media sites.
    # Python's XML parser (expat) supports only UTF-8, UTF-16, ISO-8859-1 and
    # US-ASCII, so decode here and strip the XML declaration before parsing.
    match = DECL_RE.search(raw[:300])
    declared = match.group(1).decode("ascii", "ignore").lower() if match else None

    candidates: list[str] = []
    if declared:
        candidates.append(declared)
    for codec in ("utf-8", "cp949", "euc-kr", "latin-1"):
        if codec not in candidates:
            candidates.append(codec)

    for codec in candidates:
        try:
            text = raw.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
        return re.sub(r"^\s*<\?xml.*?\?>", "", text, count=1, flags=re.S).strip()
    return None


def parse_feed(raw: bytes, source: str, *, strict: bool = False) -> list[dict]:
    """수집 시 strict를 켜 정상 빈 피드와 해석 실패를 구별한다."""
    text = to_text(raw)
    try:
        root = ET.fromstring(text or "")
    except ET.ParseError:
        if strict:
            raise
        return []
    kind = strip_ns(root.tag)
    if strict and not (kind == "feed" or (kind in ("rss", "RDF") and _first(root, {"channel"}) is not None)):
        raise ValueError("피드 형식 오류")

    entries: list[dict] = []
    nodes = [n for n in root.iter() if strip_ns(n.tag) in ("item", "entry")]
    for node in nodes:
        title_el = _first(node, {"title"})
        title = clean_text(title_el.text if title_el is not None else "", 200)
        if not title:
            continue

        link = ""
        for child in node:
            if strip_ns(child.tag) != "link":
                continue
            if child.get("href"):
                rel = child.get("rel", "alternate")
                if rel == "alternate" or not link:
                    link = child.get("href", "")
            elif child.text:
                link = child.text.strip()
        if not link:
            guid = _first(node, {"guid", "id"})
            if guid is not None and guid.text and guid.text.startswith("http"):
                link = guid.text.strip()
        if not link:
            continue

        summary_el = _first(node, {"description", "summary", "content"})
        summary = clean_text(summary_el.text if summary_el is not None else "")

        date_el = _first(node, {"pubDate", "published", "updated", "date"})
        published = parse_date(date_el.text if date_el is not None else None)

        entries.append(
            {
                "title": title,
                "link": link,
                "summary": summary,
                "source": source,
                "published": published.isoformat() if published else None,
                "published_dt": published,
            }
        )
    if strict and nodes and not entries:
        raise ValueError("읽을 수 있는 기사 없음")
    return entries


# Titles that are attachments or navigation, not articles.
BOARD_NOISE = ("첨부", "다운로드", "미리보기", "바로가기", "이전", "다음", "목록", "hwp", "pdf")
BOARD_LINK_RE = re.compile(
    r"<a\s[^>]*?href=[\"']([^\"']*?nttId=(\d+)[^\"']*)[\"'][^>]*>(.*?)</a>", re.S | re.I
)
BOARD_DATE_RE = re.compile(r"(20\d{2})[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{1,2})")


def parse_board(raw: bytes, base_url: str, source: str) -> list[dict]:
    """Parse a standard Korean government bulletin board (eGovFrame style).

    Looks for article links carrying an nttId and a nearby YYYY-MM-DD date.
    Returns [] when the layout does not match, so the run continues.
    """
    text = to_text(raw)
    if not text:
        return []

    found: dict[str, dict] = {}
    for m in BOARD_LINK_RE.finditer(text):
        href, ntt_id, inner = m.group(1), m.group(2), m.group(3)
        title = clean_text(inner, 200)
        # Drop "new post" badges that render as a leading token (N, NEW, 새글).
        title = re.sub(r"^(?:N|NEW|새글|신규)\s+", "", title, flags=re.I)
        if len(title) < 4 or any(n in title.lower() for n in BOARD_NOISE):
            continue
        if href.lower().startswith("javascript"):
            continue
        link = urljoin(base_url, html.unescape(href))

        # Date usually follows the title cell; fall back to the text before it.
        after = text[m.end(): m.end() + 800]
        before = text[max(0, m.start() - 400): m.start()]
        dm = BOARD_DATE_RE.search(after) or BOARD_DATE_RE.search(before)
        published = None
        if dm:
            try:
                published = datetime(int(dm[1]), int(dm[2]), int(dm[3]), 23, 59, tzinfo=KST)
            except ValueError:
                published = None

        # Keep the longest title per article id (title link beats icon links).
        prev = found.get(ntt_id)
        if prev is None or len(title) > len(prev["title"]):
            found[ntt_id] = {
                "title": title,
                "link": link,
                "summary": "",
                "source": source,
                "published": published.isoformat() if published else None,
                "published_dt": published,
            }

    return list(found.values())


def normalize_title(title: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", title.lower())[:60]


def extract_cves(*texts: str) -> list[str]:
    found: list[str] = []
    for text in texts:
        for cve in re.findall(r"CVE-\d{4}-\d{4,7}", text or "", re.IGNORECASE):
            cve = cve.upper()
            if cve not in found:
                found.append(cve)
    return found[:6]


# RSS 요약문(summary)은 주제 필터·주요 표시·CVE 추출 같은 내부 판별에만 쓴다.
# 기사 본문 발췌라 게시용 JSON·HTML에는 싣지 않는다. 내부 전용 필드를 늘리면 여기에 추가.
INTERNAL_FIELDS = ("summary",)


def strip_internal(data: dict) -> dict:
    """게시 직전에 내부 판별용 필드를 기사 항목에서 제거한다 (제자리 수정 후 반환)."""
    for category in data.get("categories", []):
        for item in category.get("items", []):
            for field in INTERNAL_FIELDS:
                item.pop(field, None)
    return data


def read_source(feed: dict, cutoff: datetime) -> tuple[list[dict], dict]:
    """주소 하나의 수집·해석 결과와 분야별 분류 전 후보를 돌려준다."""
    url = feed["url"]
    report = {
        "id": hashlib.sha256(url.encode()).hexdigest()[:16],
        "name": feed["name"], "status": "network", "http_status": None,
        "parsed": 0, "recent": 0, "included": 0, "attempts": 0,
    }
    raw = fetch(url, report=report)
    if raw is None:
        return [], report
    try:
        if feed.get("type") == "board":
            entries = parse_board(raw, url, feed["name"])
            if not entries:
                raise ValueError("게시판 형식 오류")
        else:
            entries = parse_feed(raw, feed["name"], strict=True)
    except (ET.ParseError, ValueError, LookupError):
        report["status"] = "parse"
        return [], report

    recent = [e for e in entries if e["published_dt"] is None or e["published_dt"] >= cutoff]
    report.update(parsed=len(entries), recent=len(recent), status="ok" if recent else "empty")
    return recent, report


def collect(config: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    site = config["site"]
    cutoff = now - timedelta(hours=int(site.get("lookback_hours", 30)))
    limit = int(site.get("max_items_per_category", 12))
    keywords = [k.lower() for k in config.get("highlight_keywords", [])]

    result = {"generated_at": now.isoformat(), "date": now.strftime("%Y-%m-%d"), "categories": []}
    seen: set[str] = set()
    sources: dict[str, tuple[list[dict], dict]] = {}

    for category in config["categories"]:
        items: list[dict] = []
        # Optional per-category topic filter: an item must match at least one.
        required = [k.lower() for k in category.get("require_keywords", [])]
        for feed in category["feeds"]:
            print(f"  · {category['name']} / {feed['name']}")
            url = feed["url"]
            if url not in sources:
                sources[url] = read_source(feed, cutoff)
            entries, report = sources[url]
            # A source that is on-topic by definition (e.g. the regulator's own
            # press releases) can skip the category keyword filter.
            feed_required = [] if feed.get("bypass_filter") else required
            for original in entries:
                key = normalize_title(original["title"])
                if not key or key in seen:
                    continue
                # 같은 원문을 다른 분야에서도 필터링할 수 있게 캐시의 날짜·요약은 유지한다.
                entry = original.copy()
                entry["source"] = feed["name"]
                dt = entry.pop("published_dt", None)
                if dt is None:
                    entry["published"] = now.isoformat()
                    dt = now
                blob = f"{entry['title']} {entry['summary']}".lower()
                # Rejected items are not marked as seen, so a later category
                # can still pick them up.
                if feed_required and not any(k in blob for k in feed_required):
                    continue
                seen.add(key)
                entry["highlight"] = any(k in blob for k in keywords)
                entry["cves"] = extract_cves(entry["title"], entry["summary"])
                entry["sort_key"] = dt.isoformat()
                entry["_report"] = report
                items.append(entry)

        items.sort(key=lambda e: (not e["highlight"], e["sort_key"]), reverse=False)
        items.sort(key=lambda e: e["sort_key"], reverse=True)
        items.sort(key=lambda e: not e["highlight"])
        items = items[:limit]
        for item in items:
            item.pop("sort_key", None)
            item.pop("_report")["included"] += 1

        result["categories"].append(
            {"id": category["id"], "name": category["name"], "emoji": category.get("emoji", "•"), "items": items}
        )
        print(f"    -> {len(items)}건")

    result["total"] = sum(len(c["items"]) for c in result["categories"])
    result["sources"] = [report for _, report in sources.values()]
    for report in result["sources"]:
        print(f"  · {report['name']} {report['status']} / 최근 {report['recent']}건 / 수록 {report['included']}건")
    return strip_internal(result)


if __name__ == "__main__":
    with open("feeds.json", encoding="utf-8") as fp:
        cfg = json.load(fp)
    print(json.dumps(collect(cfg), ensure_ascii=False, indent=2)[:2000])

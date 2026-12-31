"""Compare official sources without importing or writing the daily publication pipeline."""
import argparse
import hashlib
import json
import re
import ssl
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

KST = timezone(timedelta(hours=9))
HOSTS = {"www.ncsc.go.kr", "kisa.or.kr", "www.kisa.or.kr", "isms-p.or.kr", "www.law.go.kr", "law.go.kr",
         "www.isms-p.or.kr", "pipc.go.kr", "www.pipc.go.kr"}
CONFIG = Path(__file__).with_name("sources.json")
N2SF = re.compile(r"N\s*[²2]\s*SF|국가\s*망\s*보안\s*체계", re.I)
CSAP = re.compile(r"CSAP|클라우드", re.I)
DAY = timedelta(days=1)


def host(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS or "\\" in url:
        raise ValueError("unexpected origin")
    return parsed.netloc.removeprefix("www.")


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if host(req.full_url) != host(newurl):
            raise ValueError("unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, pdf=False):
    host(url)
    limit = (32 if pdf else 3) * 1024 * 1024
    req = Request(url, headers={"User-Agent": "SecNews/1.0 (+https://danny-secnews.github.io/)"})
    with build_opener(OfficialRedirect()).open(req, timeout=25 if host(url) == "ncsc.go.kr" else 15) as response:
        data = response.read(limit + 1)
        if response.status != 200 or not data or len(data) > limit:
            raise ValueError("invalid response")
        if response.headers.get("Content-Length") and int(response.headers["Content-Length"]) != len(data):
            raise ValueError("truncated response")
        return data


def clean(value):
    # Only normalized, short, plain titles enter the public state.
    text = re.sub(r"[^가-힣A-Za-z0-9² ·.,()\[\]/+&:~'_-]", " ", value)
    text = " ".join(text.split())[:150].strip()
    return re.sub(r"(?: (?:NEW|N|새글))+$", "", text)


class Board(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.text, self.attachments, self.links = [], [], [], []
        self.row = self.cell = self.anchor = None
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip = True
        elif tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []
        elif tag == "a":
            self.anchor = (dict(attrs).get("href") or "", [])

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.cell is not None:
                self.cell.append(data)
            if self.anchor:
                self.anchor[1].append(data)

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip = False
        elif tag == "td" and self.cell is not None and self.row is not None:
            self.row.append(clean(" ".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.cell = self.row = None
        elif tag == "a" and self.anchor:
            href, label = self.anchor
            title = clean(" ".join(label))
            self.links.append(title)
            if N2SF.search(title) and urlsplit(href).path.lower().endswith(".pdf"):
                self.attachments.append(href)
            self.anchor = None


def board_entries(board, topic):
    titles = set()
    rows = 0
    for cells in board.rows:
        # Ignore volatile view/download counts, badges and pager navigation.
        dates = [x for x in cells if re.fullmatch(r"20\d\d[-./] *\d\d?[-./] *\d\d?\.?", x)]
        if not dates:
            continue
        before = cells[:cells.index(dates[0])]
        candidates = [x for x in before if len(x) >= 4 and not x.isdigit()]
        if not candidates:
            continue
        rows += 1
        title = max(candidates, key=len) if topic == "csap" else candidates[0]
        if topic == "n2sf" and not N2SF.search(title):
            continue
        if topic == "csap" and not CSAP.search(title):
            continue
        titles.add(clean(title[:120] + " " + " ".join(dates)))
    # The ISMS-P resource list can render titles as links without table cells.
    if topic == "csap" and not titles and "게시일" in " ".join(board.text):
        for link in board.links:
            if CSAP.search(link) and len(link) >= 12 and "다운로드" not in link:
                titles.add(link)
        rows = len(titles)
    if not rows or (not titles and topic != "n2sf"):
        raise ValueError("unrecognized board")
    return sorted(titles)[:100]


def rss_entries(raw):
    xml = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("unsupported XML")
    root = ET.fromstring(xml)
    items = root.findall("channel/item")
    if root.tag != "rss" or not items:
        raise ValueError("unrecognized feed")
    titles = set()
    for item in items:
        title = clean(item.findtext("title") or "")
        if not title:
            raise ValueError("missing title")
        if N2SF.search(title) or N2SF.search(item.findtext("description") or ""):
            titles.add(title)
    return sorted(titles)[:100]


def pdf_hash(raw):
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
        raise ValueError("invalid PDF")
    return hashlib.sha256(raw).hexdigest()


def amendment_entries(board, source_id):
    # Compare promulgation + enforcement headers, not signatures or viewer controls.
    text = " ".join(" ".join(board.text).split())
    name = "대통령령" if source_id == "pipa-decree" else "법률"
    headers = re.findall(r"\[시행\s+20[0-9. ]+\]\s*\[" + name + r"\s+제\d+호,[^]]{1,75}\]", text)
    if "개인정보 보호법" not in text or not headers:
        raise ValueError("unrecognized amendment document")
    return sorted({clean(header) for header in headers[:50]})


def guide_entries(board):
    entries = {clean(s) for s in board.text + board.links if N2SF.search(s)
               and re.search(r"가이드라인|해설서|보안통제|\.pdf|\.zip", s, re.I)}
    if not entries:
        raise ValueError("unrecognized guideline")
    return sorted(entries)[:50]


def inspect(source, get):
    mode, url = source["mode"], source["url"]
    raw = get(url, mode == "pdf")
    if mode == "pdf":
        return pdf_hash(raw), []
    entries = []
    if mode == "rss":
        entries = rss_entries(raw)
        body = "\n".join(entries)
    else:
        board = Board()
        board.feed(raw.decode("utf-8-sig"))
        board.close()
        if mode in ("board", "guide", "amendment"):
            if mode == "amendment":
                entries = amendment_entries(board, source["id"])
            elif mode == "guide":
                entries = guide_entries(board)
            else:
                entries = board_entries(board, source["topic"])
            body = "\n".join(entries)
        else:
            text = " ".join(" ".join(board.text).split())
            start = text.find("자료명")
            end = text.find("이전글", start)
            body = text[start:end]
            if start < 0 or end < 0 or not N2SF.search(body) or ".pdf" not in body.lower():
                raise ValueError("unrecognized casebook")
            # Hash a direct same-origin PDF if present. Never execute JS download links.
            if board.attachments:
                pdf = urljoin(url, board.attachments[0])
                if host(pdf) != host(url):
                    raise ValueError("external file")
                body += pdf_hash(get(pdf, True))
    return hashlib.sha256(body.encode()).hexdigest(), entries


def weekly(history, today):
    end = today - (today.weekday() + 1) * DAY
    start = end - 6 * DAY
    rows = [d for d in history if str(start) <= d["date"] <= str(end)]
    complete = len(rows) == 7 and all(d["complete"] for d in rows)
    return dict(start=str(start), end=str(end), days=len(rows), complete=complete,
                unconfirmed=sorted({s for d in rows for s in d["unconfirmed"]}),
                changes=sorted({s for d in rows for s in d["changes"]}))


def previous(state, config, now):
    if state is None or state == dict(version=1, checked_at=None, sources=[], history=[], weekly=None):
        return {}, []
    if state["version"] != 1 or datetime.fromisoformat(state["checked_at"]) > now:
        raise ValueError("invalid prior version or clock")
    old = {s["id"]: s for s in state["sources"]}
    allowed = {s["id"]: s["url"] for s in config}
    if len(old) != len(state["sources"]):
        raise ValueError("duplicate ID")
    if {k: s["url"] for k, s in old.items()} != allowed:
        return {}, []  # Scope changed. A prior complete week is not comparable.
    for s in old.values():
        for key in ("digest", "previous_digest"):
            if s[key] is not None and not re.fullmatch("[a-f0-9]{64}", s[key]):
                raise ValueError("invalid digest")
        for key in ("last_change", "last_success"):
            if s[key] is not None and datetime.fromisoformat(s[key]) > now:
                raise ValueError("invalid timestamp")
        for key in ("entries", "added", "removed"):
            if not isinstance(s[key], list) or len(s[key]) > 100 or any(clean(t) != t for t in s[key]):
                raise ValueError("invalid list")
    history = []
    for day in state["history"]:
        stamp = date.fromisoformat(day["date"])
        if stamp > now.date() or (history and str(stamp) <= history[-1]["date"]):
            raise ValueError("invalid history order")
        missing = set(day.get("unconfirmed", [] if day["complete"] else old))
        if (not isinstance(day["complete"], bool) or not set(day["changes"]) <= set(old)
                or not missing <= set(old) or bool(missing) == day["complete"]):
            raise ValueError("invalid history")
        if now.date() - stamp < 35 * DAY:
            history.append(dict(date=str(stamp), complete=day["complete"], unconfirmed=sorted(missing),
                                changes=sorted(set(day["changes"]))))
    return old, history


def collect(config, state, now, get=fetch):
    now = now.astimezone(KST).replace(microsecond=0)
    stamp = now.isoformat()
    old, history = previous(state, config, now)
    sources = []
    for source in config:
        host(source["url"])
        if source["mode"] not in {"pdf", "board", "rss", "casebook", "amendment", "guide"}:
            raise ValueError("invalid mode")
        last = old.get(source["id"], {})
        row = {k: source[k] for k in ("id", "topic", "label", "url")}
        for key in ("last_change", "last_success", "digest", "previous_digest"):
            row[key] = last.get(key)
        for key in ("entries", "added", "removed"):
            row[key] = last.get(key, [])
        try:
            digest, entries = inspect(source, get)
        except HTTPError as err:
            row.update(status="error", reason=f"http-{err.code}")
        except (OSError, HTTPException) as err:
            cause = err.reason if isinstance(err, URLError) else err
            reason = "timeout" if isinstance(cause, TimeoutError) else "network"
            row.update(status="error", reason="tls" if isinstance(cause, ssl.SSLError) else reason)
        except (ValueError, ET.ParseError):
            row.update(status="error", reason="format")
        else:
            status = "baseline" if not row["digest"] else "unchanged"
            if row["digest"] and row["digest"] != digest:
                status = "changed"
                row.update(last_change=stamp, previous_digest=row["digest"],
                           added=sorted(set(entries) - set(row["entries"]))[:3],
                           removed=sorted(set(row["entries"]) - set(entries))[:3])
            row.update(status=status, last_success=stamp, digest=digest, entries=entries, reason=None)
        sources.append(row)
    if not sources or len(sources) != len({s["id"] for s in sources}):
        raise ValueError("empty or duplicate sources")
    changes = {s["id"] for s in sources if s["status"] == "changed"}
    missing = {s["id"] for s in sources if s["status"] in ("error", "baseline")}
    if history and history[-1]["date"] == str(now.date()):
        earlier = history.pop()
        changes.update(earlier["changes"])
        missing.update(earlier["unconfirmed"])
    history.append(dict(date=str(now.date()), complete=not missing, changes=sorted(changes),
                        unconfirmed=sorted(missing)))
    return dict(version=1, checked_at=stamp, sources=sources, history=history,
                weekly=weekly(history, now.date()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    state = json.loads(args.previous.read_text(encoding="utf-8")) if args.previous.exists() else None
    result = collect(config, state, datetime.now(KST))
    previous(result, config, datetime.now(KST))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(args.output)
    failed = sum(row["status"] == "error" for row in result["sources"])
    summary = result["weekly"]
    print(f"확인 실패 {failed}곳 · 지난주 {summary['days']}일 기록 · "
          f"비교 {'완료' if summary['complete'] else '불완전'} · 변경 후보 {len(summary['changes'])}곳")


if __name__ == "__main__":
    main()

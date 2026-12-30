"""공식 자료 대조가 끝난 조치와 사건 이력을 구성한다. 네트워크 접속 없음."""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CONTENT = ROOT / "content" / "desk.json"
OUTPUT = DOCS / "data" / "desk.json"
PRODUCT = "www.boho.or.kr"
POLICY = "pipc.go.kr"
SITE = "danny-secnews.github.io"
SOURCES = {PRODUCT, POLICY, "www.pipc.go.kr", SITE, "www.boannews.com", "www.dailysecu.com"}
TYPES = {"original", "update", "correction", "withdrawal"}
ACTION_FIELDS = ("id", "title", "target", "impact", "action", "evidence", "deadline",
                 "report", "reviewed", "expires", "priority")


def load(path):
    return json.loads(path.read_bytes())


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and not any(ord(c) < 32 for c in value)


def slug(value):
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", value)


def parse_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("날짜는 YYYY-MM-DD로 입력하세요.")
    return date.fromisoformat(value)


def official(url):
    """검색 화면의 부가 매개변수와 무관하게 동일한 기관·게시판·글 번호를 식별한다."""
    u = urlsplit(url)
    query = parse_qs(u.query)
    number = query.get("nttId", [])
    if u.scheme != "https" or len(number) != 1 or not re.fullmatch(r"[0-9]+", number[0]):
        return None
    if u.netloc == PRODUCT and u.path == "/kr/bbs/view.do" and query.get("bbsId") == ["B0000133"]:
        return "KISA 보호나라", number[0]
    if u.netloc in {POLICY, "www.pipc.go.kr"} and u.path == "/np/cop/bbs/selectBoardArticle.do" \
            and query.get("bbsId") == ["BS074"]:
        return "개인정보보호위원회", number[0]
    return None


def identity(topic, url):
    return topic, official(url) or url


def case_index(events):
    """서로 다른 제품의 분석 글은 원문 링크가 같을 수 있어 주제도 함께 구분한다."""
    index = {}
    for entry in events:
        key = identity(entry["topic"], entry["link"])
        if index.setdefault(key, entry["case_id"]) != entry["case_id"]:
            raise ValueError("한 주제에서 같은 글이 여러 사건에 연결됐습니다.")
    return index


def unique(rows):
    if any(not slug(row.get("id")) for row in rows) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("식별자가 누락되었거나 중복되었습니다.")


def public_events(entries, topics, reports, today):
    events = []
    cases = {}
    for row in entries:
        if row.get("state") != "verified":
            continue
        if not all(valid_text(row.get(k)) for k in ("title", "note", "link")):
            raise ValueError("확인한 사건에 제목·근거·요약이 필요합니다.")
        if not slug(row.get("case_id")) or row.get("topic") not in topics or row.get("type") not in TYPES:
            raise ValueError("사건의 묶음 또는 주제를 확인하세요.")
        u = urlsplit(row["link"])
        if u.scheme != "https" or u.netloc not in SOURCES or "\\" in row["link"] \
                or (u.netloc == SITE and u.path.lstrip("/") not in reports):
            raise ValueError("사건 링크의 출처를 확인하세요.")
        posted, checked = parse_day(row["date"]), parse_day(row["reviewed"])
        if posted > checked:
            raise ValueError("게시일보다 이른 확인일입니다.")
        if checked > today:
            continue
        key = row["case_id"]
        if row["type"] == "original":
            if key in cases:
                raise ValueError("사건마다 최초 공지는 한 건입니다.")
            cases[key] = row
        events.append({k: row[k] for k in ("id", "case_id", "topic", "type", "date", "title",
                                            "link", "note", "reviewed")})
    for row in events:
        start = cases.get(row["case_id"])
        if not start or start["topic"] != row["topic"] or start["date"] > row["date"]:
            raise ValueError("사건별 최초 공지와 후속 기록의 주제·날짜를 확인하세요.")
    case_index(events)
    return sorted(events, key=lambda e: e["date"])


def action_card(raw, events, reports, today):
    if raw.get("state") != "verified":
        return None, "pending"
    notice = events.get(raw.get("notice"))
    report = reports.get(raw.get("report"))
    if not notice or notice["type"] != "original" or not report:
        return None, "pending"
    report_url = f"https://{SITE}/{report['url']}"
    if not any(e["case_id"] == notice["case_id"] and e["link"] == report_url
               and e["type"] == "update" for e in events.values()):
        return None, "pending"
    authority = official(notice["link"])
    if not authority or not all(valid_text(raw.get(k)) for k in ACTION_FIELDS if k != "priority"):
        return None, "pending"
    if type(raw.get("priority")) is not int or raw["priority"] < 1:
        return None, "pending"
    try:
        reviewed, expires = parse_day(raw["reviewed"]), parse_day(raw["expires"])
    except ValueError:
        return None, "pending"
    if not max(parse_day(notice["reviewed"]), parse_day(report["date"])) <= reviewed <= today:
        return None, "pending"
    if expires < reviewed:
        return None, "pending"
    if expires < today:
        return None, "expired"
    changes = [e for e in events.values() if e["case_id"] == notice["case_id"]
               and e["type"] in {"correction", "withdrawal"}]
    if any(e["type"] == "withdrawal" for e in changes):
        return None, "withdrawn"
    if changes and (raw.get("revision") != changes[-1]["id"] or parse_day(changes[-1]["reviewed"]) > reviewed):
        return None, "pending"
    card = {k: raw[k] for k in ACTION_FIELDS}
    card.update(topic=notice["topic"], case_id=notice["case_id"], source=notice["link"],
                source_label=authority[0], published=notice["date"], review_method="공식 원문과 분석 자료 대조")
    return card, "verified"


def audit_reports(notes, reports):
    by_url = {a["report"]: a for a in notes}
    if len(by_url) != len(notes):
        raise ValueError("분석 자료를 중복 분류했습니다.")
    audits = []
    for url, row in reports.items():
        audit = by_url.get(url, {"missing": ["공통 항목 대조"], "note": "새 분석 자료입니다. 검토 대기 중입니다."})
        missing = audit["missing"]
        if not isinstance(missing, list) or not all(valid_text(v) for v in missing) or not valid_text(audit["note"]):
            raise ValueError("분석 자료의 검토 기록을 확인하세요.")
        audits.append({"report": url, "title": row["title"], "published": row["date"],
                       "missing": missing, "note": audit["note"]})
    return audits


def build(data, manifest, today):
    if data.get("version") != 1:
        raise ValueError("지원하지 않는 편집 자료 형식입니다.")
    for group in ("topics", "events", "actions"):
        unique(data[group])
    reports = {d["url"]: d for d in manifest["items"] if d["cat"] in ("kisa-cert", "law")}
    topics = {}
    for row in data["topics"]:
        if (row["kind"] not in {"product", "policy"} or not valid_text(row["title"])
                or not isinstance(row["keywords"], list) or not row["keywords"]
                or not all(valid_text(word) for word in row["keywords"])):
            raise ValueError("주제의 유형, 표시명, 검색어를 확인하세요.")
        topics[row["id"]] = {k: row[k] for k in ("id", "kind", "title", "keywords")}
    events = public_events(data["events"], topics, reports, today)
    links = {e["id"]: e for e in events}
    audits = audit_reports(data["audits"], reports)
    eligible = {a["report"]: reports[a["report"]] for a in audits if not a["missing"]}
    counts = {"pending": 0, "expired": 0, "withdrawn": 0}
    cards = []
    for raw in data["actions"]:
        card, state = action_card(raw, links, eligible, today)
        if card:
            cards.append(card)
        else:
            counts[state] += 1
    cards.sort(key=lambda card: (card["priority"], card["id"]))
    if len({c["case_id"] for c in cards}) != len(cards):
        raise ValueError("같은 사건의 권고가 중복됩니다. 이전 권고를 제외하세요.")
    active = {event["topic"] for event in events}
    return {"version": 1, "topics": [topic for key, topic in topics.items() if key in active],
            "actions": cards, "events": events,
            "audits": audits, **{key + "_count": n for key, n in counts.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--date", type=parse_day, help="검증할 한국 기준일. 기본은 발행 목록의 최신 날짜")
    args = parser.parse_args()
    manifest = load(DOCS / "data" / "manifest.json")
    today = args.date or parse_day(manifest["latest"])
    out = build(load(CONTENT), manifest, today)
    body = json.dumps(out, ensure_ascii=False, indent=1) + "\n"
    if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != body:
        if args.check:
            raise SystemExit("docs/data/desk.json 갱신 필요")
        OUTPUT.write_text(body, encoding="utf-8")
    print(f"조치 {len(out['actions'])}건 · 대기 {out['pending_count']}건 · 만료 {out['expired_count']}건"
          f" · 철회 {out['withdrawn_count']}건 · 분석 {len(out['audits'])}건 · 기준일 {today}")


if __name__ == "__main__":
    main()

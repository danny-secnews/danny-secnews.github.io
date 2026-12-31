"""기존 주소를 보존한 채 주제 페이지, 분야별 구독 피드, 변경 이력을 생성한다."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlsplit
from desk import official
from news_identity import key as story_key

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BASE = json.loads((ROOT / "feeds.json").read_bytes())["site"]["base_url"].rstrip("/") + "/"
E = html.escape
CHANGES = {"original": "최초 공지", "update": "보강", "correction": "정정", "withdrawal": "철회"}
SECTIONS = {"kisa": "보안공지", "privacy": "개인정보", "domestic": "국내 보안", "global": "해외 보안"}


def external(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("잘못된 원문 주소")
    return E(url)


def feed_xml(name: str, entries: list[dict]) -> str:
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    for key, value in (("title", "SecNews · " + name), ("link", BASE + "topics/"),
                       ("description", name + " 관련 새 소식과 변경 이력"), ("language", "ko")):
        ET.SubElement(channel, key).text = value
    seen = set()
    for entry in sorted(entries, key=lambda e: e["date"], reverse=True):
        guid = entry["guid"]
        if guid in seen:
            continue
        seen.add(guid)
        external(entry["link"])
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = entry["title"]
        ET.SubElement(item, "link").text = entry["link"]
        ET.SubElement(item, "guid", isPermaLink="false").text = guid
        ET.SubElement(item, "category").text = entry["category"]
        ET.SubElement(item, "description").text = entry["date"] + " · " + entry["description"]
        if entry.get("stamp"):
            ET.SubElement(item, "pubDate").text = format_datetime(datetime.fromisoformat(entry["stamp"]))
        if len(seen) >= 50:
            break
    ET.indent(root)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def change_entry(event: dict) -> dict:
    label = CHANGES[event["type"]]
    return {"guid": "secnews:change:" + event["id"], "date": event["date"],
            "category": label, "title": "[" + label + "] " + event["title"],
            "link": event["link"], "description": event["note"]}


def channels(desk: dict, issues: list[dict]) -> dict[str, str]:
    rows = defaultdict(list)
    labels = dict(SECTIONS, changes="주제별 변경 이력")
    event_urls = {(e["topic"], official(e["link"]) or e["link"]) for e in desk["events"]}
    for topic in desk["topics"]:
        labels[topic["id"]] = topic["title"]
    for event in desk["events"]:
        entry = change_entry(event)
        rows[event["topic"]].append(entry)
        rows["changes"].append(entry)
        if event["type"] in {"correction", "withdrawal"}:
            topic = next(t for t in desk["topics"] if t["id"] == event["topic"])
            for name in ("kisa", "domestic", "global") if topic["kind"] == "product" else ("privacy",):
                rows[name].append(entry)
    # 원문이 다른 날 다시 수집되어도 식별자와 최초 수록일을 유지한다.
    seen = set()
    for issue in sorted(issues, key=lambda i: i["date"]):
        for cat in issue["categories"]:
            if cat["id"] not in SECTIONS:
                continue
            for article in cat["items"]:
                url = article["link"]
                identity = official(url) or url
                key = story_key(url)
                if not key:
                    continue
                # 기존 구독 식별자는 유지한다. 발행 시 확인한 변경분만 새 소식으로 전한다.
                updated = article.get("state") == "updated"
                if key in seen and not updated:
                    continue
                seen.add(key)
                version = str(identity) if not updated else f"{key}#{issue['date']}"
                digest = hashlib.sha256(version.encode()).hexdigest()
                entry = {"guid": "secnews:article:" + digest, "date": issue["date"],
                         "stamp": issue["generated_at"], "category": SECTIONS[cat["id"]],
                         "title": ("[수집 정보 변경] " if updated else "") + article["title"],
                         "link": url, "description": article["source"]}
                rows[cat["id"]].append(entry)
                for topic in desk["topics"]:
                    if (topic["id"], identity) in event_urls:
                        continue
                    if any(term.casefold() in article["title"].casefold() for term in topic["keywords"]):
                        rows[topic["id"]].append(entry)
    return {key: feed_xml(label, rows[key]) for key, label in labels.items()}


def layout(title: str, body: str, topic_id: str = "") -> str:
    project = "../../" if topic_id else "../"
    feed = topic_id or "changes"
    return f"""<!doctype html>
<html lang="ko" data-root="{project}" data-topic="{E(topic_id)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{E(title)} | SecNews</title>
<meta name="description" content="SecNews {E(title)} 관련 원문, 담당자별 확인 사항, 정정 내역과 RSS 구독">
<link rel="icon" href="{project}assets/mark.svg">
<link rel="alternate" type="application/rss+xml" title="{E(title)}" href="{project}feeds/{feed}.xml">
<link rel="stylesheet" href="{project}assets/home.css">
<link rel="stylesheet" href="{project}assets/hub.css?v=1">
<script>try{{document.documentElement.dataset.theme=localStorage.getItem("secnews:theme")||(matchMedia("(prefers-color-scheme:dark)").matches?"dark":"light")}}catch{{}}</script>
<script src="{project}assets/site-nav.js" data-site-nav defer></script>
<script src="{project}assets/search-engine.js?v=1" defer></script>
<script src="{project}assets/hub.js?v=2" defer></script>
</head>
<body><main class="container hub">
<div class="breadcrumb"><a href="{project}">홈</a> <span>/</span> <a href="{project}topics/">주제별 보기</a></div>
{body}
</main><footer class="container"><a href="{project}">SecNews 홈</a><a href="{project}topics/#subscriptions">분야별 RSS 구독</a></footer>
<div id="toast" role="status"></div></body></html>
"""


def subscription(key: str, label: str, prefix: str) -> str:
    url = f"{prefix}feeds/{key}.xml"
    return (f'<div class="subscription"><a href="{url}"><span>RSS</span>{E(label)}</a>'
            f'<button data-copy-url="{url}" aria-label="{E(label)} RSS 주소 복사">주소 복사</button></div>')


def timeline(events: list[dict]) -> str:
    return "".join(
        f'<li><time datetime="{E(row["date"])}">{E(row["date"].replace("-", "."))}</time>'
        f'<div><span class="badge {row["type"]}">{CHANGES[row["type"]]}</span>'
        f'<a href="{external(row["link"])}" rel="noopener noreferrer" target="_blank">{E(row["title"])} ↗</a>'
        f'<p>{E(row["note"])}</p></div></li>'
        for row in sorted(events, key=lambda r: r["date"], reverse=True)
    )


def pages(desk: dict) -> dict[str, str]:
    topics, events = desk["topics"], desk["events"]
    cards = []
    output = {}
    for topic in topics:
        key = topic["id"]
        if not re.fullmatch("[a-z0-9-]+", key) or key in {*SECTIONS, "changes"}:
            raise ValueError("주제 주소 충돌")
        part = sorted([e for e in events if e["topic"] == key], key=lambda e: e["date"], reverse=True)
        last = part[0]
        title = E(topic["title"])
        kind = "제품 보안" if topic["kind"] == "product" else "개인정보"
        cards.append(f"""<article class="panel topic-card">
<div class="row"><small>{kind}</small><button class="star" data-follow="{key}" hidden>관심 등록</button></div>
<a href="{key}/"><h2>{title}</h2><p>{E(last["title"])}</p><div class="row"><time>{E(last["date"])}</time><b>자세히 보기 →</b></div></a>
</article>""")
        groups = defaultdict(list)
        for row in part:
            groups[row.get("case_id", row["id"])].append(row)
        blocks = "".join(f'<ol class="event-list">{timeline(case)}</ol>' for case in groups.values())
        output[key + "/index.html"] = layout(topic["title"], f"""
<div class="hub-head"><div><p class="eyebrow">{kind} · 최근 변경 {E(last["date"])}</p>
<h1>{title}</h1></div><button class="star" data-follow="{key}" hidden>관심 등록</button></div>
<div class="hub-grid">
<div class="main-stack">
<section id="action-detail" class="panel" hidden></section>
<section class="panel"><h2>공지와 변경 이력</h2>{blocks}</section>
</div>
<aside><section class="panel"><h2>주제 구독</h2>{subscription(key, topic["title"], "../../")}</section>
<section class="panel"><h2>관련 뉴스와 분석</h2><div id="topic-news" aria-live="polite"><p>아래 링크에서 다른 주제와 원문을 볼 수 있습니다.</p></div>
<a class="hub-more" href="../">다른 주제 보기 →</a></section></aside></div>""", key)
    feeds = {"all": "전체 브리핑", **SECTIONS, "changes": "변경 이력", **{t["id"]: t["title"] for t in topics}}
    feed_rows = "".join(subscription(key, label, "../") for key, label in feeds.items()).replace("../feeds/all.xml", "../rss.xml")
    output["index.html"] = layout("주제별 보기", f"""
<div class="hub-head"><div><h1>주제별 보기</h1><p>제품과 정책별로 공식 공지, 확인할 조치와 변경 이력을 모았습니다.</p></div>
<a href="#subscriptions" class="star">분야별 RSS 구독</a></div>
<div class="topic-cards">{"".join(cards)}</div>
<section class="panel" id="interests"><h2>내 관심 소식</h2><p>관심 제품이나 키워드를 저장하면 관련 기사와 변경 내역을 여기에서 볼 수 있습니다. 설정은 이 브라우저에만 저장됩니다.</p>
<div id="favorites"></div></section>
<div class="hub-grid"><section class="panel"><h2>최근 변경 이력</h2>
<ol class="event-list">{timeline(sorted(events, key=lambda r: r["date"], reverse=True)[:15])}</ol></section>
<section class="panel" id="subscriptions"><h2>RSS 구독</h2><p>주소를 복사해 사용 중인 RSS 리더에 추가하세요. 분야별 피드는 시범 운영 중입니다.</p>{feed_rows}</section></div>
""")
    return output


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    data = DOCS / "data"
    desk = json.loads((data / "desk.json").read_bytes())
    archive = json.loads((data / "archive.json").read_bytes())
    issues = [json.loads((data / (d["date"] + ".json")).read_bytes()) for d in archive]
    targets = {DOCS / "topics" / path: text for path, text in pages(desk).items()}
    for name, xml in channels(desk, issues).items():
        ET.fromstring(xml)
        targets[DOCS / "feeds" / (name + ".xml")] = xml
    for path, text in targets.items():
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        if args.check:
            raise SystemExit(f"다시 생성 필요 {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print("주제 페이지 및 구독 피드 확인", len(targets))


if __name__ == "__main__":
    main()

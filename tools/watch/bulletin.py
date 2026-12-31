"""Validate editorial data and render an independent, reproducible RSS feed."""
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

SITE = Path(__file__).resolve().parents[2] / "docs/n2sf"
BASE = "https://danny-secnews.github.io/n2sf/"
KST = timezone(timedelta(hours=9))


def render(catalog):
    reviewed = date.fromisoformat(catalog["reviewed"])
    refs = catalog["references"]
    for title, url in refs.values():
        if not title or urlsplit(url).scheme != "https" or urlsplit(url).netloc not in {
                "www.kisa.or.kr", "www.ncsc.go.kr", "www.isms-p.or.kr", "pipc.go.kr", "www.law.go.kr"}:
            raise ValueError("Check official source")
    for key in ("common", "cloud", "privacy", "models"):
        for row in catalog[key]:
            if len(row) != 5 or any(not s.strip() for s in row):
                raise ValueError("Incomplete question")
            if key != "models" and row[3] not in refs:
                raise ValueError("Unknown reference")
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "SecNews Compliance Watch"
    ET.SubElement(channel, "link").text = BASE
    ET.SubElement(channel, "description").text = "N2SF · CSAP · 개인정보보호 검토 자료"
    ids = set()
    for row in sorted(catalog["notices"], key=lambda r: r["date"], reverse=True):
        slug = row["id"]
        if slug in ids or not re.fullmatch("[a-z][a-z0-9-]+", slug):
            raise ValueError("Invalid or duplicate ID")
        ids.add(slug)
        day = date.fromisoformat(row["date"])
        if day > reviewed or not row["kind"].strip() or row["topic"] not in {"N2SF", "CSAP", "개인정보보호"}:
            raise ValueError("Check date or category")
        if row["priority"] not in {"우선", "계획", "참고"} or any(
                not row[k].strip() for k in ("title", "change", "action", "evidence")):
            raise ValueError("Incomplete editorial analysis")
        effective = date.fromisoformat(row["effective"]) if row["effective"] else None
        source = refs[row["ref"]][1]
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = f'[{row["topic"]}] {row["title"]}'
        ET.SubElement(item, "guid").text = BASE + "#" + slug
        ET.SubElement(item, "link").text = BASE + "#" + slug
        ET.SubElement(item, "pubDate").text = format_datetime(datetime.combine(day, time(), KST))
        ET.SubElement(item, "description").text = " · ".join([
            row["kind"], f"시행 {effective}" if effective else "별도 시행일 없음",
            row["change"], "실무 제안", row["priority"], row["action"], "증빙", row["evidence"], source])
    ET.indent(rss)
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"


if __name__ == "__main__":
    (SITE / "rss.xml").write_bytes(render(json.loads((SITE / "catalog.json").read_bytes())))

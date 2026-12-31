"""기존 분석 글에 연결한 공식 자료를 주기적으로 대조한다. 편집 원문은 읽기만 한다."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from http.client import HTTPException

import review_law
import review_agency
from review_sources import CVE, KEV, POSTGRES, allow, parse_kev, postgres, reader

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "content/review-state.json"
OVERVIEW = ROOT / "docs/data/reviews.json"
PAGE = ROOT / "docs/reviews/index.html"
KST = timezone(timedelta(hours=9))
ERRORS = (ValueError, OSError, HTTPException, KeyError, TypeError, OverflowError, IndexError)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def analysis_cves(root, path, visible):
    ids = set(CVE.findall(visible.upper()))
    recorded = {}
    match = review_agency.REPORT.fullmatch(path)
    if match:
        source = root / "content/kisa-cert" / (match[1] + ".json")
        if source.is_file():
            issue_data = json.loads(source.read_bytes())
            complete = issue_data.get("checks", {}).get("kev", {}).get("complete") is True
            for item in issue_data["items"]:
                for issue in item.get("vulnerabilities", []):
                    cve = issue.get("cve", {})
                    if cve.get("state") == "value" and CVE.fullmatch(cve["id"]):
                        ids.add(cve["id"])
                        status = issue.get("kev", {}).get("state")
                        if complete and status in ("listed", "not_listed"):
                            recorded[cve["id"]] = status == "listed"
    # 9월 28일 호의 범위 표기를 Adobe APSB26-92와 대조했다. '외 N개'나 임의의 범위는 추측하지 않는다.
    if path.endswith("/kisa_weekly_2026-09-28_public.html") and "CVE-2026-48411~48416" in visible:
        ids.update(f"CVE-2026-{n}" for n in range(48411, 48417))
    return sorted(ids), recorded


def inventory(root=ROOT):
    docs = root / "docs"
    articles = []
    for item in json.loads((docs / "data/manifest.json").read_bytes())["items"]:
        if item["cat"] not in {"kisa-cert", "law"}:
            continue
        path = item["url"]
        if not re.fullmatch(r"(?:kisa-cert|law)/[a-zA-Z0-9_-]+\.html", path):
            raise ValueError("분석 글 경로 확인 필요")
        html = (docs / path).read_text(encoding="utf-8")
        parser = Visible()
        parser.feed(html)
        parser.close()
        ids, recorded = analysis_cves(root, path, " ".join(parser.parts))
        refs = {}
        if ids:
            refs[KEV + "#" + path] = ("kev", "CISA 실제 악용 취약점 목록")
        for kind, module in (("law", review_law), ("agency", review_agency)):
            for label, url in module.sources(path, html).items():
                allow(url)
                refs[url] = (kind, label)
        if POSTGRES in html:
            refs[POSTGRES] = ("postgres", "PostgreSQL 지원 버전표")
        articles.append(dict(path=path, title=item["title"], published=item["date"], ids=ids,
                             recorded=recorded, refs=refs))
    if not articles:
        raise ValueError("분석 글이 없음")
    return articles


def advance(old, new, today):
    """첫 대조를 기준선으로 둔다. 같은 결과를 다시 읽어도 미검토 변경은 지워지지 않는다."""
    if new is None:
        return {**old, "failed": True}
    result = {**new, "checked": str(today)}
    if old.get("digest"):
        before = old.get("before", {k: v for k, v in old.items() if k != "failed"})
        if before["digest"] != new["digest"]:
            result.update(before=before, since=old.get("since", str(today)))
    return result


def kev_entry(ids, catalog):
    listed = {c: catalog[c] for c in ids if c in catalog}
    return {"digest": digest(dump([ids, listed])), "listed": listed, "total": len(ids),
            "summary": f"분석 대상 CVE {len(ids)}개 중 KEV 등재 {len(listed)}개"}


def compare(articles, old, today, fetch):
    if old and (old["version"] != 1 or date.fromisoformat(old["date"]) > today):
        raise ValueError("기존 대조 기록 확인 필요")
    refs = old.get("sources", {})
    now = {"version": 1, "date": str(today), "sources": {}}
    prev = old.get("catalog", {})
    catalog = None
    if any(a["ids"] for a in articles):
        try:
            released, catalog = parse_kev(fetch(KEV), today, prev.get("release", ""), prev.get("count", 0))
            now["catalog"] = {"release": released, "count": len(catalog)}
        except ERRORS:
            now["catalog"] = prev
    for article in articles:
        for key, (kind, label) in article["refs"].items():
            if key in now["sources"]:
                continue
            value = None
            try:
                if kind == "kev":
                    if catalog is not None:
                        value = kev_entry(article["ids"], catalog)
                else:
                    data = fetch(key)
                    if kind == "postgres":
                        text, summary = postgres(data)
                    else:
                        module = {"agency": review_agency, "law": review_law}[kind]
                        text, summary = module.parse(key, data, fetch)
                    if not text or not summary or len(summary) > 180 or not summary.isprintable():
                        raise ValueError("출처 요약 확인 필요")
                    value = {"summary": summary, "digest": digest(text)}
            except ERRORS as error:
                print(f"재확인 필요 · {label} · {type(error).__name__}")
            now["sources"][key] = advance(refs.get(key, {}), value, today)
    if not any(not s.get("failed") for s in now["sources"].values()):
        raise ValueError("공식 자료 전체 확인 실패. 마지막 정상본을 유지합니다.")
    return now


def validate(state, articles):
    today = date.fromisoformat(state["date"])
    if state["version"] != 1 or today > datetime.now(KST).date():
        raise ValueError("점검일 또는 버전 오류")
    refs = {key: kind for a in articles for key, (kind, _) in a["refs"].items()}
    if set(refs) != set(state["sources"]):
        raise ValueError("대조 대상과 생성 기록 불일치")
    for key, row in state["sources"].items():
        if row == {"failed": True}:
            continue
        if "before" in row and not (date.fromisoformat(row["before"]["checked"]) <=
                                    date.fromisoformat(row["since"]) <= date.fromisoformat(row["checked"])):
            raise ValueError("변경 순서 오류")
        for item in [row] + ([row["before"]] if "before" in row else []):
            if (not re.fullmatch(r"[a-f0-9]{64}", item["digest"])
                    or date.fromisoformat(item["checked"]) > today
                    or (item == row and not row.get("failed") and item["checked"] != state["date"])
                    or not 0 < len(item["summary"]) <= 180 or not item["summary"].isprintable()):
                raise ValueError("출처 점검 기록 오류")
            if refs[key] == "kev":
                if not 0 <= len(item["listed"]) <= item["total"]:
                    raise ValueError("KEV 건수 오류")
                for cve, day in item["listed"].items():
                    if not CVE.fullmatch(cve) or date.fromisoformat(day) > date.fromisoformat(item["checked"]):
                        raise ValueError("KEV 번호 또는 등재일 오류")
    for article in articles:
        if article["ids"]:
            item = state["sources"][KEV + "#" + article["path"]]
            if not item.get("failed"):
                expected = kev_entry(article["ids"], item["listed"])
                if not expected.items() <= item.items() or date.fromisoformat(state["catalog"]["release"]) > today:
                    raise ValueError("본문과 KEV 대조 기록 불일치")


def accept(state, receipt):
    matches = [s for key, s in state["sources"].items() if "before" in s and not s.get("failed")
               and receipt == token(key, s)]
    if len(matches) != 1:
        raise ValueError("확인한 출처 및 변경본 식별자가 일치하지 않습니다.")
    for name in ("before", "since"):
        del matches[0][name]


def token(key, row):
    return digest(key + ":" + row["digest"] + ":" + row["since"])[:24]


def report_summary(state, articles):
    lines = ["## 분석 자료의 공식 근거 점검", "", f"한국 날짜 {state['date']} · 분석 {len(articles)}건", ""]
    for a in articles:
        lines.append("### " + a["path"])
        if not a["refs"]:
            lines.append("- 추적할 공식 자료를 등록하세요.")
        changed = 0
        for key, (kind, label) in a["refs"].items():
            row = state["sources"][key]
            link = key.split("#")[0]
            if row.get("failed"):
                lines.append(f"- [{label}]({link}) 재시도 필요 · 마지막 성공 {row.get('checked', '없음')}")
                changed += 1
            elif "before" in row:
                lines.append(f"- [{label}]({link}) {row['since']} 변경 감지 · "
                             f"{row['before']['summary']} → {row['summary']} · 검토 ID " + chr(96) +
                             token(key, row) + chr(96))
                changed += 1
        if a["refs"] and not changed:
            lines.append(f"- {len(a['refs'])}개 항목 대조 완료")
        lines.append("")
    lines.append("변경 내용을 대조한 후 편집 지침에 따라 해당 ID만 처리하세요.")
    return "\n".join(lines) + "\n"


def main():
    from review_page import render
    cli = argparse.ArgumentParser()
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--refresh", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--accept", metavar="REVIEW_ID")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    old = json.loads(STATE.read_bytes()) if STATE.exists() else {}
    articles = inventory()
    if args.refresh:
        state = compare(articles, old, datetime.now(KST).date(), reader())
    else:
        state = old
    validate(state, articles)
    if args.accept:
        accept(state, args.accept)
    overview, page = render(state, articles)
    for path, content in [(STATE, dump(state)), (OVERVIEW, dump(overview)), (PAGE, page)]:
        if args.check:
            if path.read_text(encoding="utf-8") != content:
                raise ValueError(f"갱신 필요 {path.name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    if args.output:
        args.output.write_text(report_summary(state, articles), encoding="utf-8")
    rows = state["sources"].values()
    print(f"{state['date']} · 분석 {len(articles)}건 · 대조 {len(rows)}개 · "
          f"검토 대기 {sum('before' in r for r in rows)}개 · 재시도 {sum(bool(r.get('failed')) for r in rows)}개")


if __name__ == "__main__":
    main()

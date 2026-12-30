"""한국 날짜별로 첫 발행·아침 갱신·중복 생략을 결정하고 공개 결과를 점검한다."""
from __future__ import annotations

import argparse
import json
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, time as clock, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
REFRESH = clock(8)
CUTOFF = clock(8, 35)
DEADLINE = clock(8, 40)
DOCS = Path(__file__).resolve().parents[1] / "docs"
Read = Callable[[str], bytes]


def inspect_issue(read: Read, day: str, allow_empty: bool = False) -> datetime:
    """동일 날짜의 기사, 두 페이지, 목록과 RSS가 일치할 때만 생성 시각을 반환한다."""
    data = json.loads(read(f"data/{day}.json"))
    stamp = datetime.fromisoformat(data["generated_at"])
    if stamp.tzinfo is None or stamp.astimezone(KST).date().isoformat() != day or data["date"] != day:
        raise ValueError("기사 날짜 불일치")
    total = data["total"]
    if type(total) is not int or total < (0 if allow_empty else 1) or total != sum(
        len(c["items"]) for c in data["categories"]
    ):
        raise ValueError("기사 건수 불일치 또는 빈 호")
    url = f"daily/{day}.html"
    for path in (url, "daily/index.html"):
        page = read(path).decode("utf-8")
        if f"/{url}" not in page or f"총 {total}건" not in page or page.count('class="t"') != total:
            raise ValueError(f"본문 불일치 {path}")
    items = json.loads(read("data/manifest.json"))["items"]
    daily = [i for i in items if i["cat"] == "daily" and i["url"] == url]
    archive = [i for i in json.loads(read("data/archive.json")) if i["date"] == day]
    if any(len(rows) != 1 or rows[0]["date"] != day or rows[0]["total"] != total
           for rows in (daily, archive)):
        raise ValueError("목록 누락 또는 중복")
    links = ET.fromstring(read("rss.xml")).findall("channel/item/link")
    if sum((link.text or "").endswith("/" + url) for link in links) != 1:
        raise ValueError("RSS 누락 또는 중복")
    return stamp.astimezone(KST)


def decide(now: datetime, existing: datetime | None) -> str:
    local = now.astimezone(KST)
    if existing is None or existing.astimezone(KST).date() != local.date():
        return "publish"
    if REFRESH <= local.time() < CUTOFF and existing.astimezone(KST).time() < REFRESH:
        return "refresh"
    return "skip"


def public_reader(base: str, timeout: int = 8) -> Read:
    def read(path: str) -> bytes:
        request = Request(f"{base.rstrip('/')}/{path}?check={time.time_ns()}",
                          headers={"Cache-Control": "no-cache", "User-Agent": "SecNews-Publication"})
        with urlopen(request, timeout=timeout) as response:
            return response.read(4_000_000)
    return read


ISSUE_ERRORS = (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, ET.ParseError)


def verify_live(base: str, day: str, expected: datetime, allow_empty: bool,
                proof: Path | None = None) -> int:
    until = time.monotonic() + 180
    while True:
        try:
            documents = {}
            fetch = public_reader(base)

            def read(path: str) -> bytes:
                documents[path] = fetch(path)
                return documents[path]

            actual = inspect_issue(read, day, allow_empty)
            # 같은 수의 기사를 보강했을 때도 이전 HTML과 새 JSON의 혼합을 허용하지 않는다.
            current = (f"data/{day}.json", f"daily/{day}.html", "daily/index.html")
            if actual == expected and all(documents[path].replace(b"\r\n", b"\n") ==
                                          (DOCS / path).read_bytes().replace(b"\r\n", b"\n")
                                          for path in current):
                now = datetime.now(KST)
                issue = json.loads(documents[current[0]])
                if proof:
                    proof.write_text(json.dumps({"confirmed_at": now.isoformat(),
                        "generated_at": actual.isoformat(), "total": issue["total"]}), encoding="utf-8")
                print(f"공개 확인 {now.isoformat()} / 수집 {actual.isoformat()}")
                return 0
            print("이전 수집본이 보입니다.")
        except ISSUE_ERRORS as err:
            print(f"공개 대기 중 ({type(err).__name__})")
        if time.monotonic() >= until:
            print("::error::공개 사이트에서 최신호를 확인하지 못했습니다. Pages 배포를 확인하세요.")
            return 1
        time.sleep(12)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("plan", "check", "live"))
    ap.add_argument("--day")
    ap.add_argument("--mode", choices=("auto", "force", "test", "probe"), default="auto")
    ap.add_argument("--proof", type=Path)
    ap.add_argument("--allow-empty", action="store_true")
    args = ap.parse_args()
    now = datetime.now(KST)
    day = now.date().isoformat()
    if args.day and args.day != day:
        raise SystemExit("한국 날짜가 바뀌었습니다. 날짜를 다시 확인하세요.")
    if 'data-page="portal"' not in (DOCS / "index.html").read_text(encoding="utf-8"):
        raise SystemExit("포털 파일 이상. 발행을 중단합니다.")
    try:
        stamp = inspect_issue(lambda path: (DOCS / path).read_bytes(), day, args.allow_empty)
    except ISSUE_ERRORS as err:
        if args.command != "plan":
            raise
        print(f"오늘자 완성본 없음 ({type(err).__name__})")
        stamp = None
    if args.command == "plan":
        action = decide(now, stamp) if args.mode == "auto" else args.mode
        print(f"{now.isoformat()} / {day} / {action} / 기존 수집 {stamp}")
        if action == "publish" and now.time() >= DEADLINE:
            print("::warning::08:40 이후 미발행 복구를 시도합니다.")
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                print(f"action={action}\nday={day}\nstarted={now.isoformat()}", file=output)
    elif args.command == "live":
        base = json.loads((DOCS.parent / "feeds.json").read_bytes())["site"]["base_url"]
        return verify_live(base, day, stamp, args.allow_empty, args.proof)
    else:
        print(f"발행본 검증 완료 {stamp.isoformat()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""기존 일반호와 발행 기록으로 검토 대기 초안을 만든다. 사이트에는 쓰지 않는다."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from publication import KST, inspect_issue

ROOT = Path(__file__).resolve().parents[1]
START = date(2027, 1, 1)
DAY = timedelta(days=1)
KISA = "KISA 보안공지"
PRIVACY = "개인정보보호위원회 보도자료"
BOARDS = {
    KISA: ("www.boho.or.kr", "/kr/bbs/view.do", "B0000133"),
    PRIVACY: ("www.pipc.go.kr", "/np/cop/bbs/selectBoardArticle.do", "BS074"),
}


def read(path: Path):
    return json.loads(path.read_bytes())


def official(source: str, link: str) -> str | None:
    """기존 글과 후보의 링크를 기관·게시판·공지 번호로 맞춘다."""
    host, path, board = BOARDS[source]
    try:
        origin = urlsplit(html.unescape(link))
        params = parse_qs(origin.query)
    except ValueError:
        return None
    if (origin.scheme != "https" or origin.netloc not in (host, host.removeprefix("www."))
            or origin.path != path or params.get("bbsId") != [board]):
        return None
    ids = params.get("nttId", [])
    if len(ids) != 1 or not re.fullmatch("[0-9]+", ids[0]):
        return None
    menu = "menuNo=205020" if source == KISA else "mCode=C020010000"
    return f"https://{host}{path}?bbsId={board}&{menu}&nttId={ids[0]}"


def reports(day: date, root: Path) -> tuple[list, set]:
    existing, links = [], set()
    for row in read(root / "docs/data/manifest.json")["items"]:
        if row["cat"] not in ("kisa-cert", "law") or row["date"] > day.isoformat():
            continue
        existing.append((date.fromisoformat(row["date"]), row["cat"]))
        path = (root / "docs" / row["url"]).resolve()
        if not path.is_relative_to((root / "docs").resolve()):
            raise ValueError("분석 문서 경로 확인 필요")
        body = path.read_text(encoding="utf-8")
        # 새로운 KISA 주간 자료는 출처 주소를 원본 JSON에 보관한다.
        match = re.fullmatch(r"kisa_weekly_(\d{4}-\d\d-\d\d)_public", path.stem)
        if match:
            data = root / "content/kisa-cert" / (match[1] + ".json")
            if data.is_file():
                body += "\n" + data.read_text(encoding="utf-8")
        for url in re.findall(r'https://[^"<>\s]+', body):
            for source in BOARDS:
                key = official(source, url)
                if key:
                    links.add(key)
    return sorted(existing), links


def candidates(day: date, root: Path, used: set) -> tuple[dict, list]:
    first = day - 27 * DAY
    items, missing = {KISA: {}, PRIVACY: {}}, []
    for offset in range(28):
        issue = first + offset * DAY
        path = root / f"docs/data/{issue}.json"
        if not path.is_file():
            missing.append(str(issue))
            continue
        data = read(path)
        if data["date"] != str(issue):
            raise ValueError("발행일이 다른 일반호")
        for category in data["categories"]:
            for article in category["items"]:
                name = article.get("source")
                if name not in BOARDS:
                    continue
                url = official(name, article.get("link") or "")
                if not url or url in used:
                    continue
                try:
                    published = date.fromisoformat((article.get("published") or "")[:10])
                except ValueError:
                    continue
                title = " ".join((article.get("title") or "").split())
                if first <= published <= day and title:
                    items[name][url] = (published, title)
    return items, missing


def plan(day: date, root: Path = ROOT) -> tuple[str, str]:
    start = START + max(0, (day - START).days // 28) * 28 * DAY
    end = start + 27 * DAY
    existing, links = reports(day, root)
    items, missing = candidates(day, root, links)
    lines = [f"## 편집 일정 · {day} 기준" + (" (예행)" if day < START else ""),
             f"\n주기 {start} ~ {end} · 편집 마감은 한국 날짜 기준입니다.",
             "\n|마감|검토할 자료|상태|", "|---|---|---|"]
    for offset, category, index, source in [(6, "kisa-cert", 0, KISA), (13, "law", 0, PRIVACY),
                                              (20, "kisa-cert", 1, KISA)]:
        due = start + offset * DAY
        published = [d for d, cat in existing if cat == category and start <= d <= end]
        if len(published) > index:
            state = f"발행 기록 {published[index]}"
        elif not items[source]:
            state = "후보 없음 · 발행 보류"
        else:
            state = ("기한 경과 · " if due < day else "") + "검토 대기"
        lines.append(f"|{due}|{source} {index + 1}회차|{state}|")
    lines += [f"\n{end}에 편집 시간과 정정 이력을 확인합니다.",
              f"\n최근 28일 일반호 {28-len(missing)}일 · 이미 다룬 원문을 뺀 KISA 후보 "
              f"{len(items[KISA])}건 · 개인정보 후보 {len(items[PRIVACY])}건."]
    if missing:
        lines.append("\n일반호 기록 없음 · " + ", ".join(missing))
    monitor = root / "docs/data/monitor.json"
    history = {r["date"]: r for r in read(monitor)["days"]} if monitor.exists() else {}
    recent = [history.get(str(day - i * DAY), {}) for i in range(30)]
    timely = sum(r.get("on_time") is True for r in recent)
    late = sum(r.get("on_time") is False for r in recent)
    lines.append(f"\n최근 30일 정시 확인 {timely}일 · 마감 후 확인 {late}일 · 미확인 {30-timely-late}일.")
    if timely >= 29:
        lines.append("\n정시 공개 목표 달성 · 30일 중 29일 이상 확인")
    elif late >= 2 or len([r for r in recent if r]) == 30:
        lines.append("\n정시 공개 목표 미달 · 수집 실패, 실행 지연, 공개 확인 기록을 먼저 점검하세요.")
    else:
        lines.append("\n정시 공개 목표 판정 대기 · 30일 중 29일 이상 정시 확인이 목표입니다.")
    desk_file = root / "docs/data/desk.json"
    if desk_file.exists():
        desk = read(desk_file)
        due = [row for row in desk["actions"] if date.fromisoformat(row["expires"]) <= day + 7 * DAY]
        lines.append(f"\n조치 재검토 기한 7일 이내 {len(due)}건 · 검토 대기 {desk['pending_count']}건 · 기한 경과로 제외 {desk['expired_count']}건.")
        if due:
            lines.append("기한이 지나면 홈에서 제외됩니다. 공식 원문을 다시 확인하고 필요한 내용만 갱신하세요.")
    lines.append("\n최근 7일 공개 확인 내역")
    for i in reversed(range(7)):
        row = recent[i]
        if not row.get("first_confirmed_at"):
            status = "미확인"
        elif row.get("last_result") != "confirmed":
            status = "공개 후 재점검 필요"
        elif any(run["result"] != "confirmed" for run in row.get("runs", [])):
            status = "실패 후 공개 재확인"
        else:
            status = "정시 확인" if row.get("on_time") else "마감 후 확인"
        lines.append(f"- {day - i * DAY} · {status}")
    lines.append("\n신규 조치는 편집자가 원문과 적용 범위를 확인한 뒤에만 공개합니다.")
    summary = "\n".join(lines) + "\n"
    draft = ["# 비공개 편집 초안 · 자동 발행 금지", "", summary,
             "후보는 일반호에 실린 공식 발표 중 최근 28일 자료입니다. 실제 발표 여부와 정정은 원문을 확인하세요."]
    for name, queue in items.items():
        draft.append(f"\n## {name} · 검토 대기 {len(queue)}건\n")
        for url, (published, title) in sorted(queue.items(), key=lambda pair: pair[1], reverse=True):
            clean = re.sub(r"([\\\x60*_\[\]()!|])", r"\\\1", html.escape(title, quote=False))
            draft.append(f"- {published} · [{clean}](<{url}>)")
        if not queue:
            draft.append("후보 없음. 수집원 상태와 미발행일을 확인하고 이번 추천은 보류합니다.")
        draft += ["", "- [ ] 분석 대상과 원문 게시일, 정정 여부, 최종 확인일 기록",
                  "- [ ] 대상 제품·적용 범위와 제조사 공지 대조" if name == KISA
                  else "- [ ] 공식 발표의 사실과 편집자의 점검 제안 구분",
                  "- [ ] 영향, 권고 조치, 기한 근거, 완료 확인 방법과 증빙 기록",
                  "- [ ] 원문이 바뀌었으면 이전 글과 정정 이력 연결",
                  "- [ ] 검토자가 최종 확인하기 전까지 추천과 구독 대상에서 제외"]
    return summary, "\n".join(draft) + "\n"


def evaluate(rounds: list[dict]) -> str:
    """실제 측정이 끝난 4주 단위의 비식별 집계만 다룬다."""
    if not isinstance(rounds, list) or not 1 <= len(rounds) <= 2:
        raise ValueError("최근 한두 차례의 측정값을 입력하세요.")
    results, lines = [], ["## 비공개 운영 평가"]
    for i, row in enumerate(rounds, 1):
        values = [row.get(k) for k in ("editing_minutes", "shared_in_180s", "returned_two_weeks")]
        if any(v is not None and (type(v) is not int or v < 0 or (idx and v > 5))
               for idx, v in enumerate(values)):
            raise ValueError("편집 시간은 0 이상 분 단위, 실험은 5명 중 인원수만 허용합니다.")
        flags = [None if v is None else (v <= target if j == 0 else v >= target)
                 for j, (v, target) in enumerate(zip(values, [480, 4, 3]))]
        results.append(flags)
        lines.append(f"\n{i}회차 · " + " · ".join(
            label + (" 미측정" if value is None else f" {value}{unit} ({'달성' if flag else '미달'})")
            for label, value, unit, flag in zip(("편집", "정확한 공유", "재사용"), values, ("분", "/5명", "/5명"), flags)))
    blocked = [label for label, checks in zip(("발행 빈도 확대", "공유 기능 확대", "구독 확대"), zip(*results))
               if checks == (False, False)]
    if blocked:
        lines.append("\n두 차례 연속 미달로 보류 · " + ", ".join(blocked))
    elif all(v is True for v in results[-1]):
        lines.append("\n이번 측정 목표 달성. 원문 근거와 정정 누락을 확인한 뒤 확대 여부를 결정하세요.")
    else:
        lines.append("\n추가 측정 또는 개선 후 재시험이 필요합니다.")
    return "\n".join(lines) + "\n"


class InternalLinks(HTMLParser):
    """복원한 파일에서 로컬 대상만 확인한다. 외부 접속은 하지 않는다."""
    def __init__(self, docs: Path, page: Path, checked: set):
        super().__init__()
        self.docs, self.page, self.checked = docs, page, checked

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "link", "script", "img"):
            return
        key = "href" if tag in ("a", "link") else "src"
        link = dict(attrs).get(key)
        if not link:
            return
        base = "https://danny-secnews.github.io/" + self.page.relative_to(self.docs).as_posix()
        url = urlsplit(urljoin(base, link))
        if url.hostname != "danny-secnews.github.io":
            return
        target = (self.docs / unquote(url.path).lstrip("/")).resolve()
        if not target.is_relative_to(self.docs):
            raise ValueError(f"사이트 밖으로 이어지는 경로 · {self.page.name}")
        if target.is_dir():
            target = (target / "index.html").resolve()
        if not target.is_relative_to(self.docs) or not target.is_file():
            raise ValueError(f"내부 링크 대상 누락 · {self.page.name} / {target.name}")
        self.checked.add(target)


def verify_restore(root: Path = ROOT) -> None:
    docs = (root / "docs").resolve()
    archive = read(docs / "data/archive.json")
    for issue in archive:
        day = date.fromisoformat(issue["date"]).isoformat()
        data = read(docs / f"data/{day}.json")
        if (data["date"] != day or data["total"] != issue["total"]
                or sum(len(c["items"]) for c in data["categories"]) != issue["total"]
                or not (docs / f"daily/{day}.html").is_file()):
            raise ValueError(f"일반호 파일·건수 불일치 · {day}")
    latest = archive[0]["date"]
    inspect_issue(lambda name: (docs / name).read_bytes(), latest)
    checked = set()
    for page in docs.rglob("*.html"):
        parser = InternalLinks(docs, page, checked)
        parser.feed(page.read_text(encoding="utf-8"))
        parser.close()
    for row in read(docs / "data/manifest.json")["items"]:
        target = (docs / unquote(row["url"])).resolve()
        if not target.is_relative_to(docs) or not target.is_file():
            raise ValueError("발행 목록에 있는 파일 누락")
        checked.add(target)
    print(f"일반호 {len(archive)}건 · 최신호 {latest} · 본문과 목록, RSS, 내부 경로 {len(checked)}개 확인")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=datetime.now(KST).date())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify-restore", action="store_true", help="복원한 사이트의 내부 경로 확인")
    parser.add_argument("--metrics", type=Path, help="저장소 외부에 있는 비공개 측정 JSON")
    args = parser.parse_args()
    if args.verify_restore:
        if args.metrics:
            parser.error("복원 점검에는 측정 자료가 필요하지 않습니다.")
        verify_restore()
        return
    target = args.output.resolve()
    if target.is_relative_to(ROOT) or target.suffix.lower() != ".md":
        parser.error("저장소 밖의 새 .md 파일을 지정하세요.")
    if args.metrics and (args.metrics.resolve().is_relative_to(ROOT) or os.getenv("GITHUB_ACTIONS")):
        parser.error("평가 자료는 로컬에서 저장소 밖의 파일로만 사용하세요.")
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path and Path(summary_path).resolve().is_relative_to(ROOT):
        parser.error("저장소 안에 Actions 요약을 쓸 수 없습니다.")
    summary, draft = plan(args.date)
    if args.metrics:
        draft += "\n" + evaluate(read(args.metrics)["rounds"])
    with target.open("x", encoding="utf-8", newline="\n") as file:
        file.write(draft)
    if summary_path and not args.metrics:
        with open(summary_path, "a", encoding="utf-8") as file:
            file.write(summary)
    print(summary)


if __name__ == "__main__":
    main()

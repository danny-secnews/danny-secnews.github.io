"""PR에서 추가한 분석 HTML 경로를 표준 입력으로 받아 공통 필수 정보를 검사한다."""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
FIELDS = ("target", "source", "action", "evidence", "reviewed")
WEEKLY = re.compile(r"kisa_weekly_(\d{4}-\d{2}-\d{2})_public\.html")


def filled(value):
    return isinstance(value, str) and value.strip() not in ("", "-", "미확인", "[미확인]", "미정", "TODO")


def source_url(value):
    if not filled(value) or re.search(r'[\s\\<>"\x00-\x1f]', value):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and bool(url.hostname) and url.username is None
                and url.port != 0)
    except ValueError:
        return False


def checked(value, *, weekly=False):
    try:
        if weekly:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo != KST or stamp.isoformat(timespec="seconds") != value:
                return False
            day = stamp.date()
        else:
            day = date.fromisoformat(value)
            if day.isoformat() != value:
                return False
        return day <= datetime.now(KST).date()
    except (TypeError, ValueError):
        return False


class LawReport(HTMLParser):
    """독자가 보는 본문에 표시한 항목을 읽는다. 별도 메타데이터를 중복 입력하지 않는다."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.values = {key: [] for key in FIELDS}

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        attrs = dict(attrs)
        hidden = (tag in {"head", "script", "style", "template", "noscript"} or "hidden" in attrs
                  or bool(self.stack and self.stack[-1][1]))
        key = attrs.get("data-report-field")
        self.stack.append((tag, hidden, key, attrs, []))

    def handle_data(self, data):
        if self.stack and not self.stack[-1][1]:
            for _, _, key, _, chunks in self.stack:
                if key in self.values:
                    chunks.append(data)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            return
        _, hidden, key, attrs, chunks = self.stack.pop()
        if hidden or key not in self.values:
            return
        valid = filled("".join(chunks))
        if key == "source":
            valid = valid and tag == "a" and source_url(attrs.get("href"))
        elif key == "reviewed":
            valid = valid and tag == "time" and checked(attrs.get("datetime"))
        self.values[key].append(valid)

    def errors(self):
        return [f"data-report-field={key} 누락 또는 형식 오류"
                for key, values in self.values.items() if not values or not all(values)]


def kisa_errors(data, week):
    """형식·출처 종류·HTML과의 일치 여부는 기존 tools/kisa/validate.py에서 검사한다."""
    errors = []
    if data.get("week_start") != week:
        errors.append("파일명과 week_start 불일치")
    if not checked(data["checks"]["kisa"].get("checked_at"), weekly=True):
        errors.append("checks.kisa.checked_at 확인일 오류")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return errors + ["items 누락"]
    for index, item in enumerate(items, 1):
        if not filled(item.get("priority", {}).get("target")):
            errors.append(f"항목 {index} priority.target 대상 누락")
        sources = item.get("sources")
        if not isinstance(sources, list) or not any(
            s.get("viewed") is True and source_url(s.get("url")) for s in sources
        ):
            errors.append(f"항목 {index} sources 열람한 HTTPS 근거 누락")
        for key in ("remediation", "verification"):
            lines = item.get(key)
            if not isinstance(lines, list) or not any(
                filled(line.get("note") if isinstance(line, dict) else line) for line in lines
            ):
                errors.append(f"항목 {index} {key} 누락")
    return errors


def read(root, path):
    file = root / path
    if file.resolve() != file or not file.is_file():
        raise ValueError("정상 파일이 아님")
    return file.read_text(encoding="utf-8-sig")


def check_paths(paths, root=ROOT):
    errors = []
    count = 0
    for name in paths:
        path = PurePosixPath(name)
        if (path.parts[:2] not in {("docs", "law"), ("docs", "kisa-cert")}
                or path.suffix.lower() not in {".html", ".htm"} or path.name.lower() == "index.html"):
            continue
        count += 1
        try:
            if ".." in path.parts or "\\" in name:
                raise ValueError("잘못된 경로")
            html = read(root, path)
            if path.parts[1] == "kisa-cert":
                match = WEEKLY.fullmatch(path.name)
                if not match or len(path.parts) != 3 or not html.strip():
                    raise ValueError("KISA 호 파일명 또는 본문 오류")
                week = match.group(1)
                data = json.loads(read(root, f"content/kisa-cert/{week}.json"))
                problems = kisa_errors(data, week)
            else:
                report = LawReport()
                report.feed(html)
                report.close()
                problems = report.errors()
            errors.extend(f"{name!r} {problem}" for problem in problems)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
            errors.append(f"{name!r} HTML 또는 호별 JSON 확인 필요 ({exc!r})")
    return count, errors


def main():
    raw = sys.stdin.buffer.read().decode("utf-8")
    paths = raw.split("\0") if "\0" in raw else raw.splitlines()
    count, errors = check_paths(paths)
    for error in errors:
        print(f"오류 {error}", file=sys.stderr)
    print(f"신규 분석 {count}건 검사, 오류 {len(errors)}건")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

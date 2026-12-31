"""보호나라와 개인정보위 게시물의 본문 변경을 확인한다. 첨부는 파일명만 확인한다."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit


WEEKS = Path(__file__).resolve().parents[1] / "content/kisa-cert"
KST = timezone(timedelta(hours=9))
REPORT = re.compile(r"kisa-cert/kisa_weekly_([0-9]{4}-[0-9]{2}-[0-9]{2})_public(?:_final)?\.html")
KISA = "www.boho.or.kr"
PIPC = "pipc.go.kr"
BOARDS = {
    "B0000133": ("KISA 보안공지", KISA, "/kr/bbs/view.do", "menuNo=205020"),
    "B0000127": ("KISA 보고서·가이드", KISA, "/kr/bbs/view.do", "menuNo=205021"),
    "BS074": ("개인정보위 보도자료", PIPC, "/np/cop/bbs/selectBoardArticle.do", "mCode=C020010000"),
}


def _post(url):
    """식별자만 읽어 검색·세션 매개변수가 없는 공식 URL을 구성한다."""
    parsed = urlsplit(url)
    args = parse_qs(parsed.query, keep_blank_values=True)
    if parsed.scheme != "https" or len(args.get("bbsId", [])) != 1 or len(args.get("nttId", [])) != 1:
        raise ValueError("게시물 주소 확인 필요")
    board, number = args["bbsId"][0], args["nttId"][0]
    if board not in BOARDS or not re.fullmatch(r"[1-9][0-9]{0,11}", number):
        raise ValueError("게시물 번호 확인 필요")
    _, host, path, _ = BOARDS[board]
    if parsed.path != path or parsed.netloc not in ({PIPC, "www." + PIPC} if host == PIPC else {host}):
        raise ValueError("공식 게시판 주소 확인 필요")
    return board, number


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and (link := dict(attrs).get("href")):
            self.urls.append(link)


def sources(report: str, html: str) -> dict[str, str]:
    links = _Links()
    links.feed(html)
    links.close()
    # 새 주간지는 출처 URL을 HTML에 싣지 않을 수 있다.
    match = REPORT.fullmatch(report)
    if match and (path := WEEKS / (match[1] + ".json")).is_file():
        for item in json.loads(path.read_bytes())["items"]:
            for source in item.get("sources", []):
                if source.get("url"):
                    links.urls.append(source["url"])
    result = {}
    for url in links.urls:
        try:
            board, number = _post(url)
        except ValueError:
            continue
        label, host, path, menu = BOARDS[board]
        result[f"{label} · {number}"] = f"https://{host}{path}?bbsId={board}&{menu}&nttId={number}"
    return result


class _Notice(HTMLParser):
    """본문·제목·날짜·첨부명만 비교한다. 게시판 탐색, 조회수, 공유 코드는 제외한다."""

    def __init__(self, board):
        super().__init__()
        self.board = board
        self.ids = {"nttId": [], "bbsId": []}
        self.parts = {"title": [], "day": [], "body": [], "files": [], "links": []}
        self.field = self.outer = self.ignore = ""
        self.depth = 0
        self.text = []
        self.after_day_label = False

    def handle_starttag(self, tag, attrs):
        if self.ignore:
            return
        if tag in ("script", "style", "noscript"):
            self.ignore = tag
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "input" and attrs.get("name") in self.ids:
            self.ids[attrs["name"]].append(attrs.get("value"))
        if self.field:
            if tag == self.outer:
                self.depth += 1
            if self.field == "body" and tag == "a":
                link = attrs.get("href") or ""
                if link.startswith(("https://", "http://")):
                    self.parts["links"].append(re.sub(r";jsessionid=[^?#;]+", "", link, flags=re.I))
            return

        field = ""
        if self.board == "BS074":
            if tag == "th":
                field = "heading"
            elif tag == "td":
                if "txt_ct" in classes:
                    field = "title"
                elif "tbl_cnts" in classes:
                    field = "body"
                elif self.after_day_label:
                    field = "day"
                self.after_day_label = False
            elif tag == "div" and "download" in classes:
                field = "files"
        elif "b_title" in classes:
            field = "title"
        elif tag == "time" and self.board == "B0000127":
            field = "day"
        elif tag == "div" and "content_html" in classes:
            field = "body"
        elif tag == "a" and "fileDown(" in (attrs.get("onclick") or ""):
            field = "files"
        if field:
            self.field, self.outer, self.depth, self.text = field, tag, 1, []

    def handle_data(self, data):
        if self.field and not self.ignore:
            self.text.append(data)

    def handle_endtag(self, tag):
        if self.ignore:
            if self.ignore == tag:
                self.ignore = ""
            return
        if not self.field or tag != self.outer:
            return
        self.depth -= 1
        if self.depth:
            return
        value = " ".join(" ".join(self.text).split())
        if self.field == "heading":
            self.after_day_label = value == "작성일"
        else:
            if self.field == "title" and self.board == "B0000133":
                # 공지 헤더에는 제목 다음에 등록일이 있다. 안내서는 별도의 time을 쓴다.
                value, _, day = value.rpartition(" ")
                self.parts["day"].append(day)
            self.parts[self.field].append(value)
        self.field = ""


def parse(url: str, data: bytes, fetch) -> tuple[str, str]:
    board, number = _post(url)
    parser = _Notice(board)
    parser.feed(data.decode("utf-8-sig"))
    parser.close()
    if parser.ids != {"nttId": [number], "bbsId": [board]}:
        raise ValueError("공식 게시물 식별자 불일치")
    parts = parser.parts
    if parser.field or any(len(parts[k]) != 1 for k in ("title", "day", "body")):
        raise ValueError("공식 게시물 형식 확인 필요")
    title, day, body = (parts[k][0] for k in ("title", "day", "body"))
    if not title or len(body) < 30 or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("공식 게시물 내용 확인 필요")
    posted = date.fromisoformat(day)
    if posted > datetime.now(KST).date():
        raise ValueError("공식 게시물의 게시일이 한국 날짜보다 늦습니다.")
    summary = f"게시 {posted}"
    if board == "B0000133":
        # 본문에 표시된 고유 번호만 센다. 실제 악용·영향 여부를 뜻하지 않는다.
        cves = sorted(set(re.findall(r"\bCVE-[0-9]{4}-[0-9]{4,9}(?![0-9])", body.upper())))
        if len(cves) == 1:
            summary += f" · 본문에 {cves[0]} 표기"
        elif cves:
            summary += f" · 본문에 CVE 번호 {len(cves)}개 표기"
    if parts["files"]:
        summary += f" · 첨부 파일명 {len(parts['files'])}건"
    # 원문은 해시 입력으로만 사용한다. 외부 입력에서 추출한 임의 문장은 게시하지 않는다.
    return "\n".join([title, day, body, *parts["files"], *parts["links"]]), summary

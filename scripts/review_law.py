"""국가법령정보센터 현행판과 해당 분석에서 다루는 조문만 대조한다."""
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import re
from urllib.parse import quote


KST = timezone(timedelta(hours=9))
PIPA = "개인정보 보호법"
NETWORK = "정보통신망 이용촉진 및 정보보호 등에 관한 법률"
DECREE = " 시행령"
LAWS = {PIPA: "011357", PIPA + DECREE: "011468", NETWORK: "000030", NETWORK + DECREE: "004797"}

# 첫 조문으로 직접 이동한다. 비슷한 제목이나 과거 고정판 링크로 적용 법령을 추론하지 않는다.
GROUPS = {
    "safety": (PIPA, ("29",)),
    "access": (PIPA + DECREE, ("30",)),
    "notification": (PIPA, ("34", "28조의7")),
    "privacy": (PIPA + DECREE, ("39", "39조의2", "39조의3", "40")),
    "penalty": (PIPA, ("64조의2", "75")),
    "officer": (PIPA, ("30조의3", "31")),
    "qualification": (PIPA + DECREE, ("32",)),
    "assessment": (PIPA + DECREE, ("34조의2", "34조의5")),
    "processor": (PIPA, ("26", "17", "21")),
    "outsourcing": (PIPA + DECREE, ("28", "16")),
    "transfer": (PIPA, ("28조의8", "28조의11")),
    "overseas": (PIPA + DECREE, ("29조의7", "29조의10", "31")),
    "decision": (PIPA, ("37조의2", "15", "38")),
    "explanation": (PIPA + DECREE, ("44조의2", "44조의3", "44조의4")),
    "incident": (NETWORK, ("48조의3", "48조의10")),
    "reporting": (NETWORK + DECREE, ("58조의8", "58조의9", "60조의16")),
    "management": (NETWORK, ("45조의3", "48조의8", "48조의9")),
    "manual": (NETWORK + DECREE, ("36조의7", "60조의15")),
}
REPORTS = {
    "law/2027-01-01-processor-contracts.html": ("processor", "outsourcing"),
    "law/2027-01-01-overseas-cloud.html": ("transfer", "overseas"),
    "law/2027-01-01-automated-decisions.html": ("decision", "explanation"),
    "law/2026-12-30-api-access-review.html": ("safety", "access"),
    "law/2026-09-11-pipa-amendment.html": (
        "notification", "privacy", "penalty", "officer", "qualification", "assessment"),
    "law/2026-10-01-network-act-amendment.html": ("incident", "reporting", "management", "manual"),
    "law/incident-response-guide-2026-10-summary.html": ("notification", "privacy", "incident", "reporting"),
}


def _reference(number):
    return "제" + number + ("" if "조" in number else "조")


def _url(law, articles):
    return "https://www.law.go.kr/" + quote(f"법령/{law.replace(' ', '')}/{_reference(articles[0])}")


def sources(report: str, html: str) -> dict[str, str]:
    result = {}
    for key in REPORTS.get(report, ()):
        law, articles = GROUPS[key]
        label = law.replace(NETWORK, "정보통신망법") + " " + "·".join(map(_reference, articles))
        result[label] = _url(law, articles)
    return result


class _LawPage(HTMLParser):
    """고정 식별자와 본문 p 요소만 읽는다. 메뉴·위임규정 버튼·동적 속성 등은 제외한다."""

    def __init__(self, data):
        super().__init__()
        self.fields, self.articles = {}, {}
        self.depth = 0
        self.in_paragraph = self.complete = False
        self.feed(data.decode("utf-8"))
        self.close()
        if not self.complete or self.depth:
            raise ValueError("법령 응답 잘림")

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("type") == "hidden":
            name = attrs.get("id")
            if name in {"nwYn", "nwYnValue", "lsId", "lsNm", "lsiSeq", "ancNo", "frm_lsiSeq",
                        "frm_efYd", "frm_joNo", "frm_joBrNo", "efYd"}:
                if name in self.fields:
                    raise ValueError("법령 식별자 중복")
                self.fields[name] = attrs.get("value", "")
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "lawcon" in attrs.get("class", "").split():
                self.depth = 1
                self.article, self.parts = None, []
        if self.depth == 1:
            if tag == "p":
                self.in_paragraph = True
                self.parts.append(" ")
            if tag == "label" and re.fullmatch(r"Y[0-9]{6}", attrs.get("for", "")):
                self.article = attrs["for"]

    def handle_endtag(self, tag):
        if tag == "p":
            self.in_paragraph = False
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth and self.article:
                if self.article in self.articles:
                    raise ValueError("법령 조문 중복")
                self.articles[self.article] = " ".join("".join(self.parts).split())
        if tag == "html":
            self.complete = True

    def handle_data(self, data):
        if self.in_paragraph and self.depth == 1 and not self.cdata_elem:
            self.parts.append(data)


def _code(number):
    main, _, sub = number.partition("조의")
    return main.zfill(4) + sub.zfill(2)


def parse(url: str, data: bytes, fetch) -> tuple[str, str]:
    """동일한 현행판임을 검증한다. 요약에는 법령판의 시행일만, 본문에는 지정 조문만 넣는다."""
    groups = {_url(*group): group for group in GROUPS.values()}
    if url not in groups:
        raise ValueError("미등록 법령")
    law, articles = groups[url]
    head = _LawPage(data).fields
    seq, day, serial = (head.get(k, "") for k in ("lsiSeq", "frm_efYd", "ancNo"))
    common = {"lsId": LAWS[law], "lsNm": law, "lsiSeq": seq, "ancNo": serial}
    if (not re.fullmatch(r"[0-9]{1,9}", seq) or not re.fullmatch(r"[0-9]{1,7}", serial)
            or not re.fullmatch(r"[0-9]{8}", day) or head.get("nwYn") != "Y"
            or head.get("frm_lsiSeq") != seq or not common.items() <= head.items()
            or head.get("frm_joNo", "") + head.get("frm_joBrNo", "") != _code(articles[0])):
        raise ValueError("현행 법령 확인 실패")
    effective = date.fromisoformat(f"{day[:4]}-{day[4:6]}-{day[6:]}")
    if effective > datetime.now(KST).date():
        raise ValueError("시행 예정 법령")
    # 외부 HTML에서 임의의 링크를 따라가지 않고 숫자로 확인한 판 번호만 사용한다.
    body = _LawPage(fetch("https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202"
                          f"&efYd={day}&lsiSeq={seq}"))
    if (body.fields.get("nwYnValue") != "Y" or body.fields.get("efYd") != day
            or not common.items() <= body.fields.items()):
        raise ValueError("목록과 법령 본문 불일치")
    texts = []
    for n in articles:
        text = body.articles.get("Y" + _code(n), "")
        if not text.startswith(_reference(n) + "(") or len(text) < 40:
            raise ValueError("조문 원문 재확인 필요")
        texts.append(text)
    kind = "대통령령" if law.endswith(DECREE) else "법률"
    return "\n".join(texts), f"법령 시행 {effective} · {kind} 제{serial}호"

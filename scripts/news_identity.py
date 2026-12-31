"""수집한 기사의 주소와 표시 정보만 비교한다. 원문 수정이나 동일 사건을 판정하지 않는다."""
import re
from unicodedata import normalize
from urllib.parse import urlsplit, urlunsplit


_TRACKERS = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "yclid"}
_BOARD_NAV = {"searchCnd", "searchWrd", "pageIndex", "pageUnit", "menuNo", "categoryCode", "mCode"}
_NEWS_NAV = {"view_type", "sc_section_code", "sc_sub_section_code", "sc_serial_code", "sc_area", "sc_word"}
# 별칭, 기본 포트의 HTTP/HTTPS 및 목록 이동 매개변수는 아래 게시물 경로에서만 통합한다.
_ARTICLES = {
    ("boho.or.kr", "/kr/bbs/view.do"): ("www.boho.or.kr", r"B[0-9]{7}"),
    ("pipc.go.kr", "/np/cop/bbs/selectBoardArticle.do"): ("www.pipc.go.kr", r"BS[0-9]+"),
    ("boannews.com", "/news/articleView.html"): ("www.boannews.com", None),
    ("dailysecu.com", "/news/articleView.html"): ("www.dailysecu.com", None),
}


def _identity(parts, board):
    names = ("bbsId", "nttId") if board else ("idxno",)
    identity = []
    for name in names:
        values = [part.partition("=")[2] for part in parts if part.partition("=")[0] == name]
        pattern = board if name == "bbsId" else r"[1-9][0-9]*"
        if len(values) != 1 or not re.fullmatch(pattern, values[0]):
            return None
        identity.append(name + "=" + values[0])
    excluded = set(names) | (_BOARD_NAV if board else _NEWS_NAV)
    return identity + [part for part in parts if part.partition("=")[0] not in excluded]


def key(url: str) -> str:
    """주소 비교용 키. 화면·RSS에는 수집한 원래 주소를 그대로 사용한다."""
    if not isinstance(url, str) or "\\" in url or any(ord(c) < 32 for c in url):
        return ""
    try:
        u = urlsplit(url.strip())
        if u.scheme not in {"https", "http"} or not u.hostname or u.username is not None:
            return ""
        host = u.hostname.lower()
        if any(c.isspace() for c in host):
            return ""
        port = u.port
    except ValueError:
        return ""
    scheme = u.scheme
    default = port is None or port == (443 if scheme == "https" else 80)
    netloc = f"[{host}]" if ":" in host else host
    if not default:
        netloc += f":{port}"

    # 다른 매개변수의 순서·중복·빈 값·이스케이프는 보존한다.
    parts = []
    for part in u.query.split("&") if u.query else ():
        name = part.partition("=")[0].lower()
        if name not in _TRACKERS and not name.startswith("utm_"):
            parts.append(part)
    article = _ARTICLES.get((host.removeprefix("www."), u.path))
    if default and article:
        canonical, board = article
        ordered = _identity(parts, board)
        if ordered is not None:
            scheme, netloc, parts = "https", canonical, ordered
    return urlunsplit((scheme, netloc, u.path or "/", "&".join(parts), u.fragment))


def title_key(title: str) -> str:
    """조합형 문자·공백·줄임표 표기를 통일한다. 버전의 구두점과 긴 제목 끝도 비교한다."""
    if not isinstance(title, str):
        return ""
    return " ".join(normalize("NFC", title).replace("…", "...").split())


def _codes(article):
    values = article.get("cves") or ()
    if isinstance(values, str):
        values = [values]
    return {item.strip().upper() for item in values if isinstance(item, str) and item.strip()}


def relation(previous: dict, current: dict) -> str:
    """같은 주소에서 수집한 제목이나 CVE 집합이 달라지면 updated를 반환한다."""
    if not previous or not current:
        return "new"
    identity = key(current.get("link"))
    if not identity or identity != key(previous.get("link")):
        return "new"
    if (title_key(previous.get("title")) != title_key(current.get("title"))
            or _codes(previous) != _codes(current)):
        return "updated"
    return "repeat"

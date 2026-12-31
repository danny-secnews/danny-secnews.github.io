"""공개된 기사 단서로 읽을 순서를 정한다. 제품 위험도나 피해 여부를 확정하지 않는다."""
from __future__ import annotations

import re
import unicodedata


def _plain(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(text.split())


def _match(pattern):
    return re.compile(pattern, re.VERBOSE).search


# 판정 순서도 정책의 일부다. 홍보물이나 회고의 사례를 새 경보로 올리지 않는다.
_BACKGROUND = _match(r"""
    보고서(?!\s*작성)|우수\s*사례집|연재기획|(?<![가-힣])가이드(?:라인)?(?!로)|동향\s*분석|활용\s*방안|모의\s*해킹|해킹\s*대회
    |세미나|웨비나|컨퍼런스|콘퍼런스|간담회|포럼|훈련|캠페인\s*개최|수상|입상
    |광고성?\s*기사|\[(?:광고|기고|칼럼|인터뷰|부고|협찬)\]|(?<!패치\s)(?<!업데이트\s)출시|무료\s*(?:진단|체험)|인증\s*획득
    |\b(?:webinars?|sponsored|advertorial|podcast|workshop|conference|roundup|recap|threatsday
        |guide|simulation|drill|whitepaper|annual\s+report|outlook|predictions?|year\s+in\s+review)\b
    |(?:악용|보안|해킹)\s*(?:대응\s*)?(?:전망|예측)|예측\s*보안|모의\s*공격|해킹\s*교육
    |\b(?:against|prevent\w*|preventing|stop\w*)\s+(?:zero|0)[- ]day\s+attacks?\b
""")
_NEGATIVE = _match(r"""
    (?:악용|공격|침해|유출|해킹)\s*(?:된\s*)?(?:정황|증거|사례|흔적|사실|징후|여부|이력|보고)?
    (?:이|가|은|는|을|를|도)?\s*(?:없|아니|아님|부인|미확인|확인\s*안|안\s*돼|(?:발견|확인|탐지)?되지\s*않|하지\s*않)
    |(?:악용|해킹|유출|침해|공격)\s*(?:가능성|우려|의혹|가정|시나리오|주장|시\s|설계|여부|인가|됐나|의심|추정)
    |악용(?:될|할|하면|된다면|됐다면|될까)|(?:실제\s*)?악용\s*중(?:이)?(?:라면|일\s*수|이란\s*주장)
    |(?:실제\s*)?공격에\s*(?:쓰였|사용됐|사용되었).{0,8}(?:의심|추정|주장|가능성|사실\s*없)
    |(?:패치|업데이트|조치)\s*(?:불필요|필요\s*없)|오보|(?:가짜|사칭)\s*긴급
    |\b(?:not|never|no|without|denies?|denied|no\s+evidence\s+of|unlikely|unconfirmed|potential
        |possible|suspected|hypothetical|might|could|may|would|if|isn't|aren't)\b.{0,38}
        \b(?:breach|attacks?|exploita\w*|exploited|exploit|exploiting|compromise|hacking|leak|patching)\b
    |\b(?:exploit\w*|breach|attacks?)\s+(?:unconfirmed|denied|not\s+confirmed|ruled\s+out)\b
    |\b(?:fake|no|not)\s+(?:urgent|emergency|immediate)\b
""")
_VULN = _match(r"""
    취약점|보안\s*결함|인증\s*우회|원격\s*코드\s*실행|제로\s*데이|보안\s*패치
    |(?<![a-z0-9])(?:(?:zero|0)[- ]days?|flaws?|vulnerabilit(?:y|ies)
        |auth(?:entication)?\s+bypass|rce|security\s+(?:bugs?|patch(?:es)?|updates?|advisory))(?![a-z0-9])
""")
_KEV = _match(r"""
    \b(?:cisa\s+)?adds?\b.{0,70}\b(?:known\s+exploited\s+vulnerabilit(?:y|ies)|kev)\b
    |\b(?:added|listed)\s+(?:to|in)\b.{0,30}\bkev\b
    |(?:kev|실제\s*악용\s*취약점\s*목록).{0,22}(?:등재|추가|등록|편입)
""")
_ACTIVE = _match(r"""
    실제(?:로)?\s*(?:해킹에\s*|공격에\s*)?악용|악용\s*(?:중|확인|포착|사례\s*확인)
    |(?:취약점|결함).{0,24}실제\s*공격에\s*(?:쓰였|사용됐|사용되었)
    |(?:실전|공격|해킹)에(?:도|서)?\s*악용(?!\s*(?:의심|추정))|(?:취약점|결함)\s*악용(?:해|으로|된|했다|$)
    |(?:제로\s*데이|취약점)\s*(?:연계\s*)?공격\s*(?:확인|진행|포착|발생)
    |\b(?:actively\s+exploit(?:ed|ing)?|active\s+(?:exploitation|attacks?)
        |(?:flagged|confirmed|listed)\s+as\s+(?:actively\s+)?exploited
        |(?:exploited|exploiting)\s+in\s+(?:the\s+wild|(?:\w+[- ])?attacks?)
        |(?:hackers?|attackers?|threat\s+actors?|gangs?|worm)\s+(?:(?:now|are|have|actively)\s+){0,3}exploit(?:s|ed|ing)?
        |(?:bugs?|flaws?|vulnerabilit(?:y|ies)|(?:zero|0)[- ]days?)\s+(?:being\s+)?exploited\b
        |(?:zero|0)[- ]day\s+attacks?|exploited\s+(?:\S+\s+){0,3}(?:flaws?|vulnerabilit(?:y|ies)|zero-day)
        |exploitation\s+(?:in\s+the\s+wild|confirmed)|under\s+attack)\b
""")
_IMMEDIATE = _match(r"""
    (?:즉시|지금|긴급|당장)\s*(?:보안\s*)?(?:패치|업데이트|수정|차단|교체|비활성화|접속\s*중단)
    |(?:패치|업데이트|조치)\s*즉시\s*(?:필요|권고|적용)|긴급\s*보안권고.{0,50}차단\s*요청
    |\b(?:emergency|urgent|immediate)\s+(?:security\s+)?(?:patch(?:es)?|updates?|fix(?:es)?|mitigation)
    |\b(?:patch|update|mitigate|disable|disconnect|upgrade)\s+(?:\S+\s+){0,3}(?:now|immediately)\b
    |\burges?\b.{0,42}\b(?:go\s+offline|disconnect)\b
""")
_ADVISORY = _match(r"""
    보안\s*(?:업데이트|점검\s*권고|권고|패치)|(?:결함|인증정보|인증키|자격증명).{0,24}(?:패치|수정|교체|바꿔)
    |(?:사칭|피싱|스미싱|악성코드|랜섬웨어|사이버공격).{0,20}(?:주의|경고|경보|기승|유포|확산|발견|배포|데이터\s*공개)
    |(?:과징금|과태료)\s*(?:[0-9,.가-힣\s]{0,20}부과|[0-9])|[0-9]\s*만원\s*과징금
    |\b(?:patch\s+tuesday|hardcoded\s+credentials|warns?|urges?|mitigations?|malicious\s+\w+
        |(?:push|spread|deploy|deliver)\w*\s+(?:\S+\s+){0,3}(?:malware|backdoor|ransomware|infostealer))\b
""")
_INCIDENT = _match(r"""
    (?:해킹|무단\s*(?:접근|접속)|랜섬웨어\s*(?:공격|감염|피해)|탈취|유출|침입|뚫렸|침해(?:사고)?)
        (?!\s*(?:사고\s*(?:대응|예방|조사팀)|예방|방지|대비|보안협회|대응|진단|탐지|차단|막|도구|기술|연구|급증|대책|훈련|유형|현황|분석))
    |공격\s*(?:당|탐지|포착)|공격.{0,18}표적|공격자.{0,20}랜섬웨어
    |(?:고객|개인|인증|결제)\s*정보\s*노출
    |\b(?:breach(?:ed|es)?|compromised|cyberattacks?|security\s+incident|supply[- ]chain\s+attack
        |(?:stolen|leaked|steals?|stealing)\b.{0,40}\b(?:data|keys?|credentials?|passwords?|records?|cards?)
        |hacked|leaks?|(?:ransomware|phishing|malware)\s+(?:attacks?|campaigns?)
        |(?:attackers?|hackers?|attacks?)\s+(?:target|steal|abuse|use|access|poison|plant|move)\w*
        |(?:backdoor|malware).{0,35}deployed|confirms?\b.{0,36}\bexploit)\b
""")
_CONCRETE = _match(r"""
    해킹(?:으로|에|…|\.\.\.|,|당|확인|\s*(?:여파|피해|정황|발생))|침해(?:…|\.\.\.|로|\s*여파)
    |유출(?:…|\.\.\.|,|\s*(?:사고|(?:공식\s*)?확인(?!\s*(?:안|불가))|발생))|공격\s*당했|악용\s*시도\s*포착
    |\b(?:hackers?|attackers?)\s+breach\b|\bconfirms?\s+(?:a\s+)?(?:breach|cyberattack)\b
""")
_CVE = re.compile(r"cve-[0-9]{4}-[0-9]{4,10}", re.I)


def classify(item: dict, category: str) -> tuple[str, str]:
    title, source = _plain(item.get("title")), _plain(item.get("source"))
    if not title:
        return "normal", "제목 정보 부족"
    if source == "kisa 보고서·가이드" or _BACKGROUND(title):
        return "normal", "참고 자료·행사·소개 기사"

    cves = item.get("cves")
    has_id = isinstance(cves, (list, tuple)) and any(_CVE.fullmatch(str(c)) for c in cves)
    official = source in {"kisa 보안공지", "cisa advisories", "cert-eu 보안 권고"} or (
        category == "kisa" and source == "kisa")
    # CVE 번호는 독립적인 조치·악용 신호를 뒷받침할 때 사용한다.
    vulnerability = _VULN(title) or has_id or _CVE.search(title)
    negative = _NEGATIVE(title)
    # 악용이 의심 단계여도 보안 패치가 긴급 배포되었다면 조치 단서가 독립적으로 있다.
    if _IMMEDIATE(title) and (not negative or re.search(r"긴급\s*패치.{0,50}악용\s*의심", title)):
        if vulnerability or official or re.search(
                r"결함|해킹|침해|피싱|악성|보안|긴급\s*패치|zero.day|security|attack|breach|exploit", title):
            return "urgent", "즉시 대응 또는 긴급 보안 패치 안내"
    if not negative:
        if _KEV(title):
            return "urgent", "실제 악용 취약점 목록 등재 소식"
        if _ACTIVE(title) and (vulnerability or "악용" in title or "exploit" in title or "결함" in title):
            return "urgent", "제목에 실제 악용·진행 중인 공격 언급"
    if official:
        return "important", "보안기관의 공지·주의 권고"
    action = re.search(r"패치|권고|경고|수정|\b(?:patch\w*|fix\w*|warns?|unpatched)\b", title)
    if (_VULN(title) and not negative) or (vulnerability and action):
        return "important", "제목에 취약점·보안 결함 언급"
    if _ADVISORY(title) and not negative:
        return "important", "대응 권고·보안 조치 관련 보도"
    if _INCIDENT(title) and (not negative or _CONCRETE(title)):
        return "important", "침해사고·위협 관련 보도"
    if negative:
        return "normal", "가정·미확인·부인 표현 포함"
    return "normal", "제목에 긴급 대응 단서 부족"

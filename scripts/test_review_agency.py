"""게시물 경로와 세 가지 공공기관 양식의 오프라인 회귀 시험."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import review_agency as agency


KISA = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=101"
GUIDE = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000127&menuNo=205021&nttId=101"
PIPC = "https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=101"
IDS = '<input type="hidden" name="nttId" value="101"><input name="bbsId" value="{}">'
BODY = """<p>기관이 안내한 제품별 업데이트 대상 및 적용 일정을 확인합니다.</p>
          <div><a href="https://example.org/info;jsessionid=abc">제품 안내</a></div>"""
NOTICE = IDS.format("B0000133") + """
<div class="b_title"><h2>업데이트 공지</h2><span>2026-12-21</span></div>
<div class="content_html"><div>취약점(CVE-2026-12345)</div>
<table><tr><td>CVE-2026-12345</td><td>수정 버전 11.1</td></tr></table>
""" + BODY + """</div><div>다음글 12</div>"""
GUIDANCE = IDS.format("B0000127") + """
<h1 class="b_title">안내서 개정본</h1><time>2025-08-29</time>
<dl><dt>조회수</dt><dd>98</dd></dl>
<a onclick="fileDown('transient')"><span>개정.pdf</span></a>
<div class="content_html">""" + BODY + """</div>"""
PRESS = IDS.format("BS074") + """
<table><tr><th>제목</th><td class="txt_ct">보도자료 제목</td></tr>
<tr><th>작성일</th><td>2026-12-24</td><th>조회수</th><td>7</td></tr>
<tr><td><div class="download">자료.pdf<span><a>다운로드</a></span></div></td></tr>
<tr><td class="tbl_cnts"><div>""" + BODY + """</div></td></tr></table>
<a>이전글</a>"""


def read(url, html):
    return agency.parse(url, html.encode(), None)


class AgencyTests(unittest.TestCase):
    def setUp(self):
        clock = patch.object(agency, "datetime")
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.now.return_value = datetime(2027, 1, 1, tzinfo=agency.KST)

    def test_only_public_board_articles_with_unambiguous_ids(self):
        invalid = [KISA.replace("https:", "http:"), KISA.replace(".kr/", ".kr.invalid/"),
                   KISA.replace("www.", "name@www."), KISA.replace("view.", "list."),
                   KISA.replace("B0000133", "000"), KISA + "&nttId=", PIPC + "&nttId=102",
                   PIPC.replace("101", "1e2")]
        links = "".join(f'<a href="{url}">무관한 링크</a>' for url in invalid)
        self.assertFalse(agency.sources("law/a.html", links))
        self.assertFalse(agency.sources("law/a.html", f'<!-- <a href="{KISA}">무시</a> -->'))

    def test_canonical_urls_ignore_search_params_and_keep_board_distinct(self):
        urls = [KISA, KISA.replace("?", "?searchCnd=x&").replace("&", "&amp;"),
                PIPC.replace("pipc.", "www.pipc.").replace("mCode=C020010000&", ""), GUIDE]
        html = "".join(f'<a href="{url}">원문</a>' for url in urls)
        self.assertCountEqual(agency.sources("law/a.html", html).values(), [KISA, PIPC, GUIDE])

    def test_data_based_weekly_with_no_visible_links(self):
        with TemporaryDirectory() as tmp, patch.object(agency, "WEEKS", Path(tmp)):
            (Path(tmp) / "2026-12-21.json").write_text(
                '{"items":[{"sources":[{"url":"' + KISA + '"},{"url":""}]}]}', encoding="utf-8")
            weekly = "kisa-cert/kisa_weekly_2026-12-21_public.html"
            self.assertEqual(list(agency.sources(weekly, "").values()), [KISA])
            self.assertFalse(agency.sources("../" + weekly, ""))

    def test_notice_counts_visible_unique_cves_and_tracks_reference_targets(self):
        before = read(KISA, NOTICE)
        self.assertEqual(before[1], "게시 2026-12-21 · 본문에 CVE-2026-12345 표기")
        self.assertNotIn("업데이트 공지", before[1])
        self.assertNotEqual(before, read(KISA, NOTICE.replace("11.1", "11.2")))
        self.assertNotEqual(before, read(KISA, NOTICE.replace("/info", "/CVE-2026-9999")))
        self.assertEqual(before[1], read(KISA, NOTICE.replace("/info", "/CVE-2026-9999"))[1])
        self.assertIn("번호 2개", read(KISA, NOTICE.replace("12345", "7777", 1))[1])
        noise = NOTICE.replace("abc", "new").replace("다음글 12", "다음글 13").replace(
            "적용", "<script>timestamp()</script>적용")
        self.assertEqual(before, read(KISA, noise))

    def test_guide_registration_date_is_separate_from_attachment_name(self):
        before = read(GUIDE, GUIDANCE)
        self.assertEqual(before[1], "게시 2025-08-29 · 첨부 파일명 1건")
        self.assertEqual(before, read(GUIDE, GUIDANCE.replace("98", "111").replace("transient", "other")))
        self.assertNotEqual(before, read(GUIDE, GUIDANCE.replace("개정.pdf", "재개정.pdf")))

    def test_press_release_ignores_views_and_neighbours(self):
        before = read(PIPC, PRESS)
        self.assertEqual(before[1], "게시 2026-12-24 · 첨부 파일명 1건")
        self.assertEqual(before, read(PIPC, PRESS.replace(">7<", ">8<").replace("이전글", "바뀐 글")))
        for token in ("보도자료 제목", "2026-12-24", "기관이 안내한", "자료.pdf"):
            self.assertIn(token, before[0])

    def test_future_publication_date_rejected_until_midnight_kst(self):
        self.clock.now.side_effect = lambda zone: datetime(
            2026, 12, 20, 14, 59, tzinfo=timezone.utc).astimezone(zone)
        with self.assertRaises(ValueError):
            read(KISA, NOTICE)
        self.clock.now.side_effect = lambda zone: datetime(
            2026, 12, 20, 15, 0, tzinfo=timezone.utc).astimezone(zone)
        self.assertIn("2026-12-21", read(KISA, NOTICE)[1])

    def test_wrong_article_error_shell_truncation_invalid_day_and_duplicate_fields_fail(self):
        for html in ("오류 화면", NOTICE.replace("101", "102"), NOTICE.replace("B0000133", "B0000127"),
                     NOTICE.split("</table>")[0], NOTICE.replace("12-21", "02-31"),
                     NOTICE + '<div class="content_html">중복</div>'):
            with self.assertRaises(ValueError):
                read(KISA, html)
        with self.assertRaises(ValueError):
            read(PIPC, PRESS.replace("작성일", "조회수"))


if __name__ == "__main__":
    unittest.main()

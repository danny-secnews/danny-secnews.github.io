"""실제 법문을 복제하지 않는 현행판·조문 대조 시험."""
import unittest
from unittest.mock import Mock

import review_law


def page(fields, content=""):
    inputs = "".join(f'<input type="hidden" id="{key}" value="{val}">' for key, val in fields.items())
    return f"<html><body>{inputs}{content}</body></html>".encode()


def article(code, title):
    return (f'<div class="lawcon"><p><label for="Y{code}"> {title}(시험조문) </label>'
            '① 적용 기준과 점검 대상을 확인합니다.</p><p>② 변경 이력을 보관합니다.</p>'
            '<div class="rule_area"><div>동적 메뉴</div></div></div>')


class LawReviewTests(unittest.TestCase):
    def setUp(self):
        sources = review_law.sources("law/2026-09-11-pipa-amendment.html", "")
        self.url = sources["개인정보 보호법 제34조·제28조의7"]
        common = dict(lsId="011357", lsNm="개인정보 보호법", lsiSeq="12345", ancNo="10203")
        self.head = dict(common, frm_efYd="20240301", frm_lsiSeq="12345", nwYn="Y",
                         frm_joNo="0034", frm_joBrNo="00")
        self.body = dict(common, efYd="20240301", nwYnValue="Y")
        self.articles = article("003400", "제34조") + article("002807", "제28조의7")

    def parse(self, content):
        fetch = Mock(return_value=page(self.body, content))
        result = review_law.parse(self.url, page(self.head), fetch)
        fetch.assert_called_once_with("https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202"
                                      "&efYd=20240301&lsiSeq=12345")
        return result

    def test_scoped_sources(self):
        self.assertFalse(review_law.sources("law/new.html", "<a>개인정보 보호법</a>"))
        self.assertFalse(review_law.sources("kisa-cert/old.html", ""))
        refs = {label: url for report in review_law.REPORTS
                for label, url in review_law.sources(report, "").items()}
        self.assertEqual(len(set(refs.values())), len(review_law.GROUPS))
        self.assertTrue(all(url.startswith("https://www.law.go.kr/") and "?" not in url for url in refs.values()))

    def test_scope_and_normalization(self):
        body, summary = self.parse(self.articles)
        self.assertEqual(summary, "법령 시행 2024-03-01 · 법률 제10203호")
        self.assertNotIn("동적 메뉴", body)
        self.assertIn("제28조의7", body)
        noisy = self.articles.replace("① ", "①\n    ").replace("동적 메뉴", "개정 안내")
        self.assertEqual(self.parse(noisy + article("004200", "제42조"))[0], body)
        self.assertNotEqual(self.parse(self.articles.replace("보관", "점검"))[0], body)

    def test_reject_stale_or_untrusted_landing_page_before_fetch(self):
        fetch = Mock()
        for field, value in (("nwYn", "N"), ("frm_efYd", "20990101"), ("frm_efYd", "20241232"),
                             ("lsId", "000030"), ("frm_joBrNo", "09"), ("ancNo", "1<bad>"),
                             ("frm_lsiSeq", "12346"), ("lsiSeq", "12345&foo")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                review_law.parse(self.url, page({**self.head, field: value}), fetch)
        with self.assertRaises(ValueError):
            review_law.parse(self.url + "?other", page(self.head), fetch)
        fetch.assert_not_called()

    def test_disagreeing_body_version(self):
        for field, value in (("nwYnValue", ""), ("efYd", "20231231"), ("lsNm", "다른 법"),
                             ("lsiSeq", "000001"), ("ancNo", "10000")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                review_law.parse(self.url, page(self.head), lambda _: page({**self.body, field: value}, self.articles))

    def test_reject_shell_duplicate_and_partial_law(self):
        for content in ("", article("003400", "제34조"), self.articles * 2,
                        self.articles.replace("제34조", "제34조의2"), self.articles[:-8]):
            with self.assertRaises(ValueError):
                self.parse(content)
        with self.assertRaises(ValueError):
            review_law.parse(self.url, page(self.head), lambda _: page(self.body, self.articles)[:-16])

import unittest
import unicodedata

from news_identity import key, relation, title_key


KISA = "https://www.boho.or.kr/kr/bbs/view.do"
PIPC = "https://www.pipc.go.kr/np/cop/bbs/selectBoardArticle.do"
NEWS = "https://www.boannews.com/news/articleView.html"
DAILY = "https://www.dailysecu.com/news/articleView.html"


class ArticleKeys(unittest.TestCase):
    def test_official_ids_ignore_search_page_and_trackers(self):
        direct = KISA + "?bbsId=B0000133&nttId=73351"
        rss = KISA + "?searchCnd=&bbsId=B0000133&searchWrd=&menuNo=205020&pageIndex=1&categoryCode=&nttId=73351"
        self.assertEqual(key(direct), key(rss))
        self.assertEqual(key(direct), key(KISA + "?pageIndex=2&nttId=73351&bbsId=B0000133&utm_medium=rss"))
        a = PIPC + "?bbsId=BS074&mCode=C020010000&nttId=12759"
        b = PIPC.replace("www.", "") + "?nttId=12759&bbsId=BS074"
        self.assertEqual(key(a), key(b))

    def test_distinct_posts_and_boards(self):
        article = KISA + "?bbsId=B0000133&nttId=73351"
        for other in [article.replace("B0000133", "B0000127"), article.replace("73351", "73352"),
                      article.replace("view.do", "list.do"), article + "&lang=en",
                      article + "&nttId=73352", article + "&bbsId=B0000133",
                      article.replace("www.boho.or.kr", "www.boho.or.kr.example.org")]:
            self.assertNotEqual(key(article), key(other), other)

    def test_publisher_id_is_scoped_to_publisher(self):
        for url in NEWS, DAILY:
            canonical = url + "?idxno=751"
            alternate = url.replace("https://www.", "http://") + "?view_type=sm&idxno=751&sc_section_code=S1N2"
            self.assertEqual(key(canonical), key(alternate))
            for variant in ["&idxno=750", "&page=2", "&rev=2", "&lang=ko", "#part-2"]:
                self.assertNotEqual(key(canonical), key(canonical + variant))
        self.assertNotEqual(key(NEWS + "?idxno=751"), key(DAILY + "?idxno=751"))

    def test_generic_strips_only_known_tracking(self):
        plain = "https://news.example.org/Story?source=abc&ref=42&lang=ko"
        tagged = "https://News.EXAMPLE.org:443/Story?utm_source=mail&source=abc&FBCLID=x&ref=42&lang=ko&gclid=y"
        self.assertEqual(key(plain), key(tagged))
        for other in [plain.replace("Story", "story"), plain.replace("https", "http"),
                      plain.replace(".org/", ".org:444/"), plain.replace("//", "//www."),
                      plain.replace("?source", "/?source"), plain + "&ref=1", plain + "&empty="]:
            self.assertNotEqual(key(plain), key(other))

    def test_repeated_values_encoded_paths_and_spa_fragments(self):
        base = "https://news.example.org"
        for a, b in [("/eng%2Fnews", "/eng/news"), ("/?id=10&id=20", "/?id=20&id=10"),
                     ("/?id=A+B", "/?id=A%2BB"), ("/#/a", "/#/b"),
                     ("/#/read?id=2", "/#/read?id=3"), ("/#p.1", "/#p.2")]:
            self.assertNotEqual(key(base + a), key(base + b))
        self.assertEqual(key(base + "/?utm_medium=mail#/a"), key(base + "/#/a"))

    def test_untrusted_or_absent_links_do_not_bind_unrelated_items(self):
        for url in ["", None, "/path", "javascript:alert(1)", "https://", "https://x:invalid/",
                    "https://u:p@x.example/a", "https://[broken", "https://exam\nple.org/"]:
            self.assertEqual(key(url), "")
            self.assertEqual(relation({"link": url}, {"link": url}), "new")


class ArticleRelations(unittest.TestCase):
    def setUp(self):
        self.article = {"title": "보안 권고… 업데이트 1.2", "link": DAILY + "?idxno=209540",
                        "cves": ["CVE-2026-1234", "CVE-2026-1235"]}

    def test_same_cves_or_title_do_not_prove_identity(self):
        self.assertEqual(relation(None, self.article), "new")
        for url in [NEWS + "?idxno=209540", DAILY + "?idxno=209541"]:
            self.assertEqual(relation(self.article, dict(self.article, link=url)), "new")

    def test_presentation_only_changes(self):
        variant = dict(self.article, title=unicodedata.normalize("NFD", "  보안   권고... 업데이트 1.2 "),
                       link=self.article["link"] + "&utm_source=rss",
                       cves=["CVE-2026-1235", "cve-2026-1234", "CVE-2026-1235"],
                       published="2027-01-01", highlight=True, source="분야별 피드")
        self.assertEqual(relation(self.article, variant), "repeat")
        self.assertEqual(relation({"link": NEWS, "title": "A"},
                                  {"link": NEWS, "title": "A", "cves": None}), "repeat")

    def test_full_title_and_cve_changes(self):
        for change in [dict(title="보안 권고… 업데이트 12"), dict(title="보안 권고… 업데이트 1.2 철회"),
                       dict(cves=["CVE-2026-1234"]), dict(cves=[]),
                       dict(cves=self.article["cves"] + ["CVE-2026-1236"])]:
            self.assertEqual(relation(self.article, dict(self.article, **change)), "updated")
        long = "동일한 제목 " * 20
        self.assertNotEqual(title_key(long + "발표"), title_key(long + "취소"))


if __name__ == "__main__":
    unittest.main()

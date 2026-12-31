"""메모리에서 4주치 구독 자료와 사건별 변경 이력을 확인한다."""
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
import unittest
import xml.etree.ElementTree as ET

import hub

KISA = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&nttId=73340"
PIPC = "https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&nttId=12759"
START = date(2027, 1, 1)


def issue(offset, url=KISA, title="장비 업데이트", category="kisa"):
    day = (START + timedelta(days=offset)).isoformat()
    return {"date": day, "generated_at": day + "T07:54:00+09:00",
            "categories": [{"id": category, "items": [
                {"link": url, "title": title, "source": "기관 & 보안팀"}]}]}


def events(topic, link):
    return [dict(id=topic + "-" + kind, case_id=topic + "-case", topic=topic,
                 type=kind, title=kind, link=link, note="이력 & 확인",
                 date=(START + timedelta(days=n)).isoformat())
            for n, kind in enumerate(("original", "update", "correction", "withdrawal"))]


def items(xml):
    return ET.fromstring(xml).findall("channel/item")


def ids(xml):
    return [row.findtext("guid") for row in items(xml)]


class HubTests(unittest.TestCase):
    def setUp(self):
        self.desk = {"topics": [
            dict(id="device", kind="product", title="장비", keywords=["장비"]),
            dict(id="account", kind="policy", title="계정", keywords=["계정"])],
            "events": []}

    def test_fully_rebuilt_feeds_preserve_first_issue_for_four_weeks(self):
        archive = []
        for n in range(28):
            archive.insert(0, issue(n, KISA + f"&pageIndex={n}", f"장비 소식 {n}"))
            feeds = hub.channels(self.desk, archive)
            if n == 0:
                original = feeds["kisa"]
            with self.subTest(day=n + 1):
                self.assertEqual(feeds["kisa"], original)
                self.assertEqual(ids(feeds["device"]), ids(original))
        row, = items(original)
        self.assertEqual(row.find("guid").get("isPermaLink"), "false")
        self.assertEqual(row.findtext("title"), "장비 소식 0")
        self.assertEqual(parsedate_to_datetime(row.findtext("pubDate")).isoformat(), "2027-01-01T07:54:00+09:00")

    def test_tracking_links_share_original_but_marked_updates_remain(self):
        url = "https://example.org/news/1"
        original = issue(0, url)
        repeat = issue(1, url + "?utm_source=a")
        changed = issue(2, url, "장비 추가 패치")
        changed["categories"][0]["items"][0]["state"] = "updated"
        feeds = hub.channels(self.desk, [changed, repeat, original])
        self.assertEqual(len(set(ids(feeds["kisa"]))), 2)
        self.assertEqual(ids(feeds["device"]), ids(feeds["kisa"]))
        self.assertEqual(ids(feeds["kisa"])[1:], ids(hub.channels(self.desk, [original])["kisa"]))

    def test_article_identity_ignores_date_title_and_official_host_alias(self):
        a = hub.channels(self.desk, [issue(0, PIPC, "계정", "privacy")])
        b = hub.channels(self.desk, [issue(27, PIPC.replace("://", "://www.") + "&mCode=1", "계정 변경", "privacy")])
        self.assertEqual(ids(a["privacy"]), ids(b["privacy"]))
        self.assertNotEqual(ids(a["privacy"]), ids(hub.channels(self.desk, [issue(0)])["kisa"]))

    def test_same_source_corrections_and_withdrawals_have_separate_guids(self):
        self.desk["events"] = events("device", KISA) + events("account", PIPC)
        feeds = hub.channels(self.desk, [issue(0, KISA + "&pageIndex=1"),
                                         issue(1, PIPC, "계정", "privacy")])
        self.assertEqual(len(set(ids(feeds["changes"]))), 8)
        for key, target in (("device", ["kisa", "domestic", "global"]), ("account", ["privacy"])):
            with self.subTest(key=key):
                rows = items(feeds[key])
                self.assertEqual([row.findtext("category") for row in rows], ["철회", "정정", "보강", "최초 공지"])
                self.assertEqual(len(set(ids(feeds[key]))), 4)
                self.assertTrue(set(ids(feeds[key])) <= set(ids(feeds["changes"])))
                for channel in hub.SECTIONS:
                    changes = set(ids(feeds[channel])) & set(ids(feeds[key]))
                    self.assertEqual(changes, set(ids(feeds[key])[:2]) if channel in target else set())
                self.assertEqual(len(items(feeds["kisa" if key == "device" else "privacy"])), 3)
        pages = hub.pages(self.desk)
        for key in ("device", "account"):
            page = pages[key + "/index.html"]
            self.assertEqual(page.count('<ol class="event-list">'), 1)
            self.assertLess(page.index(">철회<"), page.index(">정정<"))
            self.assertIn(f"../../feeds/{key}.xml", page)
        self.assertIn('href="../rss.xml"', pages["index.html"])
        self.assertNotIn("../feeds/all.xml", pages["index.html"])

    def test_event_suppresses_article_only_in_its_own_topic(self):
        self.desk["events"] = events("device", KISA)[:1]
        feeds = hub.channels(self.desk, [issue(0, KISA + "&pageIndex=1", "장비 계정 업데이트"),
                                         issue(1, KISA, "장비 계정 업데이트")])
        self.assertEqual(len(items(feeds["device"])), 1)
        self.assertEqual(ids(feeds["device"]), ids(feeds["changes"]))
        self.assertEqual(len(items(feeds["account"])), 1)
        self.assertEqual(ids(feeds["account"]), ids(feeds["kisa"]))
        self.assertNotEqual(ids(feeds["account"]), ids(feeds["device"]))

    def test_feed_window_keeps_fifty_distinct_newest_items(self):
        issues = [issue(i, f"https://example.org/{i}") for i in range(55)]
        feed = hub.channels(self.desk, issues + issues)["kisa"]
        self.assertEqual(len(set(ids(feed))), 50)
        self.assertEqual([i.findtext("link") for i in items(feed)],
                         [f"https://example.org/{i}" for i in range(54, 4, -1)])

    def test_html_and_xml_escape_untrusted_text_and_urls(self):
        title = '장비 <b>제목</b> & "따옴표"'
        records = events("device", KISA)[:1]
        records[0].update(title=title, note="<em>정정</em>")
        self.desk.update(events=records, topics=[dict(self.desk["topics"][0], title=title)])
        feeds = hub.channels(self.desk, [issue(0, title=title)])
        for feed in ("kisa", "device", "changes"):
            row, = items(feeds[feed])
            self.assertIn(title, row.findtext("title"))
            self.assertEqual(row.findtext("link"), KISA)
            self.assertIsNone(row.find("title/b"))
            self.assertIsNone(row.find("description/em"))
        for page in hub.pages(self.desk).values():
            self.assertNotIn("<b>제목</b>", page)
            self.assertNotIn("<em>정정</em>", page)
            self.assertIn("&lt;b&gt;제목&lt;/b&gt; &amp; &quot;따옴표&quot;", page)
            self.assertIn("&amp;nttId=", page)

    def test_reject_invalid_addresses_and_reserved_topic_names(self):
        for address in ("javascript:void(0)", "//example.org/article", "https://user@example.org/a"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                hub.external(address)
        for key in ("../other", "privacy", "changes"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                hub.pages({"topics": [dict(self.desk["topics"][0], id=key)], "events": []})


if __name__ == "__main__":
    unittest.main()

"""가상 RSS와 지난 발행본을 사용해 수집부터 공개용 데이터까지 함께 검증한다."""
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from html import escape
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import collect


NOW = datetime(2027, 1, 1, 8, tzinfo=collect.KST)
BASE = "https://news.example.org/"
A = {"name": "가 매체 일반", "publisher": "가 매체", "url": BASE + "all?private=feed-only"}
B = {"name": "가 매체 정책", "publisher": "가 매체", "url": BASE + "policy"}
C = {"name": "나 매체", "url": "https://other.example.org/news"}
GOV = {"name": "기관 소식", "publisher": "기관", "url": "https://gov.example.org/rss", "official": True}


def category(name, *feeds, **options):
    return {"id": name, "name": name, "feeds": list(feeds), **options}


def article(link, title, summary="", minutes=0):
    stamp = (NOW - timedelta(minutes=minutes)).isoformat()
    return (f"<item><title>{escape(title)}</title><link>{escape(link)}</link>"
            f"<description>{escape(summary)} internal-only</description>"
            f"<pubDate>{stamp}</pubDate></item>")


class NewsQualityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def issue(self, days_ago, *items):
        day = str(NOW.date() - timedelta(days=days_ago))
        data = {"date": day, "categories": [{"id": "domestic", "items": list(items)}]}
        (self.folder / (day + ".json")).write_text(json.dumps(data), encoding="utf-8")
        return day

    def run_feeds(self, docs, *categories, limit=12):
        calls = []

        def fetch(url, *, report):
            calls.append(url)
            report.update(status="ok", attempts=1, http_status=200)
            return ("<rss><channel>" + "".join(docs[url]) + "</channel></rss>").encode()

        config = {"site": {"max_items_per_category": limit},
                  "categories": list(categories) or [category("domestic", A)]}
        output = io.StringIO()
        with patch.object(collect, "fetch", fetch), redirect_stdout(output):
            data = collect.collect(config, NOW, data_dir=self.folder)
        self.assertCountEqual(calls, docs.keys())
        items = [row for cat in data["categories"] for row in cat["items"]]
        self.assertEqual(len(items), data["total"])
        self.assertEqual(data["total"], sum(r["included"] for r in data["sources"]))
        public = json.dumps(data, ensure_ascii=False) + output.getvalue()
        for marker in ("feed-only", "internal-only", '"summary"', '"_report"', '"published_dt"'):
            self.assertNotIn(marker, public)
        return data, items, calls

    def test_seven_day_window_crosses_year_and_ignores_today(self):
        for age in (0, 1, 7, 8):
            self.issue(age, {"link": BASE + str(age), "title": "공지"})
        docs = {A["url"]: [article(BASE + str(age), "공지") for age in (0, 1, 7, 8)]}
        data, items, _ = self.run_feeds(docs)
        self.assertCountEqual([item["link"] for item in items], [BASE + "0", BASE + "8"])
        self.assertTrue(all(i["state"] == "new" and "previous" not in i for i in items))
        self.assertCountEqual([i["previous"] for i in data["repeated"]], ["2026-12-31", "2026-12-25"])
        self.assertTrue(all(i["state"] == "repeat" and i["cat"] == "domestic" for i in data["repeated"]))
        self.assertEqual(self.run_feeds(docs)[0], data)

    def test_dated_history_mismatch_stops_before_fetch(self):
        path = self.folder / "2026-12-31.json"
        path.write_text('{"date": "2026-12-30", "categories": []}', encoding="utf-8")
        with patch.object(collect, "fetch") as fetch:
            with self.assertRaises(ValueError):
                collect.collect({"site": {}, "categories": [category("domestic", A)]},
                                NOW, data_dir=self.folder)
            fetch.assert_not_called()

    def test_latest_issue_overrides_older_title_and_cve_order_is_ignored(self):
        self.issue(5, {"link": BASE + "1", "title": "처음 제목"})
        prior = self.issue(2,
                           {"link": BASE + "1", "title": "새 제목"},
                           {"link": BASE + "2", "title": "기록", "cves": ["CVE-2026-0001"]},
                           {"link": BASE + "3", "title": "수정… 안내",
                            "cves": ["CVE-2026-0002", "CVE-2026-0001"]})
        docs = {A["url"]: [
            article(BASE + "1?utm_source=rss", "처음 제목"),
            article(BASE + "2", "기록", "CVE-2026-0001 CVE-2026-0002"),
            article(BASE + "3", "수정...  안내", "cve-2026-0001 CVE-2026-0002"),
        ]}
        data, items, _ = self.run_feeds(docs)
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i["previous"] == prior and i["state"] == "updated" for i in items))
        self.assertEqual(data["repeated"][0]["link"], BASE + "3")
        self.assertEqual(data["sources"][0]["included"], 2)

    def test_repeated_item_does_not_fill_a_slot_or_fall_back_to_another_category(self):
        self.issue(1, {"link": BASE + "1", "title": "재게시"})
        data, items, _ = self.run_feeds(
            {A["url"]: [article(BASE + "1", "재게시", "개인정보")]},
            category("privacy", A, require_keywords=["개인정보"]), category("domestic", A))
        self.assertEqual(items, [])
        self.assertEqual(data["total"], 0)
        self.assertEqual([r["cat"] for r in data["repeated"]], ["privacy"])
        self.assertEqual(data["sources"][0]["recent"], 1)

    def test_latest_normalized_link_wins_and_original_url_remains_public(self):
        old = "http://boannews.com/news/articleView.html?idxno=11&view_type=pc"
        new = "https://www.boannews.com/news/articleView.html?utm_source=rss&idxno=11"
        data, items, calls = self.run_feeds(
            {A["url"]: [article(old, "처음 제목", minutes=40)],
             B["url"]: [article(new, "수정한 제목", minutes=10)]},
            category("domestic", A, B))
        self.assertEqual(calls, [A["url"], B["url"]])
        self.assertEqual([r["included"] for r in data["sources"]], [0, 1])
        self.assertEqual([i["link"] for i in items], [new])
        self.assertEqual(items[0]["identity"], "https://www.boannews.com/news/articleView.html?idxno=11")
        self.assertEqual(items[0]["source"], B["name"])

    def test_older_repeat_in_first_category_does_not_hide_a_newer_update(self):
        original = BASE + "story"
        new = original + "?utm_source=wire"
        prior = self.issue(1, {"link": original, "title": "개인정보 관련 발표"})
        for first_age in (130, 2):
            with self.subTest(first_age=first_age):
                docs = {A["url"]: [article(original, "개인정보 관련 발표", minutes=first_age)],
                        B["url"]: [article(new, "조사 결과 추가 발표", minutes=2)]}
                data, items, _ = self.run_feeds(docs, category("privacy", A, require_keywords=["개인정보"]),
                                               category("domestic", B))
                self.assertEqual(data["repeated"], [])
                self.assertEqual([r["included"] for r in data["sources"]], [0, 1])
                self.assertEqual([i["link"] for i in items], [new])
                self.assertEqual((items[0]["title"], items[0]["state"], items[0]["previous"]),
                                 ("조사 결과 추가 발표", "updated", prior))

    def test_distinct_urls_preserved_even_with_identical_or_long_titles(self):
        prefix = "보안 업데이트 안내 " * 8
        self.issue(1, {"link": BASE + "3", "title": prefix + "1.2"})
        data, items, _ = self.run_feeds({A["url"]: [
            article(BASE + "1", prefix + "1.2"), article(BASE + "2", prefix + "1.2"),
            article(BASE + "3", prefix + "1.3"),
        ]})
        self.assertEqual(data["total"], 3)
        self.assertEqual({i["link"]: i["state"] for i in items},
                         {BASE + "1": "new", BASE + "2": "new", BASE + "3": "updated"})

    def test_category_and_title_filters_are_independent_without_summary_urgency(self):
        private = dict(A, require_title_keywords=["정책"])
        agency = dict(GOV, bypass_filter=True, require_title_keywords=["GDPR"])
        docs = {
            A["url"]: [article(BASE + "1", "정책 논의", "개인정보 실제 악용 중 긴급 패치 CVE-2026-7777"),
                       article(BASE + "2", "의견 모집", "정책 개인정보"),
                       article(BASE + "3", "정책 자료")],
            GOV["url"]: [article(BASE + "4", "gdpr consultation"), article(BASE + "5", "연말 인사")],
        }
        data, items, _ = self.run_feeds(
            docs, category("privacy", private, agency, require_keywords=["개인정보"]),
            category("domestic", A))
        self.assertEqual([r["included"] for r in data["sources"]], [3, 1])
        self.assertCountEqual([i["title"] for i in data["categories"][0]["items"]],
                              ["정책 논의", "gdpr consultation"])
        row = next(i for i in items if i["link"] == BASE + "1")
        self.assertEqual(row["cves"], ["CVE-2026-7777"])
        self.assertEqual(row["priority"], "normal")
        self.assertFalse(row["highlight"])

    def test_two_sections_of_one_publisher_do_not_crowd_out_another_outlet(self):
        docs = {A["url"]: [article(BASE + "1", "첫 기사")],
                B["url"]: [article(BASE + "2", "두 번째 기사", minutes=1)],
                C["url"]: [article(BASE + "3", "세 번째 기사", minutes=5)]}
        data, items, _ = self.run_feeds(docs, category("domestic", A, B, C), limit=2)
        self.assertCountEqual([i["publisher"] for i in items], ["가 매체", "나 매체"])
        self.assertEqual([r["included"] for r in data["sources"]], [1, 0, 1])

    def test_tied_candidates_favor_publisher_absent_from_first_category(self):
        docs = {A["url"]: [article(BASE + "1", "정책 소식")],
                B["url"]: [article(BASE + "2", "국내 소식")],
                C["url"]: [article(BASE + "3", "다른 국내 소식")]}
        data, items, _ = self.run_feeds(docs, category("privacy", A),
                                       category("domestic", B, C), limit=1)
        self.assertEqual([i["publisher"] for i in items], ["가 매체", "나 매체"])
        self.assertEqual([r["included"] for r in data["sources"]], [1, 0, 1])

    def test_urgent_items_take_precedence_and_official_source_gets_next_slot(self):
        docs = {A["url"]: [article(BASE + "1", "긴급 보안 패치 배포", minutes=15),
                           article(BASE + "2", "취약점 실제 악용 확인", minutes=20)],
                C["url"]: [article(BASE + "3", "취약점 공개")],
                GOV["url"]: [article(BASE + "4", "기관 소식", minutes=30)]}
        categories = category("global", C, GOV, A)
        data, items, _ = self.run_feeds(docs, categories, limit=3)
        self.assertEqual([r["included"] for r in data["sources"]], [0, 1, 2])
        self.assertEqual([i["priority"] for i in items], ["urgent", "urgent", "normal"])
        self.assertTrue(items[-1]["official"])
        self.assertEqual(Counter(i["publisher"] for i in items), {"가 매체": 2, "기관": 1})
        self.assertTrue(all(i["highlight"] and i["reason"] for i in items[:2]))
        self.assertEqual([i["priority"] for i in self.run_feeds(docs, categories, limit=2)[1]],
                         ["urgent", "urgent"])

    def test_invalid_urls_do_not_suppress_valid_article_with_same_title(self):
        links = ["javascript:void(0)", "/article", "https://user@news.example.org/",
                 "https://news.example.org:99999/a", "https://bad host/", "https://[bad/",
                 "https://bad\\path/", BASE + "valid"]
        data, items, _ = self.run_feeds({A["url"]: [article(link, "공지") for link in links]})
        self.assertEqual([i["link"] for i in items], [BASE + "valid"])
        self.assertEqual(data["sources"][0]["included"], 1)


if __name__ == "__main__":
    unittest.main()

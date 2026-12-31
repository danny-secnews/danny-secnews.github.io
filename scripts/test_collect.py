"""원격 요청 없이 수집원 상태와 분류 결과를 함께 확인한다."""
import gzip
import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import collect


NOW = datetime(2026, 12, 31, 8, tzinfo=collect.KST)
URL = "https://example.org/feed?q=private-marker"
FEED = {"name": "자료", "url": URL}


def item(title, date="2026-12-31T07:00:00+09:00", summary=""):
    return (f"<item><title>{title}</title><link>https://example.org/story/{title}</link>"
            f"<pubDate>{date}</pubDate><description>{summary}</description></item>")


def rss(*items):
    return ("<rss><channel>" + "".join(items) + "</channel></rss>").encode()


class Response(io.BytesIO):
    status = 200

    def __init__(self, raw, encoding=""):
        super().__init__(raw)
        self.headers = {"Content-Encoding": encoding}


class SourceTests(unittest.TestCase):
    def run_collect(self, replies, categories=None, limit=12):
        config = {
            "site": {"lookback_hours": 30, "max_items_per_category": limit},
            "categories": categories or [{"id": "all", "name": "전체", "feeds": [FEED]}],
        }
        output = io.StringIO()
        with redirect_stdout(output), patch.object(collect.ssl, "create_default_context"), \
                patch.object(collect.urllib.request, "urlopen", side_effect=replies) as request:
            data = collect.collect(config, NOW)
        self.assertEqual(request.call_count, len(replies))
        self.assertNotIn("private-marker", output.getvalue() + json.dumps(data))
        self.assertEqual(data["total"], sum(row["included"] for row in data["sources"]))
        return data

    def test_shared_source_is_fetched_once_and_classified_twice(self):
        categories = [
            {"id": "privacy", "name": "정책", "feeds": [FEED], "require_keywords": ["정책"]},
            {"id": "local", "name": "국내", "feeds": [dict(FEED, name="일반 자료")]},
        ]
        raw = rss(item("공지", summary="정책 private-marker"),
                  item("취약점 긴급 패치", "2026-12-30T02:00:00+09:00", "CVE-2026-12345"),
                  item("일반"), item("이전", "2026-12-30T01:59:59+09:00"))
        data = self.run_collect([Response(raw)], categories, limit=1)
        self.assertEqual(data["sources"], [{
            "id": hashlib.sha256(URL.encode()).hexdigest()[:16],
            "name": "자료", "status": "ok", "http_status": 200, "attempts": 1,
            "parsed": 4, "recent": 3, "included": 2,
        }])
        first, second = [c["items"][0] for c in data["categories"]]
        self.assertEqual(first["title"], "공지")
        self.assertEqual(second["source"], "일반 자료")
        self.assertEqual(second["title"], "취약점 긴급 패치")
        self.assertEqual(second["priority"], "urgent")
        self.assertEqual(second["published"], "2026-12-30T02:00:00+09:00")
        self.assertEqual(second["cves"], ["CVE-2026-12345"])
        self.assertTrue(second["highlight"])
        for article in (first, second):
            self.assertFalse({"summary", "_report", "sort_key", "published_dt"} & article.keys())

    def test_healthy_empty_feeds_are_distinct_from_bad_documents(self):
        cases = [(rss(), "empty", 0), (b"<feed/>", "empty", 0),
                 (rss(item("이전", "2026-12-28")), "empty", 1),
                 (b"", "parse", 0), (b"<rss>", "parse", 0),
                 (b"<html><body>private-marker</body></html>", "parse", 0),
                 (rss("<item><title>No link</title></item>"), "parse", 0)]
        for raw, status, count in cases:
            with self.subTest(status=status, length=len(raw)):
                row, = self.run_collect([Response(raw)])["sources"]
                self.assertEqual((row["status"], row["parsed"], row["recent"]), (status, count, 0))
                self.assertEqual(row["http_status"], 200)

    def test_http_error_timeout_and_connectivity_failures(self):
        cases = [
            (lambda: HTTPError(URL, 503, "private-marker", {}, None), "http", 503),
            (lambda: TimeoutError("private-marker"), "timeout", None),
            (lambda: URLError(TimeoutError("private-marker")), "timeout", None),
            (lambda: URLError("private-marker"), "network", None),
            (lambda: Response(b"private-marker", "gzip"), "parse", 200),
        ]
        for error, status, code in cases:
            with self.subTest(status=status):
                row, = self.run_collect([error(), error()])["sources"]
                self.assertEqual((row["status"], row["http_status"], row["attempts"]), (status, code, 2))
                self.assertEqual((row["parsed"], row["recent"], row["included"]), (0, 0, 0))

    def test_retry_after_transient_failure_reports_success(self):
        raw = gzip.compress(rss(item("정상")))
        row, = self.run_collect([HTTPError(URL, 429, "private-marker", {}, None),
                                Response(raw, "gzip")])["sources"]
        self.assertEqual((row["status"], row["attempts"], row["http_status"]), ("ok", 2, 200))

    def test_board_layout_error_does_not_drop_other_sources(self):
        feeds = [dict(FEED, type="board"), {"name": "다른 자료", "url": "https://example.org/other"}]
        categories = [{"id": "all", "name": "전체", "feeds": feeds}]
        data = self.run_collect([Response(b"<html/>"), Response(rss(item("기사")))], categories)
        self.assertEqual([s["status"] for s in data["sources"]], ["parse", "ok"])
        self.assertEqual(data["total"], 1)

    def test_same_article_in_multiple_sources_only_counts_once(self):
        categories = [{"id": "all", "name": "전체",
                       "feeds": [FEED, {"name": "다른 자료", "url": "https://example.org/second"}]}]
        data = self.run_collect([Response(rss(item("기사"))), Response(rss(item("기사")))], categories)
        self.assertEqual([(s["status"], s["recent"], s["included"]) for s in data["sources"]],
                         [("ok", 1, 1), ("ok", 1, 0)])

    def test_failed_reused_source_is_not_requested_again(self):
        categories = [{"id": name, "name": name, "feeds": [FEED]} for name in ("정책", "국내")]
        data = self.run_collect([TimeoutError(), TimeoutError()], categories)
        row, = data["sources"]
        self.assertEqual((row["status"], row["attempts"], data["total"]), ("timeout", 2, 0))

    def test_dated_board_and_atom(self):
        feeds = [dict(FEED, type="board"), {"name": "Atom", "url": "https://example.org/atom"}]
        categories = [{"id": "all", "name": "전체", "feeds": feeds}]
        board = '<a href="/view?nttId=3">공지사항 안내</a> 2026.12.30'.encode()
        atom = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom</title>'
                b'<link href="https://example.org/article"/></entry></feed>')
        data = self.run_collect([Response(board), Response(atom)], categories)
        self.assertEqual(data["total"], 2)
        items = data["categories"][0]["items"]
        self.assertEqual(items[0]["published"], NOW.isoformat())
        self.assertEqual(items[1]["published"], "2026-12-30T23:59:00+09:00")


if __name__ == "__main__":
    unittest.main()

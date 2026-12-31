"""발행일과 원문 공개 범위를 임시 사이트에서 확인한다."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import search_index


class SearchIndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.docs = self.root / "docs"
        self.data = self.docs / "data"
        self.data.mkdir(parents=True)
        self.base = "https://example.org"
        self.write(self.root / "feeds.json", {"site": {"base_url": self.base}})
        self.write(self.data / "manifest.json", {"items": []})
        self.days = []
        self.issue("2027-01-01")

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def issue(self, day, link="https://news.example.org/item"):
        self.days.append({"date": day})
        self.write(self.data / "archive.json", self.days)
        article = dict(title="제품 공지", source="테스트", link=link, summary="기사 내부 필드")
        self.write(self.data / f"{day}.json", {
            "date": day, "categories": [{"id": "kisa", "items": [article]}]
        })

    def records(self):
        return {k: json.loads(v) for k, v in search_index.build(self.docs, self.base).items()}

    def test_rolling_365_days_include_first_day_only(self):
        self.issue("2026-01-01")
        self.issue("2026-01-02")
        records = self.records()
        self.assertEqual(records["catalog.json"]["from"], "2026-01-02")
        self.assertEqual([i["date"] for i in records["2026-01.json"]], ["2026-01-02"])
        self.assertEqual(records["catalog.json"]["to"], "2027-01-01")

    def test_same_url_preserves_issue_dates_and_excludes_feed_summary(self):
        self.issue("2026-12-31")
        records = self.records()
        previous, current = records["2026-12.json"][0], records["2027-01.json"][0]
        self.assertEqual(previous["link"], current["link"])
        self.assertNotEqual(previous["date"], current["date"])
        self.assertNotIn("summary", current)
        self.assertEqual((previous["state"], current["state"]), ("new", "repeat"))
        self.assertEqual(current["previous"], previous["date"])
        self.assertEqual(current["publisher"], "테스트")
        self.assertEqual(current["priority"], "normal")

    def test_only_public_reports_within_period(self):
        folder = self.docs / "kisa-cert"
        folder.mkdir()
        (folder / "review.html").write_text(
            "<html><head><style>hidden</style></head><body><h2>제품 ServiceNow</h2>"
            "<p>CVE-2026-11111을 확인합니다.</p><script>secret</script></body></html>", encoding="utf-8")
        entry = dict(cat="kisa-cert", title="주간 자료", url="kisa-cert/review.html", date="2026-12-30")
        self.write(self.data / "manifest.json", {"items": [
            entry, dict(entry, date="2027-01-02", url="kisa-cert/future.html"),
            dict(entry, cat="daily", url="daily/2026-12-30.html")]})
        item, = self.records()["2026-12.json"]
        self.assertEqual(item["cat"], "report")
        self.assertEqual(item["link"], self.base + "/kisa-cert/review.html")
        self.assertEqual(item["cves"], ["CVE-2026-11111"])
        self.assertIn("servicenow", item["terms"])
        self.assertNotRegex(item["terms"], "hidden|secret")

    def test_untrusted_url_not_indexed(self):
        self.issue("2027-01-01", "javascript:alert(0)")
        self.assertEqual(self.records()["2027-01.json"], [])
        self.assertFalse(search_index.safe_url("https://name:secret@example.org/"))

    def test_published_report_before_morning_issue(self):
        self.days.clear()
        self.issue("2026-12-31")
        folder = self.docs / "law"
        folder.mkdir()
        (folder / "cloud.html").write_text("<p>국외이전</p>", encoding="utf-8")
        self.write(self.data / "manifest.json", {"latest": "2027-01-01", "items": [
            dict(cat="law", title="클라우드", url="law/cloud.html", date="2027-01-01")]})
        records = self.records()
        self.assertEqual(records["catalog.json"]["to"], "2027-01-01")
        self.assertEqual(records["2027-01.json"][0]["title"], "클라우드")

    def test_inconsistent_issue_rejected(self):
        self.write(self.data / "2027-01-01.json", {"date": "2026-12-31"})
        with self.assertRaises(ValueError):
            self.records()

    def test_manifest_does_not_allow_path_outside_its_category(self):
        self.write(self.data / "manifest.json", {"items": [
            dict(cat="law", title="자료", url="law/%2E%2E/private.html", date="2026-12-30")]})
        with self.assertRaises(ValueError):
            self.records()

    def test_check_is_read_only_and_crlf_is_portable(self):
        with patch.object(search_index, "ROOT", self.root), patch.object(sys, "argv", ["script", "--check"]), \
                patch("builtins.print"):
            self.assertEqual(search_index.main(), 1)
            self.assertFalse((self.data / "search").exists())
            with patch.object(sys, "argv", ["script"]):
                self.assertEqual(search_index.main(), 0)
            path = self.data / "search/2027-01.json"
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(search_index.main(), 0)
            path.write_bytes(b"[]")
            self.assertEqual(search_index.main(), 1)
            self.assertEqual(path.read_bytes(), b"[]")


if __name__ == "__main__":
    unittest.main()

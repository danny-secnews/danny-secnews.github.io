"""과거 리포트와 공식 원문 보완 구간을 다시 생성해 확인한다."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from kisa import reviews

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(reviews.DATA.read_bytes())

    def test_all_pages_match(self):
        names = {**reviews.LEGACY, "2026-09-28": "kisa_weekly_2026-09-28_public.html"}
        self.assertEqual(set(names), set(self.data))
        for day, name in names.items():
            with self.subTest(week=day):
                page = (ROOT / "docs/kisa-cert" / name).read_text(encoding="utf-8")
                self.assertEqual(page.count(reviews.START), 1)
                self.assertEqual(page, reviews.with_review(page, day))
                self.assertIn(reviews.panel(self.data[day]), page)
                self.assertLess(page.index(reviews.END), page.index("1. 한눈에 보기"))

    def test_unsafe_link_or_missing_evidence(self):
        for key, value in [("links", []), ("links", [["원문", "javascript:void(0)"]]),
                           ("links", [["원문", "https://user@example.org"]]), ("proof", "")]:
            with self.subTest(field=key):
                issue = deepcopy(self.data["2026-09-28"])
                issue["rows"][0][key] = value
                with self.assertRaises(ValueError):
                    reviews.panel(issue)

    def test_labels_are_text_and_other_issues_unchanged(self):
        self.assertIn("&lt;test&gt;", reviews.source("<test>", "https://example.com/"))
        self.assertEqual(reviews.with_review("원문", "2026-12-21"), "원문")

    def test_does_not_overwrite_damaged_markers(self):
        with self.assertRaises(ValueError):
            reviews.with_review(reviews.START + "문서", "2026-09-21")

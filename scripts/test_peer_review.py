import json
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urljoin

import peer_review as peer

TODAY = "2027-01-01"
NEXT = "2027-02-01"
SAMPLE = peer.SITES["dailysecu"]


def sample(url, *, omit="", extra="", outside="", reverse=False):
    if url.endswith("/robots.txt"):
        return "User-agent: *\nAllow: /"
    _, _, marker, labels = next(site for site in peer.SITES.values() if url == site[1])
    links = [f'<a href="{path}">Untrusted</a>' for label, path in labels.items() if label != omit]
    if reverse:
        links.reverse()
    return f'<html><title>{marker}</title><nav>{"".join(links)}{extra}</nav>{outside}</html>'


class TestPeers(unittest.TestCase):
    def test_start_then_reorder_or_replace_articles(self):
        baseline, _, count = peer.review({}, TODAY, sample)
        self.assertEqual(count, len(peer.SITES))
        self.assertTrue(all(len(v["links"]) == 4 for v in baseline.values()))
        changed = lambda u: sample(u, reverse=True, outside='<a href="/news/345">New story</a>')
        current, report, _ = peer.review(baseline, NEXT, changed)
        self.assertEqual(report.count("| 동일 |"), count)
        self.assertNotIn("Untrusted", report)
        self.assertNotIn("New story", report)
        self.assertNotIn("/news/", json.dumps(current))

    def test_changed_named_and_new_unnamed_path(self):
        baseline, _, _ = peer.review({}, TODAY, sample)

        def changed(url):
            return sample(url, omit="알림", extra='<a href="/topic/new">secret</a>') if url == SAMPLE[1] else sample(url)

        after, report, _ = peer.review(baseline, NEXT, changed)
        self.assertIn("보이지 않는 링크 알림", report)
        self.assertIn("탐색 경로 변경 · 4개 → 4개", report)
        self.assertEqual(report.count("| 동일 |"), len(peer.SITES) - 1)
        self.assertNotIn("secret", report)
        self.assertNotIn("/topic/new", json.dumps(after))
        self.assertIn("새로 확인된 링크 알림", peer.review(after, NEXT, sample)[1])

    def test_policy_disallows_without_page_request(self):
        called = []

        def blocked(url):
            called.append(url)
            return "User-agent: *\nDisallow: /"

        with self.assertRaises(PermissionError):
            peer.observe(SAMPLE, blocked)
        self.assertEqual(called, [urljoin(SAMPLE[1], "/robots.txt")])

    def test_partial_failure_retains_last_success_and_does_not_echo_errors(self):
        baseline, _, _ = peer.review({}, TODAY, sample)

        def broken(url):
            if url == SAMPLE[1]:
                raise TimeoutError("Do not render")
            return sample(url)

        state, report, count = peer.review(baseline, NEXT, broken)
        self.assertEqual(count, len(peer.SITES) - 1)
        self.assertEqual(state["dailysecu"], baseline["dailysecu"])
        self.assertIn(f"최근 성공 {TODAY} 유지", report)
        self.assertNotIn("Do not render", report)
        self.assertEqual(state["thn"]["date"], NEXT)

    def test_error_page_or_incomplete_html_never_replaces_state(self):
        baseline, _, _ = peer.review({}, TODAY, sample)
        for body in ("<html>captcha</html>", sample(SAMPLE[1])[:-8]):
            with self.subTest(body=body[:8]):
                current, _, count = peer.review(baseline, NEXT, lambda url: sample(url) if url.endswith(".txt") else body)
                self.assertEqual(current, baseline)
                self.assertEqual(count, 0)

    def test_fixed_urls_only_and_no_redirect(self):
        with patch.object(peer, "build_opener") as opener:
            for url in ["http://www.dailysecu.com/", "https://www.dailysecu.com.evil.invalid/",
                        "https://www.dailysecu.com/private", "https://127.0.0.1/robots.txt"]:
                with self.assertRaises(ValueError):
                    peer.download(url)
            opener.assert_not_called()
        self.assertIsNone(peer.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com/"))

    def test_untrusted_state_rejected(self):
        previous, _, _ = peer.review({}, TODAY, sample)
        previous["sharedit"]["links"] = ["[text](data:example)"]
        with self.assertRaises(ValueError):
            peer.review(previous, NEXT, sample)

    def test_cli_preserves_file_on_total_failure(self):
        with TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            output = Path(folder) / "peer.md"
            state.write_text("{}\n", encoding="utf-8")
            args = ["peer_review.py", "--state", str(state), "--output", str(output)]
            with patch.object(sys, "argv", args), patch.object(peer, "observe", side_effect=TimeoutError), \
                    patch.object(peer, "own_summary", side_effect=ValueError):
                self.assertEqual(peer.main(), 1)
            self.assertEqual(state.read_text(encoding="utf-8"), "{}\n")
            summary = output.read_text(encoding="utf-8")
            self.assertIn("0곳 확인", summary)
            self.assertIn("집계를 건너뛰었", summary)

    def test_own_summary_uses_completed_days_and_distinct_dates(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            a = {"link": "https://www.dailysecu.com/x", "highlight": True}
            b = {"link": "https://example.org/hidden", "highlight": False}
            for day, items in [("2026-12-01", [a]), ("2026-12-02", [a, b, b]),
                               ("2026-12-31", [a]), ("2027-01-01", [b])]:
                data = {"date": day, "categories": [{"items": items}]}
                (root / f"{day}.json").write_text(json.dumps(data), encoding="utf-8")
            summary = peer.own_summary(date.fromisoformat(TODAY), root)
            self.assertIn("일반호 2/30일, 수록 4건", summary)
            self.assertIn("고유 주소 2개 중 1개", summary)
            self.assertEqual(summary.count("50.0%"), 2)
            self.assertNotIn("hidden", summary)

    def test_empty_month_is_not_a_valid_ratio(self):
        with TemporaryDirectory() as folder:
            summary = peer.own_summary(date.fromisoformat(TODAY), Path(folder))
            self.assertIn("일반호 0/30일", summary)
            self.assertNotIn("%", summary)


if __name__ == "__main__":
    unittest.main()

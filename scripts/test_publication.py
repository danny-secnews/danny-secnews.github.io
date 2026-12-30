import json
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import publication as pub
import windows_watch as watch


def kst(hour, minute, day=31):
    return datetime(2026, 12, day, hour, minute, tzinfo=pub.KST)


class ScheduleTests(unittest.TestCase):
    def test_late_missing_is_recovered(self):
        self.assertEqual(pub.decide(kst(14, 0), None), "publish")

    def test_korean_day_not_utc(self):
        midnight = kst(0, 1).astimezone(timezone.utc)
        self.assertEqual(pub.decide(midnight, kst(23, 55, day=30)), "publish")
        self.assertEqual(pub.decide(midnight, kst(0, 0)), "skip")

    def test_early_retries_and_refresh_window(self):
        early = kst(2, 17)
        for hour, minute, result in [(4, 43, "skip"), (7, 59, "skip"), (8, 0, "refresh"),
                                     (8, 34, "refresh"), (8, 35, "skip"), (13, 55, "skip")]:
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(pub.decide(kst(hour, minute), early), result)

    def test_only_one_refresh(self):
        self.assertEqual(pub.decide(kst(8, 22), kst(8, 7)), "skip")
        self.assertEqual(pub.decide(kst(8, 22).astimezone(timezone.utc),
                                    kst(7, 54).astimezone(timezone.utc)), "refresh")

    def test_pc_does_not_dispatch_if_live(self):
        with patch.object(watch, "inspect_at", return_value="skip") as check, \
                patch.object(watch, "dispatch") as send:
            self.assertEqual(watch.watch(Path("git.exe"), kst(8, 12)), 0)
            check.assert_called_once_with(watch.SITE, kst(8, 12))
            send.assert_not_called()

    def test_wait_for_pages_when_main_ready(self):
        with patch.object(watch, "inspect_at", side_effect=["publish", "skip"]), \
                patch.object(watch, "dispatch") as send, self.assertLogs(watch.LOG):
            self.assertEqual(watch.watch(Path("git.exe"), kst(8, 22)), 2)
            send.assert_not_called()

    def test_pc_asks_actions_to_decide(self):
        for state in ("publish", "refresh"):
            with patch.object(watch, "inspect_at", return_value=state), \
                    patch.object(watch, "dispatch") as send:
                self.assertEqual(watch.watch(Path("git.exe"), kst(8, 12)), 0)
                send.assert_called_once_with(Path("git.exe"), "auto")


class IssueTests(unittest.TestCase):
    day = "2026-12-31"
    path = "data/2026-12-31.json"

    def setUp(self):
        self.data = dict(date=self.day, generated_at=kst(2, 17).isoformat(), total=1,
                         categories=[{"items": [{"title": "a"}]}])
        url = "daily/" + self.day + ".html"
        item = dict(cat="daily", date=self.day, url=url, total=1)
        page = f'<a class="t" href="/{url}">총 1건</a>'.encode()
        self.files = {self.path: json.dumps(self.data).encode(), url: page, "daily/index.html": page,
                      "data/manifest.json": json.dumps({"items": [{"cat": "law"}, item]}).encode(),
                      "data/archive.json": json.dumps([item]).encode(),
                      "rss.xml": f"<rss><channel><item><link>/{url}</link></item></channel></rss>".encode()}

    def inspect(self):
        return pub.inspect_issue(self.files.__getitem__, self.day)

    def test_complete_issue(self):
        self.assertEqual(self.inspect(), kst(2, 17))

    def test_empty_and_inconsistent_totals(self):
        for total in (0, 2):
            self.data.update(total=total)
            self.files[self.path] = json.dumps(self.data).encode()
            with self.assertRaises(ValueError):
                self.inspect()

    def test_inconsistent_timestamp(self):
        for value in ("2026-12-31T10:00", "2026-12-31T23:00:00Z", "invalid"):
            self.data.update(generated_at=value)
            self.files[self.path] = json.dumps(self.data).encode()
            with self.assertRaises(ValueError):
                self.inspect()

    def test_missing_or_corrupt_part(self):
        for path in self.files:
            with self.subTest(path=path), patch.dict(self.files, {path: b"!"}):
                with self.assertRaises((ValueError, ET.ParseError)):
                    self.inspect()

    def test_duplicate_in_archive(self):
        self.files["data/archive.json"] = json.dumps(json.loads(self.files["data/archive.json"]) * 2).encode()
        with self.assertRaises(ValueError):
            self.inspect()

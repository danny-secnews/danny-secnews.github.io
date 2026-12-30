"""당일 발행과 보강을 임시 폴더에서 검증한다."""
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import build


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.docs = Path(temp.name) / "docs"
        paths = patch.multiple(build, DOCS=str(self.docs), DAILY_DIR=str(self.docs / "daily"))
        paths.start()
        self.addCleanup(paths.stop)

    def publish(self, counts, *flags, stamp="02:17:10"):
        categories = [
            {"id": name, "name": name, "emoji": "", "items": [
                {"title": f"{name} {i}", "link": f"https://example.org/{name}/{i}", "source": name}
                for i in range(count)
            ]}
            for name, count in counts.items()
        ]
        data = {"date": "2026-12-31", "generated_at": f"2026-12-31T{stamp}+09:00",
                "total": sum(counts.values()), "categories": categories}
        with patch.object(sys, "argv", ["build.py", *flags]), \
                patch.object(build, "collect", return_value=data), patch("builtins.print"):
            return build.main()

    def snapshot(self):
        return {p: p.read_bytes() for p in self.docs.rglob("*") if p.is_file()}

    def test_refresh_keeps_first_publication_and_rss_guid(self):
        self.assertEqual(self.publish({"a": 3}, "--protect-existing"), 0)
        rss = self.docs / "rss.xml"
        guid = ET.parse(rss).findtext("channel/item/guid")
        self.assertTrue(guid.endswith("/posts/2026-12-31.html"))
        self.assertEqual(self.publish({"a": 4}, "--protect-existing", stamp="08:10:26"), 0)
        archive = json.loads((self.docs / "data/archive.json").read_text(encoding="utf-8"))
        self.assertEqual(len(archive), 1)
        self.assertEqual(archive[0]["total"], 4)
        self.assertEqual(archive[0]["published_at"], "2026-12-31T02:17:10+09:00")
        issue = json.loads((self.docs / "data/2026-12-31.json").read_text(encoding="utf-8"))
        self.assertEqual(issue["generated_at"], "2026-12-31T08:10:26+09:00")
        item, = ET.parse(rss).findall("channel/item")
        self.assertEqual(item.findtext("guid"), guid)
        self.assertEqual(parsedate_to_datetime(item.findtext("pubDate")).isoformat(),
                         archive[0]["published_at"])

    def test_legacy_rss_time(self):
        self.docs.mkdir()
        build.build_rss([{"date": "2026-12-30"}], {"title": "", "subtitle": ""}, "https://example.org")
        pub = ET.parse(self.docs / "rss.xml").findtext("channel/item/pubDate")
        self.assertEqual(parsedate_to_datetime(pub).isoformat(), "2026-12-30T09:00:00+09:00")

    def test_empty_requires_explicit_opt_in(self):
        self.assertNotEqual(self.publish({"a": 0}), 0)
        self.assertFalse(self.docs.exists())
        self.assertEqual(self.publish({"a": 0}, "--allow-empty"), 0)
        self.assertTrue((self.docs / "daily/2026-12-31.html").exists())

    def test_rejected_refresh_preserves_all_files(self):
        self.assertEqual(self.publish({"a": 3, "b": 4}), 0)
        before = self.snapshot()
        for counts in ({"a": 0, "b": 8}, {"a": 7}, {"a": 2, "b": 1}, {}):
            with self.subTest(counts=counts):
                self.assertNotEqual(self.publish(counts, "--protect-existing", "--allow-empty"), 0)
                self.assertEqual(self.snapshot(), before)

    def test_half_with_same_active_categories_is_allowed(self):
        self.assertEqual(self.publish({"a": 8, "b": 0}), 0)
        self.assertEqual(self.publish({"a": 4}, "--protect-existing"), 0)

    def test_malformed_issue_can_be_recovered(self):
        self.assertEqual(self.publish({"a": 1}), 0)
        path = self.docs / "data/2026-12-31.json"
        path.write_text("{", encoding="utf-8")
        self.assertEqual(self.publish({"a": 1}, "--protect-existing"), 0)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["total"], 1)


if __name__ == "__main__":
    unittest.main()

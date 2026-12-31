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

    def test_priority_and_repeats_in_static_issue(self):
        first = dict(link="https://example.org/one", title="일반 보안공지", source="기관 게시판",
                     publisher="기관", official=True, priority="important", reason="공식 공지")
        second = dict(first, link="https://example.org/two", title="브라우저 & 서버 경고",
                      source="기관 피드", priority="urgent", reason="악용 <확인>", state="updated",
                      previous="2026-12-30", cves=["CVE-2026-12345"])
        third = dict(second, title="다른 매체 기사", link="https://example.org/three",
                     source="매체", publisher="매체", official=False, state="new")
        repeat = dict(first, title="같은 기사", source="재수록 매체", publisher="재수록 매체",
                      link="https://example.org/repeat", state="repeat", previous="2026-12-28")
        data = dict(date="2026-12-31", generated_at="2026-12-31T07:50:00+09:00", total=3,
                    categories=[dict(id="a", name="국내", emoji="", items=[first, third]),
                                dict(id="b", name="해외", emoji="", items=[second])],
                    repeated=[repeat])
        with patch.object(sys, "argv", ["build.py"]), patch("builtins.print"), \
                patch.object(build, "collect", return_value=data) as collect:
            self.assertEqual(build.main(), 0)
        self.assertEqual(collect.call_args.kwargs["data_dir"], str(self.docs / "data"))
        for page in ("index.html", "2026-12-31.html"):
            text = (self.docs / "daily" / page).read_text(encoding="utf-8")
            self.assertEqual(text.count('class="t"'), 3)
            self.assertIn("총 3건", text)
            self.assertIn("주요 이슈는 <strong>3건", text)
            for expected in ("발행처 2곳", "긴급 2건", "중요 1건", "악용 &lt;확인&gt;", "공식 기관",
                             "제목 또는 CVE 변경", 'href="2026-12-30.html"', "브라우저 &amp; 서버 경고"):
                self.assertIn(expected, text)
            issues, repeats = text.split('<details class="cat repeat-list">')
            self.assertNotIn("같은 기사", issues)
            self.assertIn("같은 기사", repeats)
            self.assertIn('href="2026-12-28.html"', repeats)
            self.assertNotIn('class="t"', repeats)
        archive = json.loads((self.docs / "data/archive.json").read_bytes())
        self.assertEqual(archive[0]["headline"], second["title"])
        self.assertEqual(ET.parse(self.docs / "rss.xml").findtext("channel/item/description"), second["title"])

    def test_legacy_and_non_date_history(self):
        old = dict(title="기존 기사", link="https://example.org/", source="매체", highlight=True)
        data = dict(total=1, categories=[dict(name="뉴스", emoji="", items=[old])])
        self.assertEqual(build.top_item(data), old)
        text = build.render_body(data, {}, "https://example.org/")
        self.assertIn('class="badge hot">주요', text)
        self.assertNotIn("긴급", text)
        self.assertNotIn("<details", text)
        self.assertEqual(build.previous_link({"previous": "../2026-01-01"}), "")
        self.assertEqual(build.previous_link({"previous": "2026-02-30"}), "")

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

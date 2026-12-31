import json
import unittest
import re
from xml.etree import ElementTree as ET
from html.parser import HTMLParser

from bulletin import SITE, render


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        if "id" in dict(attrs):
            self.ids.add(dict(attrs)["id"])


class BulletinTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((SITE / "catalog.json").read_bytes())

    def test_rss_and_anchors(self):
        rss = render(self.data)
        self.assertEqual(rss, (SITE / "rss.xml").read_bytes())
        items = ET.fromstring(rss).findall("channel/item")
        ids = {n["id"] for n in self.data["notices"]}
        self.assertEqual({i.findtext("link").split("#")[1] for i in items}, ids)
        parser = Anchors()
        parser.feed((SITE / "index.html").read_text(encoding="utf-8"))
        self.assertFalse(ids & parser.ids)
        self.assertEqual(len(self.data["models"]), 11)

    def test_model_reference_matches_release(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn(self.data["references"]["model"][1], html)
        self.assertEqual(len(set(re.findall(r"<code>([a-f0-9]{64})</code>", html))), 3)
        self.assertEqual(sum(n["ref"] == "model" for n in self.data["notices"]), 1)

    def test_duplicate(self):
        self.data["notices"] *= 2
        with self.assertRaises(ValueError):
            render(self.data)

    def test_non_official_source(self):
        self.data["references"]["grade"][1] = "https://www.ncsc.go.kr.example.org/"
        with self.assertRaises(ValueError):
            render(self.data)

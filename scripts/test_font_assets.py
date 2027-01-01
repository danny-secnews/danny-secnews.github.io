"""Offline checks for the published font resources. No build dependencies needed."""
from pathlib import Path
import re
import unittest

DOCS = Path(__file__).resolve().parents[1] / "docs"
ASSETS = DOCS / "assets"
FONTS = ASSETS / "fonts"


class FontAssets(unittest.TestCase):
    def test_styles_share_one_split_family_without_full_font_request(self):
        home = (DOCS / "index.html").read_text(encoding="utf8")
        self.assertIn('href="assets/fonts/v1.css" as="style"', home)
        for file in ("home.css", "style.css"):
            style = (ASSETS / file).read_text(encoding="utf8")
            self.assertIn('@import url("fonts/v1.css");', style)
            self.assertIn('"SecNews Sans"', style)
            self.assertNotIn("pretendard.woff2", home + style)
        self.assertTrue((ASSETS / "pretendard-LICENSE.txt").is_file())
        self.assertTrue((ASSETS / "pretendard.woff2").is_file())  # old cached stylesheets

    def test_no_duplicate_ranges_or_missing_resources(self):
        css = (FONTS / "v1.css").read_text(encoding="utf8")
        rules = re.findall(r'@font-face\{font-family:"SecNews Sans";src:url\("([a-z0-9-]+\.woff2)"\)'
                           r' format\("woff2"\);font-weight:45 920;font-display:swap;unicode-range:([^}]+)}', css)
        self.assertEqual(len(rules), css.count("@font-face"))
        self.assertCountEqual([name for name, _ in rules], [p.name for p in FONTS.glob("*.woff2")])
        seen = set()
        for name, ranges in rules:
            data = (FONTS / name).read_bytes()
            self.assertEqual(data[:4], b"wOF2")
            self.assertEqual(int.from_bytes(data[8:12], "big"), len(data))
            for token in ranges.split(","):
                self.assertRegex(token, r"^U\+[0-9A-F]+(-[0-9A-F]+)?$")
                span = token[2:].split("-")
                codes = set(range(int(span[0], 16), int(span[-1], 16)+1))
                self.assertTrue(codes and codes.isdisjoint(seen), (name, token))
                seen.update(codes)
        self.assertEqual(len(seen), 14336)
        self.assertTrue(set(range(0xAC00, 0xD7A4)) <= seen)
        common = ("core.woff2", "ko-common.woff2", "ko-news.woff2")
        self.assertLess(sum((FONTS / name).stat().st_size for name in common), 260_000)

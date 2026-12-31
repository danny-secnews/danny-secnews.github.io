"""Offline fixtures only, with no network or daily pipeline imports."""
import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request

import monitor as watch

MON = datetime(2026, 12, 28, 9, tzinfo=watch.KST)
PDF = b"%PDF-1.7\nA\n%%EOF"
CONFIG = json.loads(watch.CONFIG.read_text(encoding="utf-8"))
BOOT = dict(version=1, checked_at=None, sources=[], history=[], weekly=None)


def fake(url, pdf):
    if pdf:
        return PDF
    if "2060207" in url:
        return "<tr><td>국가 망 보안체계 보안 가이드라인 1.0</td><td>2026-11-05</td></tr>".encode()
    if "lsRvsDocListP" in url:
        kind = "대통령령" if "011468" in url else "법률"
        return f"개인정보 보호법 [시행 2027. 3. 9.] [{kind} 제21910호, 2026. 9. 8., 일부개정]".encode()
    if "/rss/" in url:
        return b"<rss><channel><item><title>N2SF 1.0</title></item></channel></rss>"
    if "postSeq" in url:
        return "자료명 국가 망 보안체계 사례집.pdf 이전글".encode()
    return ("<tr><td>1</td><td>N2SF와 클라우드 현황</td><td>2026-12-23</td>"
            "<td>888</td></tr>").encode()


def run(state=None, day=0, get=fake, config=CONFIG[:1]):
    return watch.collect(config, state, MON + day * watch.DAY, get)


def change(url, pdf):
    return PDF.replace(b"A", b"B")


class WatchTest(unittest.TestCase):
    def test_guide_and_amendment_header_changes(self):
        config = [s for s in CONFIG if s["id"] == "n2sf-guide" or s["mode"] == "amendment"]
        base = run(config=config)
        def edit(url, pdf):
            return fake(url, pdf).replace(b"1.0", b"1.1").replace(b"21910", b"22000")
        updates = run(base, 1, edit, config)
        self.assertEqual(updates["history"][-1]["changes"], ["n2sf-guide", "pipa", "pipa-decree"])
        broken = run(updates, 2, lambda *a: b"<html>Error</html>", config)
        self.assertTrue(all(s["status"] == "error" for s in broken["sources"]))

    def test_isms_resource_list_and_privacy_dates(self):
        board = watch.Board()
        board.feed("게시일 <a>클라우드서비스 보안인증기준 해설서</a><a>클라우드서비스 다운로드 7</a>")
        self.assertEqual(watch.board_entries(board, "csap"), ["클라우드서비스 보안인증기준 해설서"])
        board.feed("<tr><td>1</td><td>개인정보 보호법</td><td>2026. 9. 11.</td><td>2011.09.30</td></tr>")
        self.assertEqual(watch.board_entries(board, "privacy"), ["개인정보 보호법 2026. 9. 11. 2011.09.30"])

    def test_bootstrap_and_full_config(self):
        baseline = run(BOOT, config=CONFIG)
        self.assertTrue(all(s["status"] == "baseline" for s in baseline["sources"]))
        self.assertFalse(baseline["history"][0]["complete"])
        again = run(baseline, 1, config=CONFIG)
        self.assertTrue(all(s["status"] == "unchanged" for s in again["sources"]))

    def test_error_preserves_last_success_and_digest(self):
        first = run()
        def fail(*args):
            raise TimeoutError("message from untrusted origin")
        state = run(first, 1, fail)
        row = state["sources"][0]
        self.assertEqual(row["status"], "error")
        self.assertEqual(row["reason"], "timeout")
        self.assertEqual(row["last_success"], first["checked_at"])
        self.assertEqual(row["digest"], first["sources"][0]["digest"])
        self.assertNotIn("untrusted", json.dumps(state))
        new = run(state, 2, change)["sources"][0]
        self.assertEqual(new["status"], "changed")
        self.assertEqual(new["previous_digest"], row["digest"])

    def test_failure_isolated_and_partial(self):
        state = run(config=CONFIG)
        again = run(state, 1, lambda url, pdf: b"<html>" if pdf else fake(url, pdf), CONFIG)
        self.assertEqual(again["sources"][0]["reason"], "format")
        self.assertEqual(again["sources"][1]["status"], "unchanged")
        self.assertFalse(again["history"][-1]["complete"])

    def test_rollover_and_missed_days(self):
        state = run(day=-1)
        for i in range(8):
            state = run(state, i, change if i >= 4 else fake)
        self.assertEqual(state["weekly"], dict(start="2026-12-28", end="2027-01-03", unconfirmed=[],
                         complete=True, days=7, changes=["n2sf-guideline"]))
        self.assertFalse(run(state, 21)["weekly"]["complete"])
        self.assertEqual(len(run(state, 45)["history"]), 1)

    def test_one_failed_source_is_distinct_from_successful_coverage(self):
        def partial(url, pdf):
            if "2060207" in url:
                raise HTTPError(url, 503, "private", {}, None)
            return fake(url, pdf)
        state = run(day=-1, config=CONFIG)
        for day in range(8):
            state = run(state, day, partial if day == 1 else fake, CONFIG)
            if day == 1:
                self.assertEqual(state["sources"][2]["reason"], "http-503")
        self.assertFalse(state["weekly"]["complete"])
        self.assertEqual(state["weekly"]["unconfirmed"], ["n2sf-guide"])
        self.assertEqual(state["weekly"]["days"], 7)
        def tls_failure(*args):
            raise URLError(watch.ssl.SSLError("private"))
        self.assertEqual(run(get=tls_failure)["sources"][0]["reason"], "tls")

    def test_sunday_utc_monday_kst(self):
        state = watch.collect(CONFIG, BOOT, datetime(2027, 1, 3, 15, tzinfo=timezone.utc), fake)
        self.assertEqual(state["weekly"]["end"], "2027-01-03")
        self.assertEqual(state["history"][0]["date"], "2027-01-04")

    def test_retry_does_not_erase_change_or_error(self):
        state = run(run(), 1, change)
        state = run(state, 1, lambda *args: b"")
        state = run(state, 1, change)
        self.assertEqual(state["history"][-1]["changes"], ["n2sf-guideline"])
        self.assertFalse(state["history"][-1]["complete"])
        self.assertEqual(state["sources"][0]["last_change"], state["checked_at"])

    def test_cli_preserves_current_file_on_invalid_previous(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "status.json"
            target.write_text(json.dumps(BOOT))
            argv = ["monitor.py", "--previous", str(target), "--output", str(target)]
            with patch("sys.argv", argv), patch.object(watch, "build_opener") as opener:
                opener.return_value.open.side_effect = TimeoutError("provider failure")
                with patch("sys.stdout"):
                    watch.main()
                state = json.loads(target.read_text(encoding="utf-8"))
                self.assertFalse(state["history"][0]["complete"])
                self.assertTrue(all(s["status"] == "error" for s in state["sources"]))
                target.write_bytes(b"{")
                with self.assertRaises(ValueError):
                    watch.main()
                self.assertEqual(target.read_bytes(), b"{")

    def test_response_size_and_truncation(self):
        for raw, length in [(b"", "0"), (b"abc", "4"), (b"x" * (3 * 1024 * 1024 + 1), None)]:
            with patch.object(watch, "build_opener") as opener:
                stream = BytesIO(raw)
                stream.status, stream.headers = 200, {"Content-Length": length}
                opener.return_value.open.return_value = stream
                with self.assertRaises(ValueError):
                    watch.fetch(CONFIG[1]["url"])

    def test_unsafe_urls_and_legacy_state(self):
        for url in ["https://kisa.or.kr.invalid/", "http://kisa.or.kr/", "https://a@kisa.or.kr/",
                    "https://localhost/", "file:///tmp/data", "https://kisa.or.kr:444/"]:
            with self.assertRaises(ValueError):
                watch.host(url)
        with self.assertRaises(ValueError):
            watch.OfficialRedirect().redirect_request(Request("https://kisa.or.kr/"), None,
                                                       302, "", {}, "https://pipc.go.kr/")
        state = run()
        state["sources"][0]["digest"] = "<html>"
        with self.assertRaises(ValueError):
            run(state, 1)

    def test_casebook_hashes_direct_pdf_only(self):
        def direct(url, pdf):
            return PDF if pdf else '자료명 <a href="/case.pdf">N2SF.pdf</a> 이전글'.encode()
        config = CONFIG[1:2]
        base = run(get=direct, config=config)
        def edited(url, pdf):
            return change(url, pdf) if pdf else direct(url, pdf)
        self.assertEqual(run(base, 1, edited, config)["sources"][0]["status"], "changed")
        def unsafe(url, pdf):
            self.assertFalse(pdf)
            return direct(url, pdf).replace(b"/case", b"https://invalid.tld/case")
        self.assertEqual(run(base, 1, unsafe, config)["sources"][0]["status"], "error")

    def test_views_ignored_and_first_page_diff(self):
        config = CONFIG[-1:]
        first = run(config=config)
        retry = run(first, 1, lambda *args: fake(*args).replace(b"888", b"999"), config)
        self.assertEqual(retry["sources"][0]["status"], "unchanged")
        edit = run(retry, 2, lambda *args: fake(*args).replace(b"N2SF", b"CSAP"), config)
        self.assertIn("CSAP", edit["sources"][0]["added"][0])
        self.assertIn("N2SF", edit["sources"][0]["removed"][0])

    def test_rss_keyword_filter_and_bad_feed(self):
        rss = b"<rss><channel><item><title>Safe &lt;b&gt;</title><description>N2SF</description></item>"
        self.assertEqual(watch.rss_entries(rss + b"<item><title>Other</title></item></channel></rss>"),
                         ["Safe b"])
        for bad in [b"<rss/>", b"<html/>", b"<!DOCTYPE rss><rss/>"]:
            with self.assertRaises(ValueError):
                watch.rss_entries(bad)


if __name__ == "__main__":
    unittest.main()

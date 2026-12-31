"""공식 자료의 변경, 장애, 복구와 미검토 상태가 서로 섞이지 않는지 검사한다."""
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.request import Request

import official_review as r
from review_page import render
from review_sources import Redirect, allow, parse_kev, postgres


DAY = date(2026, 12, 22)
LATER = date(2026, 12, 23)
URL = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=1"
AGENCY = dict(path="law/example.html", published="2026-12-21", title="예시 <제목>", ids=[],
              refs={URL: ("agency", "기관 공지")})
ID = "CVE-2026-1001"
WEEK = "kisa-cert/kisa_weekly_2026-12-21_public.html"
KEY = r.KEV + "#" + WEEK
WEEKLY = dict(path=WEEK, published="2026-12-21", title="주간지", ids=[ID],
              refs={KEY: ("kev", "CISA")})


def catalog(**changes):
    data = {"count": 1000, "catalogVersion": "2026.12.22",
            "dateReleased": "2026-12-22T00:00:00Z",
            "vulnerabilities": [dict(cveID=f"CVE-2026-{i}", dateAdded="2026-12-22")
                                for i in range(1000, 2000)]}
    return json.dumps({**data, **changes}).encode()


def snapshot(old, text, day=DAY):
    with patch.object(r.review_agency, "parse", return_value=(text, "게시 2026-12-21")):
        return r.compare([AGENCY], old, day, lambda _: b"test")


class Official(unittest.TestCase):
    def test_cve_boundaries_and_structured_data(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "content/kisa-cert/2026-12-21.json"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({"items": [{"vulnerabilities": [
                {"cve": {"state": "value", "id": ID}}, {"cve": {"state": "unknown"}}]}]}))
            self.assertEqual(r.analysis_cves(base, WEEK, "취약점CVE-2026-1002와 CVE-2026-1234A 외 3건")[0],
                             [ID, "CVE-2026-1002"])

    def test_cited_range_only(self):
        with TemporaryDirectory() as tmp:
            s = "CVE-2026-48411~48416"
            self.assertEqual(len(r.analysis_cves(Path(tmp), "kisa-cert/kisa_weekly_2026-09-28_public.html", s)[0]), 6)
            self.assertEqual(len(r.analysis_cves(Path(tmp), WEEK, s)[0]), 1)

    def test_first_run_compares_original_publication(self):
        article = dict(WEEKLY, recorded={ID: False})
        now = r.compare([article], {}, DAY, lambda _: catalog())
        output, page = render(now, [article])
        self.assertIn(ID + " 추가 등재", page)
        self.assertIn(ID + " 추가 등재", output["reports"][WEEK]["fact"])
        self.assertNotIn(ID + " 추가 등재", render(now, [WEEKLY])[1])

    def test_reject_bad_endpoints(self):
        for u in ("http://www.law.go.kr/", "https://www.law.go.kr.example.com", "https://user@www.law.go.kr",
                  "https://www.law.go.kr:8080/", r.KEV + "?other", "https://127.0.0.1/", URL + "\n"):
            with self.subTest(u=u), self.assertRaises(ValueError):
                allow(u)
        with self.assertRaises(ValueError):
            Redirect().redirect_request(Request(URL), None, 301, "", {}, "https://www.law.go.kr/")

    def test_catalog_checks(self):
        self.assertEqual(parse_kev(catalog(), DAY)[1][ID], str(DAY))
        for override in ({"count": 991}, {"vulnerabilities": []}, {"dateReleased": None},
                         {"catalogVersion": "2025.10.09"}, {"dateReleased": "2031-01-01T00:00:00Z"}):
            with self.assertRaises(ValueError):
                parse_kev(catalog(**override), DAY)
        with self.assertRaises(ValueError):
            parse_kev(catalog(), DAY, previous_release="2026-12-23")
        with self.assertRaises(ValueError):
            parse_kev(catalog(), DAY, previous_count=1800)

    def test_kev_added_and_removed(self):
        start = json.loads(catalog())
        start["vulnerabilities"][1]["cveID"] = "CVE-2026-3111"
        old = r.compare([WEEKLY], {}, DAY, lambda _: json.dumps(start))
        now = r.compare([WEEKLY], old, LATER, lambda _: catalog())
        r.validate(now, [WEEKLY])
        _, page = render(now, [WEEKLY])
        self.assertIn("새로 일치 " + ID, page)
        self.assertEqual(now["sources"][KEY]["listed"], {ID: str(DAY)})
        removed = r.compare([WEEKLY], r.compare([WEEKLY], {}, DAY, lambda _: catalog()),
                            LATER, lambda _: json.dumps(start))
        self.assertIn("이전 대조에서만 일치 " + ID, render(removed, [WEEKLY])[1])

    def test_unchanged_rerun_and_edit(self):
        original = snapshot({}, "원문")
        self.assertEqual(original, snapshot(original, "원문"))
        changed = snapshot(original, "수정")
        repeated = snapshot(changed, "수정", LATER)
        self.assertEqual(repeated["sources"][URL]["since"], str(DAY))
        self.assertEqual(repeated["sources"][URL]["before"], original["sources"][URL])
        output, page = render(repeated, [AGENCY])
        self.assertEqual(output["reports"][AGENCY["path"]]["hold"], [URL])
        self.assertIn("변경 감지", page)
        self.assertIn("&lt;제목&gt;", page)
        self.assertNotIn("<제목>", page)
        self.assertNotIn("before", snapshot(repeated, "원문", LATER)["sources"][URL])

    def test_acknowledge_specific_version(self):
        initial = snapshot({}, "원문")
        edited = snapshot(initial, "수정")
        receipt = r.token(URL, edited["sources"][URL])
        latest = snapshot(edited, "두 번째 수정")
        self.assertIn(receipt, r.report_summary(edited, [AGENCY]))
        with self.assertRaises(ValueError):
            r.accept(latest, receipt)
        r.accept(edited, receipt)
        self.assertNotIn("before", edited["sources"][URL])
        with self.assertRaises(ValueError):
            r.accept(edited, receipt)

    def test_law_version_update_vs_clause_change(self):
        notice = dict(AGENCY, refs={URL: ("law", "개인정보 보호법 제29조")})
        with patch.object(r.review_law, "parse", side_effect=[
                ("조문", "법령 시행 2026-12-21"), ("조문", "법령 시행 2026-12-22"),
                ("변경", "법령 시행 2026-12-23")]):
            old = r.compare([notice], {}, DAY, lambda _: b"x")
            edition = r.compare([notice], old, DAY, lambda _: b"x")
            self.assertNotIn("before", edition["sources"][URL])
            self.assertIn("2026-12-22", edition["sources"][URL]["summary"])
            change = r.compare([notice], edition, LATER, lambda _: b"x")
            self.assertTrue(render(change, [notice])[0]["reports"][notice["path"]]["lawChanged"])

    def test_failed_source_retains_unreviewed(self):
        edited = snapshot(snapshot({}, "전"), "후")
        def offline(url):
            if url == r.KEV:
                return catalog()
            raise TimeoutError()
        state = r.compare([AGENCY, WEEKLY], edited, LATER, offline)
        r.validate(state, [AGENCY, WEEKLY])
        row = state["sources"][URL]
        self.assertTrue(row["failed"])
        self.assertIn("before", row)
        self.assertEqual(row["checked"], str(DAY))
        self.assertIn("마지막 성공 " + str(DAY), render(state, [AGENCY, WEEKLY])[1])
        with self.assertRaises(ValueError):
            r.accept(state, r.token(URL, row))
        self.assertNotIn("failed", snapshot(state, "후", LATER)["sources"][URL])

    def test_catalog_failure_isolated(self):
        old = r.compare([WEEKLY], {}, DAY, lambda _: catalog())
        with patch.object(r.review_agency, "parse", return_value=("원문", "게시 2026-12-21")):
            state = r.compare([AGENCY, WEEKLY], old, LATER, lambda _: catalog(dateReleased=None))
        self.assertTrue(state["sources"][KEY]["failed"])
        self.assertEqual(state["catalog"], old["catalog"])
        self.assertEqual(state["sources"][KEY]["listed"], {ID: str(DAY)})
        self.assertNotIn("failed", state["sources"][URL])

    def test_all_failed(self):
        with self.assertRaises(ValueError):
            r.compare([WEEKLY], {}, DAY, lambda _: b"not json")

    def test_no_source_stays_unverified(self):
        output, page = render(snapshot({}, "원문"), [dict(AGENCY, refs={})])
        self.assertIn("출처 등록 대기", output["reports"][AGENCY["path"]]["warning"])
        self.assertIn("추가 확인이 필요한 글 1건", page)

    def test_postgres(self):
        html = "".join(f"<tr><td>{v}</td><td>{v}.5</td><td>{'Yes' if v>14 else 'No'}</td>"
                       "<td>ignore</td><td>November 12, 2026</td></tr>" for v in range(14, 19))
        self.assertIn("18.5", postgres(html.encode())[1])
        with self.assertRaises(ValueError):
            postgres(html.replace("14.5", "invalid").encode())

    def test_wrong_date_or_source(self):
        old = snapshot({}, "원문")
        with self.assertRaises(ValueError):
            r.validate(old, [WEEKLY])
        old["sources"][URL]["checked"] = "2100-01-01"
        with self.assertRaises(ValueError):
            r.validate(old, [AGENCY])


if __name__ == "__main__":
    unittest.main()

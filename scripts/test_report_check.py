"""신규 분석의 본문 표시와 이미 쓰는 KISA 호별 데이터의 공통 검사."""
import json
import tempfile
import unittest
from pathlib import Path

import report_check as check

LAW = "docs/law/새-글.html"
KISA = "docs/kisa-cert/kisa_weekly_2025-12-15_public.html"
ISSUE = "content/kisa-cert/2025-12-15.json"
EXAMPLE = """
<p data-report-field="target"><strong>고객 조회 API</strong> 운영 팀</p>
<a data-report-field="source" href="https://www.law.go.kr/법령/개인정보보호법">근거</a>
<p data-report-field="action">역할별 권한 설정을 비교합니다.</p>
<p data-report-field="evidence">권한 검토 이력을 확인합니다.</p>
<time data-report-field="reviewed" datetime="2025-12-30">2025년 12월 30일</time>
"""


class ReportCheckTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, text):
        file = self.root / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(text, encoding="utf-8")

    def issue(self):
        # 공통 항목 시험 전용 자료. 운영 중인 과거 글은 이 검사 대상에 넣지 않는다.
        def item():
            return {"priority": {"target": "점검 대상"},
                    "sources": [{"viewed": True, "url": "https://example.org/notice"}],
                    "remediation": ["사용 버전을 확인합니다."],
                    "verification": [{"note": "설치 내역과 대조합니다."}]}

        return {"week_start": "2025-12-15",
                "checks": {"kisa": {"checked_at": "2025-12-22T09:45:20+09:00"}},
                "items": [item(), item()]}

    def test_only_added_html(self):
        self.write("docs/law/old.html", "경로 입력에 없는 과거 글")
        paths = ["docs/kisa-cert/index.html", "docs/law/index.html", "docs/law/main.css",
                 "docs/daily/2026-12-30.html", ""]
        self.assertEqual(check.check_paths(paths, self.root), (0, []))
        self.write(LAW, EXAMPLE)
        self.assertEqual(check.check_paths([LAW] + paths, self.root), (1, []))

    def test_missing_field(self):
        for key in check.FIELDS:
            with self.subTest(key=key):
                self.write(LAW, EXAMPLE.replace(f'field="{key}"', 'field="other"'))
                errors = check.check_paths([LAW], self.root)[1]
                self.assertEqual(len(errors), 1)
                self.assertIn(key, errors[0])

    def test_invalid_fields(self):
        for old, new in [
            ("2025-12-30", day) for day in ("9999-02-28", "2025-02-29", "20251230")
        ] + [
            ("https://www.law.go.kr", url)
            for url in ("javascript:void", "http://www.law.go.kr", "https://", "https://a@b", "https://[")
        ] + [
            ("역할별 권한 설정을 비교합니다.", "&nbsp;"),
            ("권한 검토 이력을 확인합니다.", "<script>text</script>"),
            ('data-report-field="target"', 'hidden data-report-field="target"'),
        ]:
            with self.subTest(new=new):
                self.write(LAW, EXAMPLE.replace(old, new))
                self.assertTrue(check.check_paths([LAW], self.root)[1])

    def test_structured_week(self):
        self.write(KISA, "KISA")
        self.write(ISSUE, json.dumps(self.issue()))
        self.assertEqual(check.check_paths([KISA], self.root), (1, []))

    def test_all_kisa_items_checked(self):
        self.write(KISA, "KISA")
        for key, replacement in [
            ("priority", {"target": " "}), ("sources", [{"viewed": False, "url": "https://example.org"}]),
            ("remediation", []), ("verification", [{"note": "미확인"}]),
        ]:
            with self.subTest(key=key):
                data = self.issue()
                data["items"][-1][key] = replacement
                self.write(ISSUE, json.dumps(data))
                errors = check.check_paths([KISA], self.root)[1]
                self.assertEqual(len(errors), 1)
                self.assertIn(key, errors[0])

    def test_kisa_identity_and_check_date(self):
        self.write(KISA, "KISA")
        self.assertTrue(check.check_paths([KISA], self.root)[1])
        data = self.issue()
        data["week_start"] = "2025-01-01"
        data["checks"]["kisa"]["checked_at"] = "2025-01-01"
        self.write(ISSUE, json.dumps(data))
        self.assertEqual(len(check.check_paths([KISA], self.root)[1]), 2)

    def test_invalid_paths(self):
        for path in ("docs/law/../other.html", "docs/kisa-cert/unknown.html", LAW):
            with self.subTest(path=path):
                self.assertTrue(check.check_paths([path], self.root)[1])


if __name__ == "__main__":
    unittest.main()

"""제목 판정의 경계와 공개 데이터로 재현할 수 있는지 확인한다."""
import unittest

from urgency import classify


class UrgencyTests(unittest.TestCase):
    def expect(self, level, *titles, source="뉴스", category="domestic", cves=()):
        for title in titles:
            with self.subTest(title=title):
                row = {"title": title, "source": source, "cves": list(cves)}
                rank, reason = classify(row, category)
                self.assertEqual(rank, level)
                self.assertTrue(0 < len(reason) <= 38 and reason.isprintable())

    def test_real_exploitation_and_catalog_changes(self):
        self.expect("urgent", "인증 우회 취약점 실제 악용 확인", "메일 결함 공격에 악용",
                    "CISA Adds Two Known Exploited Vulnerabilities to Catalog",
                    "서버 취약점, KEV 목록에 추가", "VPN zero-day exploited in the wild",
                    "Hackers Now Exploiting Remote Access Flaw",
                    "CISA warns of active exploitation of new flaws")

    def test_concrete_urgent_action(self):
        self.expect("urgent", "VPN 제품 보안 업데이트 즉시 적용 권고", "서버 긴급 패치 필요", "VPN 긴급 패치 출시",
                    "Vendor ships emergency security patch", "Critical flaw, patch now")
        self.expect("normal", "Microsoft releases emergency fix for printing issues",
                    "기관, 긴급 통신 설비 교체", "긴급 가이드라인 마련")

    def test_active_use_with_qualified_language(self):
        self.expect("urgent", "제품 결함 실제 공격에 쓰였다", "Server Flaw Flagged as Exploited")
        self.expect("normal", "결함 실제 공격에 쓰였다는 추정", "No flaw flagged as exploited")
        self.expect("important", "Browser update advisory", source="CERT-EU 보안 권고")

    def test_agency_not_source_wide_urgency(self):
        self.expect("important", "제품 보안 업데이트 권고", "연휴 기간 사이버공격 주의사항",
                    category="kisa", source="KISA 보안공지")
        self.expect("important", "Industrial controller 3", source="CISA Advisories")
        self.expect("normal", "실제 악용 사례 및 침해사고 동향", source="KISA 보고서·가이드")

    def test_incident_notice_and_partial_uncertainty(self):
        self.expect("important", "접근 키 탈취로 고객정보 유출", "고객사 해킹…추가 유출 가능성",
                    "Store discloses breach of customer data", "랜섬웨어 감염으로 업무 중단",
                    "[긴급] 기업용 제품 취약점 발견…보안 업데이트 권고",
                    "Critical vulnerability gets public exploit", "Remote execution flaw patched",
                    "No known exploitation, vendor patches critical flaw")

    def test_deniable_and_hypothetical_cases(self):
        self.expect("normal", "해킹 사실 없어", "개인정보 유출 증거 발견되지 않아",
                    "신규 취약점 실제 악용 사례 없음", "취약점 악용 가능성 논의",
                    "No evidence of actively exploited flaws", "If attackers exploit a flaw",
                    "Vendor denies a breach", "New flaw could be exploited in attacks")

    def test_background_and_advertising(self):
        self.expect("normal", "기업용 유출 방지 제품 출시", "제로데이 해킹 대회 수상",
                    "연간 보고서, 실제 악용 취약점 사례", "취약점 악용 세미나",
                    "Weekly Recap: 0-day exploited in the wild", "Webinar: security breach",
                    "Five defenses against zero-day attacks", "Sponsored: CVE-2026-12345")

    def test_uses_only_public_clues(self):
        self.expect("normal", "CVE-2026-12345 용어 설명")
        self.expect("important", "CVE-2026-12345 패치 권고")
        row = dict(title="새 소식", source="뉴스", cves=["CVE-2026-12345"])
        self.assertEqual(classify(row, "global")[0], "normal")
        self.assertEqual(classify(row, "global"), classify(dict(
            row, highlight=True, summary="Hackers exploit a flaw", published="2026-08-01",
            link="https://example.org/attack", urgency="urgent"), "global"))
        self.expect("normal", "", None, cves=("CVE-2026-12345",))

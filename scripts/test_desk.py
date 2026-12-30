"""기존 공개 자료에 근거한 20개 묶음 표본과 추천 검토 경계."""
import copy
import json
import unittest
from datetime import date, timedelta

import desk


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.manifest = desk.load(desk.DOCS / "data/manifest.json")
        self.today = date(2026, 12, 30)
        # 편집자가 추천을 교체해도 운영 시험에 과거의 추천 수나 순서를 강제하지 않는다.
        weekly = "kisa-cert/kisa_weekly_2026-12-21_public.html"
        law = "law/2026-12-30-api-access-review.html"
        kisa = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId="
        rows = [
            ("f5-apm-kisa", "apm", "f5-big-ip", kisa + "73318"),
            ("f5-kisa", "bigip", "f5-big-ip", kisa + "73340"),
            ("sn-kisa", "sn", "servicenow", kisa + "73344"),
            ("api-pipc", "api", "customer-api",
             "https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=12759"),
            ("api-boan", "api", "customer-api", "https://www.boannews.com/news/articleView.html?idxno=148224"),
            ("api-daily", "api", "customer-api", "https://www.dailysecu.com/news/articleView.html?idxno=210484"),
            ("f5-report", "bigip", "f5-big-ip", f"https://{desk.SITE}/{weekly}"),
            ("sn-report", "sn", "servicenow", f"https://{desk.SITE}/{weekly}"),
            ("api-report", "api", "customer-api", f"https://{desk.SITE}/{law}"),
        ]
        events = [dict(id=key, topic=topic, case_id=case, title=key, date="2026-12-30", link=url,
                       type="original" if i < 4 else "update", state="verified", reviewed="2026-12-30", note=key)
                  for i, (key, case, topic, url) in enumerate(rows)]
        actions = [dict(id=key, title=key, target=key, action="점검", impact="영향", evidence="기록",
                        deadline="계획", notice=notice, state="verified", report=report, priority=i + 1,
                        reviewed="2026-12-30", expires="2027-01-12")
                   for i, (key, notice, report) in enumerate([
                       ("big-ip-ha", "f5-kisa", weekly), ("sn-patch", "sn-kisa", weekly),
                       ("api-access", "api-pipc", law)])]
        topics = [dict(id=key, title=key, keywords=[key], kind="policy" if key == "customer-api" else "product")
                  for key in ("f5-big-ip", "servicenow", "customer-api")]
        self.data = dict(version=1, topics=topics, events=events, actions=actions,
                         audits=[dict(report=path, note="확인", missing=[]) for path in (weekly, law)])

    def build(self, data=None, offset=0):
        return desk.build(data or self.data, self.manifest, self.today + timedelta(days=offset))

    def test_existing_sources_and_reports(self):
        out = desk.build(desk.load(desk.CONTENT), self.manifest, desk.parse_day(self.manifest["latest"]))
        for card in out["actions"]:
            self.assertTrue(desk.official(card["source"]))
            self.assertTrue((desk.DOCS / card["report"]).is_file())
            self.assertLessEqual(card["published"], card["reviewed"])
        known = {d["url"] for d in self.manifest["items"] if d["cat"] in ("law", "kisa-cert")}
        self.assertEqual({a["report"] for a in out["audits"]}, known)

    def test_ten_rejections_keep_other_actions(self):
        bad = [("source", "https://example.org/news"), ("source", "https://www.boho.or.kr/"),
               ("target", ""), ("title", " "), ("action", ""), ("evidence", ""), ("reviewed", ""),
               ("reviewed", "2026-12-15"), ("report", "law/missing.html"), ("state", "pending")]
        for key, value in bad:
            with self.subTest(field=key, value=value):
                data = copy.deepcopy(self.data)
                if key == "source":
                    next(e for e in data["events"] if e["id"] == "f5-kisa")["link"] = value
                    # 비허용 도메인은 전체 빌드에서 차단되므로 추천 분기 역시 별도 시험한다.
                    self.assertIsNone(desk.action_card(data["actions"][0], {e["id"]: e for e in data["events"]},
                        {e["url"]: e for e in self.manifest["items"]}, self.today)[0])
                    if "example.org" in value:
                        with self.assertRaises(ValueError):
                            self.build(data)
                        continue
                else:
                    data["actions"][0][key] = value
                out = self.build(data)
                self.assertEqual(out["pending_count"], 1)
                self.assertNotIn("big-ip-ha", [card["id"] for card in out["actions"]])

    def test_pending_content_and_unknown_fields_are_not_distributed(self):
        self.data["actions"][0].update(state="pending", title="private draft")
        self.data["events"][0].update(state="pending", note="private draft")
        self.data["topics"][1]["internal"] = "private draft"
        self.assertNotIn("private draft", json.dumps(self.build()))

    def test_pending_topic_does_not_create_empty_detail_page(self):
        self.data["topics"].append(dict(id="other", kind="policy", title="검토", keywords=["검토"]))
        self.assertNotIn("other", [t["id"] for t in self.build()["topics"]])

    def test_new_report_needs_audit(self):
        self.manifest["items"].append({"cat": "law", "date": "2026-12-30",
                                       "title": "새 보고서", "url": "law/new.html"})
        self.data["actions"][0]["report"] = "law/new.html"
        out = self.build()
        self.assertEqual(out["pending_count"], 1)
        self.assertEqual(out["audits"][-1]["missing"], ["공통 항목 대조"])

    def test_unrelated_report_cannot_substitute_for_the_case(self):
        self.data["actions"][0]["report"] = self.data["actions"][2]["report"]
        self.assertEqual(self.build()["pending_count"], 1)

    def test_expiry_and_seven_unattended_days(self):
        self.assertEqual(len(self.build(offset=13)["actions"]), 3)
        self.data["actions"][1]["state"] = "pending"
        for day in range(7):
            out = self.build(offset=10 + day)
            self.assertNotIn("sn-patch", [a["id"] for a in out["actions"]])
            if day >= 4:
                self.assertEqual(out["actions"], [])
                self.assertEqual(out["expired_count"], 2)
                self.assertGreater(len(out["events"]), 0)

    def test_correction_needs_explicit_recheck_with_current_date(self):
        notice = next(e for e in self.data["events"] if e["id"] == "f5-kisa")
        note = dict(notice, id="edited", type="correction", date="2026-12-31", reviewed="2026-12-31")
        self.data["events"].append(note)
        self.assertEqual(self.build(offset=1)["pending_count"], 1)
        self.data["actions"][0]["revision"] = "edited"
        self.assertEqual(self.build(offset=1)["pending_count"], 1)
        self.data["actions"][0]["reviewed"] = "2026-12-31"
        self.assertEqual(len(self.build(offset=1)["actions"]), 3)
        self.data["events"].append(dict(note, type="withdrawal", id="end"))
        out = self.build(offset=1)
        self.assertEqual(out["withdrawn_count"], 1)
        self.assertNotIn("big-ip-ha", [card["id"] for card in out["actions"]])

    def test_manual_split_and_duplicate_protection(self):
        event = next(e for e in self.data["events"] if e["id"] == "api-boan")
        event.update(type="original", case_id="other-case")
        self.assertIn("other-case", [e["case_id"] for e in self.build()["events"]])
        self.data["events"].append(dict(event, case_id="clash", id="another"))
        with self.assertRaises(ValueError):
            self.build()

    def test_twenty_labelled_story_pairs(self):
        # 같은 제목의 F5 공지 2건, 같은 주간 분석에서 다룬 서로 다른 제품,
        # 추적 매개변수가 붙은 실제 수집 주소, 동일 사안의 후속 보도를 교차 비교한다.
        events = self.build()["events"]
        index = desk.case_index(events)
        keys = {e["id"]: desk.identity(e["topic"], e["link"]) for e in events}
        for key, day, topic, token in [
            ("f5-dec11", "11", "f5-big-ip", "nttId=73318"),
            ("f5-dec21", "21", "f5-big-ip", "nttId=73340"),
            ("sn-dec25", "25", "servicenow", "nttId=73344"),
            ("api-dec24", "24", "customer-api", "nttId=12759")
        ]:
            issue = desk.load(desk.DOCS / f"data/2026-12-{day}.json")
            url = next(i["link"] for c in issue["categories"] for i in c["items"] if token in i["link"])
            keys[key] = desk.identity(topic, url)
        together = [("f5-dec11", "f5-apm-kisa"), ("f5-dec21", "f5-kisa"),
                    ("f5-dec21", "f5-report"), ("sn-dec25", "sn-kisa"),
                    ("sn-kisa", "sn-report"), ("api-dec24", "api-pipc"),
                    ("api-boan", "api-pipc"), ("api-daily", "api-report"),
                    ("api-dec24", "api-report"), ("api-boan", "api-daily")]
        apart = [("f5-dec11", "f5-dec21"), ("f5-apm-kisa", "f5-report"),
                 ("f5-report", "sn-report"), ("f5-kisa", "sn-kisa"), ("sn-dec25", "f5-dec21"),
                 ("api-pipc", "f5-kisa"), ("api-dec24", "sn-dec25"), ("api-report", "f5-report"),
                 ("api-boan", "sn-report"), ("api-daily", "f5-apm-kisa")]
        self.assertEqual(len(together + apart), 20)
        for a, b in together + apart:
            with self.subTest(left=a, right=b):
                self.assertEqual(index[keys[a]] == index[keys[b]], (a, b) in together)


if __name__ == "__main__":
    unittest.main()

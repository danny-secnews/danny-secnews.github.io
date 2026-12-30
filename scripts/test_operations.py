"""편집 대기열과 7일 부재·복구 시험. 외부 요청과 실제 발행이 없다."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import operations as ops

URL = "https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=100"
CASE = "https://www.pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=200"
NOW = ops.START + 6 * ops.DAY


def article(url=URL, name=ops.KISA, day=NOW):
    return dict(title="점검 공지", source=name, published=day.isoformat(), link=url)


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.root = self.tmp / "repo"
        self.data = self.root / "docs/data"
        self.data.mkdir(parents=True)
        self.write("manifest", {"items": []})

    def write(self, name, data):
        (self.data / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")

    def issue(self, day, *articles):
        self.write(day, {"date": str(day), "categories": [{"items": list(articles)}]})

    def test_cycles_and_no_candidates(self):
        summary, draft = ops.plan(NOW, self.root)
        self.assertIn("2027-01-07|KISA", summary)
        self.assertIn("2027-01-14|개인정보", summary)
        self.assertIn("2027-01-21|KISA", summary)
        self.assertEqual(summary.count("발행 보류"), 3)
        self.assertIn("최근 28일 일반호 0일", draft)
        self.assertIn("예행", ops.plan(ops.START - ops.DAY, self.root)[0])
        self.assertIn("2027-01-29 ~ 2027-02-25", ops.plan(ops.START + 28 * ops.DAY, self.root)[0])

    def test_release_target_and_expiring_actions(self):
        self.write("desk", {"pending_count": 2, "expired_count": 1, "actions": [
            {"expires": str(NOW + i * ops.DAY)} for i in [0, 7, 8]]})
        for first, count, expected in [(0, 1, "판정 대기"), (1, 30, "목표 달성"), (2, 30, "목표 미달")]:
            self.write("monitor", {"days": [
                {"date": str(NOW - i * ops.DAY), "on_time": i >= first} for i in range(count)]})
            summary, _ = ops.plan(NOW, self.root)
            self.assertIn(expected, summary)
            self.assertIn("재검토 기한 7일 이내 2건", summary)

    def test_link_identity_and_period(self):
        self.issue(NOW, article(), article(URL.replace("menuNo=205020&", "")),
                   article(CASE, ops.PRIVACY), article(URL.replace(".kr/", ".kr.fake/")),
                   article(URL + "&nttId=999"), article(URL + "1", day=NOW - 28 * ops.DAY),
                   article(URL + "2", day=NOW + ops.DAY), article(URL + "3", day=NOW - 27 * ops.DAY))
        summary, draft = ops.plan(NOW, self.root)
        self.assertIn("KISA 후보 2건 · 개인정보 후보 1건", summary)
        self.assertNotIn("점검 공지", summary)
        self.assertEqual(draft.count("점검 공지"), 3)
        self.assertNotIn(".fake", draft)

    def test_published_report_removed_from_queue(self):
        self.issue(NOW, article(), article(CASE, ops.PRIVACY))
        folder = self.root / "docs/law"
        folder.mkdir()
        (folder / "case.html").write_text('<a href="' + CASE.replace("&", "&amp;") + '">원문</a>', encoding="utf-8")
        self.write("manifest", {"items": [dict(cat="law", date=str(NOW), url="law/case.html")]})
        summary, draft = ops.plan(NOW, self.root)
        self.assertIn("발행 기록 2027-01-07", summary)
        self.assertIn("개인정보 후보 0건", summary)
        self.assertNotIn("nttId=200", draft)

    def test_absent_editor_seven_days(self):
        # 실제 운영 사이트를 건드리지 않고 일별 자료·상태 입력만 모의한다.
        first = self.root / "docs/index.html"
        first.write_text("원래 공개본", encoding="utf-8")
        history = []
        for n in range(7):
            day = NOW + n * ops.DAY
            if n != 1:  # 하루는 수집 실패로 일반호가 없다.
                self.issue(day, article(URL + str(n), day=day))
            history.append({"date": str(day), "on_time": None if n == 1 else n != 2})
            self.write("monitor", {"days": history})
            before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
            summary, draft = ops.plan(day, self.root)
            self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
            self.assertIn("검토 대기", summary)
            self.assertIn("자동 발행 금지", draft)
            self.assertNotIn("점검 공지", summary)
        self.assertIn("2027-01-08", summary)
        self.assertIn("정시 확인 5일 · 마감 후 확인 1일 · 미확인 24일", summary)
        self.assertIn("기한 경과", summary)
        self.assertIn("KISA 후보 6건", summary)
        self.assertEqual(first.read_text(encoding="utf-8"), "원래 공개본")

    def test_measurements(self):
        good = {"editing_minutes": 480, "shared_in_180s": 4, "returned_two_weeks": 3}
        bad = {"editing_minutes": 481, "shared_in_180s": 3, "returned_two_weeks": 2}
        self.assertIn("목표 달성", ops.evaluate([bad, good]))
        self.assertIn("발행 빈도 확대, 공유 기능 확대, 구독 확대", ops.evaluate([bad, bad]))
        self.assertIn("미측정", ops.evaluate([{}, {}]))
        self.assertNotIn("보류", ops.evaluate([{}, bad]))
        with self.assertRaises(ValueError):
            ops.evaluate([{"shared_in_180s": 6}])

    def test_cli_summary_and_protection(self):
        summary = self.tmp / "summary.md"
        draft = self.tmp / "draft.md"
        with patch.object(ops, "plan", return_value=("집계", "비공개")), \
                patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary), GITHUB_ACTIONS="true"), \
                patch.object(sys, "argv", ["operations.py", "--output", str(draft)]), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ops.main()
            self.assertEqual(summary.read_text(encoding="utf-8"), "집계")
            self.assertEqual(draft.read_text(encoding="utf-8"), "비공개")
            with self.assertRaises(FileExistsError):
                ops.main()
            with patch.object(ops, "ROOT", self.root):
                sys.argv[2] = str(self.data / "rejected.md")
                with self.assertRaises(SystemExit):
                    ops.main()
            sys.argv[2:] = [str(draft), "--metrics", str(self.tmp / "private.json")]
            with self.assertRaises(SystemExit):
                ops.main()

    def test_restore_link_targets(self):
        docs = (self.root / "docs").resolve()
        index = docs / "index.html"
        index.write_text("메인", encoding="utf-8")
        targets = set()
        parser = ops.InternalLinks(docs, self.data / "page.html", targets)
        parser.feed('<script src="../index.html?v=3"></script><a href="https://example.org">외부</a>')
        self.assertEqual(targets, {index})
        with self.assertRaises(ValueError):
            parser.feed('<a href="../missing/">없는 자료</a>')

    def test_synthetic_failure_followed_by_recovery(self):
        self.write("monitor", {"days": [
            {"date": str(NOW), "on_time": True, "last_result": "confirmed",
             "first_confirmed_at": "2027-01-07T08:25:00+09:00",
             "runs": [{"result": "collection_failed"}, {"result": "confirmed"}]}]})
        summary, _ = ops.plan(NOW, self.root)
        self.assertIn("2027-01-07 · 실패 후 공개 재확인", summary)


if __name__ == "__main__":
    unittest.main()

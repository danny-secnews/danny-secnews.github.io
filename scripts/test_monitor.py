"""발행 검증과 상태 이력 시험. 외부 접속이나 실제 발행 파일 변경 없음."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import build
import monitor
import publication as pub


def at(h, m=0, s=0, days=0):
    return datetime(2027, 1, 1, h, m, s, tzinfo=pub.KST) + timedelta(days=days)


def source(status="ok"):
    return dict(id="test", name="unused", status=status, http_status=200, parsed=2, recent=1,
                included=1, attempts=1, url="private", response="sensitive", summary="not public")


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.history = {"version": 1, "days": []}
        self.count = 0

    def record(self, now, *, status="ok", action="publish", result="confirmed",
               collected=None, ident=None, trigger="schedule"):
        self.count += 1
        stamp = (collected or now - timedelta(seconds=30)).isoformat()
        report = dict(generated_at=stamp, sources=[source(status)]) if status else None
        proof = dict(generated_at=stamp, confirmed_at=now.isoformat(), total=1) if result == "confirmed" else None
        self.history = monitor.update(self.history, started=(now - timedelta(seconds=40)).isoformat(),
            checked=now, action=action, run_id=str(ident or self.count), attempt="1", trigger=trigger,
            result=result, report=report, proof=proof, names={"test": "알림"})
        return self.history["days"][0]

    def test_refresh_and_skip_keep_first_confirmation(self):
        first = self.record(at(5))
        fresh = self.record(at(8, 14), action="refresh", trigger="workflow_dispatch")
        late = self.record(at(14), status=None, action="skip", collected=at(8, 13, 30))
        self.assertEqual(first["first_confirmed_at"], late["first_confirmed_at"])
        self.assertTrue(late["on_time"])
        self.assertNotEqual(first["first_generated_at"], fresh["latest_generated_at"])
        self.assertEqual(fresh["sources_at"], late["sources_at"])
        self.assertEqual(len(late["runs"]), 3)
        self.assertEqual(late["runs"][1]["trigger"], "workflow_dispatch")

    def test_cutoff_uses_public_verification_not_build_time(self):
        self.assertTrue(self.record(at(8, 40))["on_time"])
        self.assertFalse(self.record(at(8, 40, 1, 1))["on_time"])

    def test_unverified_does_not_count(self):
        row = self.record(at(7), result="unverified")
        self.assertIsNone(row["on_time"])
        self.assertIsNone(row["first_confirmed_at"])
        self.assertEqual(row["source_result"], "unverified")
        row = self.record(at(9), status=None, action="skip", collected=at(6, 59, 30))
        self.assertFalse(row["on_time"])
        self.assertEqual(row["source_result"], "published")
        self.assertEqual(row["first_confirmed_at"], at(9).isoformat())

    def test_streak_skips_checks_and_resets_when_empty(self):
        self.record(at(3), status="timeout")
        self.record(at(5), status=None, action="skip", collected=at(2, 59, 30))
        day = self.record(at(4, days=1), status="parse", result="collection_failed")
        self.assertEqual(day["sources"][0]["streak"], 2)
        self.assertEqual(day["source_result"], "failed")
        with patch("builtins.print") as log, patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            monitor.summarize(day)
            self.assertTrue(any("::warning::" in str(call) for call in log.call_args_list))
        again = self.record(at(7, days=1), status="empty")
        self.assertEqual(again["sources"][0]["streak"], 0)

    def test_unverified_then_refresh_keeps_earliest_collection(self):
        self.record(at(6), result="unverified")
        row = self.record(at(8, 12), action="refresh")
        self.assertEqual(row["first_generated_at"], at(5, 59, 30).isoformat())
        self.assertEqual(row["latest_generated_at"], at(8, 11, 30).isoformat())
        self.assertEqual(row["first_confirmed_at"], at(8, 12).isoformat())

    def test_protected_failure_preserves_prior_success(self):
        first = self.record(at(6))
        row = self.record(at(8, 10), status="network", result="collection_failed", action="refresh")
        self.assertEqual(row["first_confirmed_at"], first["first_confirmed_at"])
        self.assertEqual(row["latest_generated_at"], first["latest_generated_at"])
        self.assertEqual(row["sources"][0]["status"], "network")
        self.assertEqual(row["last_result"], "collection_failed")

    def test_probe_is_not_a_refresh_and_does_not_expose_untrusted_data(self):
        self.record(at(5))
        row = self.record(at(15), action="probe", collected=at(4, 59, 30))
        self.assertEqual(row["source_result"], "probe")
        self.assertEqual(row["first_generated_at"], row["latest_generated_at"])
        self.assertEqual(row["sources"][0]["name"], "알림")
        self.assertNotRegex(json.dumps(row), "unused|private|sensitive|not public")

    def test_run_idempotence_and_history_bounds(self):
        first = self.record(at(6), ident="77", status="http")
        second = self.record(at(7), ident="77", status="http")
        self.assertEqual(first, second)
        for i in range(1, 36):
            self.record(at(6, days=i))
        self.assertEqual(len(self.history["days"]), 35)
        self.assertEqual(self.history["days"][-1]["date"], "2027-01-02")

    def test_reject_duplicate_sources(self):
        with self.assertRaises(ValueError):
            monitor.source_rows([source(), source()], [], {"test": "source"})

    def test_outcomes_do_not_mask_failed_stage(self):
        env = dict(COLLECT_RESULT="skipped", CHECK_RESULT="success", PUSH_RESULT="skipped", LIVE_RESULT="success")
        self.assertEqual(monitor.classify(env), "confirmed")
        for key, reason in [("LIVE_RESULT", "unverified"), ("PUSH_RESULT", "publish_failed"),
                            ("CHECK_RESULT", "build_failed"), ("COLLECT_RESULT", "collection_failed")]:
            env[key] = "failure"
            self.assertEqual(monitor.classify(env), reason)


class MonitorIntegrationTests(unittest.TestCase):
    def test_empty_collection_writes_report_only(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            data = dict(date="2027-01-01", generated_at=at(4).isoformat(), categories=[], total=0,
                        sources=[source("timeout")])
            with patch.object(build, "DOCS", temp), patch.object(build, "collect", return_value=data), \
                    patch.object(sys, "argv", ["build.py", "--report", str(path)]), patch("builtins.print"):
                self.assertEqual(build.main(), 1)
            self.assertEqual(json.loads(path.read_bytes())["sources"][0]["status"], "timeout")
            self.assertEqual(list(Path(temp).iterdir()), [path])

    def test_live_proof_requires_matching_page_content(self):
        with tempfile.TemporaryDirectory() as temp:
            docs = Path(temp)
            for name in ("data/2027-01-01.json", "daily/2027-01-01.html", "daily/index.html"):
                f = docs / name
                f.parent.mkdir(exist_ok=True)
                f.write_bytes(b'{"total": 2}' if name.endswith("json") else b"current\n")
            proof = docs / "verified.json"
            def read_all(read, day, empty):
                for key in (f"data/{day}.json", f"daily/{day}.html", "daily/index.html"):
                    read(key)
                return at(5)
            for stale in (True, False):
                def fetch(key):
                    if stale and key == "daily/index.html":
                        return b"previous"
                    return (docs / key).read_bytes()
                with patch.object(pub, "DOCS", docs), patch.object(pub, "public_reader", return_value=fetch), \
                        patch.object(pub, "inspect_issue", side_effect=read_all), \
                        patch.object(pub.time, "monotonic", side_effect=[0, 181]), patch("builtins.print"):
                    self.assertEqual(pub.verify_live("unused", "2027-01-01", at(5), False, proof), int(stale))
                    self.assertEqual(proof.exists(), not stale)
            self.assertEqual(json.loads(proof.read_bytes())["total"], 2)

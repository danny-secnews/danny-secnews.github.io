"""WATCH_BASE=<기준 커밋 SHA>로 두 복사본에서 같은 원자료의 다음 호를 대조한다."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[2]
BASE = os.environ.get("WATCH_BASE")

# --date만으로는 RSS lastBuildDate가 실행 시각에 따라 달라지므로 시계도 고정한다.
BUILD = """
import sys
sys.path.insert(0, "scripts")
import build
class Clock(build.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromisoformat(sys.argv[-1] + "T09:00:00+09:00").astimezone(tz)
build.datetime = Clock
raise SystemExit(build.main())
"""


def publish(root, day):
    docs = root / "docs"
    home = (docs / "index.html").read_bytes()
    for args in [
        ("-c", BUILD, "--mock", "--protect-existing", "--date", day),
        ("tools/build_manifest.py", "--no-nav"),
        ("tools/build_manifest.py", "--no-nav", "--check"),
        ("-c", BUILD.replace("import build", "import publication as build"),
         "check", "--day", day),
        ("scripts/desk.py",), ("scripts/search_index.py",), ("scripts/hub.py",),
        ("scripts/operations.py", "--verify-restore"),
    ]:
        subprocess.run([sys.executable, "-B", *args], cwd=root, check=True, timeout=60)
    if home != (docs / "index.html").read_bytes():
        raise AssertionError("일반호 발행이 포털 홈을 변경했습니다.")
    return {p.relative_to(docs): p.read_bytes() for pattern in
            ("daily/*.html", "data/*.json", "data/search/*.json", "rss.xml",
             "topics/**/*.html", "feeds/*.xml") for p in docs.glob(pattern)}


@unittest.skipUnless(BASE, "기준 커밋 SHA를 WATCH_BASE에 지정하세요.")
class DailyIsolation(unittest.TestCase):
    def test_broken_watch_does_not_change_daily(self):
        self.assertRegex(BASE, r"^[0-9a-f]{7,40}$")
        raw = subprocess.check_output(["git", "archive", "--format=tar", BASE], cwd=ROOT)
        with tempfile.TemporaryDirectory() as temp:
            before, after = Path(temp) / "before", Path(temp) / "after"
            with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
                archive.extractall(before, filter="data")
            # 두 쪽의 기사는 동일하게 둔다. 자동 발행으로 기준 브랜치가 앞서도 비교할 수 있다.
            shutil.copytree(before, after)
            for folder in ("scripts", "tools", "docs/assets"):
                shutil.rmtree(after / folder)
                shutil.copytree(ROOT / folder, after / folder)
            for page in ("docs/index.html", "docs/law/index.html"):
                shutil.copyfile(ROOT / page, after / page)
            shutil.copytree(ROOT / "docs/n2sf", after / "docs/n2sf", dirs_exist_ok=True)
            state = after / "docs/n2sf/status.json"
            state.write_bytes(b'{"broken":')
            issues = json.loads((before / "docs/data/archive.json").read_bytes())
            day = (date.fromisoformat(max(i["date"] for i in issues)) + timedelta(days=1)).isoformat()
            old, new = publish(before, day), publish(after, day)
            self.assertEqual(state.read_bytes(), b'{"broken":')
            self.assertIn(Path(f"daily/{day}.html"), new)
            self.assertEqual(old.keys(), new.keys())
            self.assertEqual([str(p) for p in old if old[p] != new[p]], [])
            print(f"손상된 Watch 기록을 둔 두 번째 발행본까지 데일리 산출물 {len(new)}개 동일")

"""Windows 작업 스케줄러에서 공개본과 main을 확인한다. 토큰은 파일에 쓰지 않는다."""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from publication import ISSUE_ERRORS, KST, decide, inspect_issue, public_reader  # noqa: E402

SITE = "https://danny-secnews.github.io"
SLUG = "danny-secnews/danny-secnews.github.io"
MAIN = f"https://raw.githubusercontent.com/{SLUG}/main/docs"
WORKFLOW = f"https://api.github.com/repos/{SLUG}/actions/workflows/daily.yml"
LOG = logging.getLogger("SecNews")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def dispatch(git: Path, mode: str) -> None:
    if not git.is_absolute() or git.name.lower() != "git.exe" or mode not in ("auto", "test"):
        raise ValueError("잘못된 실행 설정")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "GCM_"))}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    query = f"protocol=https\nhost=github.com\npath={SLUG}.git\nusername=danny-secnews\n\n"
    result = subprocess.run(
        [str(git), "-c", "core.askPass=", "credential", "fill"], cwd=HERE, input=query,
        capture_output=True, text=True, timeout=25, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    cred = dict(row.split("=", 1) for row in result.stdout.splitlines() if "=" in row)
    if result.returncode or cred.get("username", "").lower() != "danny-secnews" or not cred.get("password"):
        raise RuntimeError("GitHub 인증 불가")
    request = Request(
        WORKFLOW + "/dispatches",
        data=json.dumps({"ref": "main", "inputs": {"mode": mode}}).encode(),
        headers={"Authorization": "Bearer " + cred["password"], "User-Agent": "SecNews-Windows",
                 "Accept": "application/vnd.github+json", "Content-Type": "application/json"},
        method="POST",
    )
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        run_id = json.load(response).get("workflow_run_id") if response.status == 200 else None
        LOG.info("requested mode=%s HTTP=%d run=%s", mode, response.status, run_id)


def inspect_at(base: str, now: datetime) -> str:
    try:
        stamp = inspect_issue(public_reader(base), now.date().isoformat())
    except ISSUE_ERRORS as error:
        LOG.info("%s unavailable=%s", "pages" if base == SITE else "main", type(error).__name__)
        return "publish"
    action = decide(now, stamp)
    LOG.info("%s collected=%s action=%s", "pages" if base == SITE else "main", stamp.isoformat(), action)
    return action


def watch(git: Path, now: datetime) -> int:
    if inspect_at(SITE, now) == "skip":
        return 0
    # Pages만 늦으면 기사를 다시 만들지 않는다. 다음 점검에서 공개 여부를 재확인한다.
    if inspect_at(MAIN, now) == "skip":
        LOG.warning("main ready, check Pages deployment")
        return 2
    # 네트워크 지연으로 둘 다 확인하지 못해도 Actions에서 최신 main으로 재판정한다.
    dispatch(git, "auto")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--git", type=Path, required=True)
    ap.add_argument("--probe", choices=("test", "auto"), help="설치 확인용 수동 실행")
    args = ap.parse_args()
    log = RotatingFileHandler(HERE / "status.log", maxBytes=256000, backupCount=2, encoding="utf-8")
    log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(log)
    LOG.setLevel(logging.INFO)
    try:
        if args.probe:
            dispatch(args.git, args.probe)
            return 0
        return watch(args.git, datetime.now(KST))
    except Exception as error:
        # 인증 응답이나 예외 본문은 기록하지 않는다.
        LOG.error("check failed=%s HTTP=%s", type(error).__name__,
                  error.code if isinstance(error, HTTPError) else "-")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

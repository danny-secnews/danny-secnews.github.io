"""실행별 검증 자료를 공개 가능한 35일 기록과 Actions 요약으로 만든다."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from publication import DEADLINE, KST

ROOT = Path(__file__).resolve().parents[1]
HEALTHY = {"ok", "empty"}
LABELS = {"ok": "정상", "empty": "기간 내 신규 없음", "network": "연결 오류",
          "timeout": "시간 초과", "http": "HTTP 오류", "parse": "형식 오류"}


def as_kst(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("시각에 시간대가 없습니다.")
    return stamp.astimezone(KST)


def read_json(path: Path, fallback=None):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return fallback


def configured_sources() -> dict[str, str]:
    names = {}
    for cat in read_json(ROOT / "feeds.json")["categories"]:
        for feed in cat["feeds"]:
            key = hashlib.sha256(feed["url"].encode()).hexdigest()[:16]
            names.setdefault(key, feed["name"])
    return names


def source_rows(rows: list, previous: list, names: dict) -> list:
    # 불러온 원문, 예외 메시지, URL이나 헤더는 기록하지 않는다.
    streak = {row["id"]: row["streak"] for row in previous}
    cleaned = []
    for raw in rows:
        key = raw["id"]
        status = raw["status"]
        code = raw["http_status"]
        counts = {k: raw[k] for k in ("parsed", "recent", "included", "attempts")}
        if (status not in LABELS or key not in names
                or any(type(v) is not int or v < 0 for v in counts.values())
                or (code is not None and (type(code) is not int or not 100 <= code <= 599))):
            raise ValueError("수집원 상태 형식 오류")
        cleaned.append({"id": key, "name": names[key], "status": status, "http_status": code,
                        **counts, "streak": 0 if status in HEALTHY else streak.get(key, 0) + 1})
    if len(cleaned) != len(names) or {s["id"] for s in cleaned} != set(names):
        raise ValueError("수집원별 기록이 중복되거나 빠졌습니다.")
    return cleaned


def update(history: dict, *, started: str, checked: datetime, trigger: str, action: str,
           run_id: str, attempt: str, result: str, report: dict | None,
           proof: dict | None, names: dict) -> dict:
    day = as_kst(started).date()
    if history.get("version") != 1:
        raise ValueError("발행 기록 버전을 확인하세요.")
    days = history["days"]
    if days and date.fromisoformat(days[0]["date"]) > day:
        raise ValueError("이전 날짜 실행으로 최근 기록을 덮어쓸 수 없습니다.")
    if (trigger not in {"schedule", "workflow_dispatch"} or not run_id.isdigit()
            or not attempt.isdigit() or action not in {"publish", "refresh", "force", "skip", "probe"}
            or result not in {"collection_failed", "build_failed", "publish_failed", "unverified", "confirmed"}):
        raise ValueError("잘못된 실행 정보")
    current = dict(next((d for d in days if d["date"] == day.isoformat()), {}))
    runs = list(current.get("runs", []))
    if any(r["id"] == run_id and r["attempt"] == attempt for r in runs):
        return history
    for key in ("first_confirmed_at", "first_generated_at", "latest_generated_at", "last_success_at",
                "first_trigger", "total", "on_time", "sources_at", "source_result"):
        current.setdefault(key, None)
    current.setdefault("sources", [])
    current.update(date=day.isoformat(), last_trigger=trigger, last_action=action, run_id=run_id,
                   last_result=result, last_checked_at=checked.astimezone(KST).isoformat())
    run = {"id": run_id, "attempt": attempt, "trigger": trigger, "action": action,
           "started_at": started, "result": result}
    if report:
        if as_kst(report["generated_at"]).date() != day:
            raise ValueError("다른 날짜의 수집 기록입니다.")
        prior = next((d["sources"] for d in days if d["sources"]), [])
        rows = source_rows(report["sources"], prior, names)
        source_result = ("probe" if action == "probe" else
                         "published" if result == "confirmed" else
                         "unverified" if result == "unverified" else "failed")
        current.update(sources=rows, sources_at=report["generated_at"], source_result=source_result)
        if source_result in {"published", "unverified"} and not current["first_generated_at"]:
            current["first_generated_at"] = report["generated_at"]
        run.update(collected_at=report["generated_at"],
                   errors={r["id"]: r["status"] for r in rows if r["status"] not in HEALTHY})
    if result == "confirmed":
        if not proof:
            raise ValueError("공개 확인 근거가 없습니다.")
        stamp = as_kst(proof["generated_at"])
        confirmed = as_kst(proof["confirmed_at"])
        if stamp.date() != day or confirmed < stamp or type(proof["total"]) is not int:
            raise ValueError("부정확한 공개 확인 자료입니다.")
        run.update(confirmed_at=confirmed.isoformat(), generated_at=stamp.isoformat())
        if current["source_result"] == "unverified" and current["sources_at"] == stamp.isoformat():
            current["source_result"] = "published"
        if current["first_confirmed_at"] is None:
            current.update(first_confirmed_at=confirmed.isoformat(),
                           first_generated_at=current["first_generated_at"] or stamp.isoformat(),
                           first_trigger=trigger, on_time=confirmed <= datetime.combine(day, DEADLINE, KST))
        current.update(latest_generated_at=stamp.isoformat(), total=proof["total"],
                       last_success_at=confirmed.isoformat())
    current["runs"] = (runs + [run])[-20:]
    cutoff = day - timedelta(days=34)
    keep = [d for d in days if cutoff <= date.fromisoformat(d["date"]) < day]
    return {"version": 1, "updated_at": current["last_checked_at"], "days": [current, *keep]}


def classify(env: dict) -> str:
    if env.get("COLLECT_RESULT") == "failure":
        return "collection_failed"
    if env.get("CHECK_RESULT") != "success":
        return "build_failed"
    if env.get("PUSH_RESULT") == "failure":
        return "publish_failed"
    if env.get("LIVE_RESULT") != "success":
        return "unverified"
    return "confirmed"


def summarize(row: dict) -> None:
    lines = ["## 발행 및 수집 상태", "",
             f"{row['date']} · {row['last_trigger']} · {row['last_action']} · {row['last_result']}",
             f"\n최초 공개 확인 {row['first_confirmed_at'] or '미확인'}",
             f"\n수집원 점검 {row['sources_at'] or '기록 없음'}", "",
             "|수집원|상태|해석|기간 내|선별|요청|연속 실패|", "|---|---|---:|---:|---:|---:|---:|"]
    for s in row["sources"]:
        code = f" {s['http_status']}" if s["status"] == "http" else ""
        lines.append(f"|{s['name']}|{LABELS[s['status']]}{code}|{s['parsed']}|{s['recent']}|"
                     f"{s['included']}|{s['attempts']}|{s['streak']}|")
        if s["streak"] >= 2:
            print(f"::warning::{s['name']} 연속 {s['streak']}회 실패. 수집원 점검 필요")
    print("\n".join(lines))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print("\n".join(lines), file=out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--proof", type=Path, required=True)
    args = parser.parse_args()
    env = os.environ
    history = read_json(args.file, {"version": 1, "days": []})
    record = update(history, started=env["PLAN_TIME"], checked=datetime.now(KST),
                    trigger=env["GITHUB_EVENT_NAME"], action=env["PLAN_ACTION"],
                    run_id=env["GITHUB_RUN_ID"], attempt=env["GITHUB_RUN_ATTEMPT"],
                    result=classify(env), report=read_json(args.report), proof=read_json(args.proof),
                    names=configured_sources())
    summarize(record["days"][0])
    args.file.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""수집·검색·월간 비교에서 같은 기사와 출처를 같은 방식으로 센다."""
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path

from news_identity import key, relation
from urgency import classify

WEIGHT = {"urgent": 2, "important": 1, "normal": 0}
LABEL = {"urgent": "긴급", "important": "중요", "normal": "일반"}


def feeds(config):
    return {feed["name"]: feed for cat in config.get("categories", []) for feed in cat["feeds"]}


def history(folder, day):
    """같은 날의 재실행은 직전 발행본으로 보지 않는다. 최근 7일의 가장 최근 수록분만 비교."""
    result = {}
    for offset in range(1, 8):
        stamp = str(date.fromisoformat(day) - timedelta(days=offset))
        path = Path(folder) / (stamp + ".json")
        if not path.is_file():
            continue
        issue = json.loads(path.read_bytes())
        if issue["date"] != stamp:
            raise ValueError("이전 일반호 날짜 불일치")
        remember(result, issue, latest_first=True)
    return result


def remember(seen, issue, latest_first=False):
    for cat in issue["categories"]:
        for item in cat["items"]:
            ident = key(item["link"])
            if ident and (not latest_first or ident not in seen):
                seen[ident] = (issue["date"], item)


def annotate(item, category, feed, seen, day):
    ident = key(item["link"])
    if not ident:
        raise ValueError("원문 주소 오류")
    prior_day, prior = seen.get(ident, (None, None))
    if prior_day and not 1 <= (date.fromisoformat(day) - date.fromisoformat(prior_day)).days <= 7:
        prior_day = prior = None
    level, reason = classify(item, category)
    fields = {"priority": level, "reason": reason,
              "publisher": feed.get("publisher") or item["source"],
              "official": bool(feed.get("official")), "state": relation(prior, item)}
    if ident != item["link"]:
        fields["identity"] = ident
    if prior_day:
        fields["previous"] = prior_day
    return fields


def sort_key(item):
    return (WEIGHT[item["priority"]], item["official"], item["state"] == "updated",
            item.get("published") or "")


def balanced(candidates, limit, assigned):
    """긴급은 최우선. 이후 기관 및 발행처별 대표 기사, 남는 자리는 편중을 줄이며 배정한다."""
    pool = sorted(candidates, key=sort_key, reverse=True)
    result = []
    counts = Counter()
    while pool and len(result) < limit:
        # 긴급은 매체 수와 관계없이 앞에 둔다. 나머지는 같은 발행처의 다른 피드를 합산한다.
        if pool[0]["priority"] == "urgent":
            index = 0
        else:
            def order(i):
                row = pool[i]
                source = row["publisher"]
                return (counts[source] > 0, not row["official"], counts[source],
                        -WEIGHT[row["priority"]], assigned[source], i)
            index = min(range(len(pool)), key=order)
        chosen = pool.pop(index)
        result.append(chosen)
        counts[chosen["publisher"]] += 1
        assigned[chosen["publisher"]] += 1
    return sorted(result, key=sort_key, reverse=True)

"""Fixed all-slot scoring, plus the actual cost and availability of each writer."""

from collections import Counter, defaultdict
from hashlib import sha256
from statistics import median

from ..deliberate.report import comparison, costs
from ..first_turn import protocol as first
from ..first_turn.report import ratings
from ..host import digest
from .protocol import ARMS


def summarize(root, jobs, panels, sealed, calls):
    paths = [root / "review-a.json", root / "review-b.json"]
    a, b = [ratings(first.read(path), panels, jobs) for path in paths]
    agreement = {
        metric: sum(a[i][arm][metric] == b[i][arm][metric] for i in a for arm in ARMS)
        for metric in (*first.AXES, "pass")
    }
    split = defaultdict(list)
    time = defaultdict(float)
    states = sealed["states"]
    for row in calls:
        label = row["label"]
        split[label.split("/")[1]].append(row)
        time[label] += row["reply"]["ms"]
    return {
        "sealed": digest(sealed),
        "review_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in paths},
        "cases_per_arm": len(jobs),
        "statuses": {
            arm: dict(Counter(row[arm]["status"] for row in states.values())) for arm in ARMS
        },
        "answers_with_citations": {
            arm: sum(bool(row[arm]["cited"]) for row in states.values()) for arm in ARMS
        },
        "primary": comparison(a),
        "second": comparison(b),
        "agreement": {"denominator": len(a) * len(ARMS), "same": agreement},
        "total": costs(calls),
        "by_stage": {arm: costs(rows) for arm, rows in split.items()},
        "median_provider_ms_including_planner": {
            arm: round(median(time[f"{i}/planner"] + time[f"{i}/{arm}"] for i in states), 3)
            for arm in ARMS
        },
    }

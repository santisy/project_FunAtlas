"""Primary paired changes use fresh scores of the baseline in the same panels."""

from collections import Counter, defaultdict
from hashlib import sha256
from statistics import median

from funatlas.flash import Completion
from funatlas.studio.billing import SCALE, charged

from ..first_turn import protocol as first
from ..first_turn.report import ratings
from ..host import digest
from . import protocol as p

PAIRS = {
    "writer_with_records": ("candidate_offered", "original_offered"),
    "writer_without_records": ("candidate_empty", "original_empty"),
    "records_original": ("original_offered", "original_empty"),
    "records_candidate": ("candidate_offered", "candidate_empty"),
}


def comparison(scores):
    outcomes = {
        arm: {
            metric: sum(marks[arm][metric] for marks in scores.values())
            for metric in (*first.AXES, "pass")
        }
        for arm in p.ARMS
    }
    paired = {}
    for name, (after, before) in PAIRS.items():
        groups = {"gain": [], "loss": [], "both": [], "neither": []}
        for i, marks in scores.items():
            a, b = marks[after]["pass"], marks[before]["pass"]
            key = ("both" if a else "neither") if a == b else ("gain" if a else "loss")
            groups[key].append(int(i))
        paired[name] = {k: sorted(values) for k, values in groups.items()}
    return {"outcomes": outcomes, "paired_indices": paired}


def costs(rows):
    replies = [Completion.model_validate(r["reply"]) for r in rows]
    units = sum(map(charged, replies))
    return {
        "attempts": len(rows),
        "format_retries": len(rows) - len({r["label"] for r in rows}),
        "finishes": dict(Counter(r.finish for r in replies)),
        "input": sum(r.usage.prompt_tokens for r in replies),
        "cached": sum(r.usage.prompt_cache_hit_tokens for r in replies),
        "generated": sum(r.usage.completion_tokens for r in replies),
        "peak_units": units,
        "peak_cny": units / SCALE,
        "off_peak_cny": units / (2 * SCALE),
        "provider_ms": round(sum(r.ms for r in replies), 3),
    }


def usage(earlier, calls):
    groups = defaultdict(list)
    ms = defaultdict(float)
    for row in earlier + calls:
        label = row["label"]
        arm = label.split("/")[1]
        if arm in (*p.ARMS, "planner"):
            groups[arm].append(row)
            ms[label] += row["reply"]["ms"]
    return {
        "new_charges": costs(calls),
        "by_stage_including_archive": {arm: costs(group) for arm, group in groups.items()},
        "median_provider_ms_including_planner": {
            arm: round(median(ms[f"{i}/planner"] + ms[f"{i}/{arm}"] for i in range(24)), 3)
            for arm in p.ARMS
        },
    }


def summarize(root, jobs, panels, sealed, earlier, calls):
    reviews = [root / "review-a.json", root / "review-b.json"]
    a, b = [ratings(first.read(path), panels, jobs) for path in reviews]
    agreement = {
        metric: sum(a[i][arm][metric] == b[i][arm][metric] for arm in p.ARMS for i in a)
        for metric in (*first.AXES, "pass")
    }
    states = sealed["states"].values()
    return {
        "exploratory_reuse": True,
        "sealed": digest(sealed),
        "review_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in reviews},
        "cases_per_arm": len(jobs),
        "statuses": {arm: dict(Counter(row[arm]["status"] for row in states)) for arm in p.ARMS},
        "answers_with_citations": {
            arm: sum(bool(row[arm]["cited"]) for row in states) for arm in p.ARMS
        },
        "primary": comparison(a),
        "second": comparison(b),
        "agreement": {"denominator": len(a) * len(p.ARMS), "same": agreement},
        **usage(earlier, calls),
    }

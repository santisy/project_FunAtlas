"""Blind grading validation and descriptive, within-case contrasts."""

from collections import Counter, defaultdict
from hashlib import sha256
from statistics import median

from funatlas.flash import Completion
from funatlas.studio.billing import SCALE, charged

from ..host import digest, verify
from . import protocol as p

PAIRS = {
    "check_with_evidence": ("checked_offered", "original_offered"),
    "check_without_evidence": ("checked_empty", "original_empty"),
    "offer_original": ("original_offered", "original_empty"),
    "offer_checked": ("checked_offered", "checked_empty"),
}


def ratings(review, panels, jobs):
    verify(
        set(review) == {"panels_sha256", "cases"}
        and review["panels_sha256"] == digest(panels)
        and review["cases"].keys() == panels["cases"].keys(),
        "Unmatched panels",
    )
    scores = {}
    for job in jobs:
        label = job["label"]
        values = review["cases"][label]
        verify(values.keys() == job["answers"].keys(), f"Incomplete panel {label}")
        seen = {}
        row = {}
        for key, arm in job["answers"].items():
            grade = values[key]
            answer = panels["cases"][label]["answers"][key]
            bits = grade.get("passes")
            verify(
                set(grade) == {"passes", "note"}
                and isinstance(bits, list)
                and len(bits) == len(p.AXES)
                and all(type(bit) is bool for bit in bits)
                and (answer is not None or not any(bits))
                and isinstance(grade["note"], str)
                and grade["note"].strip(),
                f"Invalid rating {label}/{key}",
            )
            verify(seen.setdefault(digest(answer), bits) == bits, f"Inconsistent duplicate {label}")
            row[arm] = {**dict(zip(p.AXES, bits, strict=True)), "pass": all(bits)}
        scores[str(job["index"])] = row
    return scores


def comparison(scores):
    summary = {
        arm: {test: sum(s[arm][test] for s in scores.values()) for test in (*p.AXES, "pass")}
        for arm in p.ARMS
    }
    contrasts = {}
    for pair, (treatment, baseline) in PAIRS.items():
        rows = {"gain": [], "loss": [], "both": [], "neither": []}
        for i, marks in scores.items():
            after = marks[treatment]["pass"]
            before = marks[baseline]["pass"]
            label = (
                ("both" if after else "neither")
                if after == before
                else ("gain" if after else "loss")
            )
            rows[label].append(int(i))
        contrasts[pair] = {key: sorted(indices) for key, indices in rows.items()}
    return {"outcomes": summary, "paired_indices": contrasts}


def expenses(calls):
    groups = defaultdict(list)
    latency = defaultdict(float)
    for call in calls:
        reply = Completion.model_validate(call["reply"])
        groups[call["stage"]].append(reply)
        groups["all"].append(reply)
        latency[call["label"]] += reply.ms
    budget = {}
    for name, group in groups.items():
        units = sum(charged(reply) for reply in group)
        budget[name] = {
            "calls": len(group),
            "prompt": sum(reply.usage.prompt_tokens for reply in group),
            "cached": sum(reply.usage.prompt_cache_hit_tokens for reply in group),
            "generated": sum(reply.usage.completion_tokens for reply in group),
            "peak_units": units,
            "peak_cny": units / SCALE,
            "off_peak_cny": units / (2 * SCALE),
            "provider_ms": round(sum(reply.ms for reply in group), 3),
        }
    times = {}
    for arm in p.ARMS:
        original = arm.replace("checked", "original")
        per_case = [
            latency[f"{i}/planner"]
            + latency[f"{i}/{original}"]
            + (latency[f"{i}/{arm}"] if arm != original else 0)
            for i in range(24)
        ]
        times[arm] = round(median(per_case), 3)
    return {"usage": budget, "median_provider_ms_per_case": times}


def summarize(root, jobs, contexts, sealed, panels, calls):
    raters = [root / "review-a.json", root / "review-b.json"]
    a, b = [ratings(p.read(path), panels, jobs) for path in raters]
    same = {
        test: sum(a[i][arm][test] == b[i][arm][test] for i in a for arm in p.ARMS)
        for test in (*p.AXES, "pass")
    }
    statuses = {
        arm: dict(Counter(row[arm]["status"] for row in sealed["states"].values()))
        for arm in p.ARMS
    }
    cited = {
        arm: sum(bool(row[arm]["cited"]) for row in sealed["states"].values()) for arm in p.ARMS
    }
    return {
        "sealed": digest(sealed),
        "review_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in raters},
        "opportunities_per_arm": len(jobs),
        "plans": sum("failure" not in row for row in contexts["rows"].values()),
        "contexts_with_records": sum(
            bool(row.get("supplied")) for row in contexts["rows"].values()
        ),
        "records_offered": sum(len(row.get("supplied", [])) for row in contexts["rows"].values()),
        "statuses": statuses,
        "answers_with_citations": cited,
        "primary": comparison(a),
        "second": comparison(b),
        "agreement": {"denominator": len(a) * len(p.ARMS), "same": same},
        **expenses(calls),
    }

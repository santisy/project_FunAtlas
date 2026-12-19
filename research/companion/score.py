"""Keep null slots and harms. Resample whole titles or author batches and correct primary tests."""

from __future__ import annotations

from collections import Counter, defaultdict
from math import comb
from statistics import median

import numpy as np

from funatlas.studio.billing import SCALE, charged

from .meter import digest
from .protocol import DESIGN, FACTS, PAIRS, ballot, numeric, require


def sign(values):
    positive = sum(v > 0 for v in values)
    negative = sum(v < 0 for v in values)
    n = positive + negative
    p = min(1, 2 * sum(comb(n, i) for i in range(min(positive, negative) + 1)) / 2**n)
    return dict(positive=positive, negative=negative, tied=len(values) - n, p=p)


def interval(observations):
    groups = defaultdict(list)
    for key, diff in observations:
        groups[key].append(diff)
    sums = np.array([sum(v) for v in groups.values()])
    counts = np.array([len(v) for v in groups.values()])
    samples = np.random.default_rng(20261219).integers(0, len(sums), size=(10_000, len(sums)))
    scores = sums[samples].sum(axis=1) / counts[samples].sum(axis=1)
    ci = [round(float(x), 6) for x in np.percentile(scores, [2.5, 97.5])]
    diffs = Counter(v for _, v in observations)
    return dict(
        n=len(observations),
        positive=diffs[1],
        negative=diffs[-1],
        unchanged=diffs[0],
        net=round(sum(v for _, v in observations) / len(observations), 6),
        ci95=ci,
        group_sign=sign(sums.tolist()),
    )


def holm(items):
    last = 0.0
    for i, x in enumerate(sorted(items, key=lambda a: a["group_sign"]["p"])):
        adjusted = min(1.0, max(last, x["group_sign"]["p"] * (len(items) - i)))
        x["p_holm"] = adjusted
        x["pass"] = bool(x["net"] >= 0.1 and x["ci95"][0] > 0 and adjusted < 0.05)
        last = adjusted


def evaluate(data, replies):
    facts = []
    design = []
    for case in data["cases"]:
        task = case["task"]
        i = task["id"]
        if case["test"] == "fact":
            observations = {}
            for a in FACTS:
                reply = replies.get(("fact-" + a, i))
                keys = case["arms"][a]["keys"]
                observations[a] = dict(numeric(reply, task["value"]), exposed=task["key"] in keys)
            facts.append(dict(id=i, app=task["app"], arms=observations))
            continue
        scores = {}
        for j, pair in enumerate(PAIRS):
            votes = [ballot(task, pair, m, replies.get((f"judge-{j}-{m}", i))) for m in (0, 1)]
            if not task["text"]:
                label = "unassigned text"
            elif not all(votes):
                label = "missing or invalid"
            elif votes[0]["better"] != votes[1]["better"]:
                label = "disagreement"
            else:
                label = votes[0]["better"]
            violations = [name for name in pair if all(v and v["violated"][name] for v in votes)]
            scores["-".join(pair)] = dict(
                result=label,
                repeat_rule_flags=violations,
                net=1 if label == pair[0] else -1 if label == pair[1] else 0,
            )
        design.append(dict(id=i, batch=task["batch"], pairs=scores))
    return facts, design


def comparisons(facts, design):
    out = {}
    for left, right in [
        ("companion", "unaided"),
        ("plain", "unaided"),
        ("companion", "plain"),
        ("companion", "withheld"),
        ("withheld", "unaided"),
    ]:
        series = []
        for row in facts:
            a = row["arms"]
            series.append(
                (
                    row["app"],
                    int(a[left]["status"] == "correct") - int(a[right]["status"] == "correct"),
                )
            )
        out["fact-" + left + "-" + right] = interval(series)
    for pair in PAIRS:
        name = "-".join(pair)
        scores = [r["pairs"][name] for r in design]
        stats = interval([(r["batch"], r["pairs"][name]["net"]) for r in design])
        stats["ratings"] = dict(Counter(s["result"] for s in scores))
        stats["repeat_rule_flags"] = {
            a: sum(a in s["repeat_rule_flags"] for s in scores) for a in pair
        }
        out["design-" + name] = stats
    holm(
        [
            out[k]
            for k in (
                "fact-companion-unaided",
                "design-companion-unaided",
                "design-companion-plain",
            )
        ]
    )
    return out


def costs(replies):
    groups = defaultdict(list)
    for (group, _), r in replies.items():
        if r:
            groups[group].append(r)
    return {
        name: dict(
            n=len(g),
            input_tokens=sum(v.usage.prompt_tokens for v in g),
            cached_tokens=sum(v.usage.prompt_cache_hit_tokens for v in g),
            output_tokens=sum(v.usage.completion_tokens for v in g),
            median_ms=round(median(v.ms for v in g), 3),
            p95_ms=round(float(np.percentile([v.ms for v in g], 95)), 3),
            peak_cny=round(sum(charged(v) for v in g) / SCALE, 8),
        )
        for name, g in sorted(groups.items())
    }


def score(data, replies):
    facts, design = evaluate(data, replies)
    require(len(facts) == len(design) == 120, "Include every frozen assignment.")
    counts = {}
    for arm in FACTS:
        rows = [row["arms"][arm] for row in facts]
        counts[arm] = dict(
            n=len(facts),
            exposed=sum(r["exposed"] for r in rows),
            outcomes=dict(Counter(r["status"] for r in rows)),
            invalid_form=sum(not r["valid_form"] for r in rows),
            confident_errors=sum(r["high_confidence_error"] for r in rows),
        )
    changes = comparisons(facts, design)
    arms = {}
    from scripts.companion.advice import parse

    for arm in DESIGN:
        tasks = [case for case in data["cases"] if case["test"] == "design" and case["arms"]]
        valid = []
        counts_used = []
        for c in tasks:
            msg = replies.get(("design-" + arm, c["task"]["id"]))
            n = len(c["arms"][arm]["keys"])
            answer = parse(msg, n) if msg else None
            counts_used.append(n)
            if answer:
                valid.append(answer)
        arms[arm] = dict(
            assigned=len(design),
            briefs=len(tasks),
            valid=len(valid),
            with_notes=sum(n > 0 for n in counts_used),
            selected_by_writer=sum(bool(a.used) for a in valid),
            returned_notes=sum(counts_used),
        )
    return dict(
        edition=data["edition"],
        selection=digest(data),
        facts=counts,
        design=arms,
        comparisons=changes,
        calls=costs(replies),
        per_item=dict(facts=facts, design=design),
    )

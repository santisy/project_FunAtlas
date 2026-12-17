"""Measure displaced targets separately from new successes and exact order changes."""

from math import comb, fsum
from statistics import mean, median

import numpy as np

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.outcomes import pair
from research.maker_workflows.architecture.requests import HOME

from .reduction import RUN, STUDY, lock


def upper(k: int, n: int, alpha: float = 0.025) -> float:
    """Exact one-sided binomial upper confidence limit."""
    if not 0 <= k <= n or n <= 0 or not 0 < alpha < 1:
        raise ValueError("Expected count, positive denominator and tail probability.")
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(65):
        p = (lo + hi) / 2
        prob = fsum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        if prob > alpha:
            lo = p
        else:
            hi = p
    return hi


def compare(slates, targets, expected, info, times, lane):
    duration = [mean([row[q][lane]["ms"] for row in times]) for q in slates]
    result = dict(
        ms=median(duration),
        p95=float(np.percentile(duration, 95)),
        processed=mean(row[lane]["processed"] for row in times[0].values()),
        measured={},
    )
    authors = {q: d["author"] for q, d in info.items()}
    for n in (8, 24, 96):
        differences = {}
        overlap = []
        exact = short = 0
        for q, panel in slates.items():
            original = expected[q][:n]
            new = panel[lane][:n]
            short += len(new) < n
            overlap.append(len(set(original) & set(new)) / n)
            exact += original == new
            if q in info:
                if q in targets:
                    truth = set(targets[q])
                    check(len(truth) == 2, "Missing targets")
                    differences[q] = int(truth <= set(new)) - int(truth <= set(original))
                else:
                    differences[q] = 0
        summary = pair(differences, authors, details=True)
        for group in ("author", "genre"):
            summary[group] = {
                k: pair({q: v for q, v in differences.items() if info[q][group] == k}, authors)
                for k in sorted({r[group] for r in info.values()})
            }
        result["measured"][n] = dict(
            overlap=mean(overlap),
            exact=exact,
            short=short,
            delta=summary,
            upper_loss=upper(summary["losses"], len(info)),
        )
    return result


def run():
    registration = lock()
    check(
        all(
            (HOME / f"{side}-{stage}-ratings.json").is_file()
            for side in ("left", "right")
            for stage in ("evidence", "practical")
        ),
        "Pending main judgments",
    )
    reference = read(RUN / "multivector.json")
    slates = read(STUDY / "results.json")
    info = read(HOME / "controls/membership.json")
    targets = read(HOME / "controls/targets.json")
    times = [read(STUDY / p) for p in ("initial.json", "reverse.json")]
    check(
        len(slates) == 444
        and set(slates) == set(reference)
        and len(info) == 144
        and set(targets) <= set(info) <= set(reference),
        "Unexpected rows",
    )
    output = {}
    for method in ("batch", "candidate", "sample"):
        output[method] = compare(slates, targets, reference, info, times, method)
        row = output[method]
        print(method, row["ms"], row["p95"])
        for n, r in row["measured"].items():
            print(
                n,
                round(r["overlap"], 4),
                r["exact"],
                r["short"],
                r["delta"]["wins"],
                r["delta"]["losses"],
                round(r["upper_loss"], 4),
            )
    exact = output["batch"]
    estimate = output["sample"]
    gate = dict(
        speed=estimate["ms"] <= 0.8 * exact["ms"],
        tail=estimate["p95"] <= exact["p95"],
        overlap=estimate["measured"][24]["overlap"] >= 0.95,
        displacement=all(estimate["measured"][n]["upper_loss"] <= 0.05 for n in (24, 96)),
    )
    report = dict(lock=registration, roster=digest(slates), methods=output, gates=gate)
    save(STUDY / "comparison.json", report)
    print(gate, digest(report))


if __name__ == "__main__":
    run()

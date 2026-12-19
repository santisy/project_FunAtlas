"""Compute paired comparisons from individual ballots. No dependency on inference or the archive."""

from __future__ import annotations

from collections import Counter
from math import comb

import numpy as np


def sign_test(wins, losses):
    n = wins + losses
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n)


def holm(values):
    out = {}
    previous = 0.0
    for i, key in enumerate(sorted(values, key=values.__getitem__)):
        out[key] = previous = min(1.0, max(previous, (len(values) - i) * values[key]))
    return out


def cluster_interval(rows, column):
    """Resample whole clusters with replacement. Use all assigned slots in the estimand."""
    grouped = {}
    for index, row in enumerate(rows):
        group = row[column] if row[column] is not None else ("absent", index)
        total, size = grouped.get(group, (0, 0))
        grouped[group] = (total + row["delta"], size + 1)
    cells = np.asarray(list(grouped.values()), dtype=np.int64)
    if not len(cells):
        raise ValueError("No slots")
    rng = np.random.default_rng(1702)
    indices = rng.integers(len(cells), size=(10_000, len(cells)))
    counts = cells[indices].sum(axis=1)
    lower, upper = np.quantile(counts[:, 0] / counts[:, 1], [0.025, 0.975], method="linear")
    return [float(lower), float(upper)]


def resolve(votes, opponent, challenger="extended"):
    """A reversal disagreement cannot become a win. Keep missing assignments in all rates."""
    result = dict(delta=0, outcome="missing", issue=False, other_issue=False, conflicts=0)
    if votes == ["identical"]:
        return {**result, "outcome": "identical"}
    if len(votes) != 2 or any(v is None for v in votes):
        return result
    first, second = votes
    result.update(
        issue=all(challenger in v["issues"] for v in votes),
        other_issue=all(opponent in v["issues"] for v in votes),
        conflicts=sum(int(v["conflict"]) for v in votes),
    )
    if first["choice"] != second["choice"]:
        return {**result, "outcome": "disagreement"}
    winner = first["choice"]
    if winner == "tie" or any(winner in v["issues"] for v in votes):
        return {**result, "outcome": "tie"}
    if winner not in (challenger, opponent):
        raise ValueError("Foreign winner")
    if winner == challenger:
        return {**result, "outcome": "win", "delta": 1}
    return {**result, "outcome": "loss", "delta": -1}


def summarize(rows):
    n = len(rows)
    counts = Counter(row["outcome"] for row in rows)
    win, loss = counts["win"], counts["loss"]
    return dict(
        slots=n,
        complete=n - counts["missing"],
        wins=win,
        losses=loss,
        unresolved=n - win - loss,
        counts=dict(counts),
        net=(win - loss) / n,
        rules=sum(row["issue"] for row in rows),
        comparator_rules=sum(row["other_issue"] for row in rows),
        conflicts=sum(row["conflicts"] for row in rows),
        sign_p=sign_test(win, loss),
        by_author=cluster_interval(rows, "batch"),
        by_title=cluster_interval(rows, "app"),
    )


def summarize_group(group, outcomes, comparators):
    by_arm = {
        c: summarize(
            [
                dict(summary[c], app=group[q]["app"], batch=group[q]["batch"])
                for q, summary in outcomes.items()
                if q in group
            ]
        )
        for c in comparators
    }
    corrected = holm({c: row["sign_p"] for c, row in by_arm.items()})
    passed = {}
    for c, row in by_arm.items():
        row["holm_p"] = corrected[c]
        passed[c] = dict(
            coverage=row["complete"] / row["slots"] >= 0.95,
            net=row["net"] >= 0.1,
            authors=row["by_author"][0] > 0,
            sources=row["by_title"][0] > 0,
            holm=corrected[c] < 0.05,
        )
    titles = len({r["app"] for r in group.values()} - {None})
    original = by_arm["original"]
    rule_gate = original["rules"] <= original["comparator_rules"]
    return dict(
        arms=by_arm,
        titles=titles,
        comparisons=passed,
        safety=rule_gate,
        clears_all=titles >= 30 and rule_gate and all(all(f.values()) for f in passed.values()),
    )

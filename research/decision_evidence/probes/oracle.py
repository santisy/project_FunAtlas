"""Reference checks on incomplete observations. Recompute unseen edges from every visited prefix."""

from __future__ import annotations

from ..secondary import require
from .assay import measures


def frontier(seen):
    children = set()
    visited = set()
    for path, walk in seen.items():
        for i, options in enumerate(walk.menus):
            reached = path[: i + 1]
            children.update((*path[:i], v) for v in options)
            visited.add(reached)
    return children - visited


def inspect(original, seen, report, truth):
    """The proof can rely only on accepted walks. The checker can also see the full game."""
    require(report["distinct_endings"] == len(seen), "Distinct end count")
    if seen[original].won:
        require(report["status"] == "already_won" and report["next_run"] is None, "Ignored win")
        return
    gaps = frontier(seen)
    require(report["open_edges"] == len(gaps), "Skipped branch")
    confirmed = {p for p, t in seen.items() if t.won}
    all_wins = {p for p, t in truth.items() if t.won}
    require(confirmed <= all_wins, "Unseen success")
    for p in truth.keys() - seen.keys():
        require(any(p[:i] in gaps for i in range(1, len(p) + 1)), "Undisclosed future")
    if not gaps and not confirmed:
        require(
            report["status"] == "no_win" and not all_wins and not report["bound"], "False closure"
        )
        return

    def rank(p, method):
        # Optimistically fill an unseen continuation with the original suffix when possible.
        future = p + original[len(p) :] if p in gaps else p
        first, edits = measures(original, future)
        return (-first, edits, p) if method == "latest" else (edits, -first, p)

    for key in ("latest", "fewest"):
        item = report[key]
        if not confirmed:
            require(item is None, "Invented winner")
            continue
        best = min(rank(p, key) for p in confirmed)
        certified = all(rank(x, key)[0] >= best[0] for x in gaps)
        path = best[2]
        require(
            item
            == dict(
                path=list(path),
                first_change=measures(original, path)[0],
                changes=measures(original, path)[1],
                proven=certified,
            ),
            "Wrong optimum",
        )
        if certified:
            require(min(rank(t, key)[0] for t in all_wins) == best[0], "Refuted optimum")
    choices = confirmed | gaps
    latest = -min(rank(v, "latest")[0] for v in choices)
    minimum = min(rank(v, "fewest")[0] for v in choices)
    failed = original[:latest]
    n = sum(p[:latest] == failed for p in seen)
    require(
        n == sum(p[:latest] == failed for p in truth)
        and all(p[:latest] != failed for p in all_wins),
        "Unjustified closure",
    )
    require(
        report["bound"]
        == dict(
            change_by=latest, at_least_edits=minimum, failed_prefix=list(failed), failed_endings=n
        ),
        "Inconsistent recovery bound",
    )
    require(
        all(a <= latest and b >= minimum for a, b in (measures(original, v) for v in all_wins)),
        "An unseen route refutes this bound",
    )
    key = report["priority"]
    if confirmed and report[key]["proven"]:
        require(
            report["status"] == "confirmed" and report["next_run"] is None,
            "Still requesting probes",
        )
    elif report["remaining"] == 0:
        require(
            report["status"] == "budget_exhausted" and report["next_run"] is None, "Over budget"
        )
    else:
        path = min(rank(p, key) for p in gaps)[2]
        require(
            report["status"] == "next"
            and report["next_run"]
            == dict(prefix=list(path), try_suffix=list(original[len(path) :])),
            "Wrong next experiment",
        )

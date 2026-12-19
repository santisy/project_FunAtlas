"""Expand playable evidence for the standalone reader without exposing maker programs."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from ..secondary import digest, require
from .history import FOUR, augment
from .study import describe, group, inputs, situations


def endings(chart):
    best = {}
    for path in sorted(chart, key=len, reverse=True):
        candidates = [best[path + str(i)] for i in range(1, len(chart[path].cards) + 1)]
        best[path] = min(candidates, key=lambda p: (-chart[p].distance, p)) if candidates else path
    return best


def summary(load):
    main = load("questions")
    history = load("history")
    first = list(main["tables"].values())
    second = list(history["tables"].values())
    cost = dict(
        fixed=sum(t["fixed"][t["best_fixed"]]["total"] for t in first),
        policy=sum(t["adaptive"]["total"] for t in first),
        after=sum(t["adaptive"]["total"] for t in second),
        simple=sum(t["adaptive"]["fixed_cost"] for t in second),
    )
    transfers = {}
    for study, name in [(main, "three"), (history, "four")]:
        tables = study["comparisons"]
        for start, title in [(0, "weather"), (4, "revision")]:
            for method in ("all", "adaptive"):
                entries = [t["scores"][method] for t in tables[start : start + 4]]
                transfers[f"{title}-{name}-{method}"] = {
                    k: sum(d[k] for d in entries) for k in ("covered", "errors")
                }
    return dict(cost=cost, transfers=transfers)


def views(load):
    charts = inputs()
    sample = load("mcp-questions")
    deck = {}
    stats = defaultdict(lambda: defaultdict(int))
    for name, chart in charts.items():
        rows = augment(situations(chart))
        best = endings(chart)
        scene = {}
        for p, row in rows.items():
            # Keep each result aligned with the named action, even if screen order differs.
            outcomes = {}
            for i, action in enumerate(chart[p].cards, 1):
                q = best[p + str(i)]
                outcomes[action] = [chart[q].distance, q]
            scene[p] = dict(path=row.path, state=row.values, choices=outcomes)
        deck[name] = scene
        for n in range(5):
            for fields in combinations(FOUR, n):
                label = "+".join(fields) or "menu"
                for kind, val in describe(group(rows, fields)).items():
                    stats[label][kind] += val
    checked = validate(load)
    return dict(charts=deck, counts=dict(stats), sample=sample, validated=checked, **summary(load))


def validate(load):
    """Reconstruct the receipt, six matching histories and all conditional endpoints."""
    sample = load("mcp-questions")
    calls = sample["calls"]
    require(len(calls) == 18 and len(sample["tools"]) == 11, "Missing client step")
    require(
        [i for i, r in enumerate(calls) if r["result"].get("error")] == [8, 9, 11, 16, 17],
        "Wrong rejection",
    )
    require(
        [i for i, r in enumerate(calls) if r["session"] == "two"] == [10, 11], "No second session"
    )
    require(calls[0]["result"]["revision"] == calls[10]["result"]["revision"], "Different brief")
    require(calls[3] == calls[12], "Interference")
    require(
        calls[3]["arguments"] == calls[11]["arguments"] == calls[16]["arguments"], "Other question"
    )
    require(
        calls[15]["result"]["revision"]
        == calls[17]["arguments"]["question"]["revision"]
        != calls[3]["arguments"]["question"]["revision"],
        "Stale test lost",
    )
    chart = inputs()[sample["chart"]]
    data = calls[1]["arguments"]["tree"]

    def units(p):
        return dict(
            distance=dict(value=p.distance, unit="km"),
            fuel=dict(value=p.fuel, unit="fuel"),
            left=dict(value=p.left, unit="flights"),
            previous=p.path[-1] if p.path else "start",
        )

    reconstructed = [
        dict(path=list(p.path), state=units(p), actions=list(p.cards)) for p in chart.values()
    ]
    require(
        data["positions"] == dict(count=len(chart), sha256=digest(reconstructed)), "Position source"
    )
    expected = ("unresolved", "ask", "closed", "preserve", "unseen", "incomplete")
    require(tuple(x["result"]["status"] for x in calls[2:8]) == expected, "Client verdicts")
    require(
        calls[14]["result"]["status"] == "incomplete" and calls[14]["result"]["next_check"] == [],
        "Incomplete tree",
    )
    require(
        calls[3]["result"]["ask"] == "previous" and not calls[3]["result"]["common_moves"],
        "No follow-up",
    )
    for c in calls[2:7]:
        q, r = c["arguments"]["question"], c["result"]
        require(
            q["tree"] == r["tree"] == calls[1]["result"]["receipt"]
            and r["origin"] == "replay_reference",
            "Missing citation",
        )
        paths = [
            i
            for i, p in chart.items()
            if sorted(p.cards) == sorted(q["menu"])
            and all(units(p)[k] == v for k, v in q["known"].items())
        ]
        require(len(paths) == r["matches"], "Different matching sample")
        for i in paths:
            pt = chart[i]
            wins = {
                pt.cards[int(k[len(i)]) - 1]
                for k, t in chart.items()
                if k.startswith(i) and not t.cards and t.distance >= 22
            }
            if r["status"] == "closed":
                require(not wins, "Premature closure")
            if r["status"] == "preserve":
                require(
                    bool(r["common_moves"]) and set(r["common_moves"]) <= wins, "Bad suggestion"
                )
            else:
                require(not r["common_moves"], "Unexpected suggestion")
    return len(calls)

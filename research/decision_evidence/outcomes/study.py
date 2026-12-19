"""Exhaustive consequences under six explicit questions. Rebuild from public tables only."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from ..questions.study import BASE, PLAN_HASH, browser_consistency, inputs
from ..secondary import digest, file_hash, require
from .oracle import Ending, reference

HERE = Path(__file__).parent
PLAN = "caab836d310ad79dcb4b453777c26ebc4359089e3869416cbebe008d6fa0d412"
FUEL = dict(field="fuel", unit="fuel", prefer="larger")
DISTANCE = dict(field="distance", unit="km", prefer="larger")
CAPPED = dict(DISTANCE, target=dict(unit="km", value=22))
PROBES = {
    "delivered": ("goal", [DISTANCE, FUEL]),
    "delivered_cap": ("goal", [CAPPED, FUEL]),
    "distance": ("goal", [DISTANCE]),
    "fuel": ("goal", [FUEL]),
    "all": ("all", [DISTANCE, FUEL]),
    "all_cap": ("all", [CAPPED, FUEL]),
}
LABELS = ("no_eligible", "one_eligible", "same_outcomes", "same_frontier", "partial_cover", "split")
SHIFTS = (
    ("delivered", "all"),
    ("delivered", "delivered_cap"),
    ("all", "all_cap"),
    ("delivered_cap", "all_cap"),
)


def branches(chart):
    """Trace each complete button sequence forward from each shorter prefix."""
    paths = defaultdict(lambda: defaultdict(list))
    for k, point in chart.items():
        if point.cards:
            continue
        leaf = Ending(point.path, point.distance >= 22, point.values())
        for i in range(len(k)):
            p = k[:i]
            a = chart[p].cards[int(k[i]) - 1]
            require(leaf.path[i] == a, "Button name mismatch")
            paths[p][a].append(leaf)
    return {k: paths[k] for k in sorted(paths, key=lambda k: (len(k), k))}


def measure(menu, options):
    reached = {k for k, v in options.items() if any(e.won for e in v)}
    sure = {k for k, v in options.items() if all(e.won for e in v)}
    row = dict(buttons=len(menu), live=len(reached), safe=len(sure))
    for mode, (subset, tests) in PROBES.items():
        stats, _, _, _ = reference(menu, options, subset, tests)
        row[mode] = stats
        require(stats["status"] in LABELS, "Non-decision")
        if subset == "goal":
            require(
                {a for a, x in stats["options"].items() if x["eligible"]} == reached, "Goal mix"
            )
        if len(tests) == 1:
            require(stats["status"] != "split", "Single metric split")
    require(row["delivered_cap"] == row["fuel"], "Saturated objective changed an outcome")
    return row


def describe(rows):
    def counts(iterable):
        return dict(sorted(Counter(iterable).items()))

    def risk(r):
        return 0 < r["safe"] < r["live"]

    result = dict(
        decisions=len(rows),
        buttons=sum(r["buttons"] for r in rows),
        live=sum(r["live"] for r in rows),
        safe=sum(r["safe"] for r in rows),
        moves=counts(str(r["buttons"]) for r in rows),
        delivery=counts(str(r["live"]) for r in rows),
        alternatives=sum(r["live"] >= 2 for r in rows),
        different_risk=sum(risk(r) for r in rows),
        same_exposure=sum(r["live"] >= 2 and not risk(r) for r in rows),
        probes={},
        shifts={},
    )
    for mode in PROBES:
        split = [r for r in rows if r[mode]["status"] == "split"]
        result["probes"][mode] = dict(
            statuses=counts(r[mode]["status"] for r in rows),
            split_live=counts(str(r["live"]) for r in split),
            exclusive_pairs=sum(len(r[mode]["exclusive"]) >= 2 for r in split),
            same_but_risk=sum(r[mode]["status"] == "same_outcomes" and risk(r) for r in rows),
            efficient_moves=sum(
                x["efficient"] > 0 for r in rows for x in r[mode]["options"].values()
            ),
            necessary_moves=sum(len(r[mode]["exclusive"]) for r in rows),
        )
    for start, end in SHIFTS:
        result["shifts"][f"{start}-{end}"] = counts(
            r[start]["status"] + ">" + r[end]["status"] for r in rows
        )
    return result


def illustrate(table, chart, p, data, routes):
    ids = {v.path: name for name, v in chart.items()}
    lines = {
        a: [
            {
                "buttons": ids[e.path],
                "distance": e.values["distance"],
                "fuel": e.values["fuel"],
                "won": e.won,
            }
            for e in items
        ]
        for a, items in routes.items()
    }
    return dict(
        table=table,
        prefix=p,
        actions=list(chart[p].path),
        current=chart[p].values(),
        endings=lines,
        result=data,
    )


def run():
    require(file_hash(HERE / "plan.md") == PLAN, "Outcome protocol changed")
    charts = inputs()
    browser_consistency(charts)
    # Both browser-checked inputs precede all archive-only candidates for illustrations.
    priority = ["creation-1-733", "creation-2-733"]
    per_table = {}
    full = []
    final = []
    earlier = []
    examples = {}
    for table in priority + [k for k in charts if k not in priority]:
        chart = charts[table]
        rows = {}
        for p, lines in branches(chart).items():
            row = measure(chart[p].cards, lines)
            rows[p] = row
            full.append(row)
            (final if len(p) == 5 else earlier).append(row)
            probe = row["delivered"]
            if "split" not in examples and len(probe["exclusive"]) >= 2:
                require(probe["status"] == "split", "Wrong split")
                examples["split"] = illustrate(table, chart, p, row, lines)
            if (
                "risk" not in examples
                and probe["status"] == "same_outcomes"
                and 0 < row["safe"] < row["live"]
            ):
                examples["risk"] = illustrate(table, chart, p, row, lines)
        require(len(rows) == 247, "Incomplete chart")
        per_table[table] = dict(
            **describe(list(rows.values())),
            rows=digest(rows),
            # Keep a compact button-prefix map to make every classification addressable.
            prefixes={
                p: [
                    r["buttons"],
                    r["live"],
                    r["safe"],
                    *(LABELS.index(r[k]["status"]) for k in PROBES),
                ]
                for p, r in rows.items()
            },
        )
    return dict(
        plan=PLAN,
        charts=PLAN_HASH,
        labels=list(LABELS),
        columns=["buttons", "delivery_possible", "delivery_unavoidable", *PROBES],
        probes={k: dict(include=i, objectives=o) for k, (i, o) in PROBES.items()},
        tables=per_table,
        all=describe(full),
        final=describe(final),
        earlier=describe(earlier),
        examples=examples,
    )


if __name__ == "__main__":
    from ..common import save

    result = run()
    save(BASE / "outcomes.json", result)
    print("Tables", len(result["tables"]), "decisions", result["all"]["decisions"])

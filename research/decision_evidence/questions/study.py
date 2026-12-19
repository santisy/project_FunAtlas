"""Measure the cost and limits of clarification on already published flight tables."""

from __future__ import annotations

import gzip
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, fields
from itertools import combinations, permutations
from pathlib import Path

from ..secondary import digest, file_hash, require
from .core import Policy, Situation, apply, decision, strategy

HOME = Path(__file__).resolve().parent
REPO = HOME.parents[2]
BASE = HOME.parent / "evidence"
SETTINGS = HOME / "plan.json"
PLAN_HASH = "f0ce6c3dff509010a3b270f1d166908ba281ec71e89bab5df0e622117c494944"
FIELDS = ("distance", "fuel", "left")
SUBSETS = tuple(s for n in range(4) for s in combinations(FIELDS, n))
METHODS = ("menu", "all", "adaptive")


def inputs():
    setup = json.loads(SETTINGS.read_bytes())
    require(
        file_hash(SETTINGS) == PLAN_HASH and file_hash(HOME / "plan.md") == setup["plan"],
        "Study plan",
    )
    charts = {}
    for chart, expected in setup["charts"].items():
        source = REPO / chart
        require(
            source.is_file() and not source.is_symlink() and file_hash(source) == expected,
            "Changed flight table",
        )
        raw = json.loads(source.read_bytes())
        name = source.parts[-4] + "-" + source.parts[-3][-1]
        for seed in ["733", "1991"]:
            charts[f"{name}-{seed}"] = positions(raw, seed)
    return charts


@dataclass(frozen=True)
class Point:
    path: tuple[str, ...]
    cards: tuple[str, ...]
    distance: int
    fuel: int
    left: int

    def values(self):
        return {k: getattr(self, k) for k in FIELDS}


def positions(chart, seed):
    result = {}
    sequence = {"": ()}
    for key, raw in sorted(chart["skies"][seed].items(), key=lambda x: (len(x[0]), x[0])):
        p = "".join(str(int(i) + 1) for i in key)
        kind = "add-" if len(p) == 2 else ""
        actions = tuple(
            kind + chart["cards"][idx]["name"].lower().replace(" ", "-") for idx in raw["cards"]
        )
        require(len(actions) == len(set(actions)) == (3, 3, 2, 3, 3, 3, 0)[len(p)], "Invalid menu")
        require(all(type(raw[k]) is int for k in ("km", "fuel")), "Noninteger receipt")
        left = 5 - len(p) + int(len(p) >= 3)
        result[p] = Point(sequence[p], actions, raw["km"], raw["fuel"], left)
        for i, a in enumerate(actions, 1):
            sequence[p + str(i)] = (*sequence[p], a)
    require(
        len(result) == len(sequence) == 733 and len({x.path for x in result.values()}) == 733,
        "Chart coverage",
    )
    return result


def browser_consistency(charts):
    for key, opening in [("creation-1-733", "5"), ("creation-2-733", "6")]:
        raw = gzip.decompress((BASE / f"sky-{opening}.json.gz").read_bytes())
        source = json.loads(raw)["nodes"]
        chart = charts[key]
        require(source.keys() == chart.keys(), "Absent public observations")
        for p, row in source.items():
            observed = []
            for item in row["menu"]:
                label = item["label"].split(".", 1)[0]
                if label.startswith("Add "):
                    label = label.split(" for ", 1)[0]
                observed.append(label.lower().replace(" ", "-"))
            point = chart[p]
            require(
                tuple(observed) == point.cards
                and all(row[k] == getattr(point, k) for k in FIELDS)
                and (
                    (point.cards and row["result"] is None)
                    or (
                        not point.cards
                        and row["result"] == ("delivered" if point.distance >= 22 else "short")
                    )
                ),
                "Observed game differs from published table",
            )


def situations(chart):
    can = {}
    rows = {}
    for k in sorted(chart, key=lambda k: (-len(k), k)):
        r = chart[k]
        if not r.cards:
            can[k] = r.distance >= 22
            continue
        wins = frozenset(a for i, a in enumerate(r.cards, 1) if can[k + str(i)])
        can[k] = bool(wins)
        rows[k] = Situation(r.path, tuple(sorted(r.cards)), wins, r.values())
    return {p: rows[p] for p in sorted(rows, key=lambda k: (len(k), k))}


def key(row, subset):
    return row.menu, tuple(row.values[k] for k in subset)


def group(rows, subset):
    groups = defaultdict(list)
    for row in rows.values():
        groups[key(row, subset)].append(row)
    return groups


def describe(groups):
    buckets = Counter()
    exact = 0
    for sample in groups.values():
        label = decision(sample)
        buckets[label.outcome] += len(sample)
        if len({r.wins for r in sample}) == 1:
            exact += len(sample)
    return dict(
        groups=len(groups),
        resolved=buckets["preserve"] + buckets["closed"],
        exact=exact,
        **{k: buckets[k] for k in ("preserve", "closed", "mixed", "incompatible")},
    )


def baseline(rows, partition, sequence):
    # Check after every step of a fixed order. Pay also for uninformative fields.
    depth = Counter()
    resolved = 0
    for r in rows.values():
        known = set()
        for i in range(4):
            subset = tuple(v for v in FIELDS if v in known)
            node = partition[subset][key(r, subset)]
            if node.answers or i == 3:
                depth[str(i)] += 1
                resolved += int(node.answers)
                break
            known.add(sequence[i])
    return dict(
        resolved=resolved, hist=dict(depth), total=sum(int(i) * n for i, n in depth.items())
    )


def policy_table(node: Policy):
    children = {str(k): policy_table(v) for k, v in node.branches.items()}
    return {
        **{a.name: getattr(node, a.name) for a in fields(node) if a.name != "branches"},
        "branches": children,
    }


def entry(row):
    return {"menu": list(row.menu), "values": row.values, "preserves": sorted(row.wins)}


def build(rows):
    census = {}
    partition = {}
    for s in SUBSETS:
        grouped = group(rows, s)
        census["+".join(s) or "menu"] = describe(grouped)
        partition[s] = {k: decision(v) for k, v in grouped.items()}
    plans = {k: strategy(v, FIELDS) for k, v in group(rows, ()).items()}
    answer_counts = Counter()
    hist = Counter()
    log = {}
    for path, r in rows.items():
        root = plans[key(r, ())]
        node = root
        asked = []
        while node.ask:
            asked.append(node.ask)
            node = node.branches[r.values[node.ask]]
        hist[str(len(asked))] += 1
        answer_counts[node.outcome] += 1
        log[path] = dict(**entry(r), ask=asked, outcome=node.outcome, shared=list(node.shared))
    fixed = {"-".join(s): baseline(rows, partition, s) for s in permutations(FIELDS)}
    ordered = min(fixed, key=lambda k: (fixed[k]["total"], k))
    total = sum(v.total for v in plans.values())
    amount = sum(v.resolved for v in plans.values())
    require(
        amount == census["distance+fuel+left"]["resolved"]
        and total == sum(int(i) * n for i, n in hist.items())
        and total <= fixed[ordered]["total"],
        "Invalid question cost",
    )
    summary = dict(
        states=len(rows),
        visible=census,
        adaptive=dict(
            total=total,
            resolved=amount,
            hist=dict(hist),
            answers=dict(answer_counts),
            worst=max(p.worst for p in plans.values()),
        ),
        fixed=fixed,
        best_fixed=ordered,
        plans=digest([[k, policy_table(p)] for k, p in sorted(plans.items())]),
    )
    return summary, dict(menu=partition[()], all=partition[FIELDS], adaptive=plans), log


def transfer(policies, source, target, method):
    counts = Counter()
    fail = None
    visits = {}
    index = policies[method]
    subset = FIELDS if method == "all" else ()
    for p, row in target.items():
        plan, n = apply(index.get(key(row, subset)), row.values)
        if plan is None:
            kind = "unseen"
        elif not plan.answers:
            kind = "withheld"
        elif plan.outcome == "closed":
            kind = "false_closed" if row.wins else "closed"
        else:
            kind = (
                "preserved"
                if plan.shared[0] in row.wins
                else "missed"
                if row.wins
                else "impossible"
            )
        counts[kind] += 1
        if kind in ("false_closed", "missed", "impossible") and fail is None:
            candidates = [
                i
                for i, r in source.items()
                if apply(index.get(key(r, subset)), r.values)[0] is plan
            ]
            fail = dict(source=candidates[0], target=p, advice=list(plan.shared), kind=kind)
        visits[p] = [kind, n]
    errors = counts["false_closed"] + counts["missed"] + counts["impossible"]
    covered = len(target) - counts["unseen"] - counts["withheld"]
    return dict(
        total=len(target),
        covered=covered,
        errors=errors,
        counts=dict(counts),
        first_error=fail,
        visits=digest(visits),
    )


def pairs():
    for series in ("creation", "revision"):
        for slot in ("1", "2"):
            yield f"{series}-{slot}-733", f"{series}-{slot}-1991"
    for seed in ("733", "1991"):
        for start, end in (("1", "2"), ("2", "1")):
            yield f"revision-{start}-{seed}", f"revision-{end}-{seed}"


def run(freeze=None):
    charts = inputs()
    browser_consistency(charts)
    records = {k: situations(v) for k, v in charts.items()}
    diagnostic = {}
    policies = {}
    traces = {}
    for k, rows in records.items():
        diagnostic[k], policies[k], traces[k] = build(rows)
    stamp = dict(
        plan=PLAN_HASH,
        methods={f: file_hash(HOME / f) for f in ("core.py", "study.py")},
        source_policies={k: r["plans"] for k, r in diagnostic.items()},
        in_sample=digest(diagnostic),
        rows=digest(traces),
    )
    if freeze:
        freeze(stamp)
    comparison = []
    for name, other in pairs():
        left, right = records[name], records[other]
        old = {r.path: r for r in left.values()}
        current = {r.path: r for r in right.values()}
        shared = old.keys() & current.keys()
        scores = {k: transfer(policies[name], left, right, k) for k in METHODS}
        comparison.append(
            dict(
                source=name,
                target=other,
                shared_history=len(shared),
                same_situation=sum(old[k] == current[k] for k in shared),
                same_observation=sum(
                    key(old[k], FIELDS) == key(current[k], FIELDS) for k in shared
                ),
                scores=scores,
            )
        )
    return dict(lock=stamp, comparisons=comparison, tables=diagnostic, observations=traces)


if __name__ == "__main__":
    from ..common import WORK, save

    result = run(lambda record: save(WORK / "questions" / "before-transfer.json", record))
    save(BASE / "questions.json", result)
    for k, r in result["tables"].items():
        print(
            k,
            [v["resolved"] for v in r["visible"].values()],
            r["adaptive"],
            r["fixed"][r["best_fixed"]]["total"],
        )
    for row in result["comparisons"]:
        print(
            row["source"],
            row["target"],
            row["same_situation"],
            row["same_observation"],
            [(k, v["covered"], v["errors"]) for k, v in row["scores"].items()],
        )

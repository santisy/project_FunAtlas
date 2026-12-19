"""Declared history and row-deletion diagnostics. Use only observations before a choice."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from itertools import combinations

from ..secondary import digest, file_hash, require
from . import oracle
from .core import apply, decision, strategy
from .study import BASE, FIELDS, HOME, describe, group, inputs, key, pairs, situations

FOUR = (*FIELDS, "previous")


def augment(rows, n=1):
    return {
        p: replace(r, values=dict(r.values, previous="/".join(r.path[-n:]) or "start"))
        for p, r in rows.items()
    }


def fixed(rows, fields):
    return {k: decision(g) for k, g in group(rows, fields).items()}


def adaptive(rows, fields):
    return {k: strategy(g, fields) for k, g in group(rows, ()).items()}


def classify(plan, row):
    if not plan:
        return "unseen"
    if not plan.answers:
        return "withheld"
    if plan.outcome == "closed":
        return "closed" if not row.wins else "false_closed"
    if plan.shared[0] in row.wins:
        return "preserved"
    return "missed" if row.wins else "impossible"


def tabulate(labels):
    counts = Counter(labels.values())
    return dict(
        covered=len(labels) - counts["withheld"] - counts["unseen"],
        total=len(labels),
        errors=counts["false_closed"] + counts["missed"] + counts["impossible"],
        counts=dict(counts),
    )


def deletion(groups, fields):
    direct = {}
    questions = {}
    for source in groups.values():
        for query in source:
            sample = [r for r in source if r.path != query.path]
            identical = [r for r in sample if key(r, fields) == key(query, fields)]
            direct[query.path] = classify(decision(identical) if identical else None, query)
            node = strategy(sample, fields) if sample else None
            questions[query.path] = classify(apply(node, query.values)[0], query)
    return dict(all=tabulate(direct), adaptive=tabulate(questions))


def census(rows, extra):
    full = augment(rows, extra) if extra else rows
    groups = group(full, FOUR if extra else FIELDS)
    totals = describe(groups)
    sizes = Counter(len(g) for g in groups.values())
    return dict(
        **totals,
        sizes={str(n): v for n, v in sizes.items()},
        repeat_keys=len(groups) - sizes[1],
        repeated=len(rows) - sizes[1],
        singletons=sizes[1],
    )


def exercise(rows, base):
    plans = adaptive(rows, FOUR)
    static = [fixed(rows, FOUR[:n]) for n in range(5)]
    oracle_rows = {
        p: dict(values=r.values, menu=r.menu, preserves=list(r.wins)) for p, r in rows.items()
    }
    expected = oracle.train(oracle_rows, FOUR)
    hist = Counter()
    answers = Counter()
    original = Counter()
    first = Counter()
    fixed_cost = 0
    interactions = {}
    changed = 0
    for p, r in rows.items():
        fixed_cost += next((n for n in range(5) if static[n][key(r, FOUR[:n])].answers), 4)
        node = plans[key(r, ())]
        first[node.ask or "-"] += 1
        previous = (base[p]["ask"] or ["-"])[0]
        changed += previous != (node.ask or "-")
        original[previous] += 1
        questions = []
        while node.ask:
            questions.append(node.ask)
            node = node.branches[r.values[node.ask]]
        choice = (oracle.STOP,) if node.outcome == "closed" else node.shared
        require(expected[p] == (tuple(questions), choice), "Question strategy mismatch")
        require(
            (not node.answers)
            or (node.shared and set(node.shared) <= r.wins)
            or (not r.wins and node.outcome == "closed"),
            "Unjustified successful transfer",
        )
        hist[str(len(questions))] += 1
        answers[node.outcome] += 1
        interactions[p] = dict(ask=questions, outcome=node.outcome, moves=list(node.shared))
    return dict(
        total=sum(v.total for v in plans.values()),
        resolved=sum(v.resolved for v in plans.values()),
        answers=dict(answers),
        hist=dict(hist),
        first=dict(first),
        previous=dict(original),
        changed=changed,
        fixed_cost=fixed_cost,
        log=digest(interactions),
    ), dict(adaptive=plans, all=static[-1])


def route(chart, rows, p):
    start = rows[p]
    reachable = [q for q, r in chart.items() if q.startswith(p) and not r.cards]
    best = min(reachable, key=lambda z: (-chart[z].distance, z))
    return dict(
        prefix=p,
        path=list(start.path),
        menu=list(start.menu),
        state=start.values,
        wins=sorted(start.wins),
        best=best,
        finish=chart[best].distance,
        remaining=list(chart[best].path[len(start.path) :]),
    )


def examples(charts, records, before):
    result = {}
    for name, rows in records.items():
        if "ambiguity" not in result:
            for i, j in combinations(rows, 2):
                a, b = rows[i], rows[j]
                if key(a, FIELDS) == key(b, FIELDS) and bool(a.wins) != bool(b.wins):
                    result["ambiguity"] = dict(
                        title=name, sides=[route(charts[name], rows, p) for p in (i, j)]
                    )
                    break
        if "live" not in result:
            members = group(rows, ())
            for i, j in combinations(rows, 2):
                a, b = rows[i], rows[j]
                if not (a.menu == b.menu and a.wins and b.wins and not a.wins & b.wins):
                    continue
                tests = members[key(a, ())]
                for f in FIELDS:
                    sets = [[r for r in tests if r.values[f] == t.values[f]] for t in (a, b)]
                    if all(decision(v).answers for v in sets):
                        result["live"] = dict(
                            title=name,
                            field=f,
                            sides=[route(charts[name], rows, p) for p in (i, j)],
                        )
                        break
                if "live" in result:
                    break
    for pair in before["comparisons"]:
        if not (error := pair["scores"]["all"]["first_error"]):
            continue
        label = "weather" if pair["source"][:-3] == pair["target"][:-4] else "revision"
        if label in result:
            continue
        sides = []
        for k in ("source", "target"):
            name = pair[k]
            sides.append(dict(title=name, **route(charts[name], records[name], error[k])))
        result[label] = dict(kind=error["kind"], advice=error["advice"], sides=sides)
    return result


def run():
    stamp = json.loads((HOME / "follow.json").read_bytes())
    require(
        file_hash(HOME / "followup.md") == stamp["plan"]
        and file_hash(BASE / "questions.json") == stamp["previous"],
        "Changed history protocol",
    )
    charts = inputs()
    previous = json.loads((BASE / "questions.json").read_bytes())
    rows = {k: augment(situations(c)) for k, c in charts.items()}
    results = {}
    plans = {}
    for k, r in rows.items():
        counts = {str(n): census(r, n) for n in range(4)}
        groups = group(r, ())
        assessment, plan = exercise(r, previous["observations"][k])
        plans[k] = plan
        results[k] = dict(
            counts=counts,
            adaptive=assessment,
            deletion={str(len(fields)): deletion(groups, fields) for fields in (FIELDS, FOUR)},
        )
    comparisons = []
    for old, new in pairs():
        target = rows[new]
        statuses = {}
        for method, model in plans[old].items():
            subset = FOUR if method == "all" else ()
            labels = {
                i: classify(apply(model.get(key(r, subset)), r.values)[0], r)
                for i, r in target.items()
            }
            statuses[method] = tabulate(labels)
        comparisons.append(dict(source=old, target=new, scores=statuses))
    return dict(
        lock=stamp,
        examples=examples(charts, rows, previous),
        tables=results,
        comparisons=comparisons,
    )


if __name__ == "__main__":
    from ..common import save

    result = run()
    save(BASE / "history.json", result)
    print(result["examples"])
    for name, t in result["tables"].items():
        print(
            name,
            [(s["resolved"], s["singletons"]) for s in t["counts"].values()],
            t["adaptive"]["total"],
        )

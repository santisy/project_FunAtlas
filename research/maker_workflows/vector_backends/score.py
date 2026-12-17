"""Separate truncated responses, changed neighbors, numeric ties and task effects."""

from __future__ import annotations

from statistics import mean
from time import perf_counter_ns

import numpy as np

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save

from .bench import Inputs
from .replay import replay
from .workload import DATA, OUT

NAMES = (
    "numpy",
    "pg_scan",
    "pg_40",
    "pg_160",
    "lance_scan",
    "lance_4",
    "lance_16",
    "lance_64",
    "lance_sq",
)
SCOPES = ("global", "genre", "masked", "title", "clause")
TOL = 2e-6


def reference(data):
    matrix = data.docs.astype(np.float64)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    expected = {}
    for i, j in enumerate(data.jobs):
        t0 = perf_counter_ns()
        vector = data.request(j).astype(np.float64)
        vector /= np.linalg.norm(vector)
        ids = data.eligible(j)
        check(len(ids) > 0, "Empty test scope")
        values = matrix[ids] @ vector
        pos = np.argsort(-values, kind="stable")[:40]
        gold = ids[pos].tolist()
        expected[str(i)] = dict(
            keys=gold, eligible=len(ids), min=float(values[pos[-1]]), elapsed=perf_counter_ns() - t0
        )
    return matrix, expected


def measure(order, gold, values):
    check(len(order) <= len(gold) and len(order) == len(set(order)), "Oversized list")
    expected = set(gold)
    returned = set(order)
    missing = expected - returned
    extra = returned - expected
    overlap = len(expected & returned)
    gap = max(
        0.0,
        max((values[i] for i in missing), default=-2.0)
        - min((values[i] for i in extra), default=2.0),
    )
    return dict(
        short=len(order) < len(gold),
        fraction=len(order) / len(gold),
        empty=not order,
        exact=order == gold,
        matched=expected == returned,
        recall=overlap / len(gold),
        eight=order[:8] == gold[:8],
        first=len(set(order[:8]) & set(gold[:8])) / min(8, len(gold)),
        lost=len(missing),
        severe=len(order) < len(gold) or gap > TOL,
        gap=gap,
        eligible=len(gold),
    )


def score(data, matrix, expected, payload):
    ranks = payload["ranks"]
    times = payload["times"]
    check(all(set(rows) == set(expected) for rows in ranks.values()), "Incomplete run")
    records = {k: {} for k in ranks}
    for i, j in enumerate(data.jobs):
        code = str(i)
        scope = set(data.eligible(j).tolist())
        query = data.request(j).astype(np.float64)
        query /= np.linalg.norm(query)
        pool = set(expected[code]["keys"])
        for name in ranks:
            pool.update(ranks[name][code])
        check(pool <= scope, "Out of scope retrieval")
        values = {key: float(query @ matrix[key]) for key in pool}
        for name, rows in ranks.items():
            result = measure(rows[code], expected[code]["keys"], values)
            records[name][code] = dict(
                **result, label=j["label"], ms=times[name][code] / 1e6, population=len(scope)
            )
    return records


def aggregate(rows):
    values = list(rows)
    columns = ("short", "empty", "exact", "matched", "eight", "lost", "severe", "eligible")
    continuous = ("recall", "first", "fraction", "population")
    ms = [r["ms"] for r in values]
    return dict(
        n=len(values),
        **{k: sum(int(r[k]) for r in values) for k in columns},
        **{k: mean(r[k] for r in values) for k in continuous},
        worst_gap=max(t["gap"] for t in values),
        median=float(np.median(ms)),
        p95=float(np.percentile(ms, 95)),
    )


def check_plans(pg, lance):
    for name, plans in pg["plans"].items():
        check(set(plans) == set(SCOPES), "Unverified filter")
        for plan in plans.values():
            check(("corpus_hnsw" in str(plan)) == (name != "pg_scan"), "Wrong graph")
    for name, plans in lance["plans"].items():
        check(set(plans) == set(SCOPES), "Unverified vector filter")
        for plan in plans.values():
            check(("ANNSubIndex" in plan) == (name != "lance_scan"), "Unexpected Lance sub-index")
            if name == "lance_scan":
                check("KNNVectorDistance" in plan, "No exact plan")
            else:
                probes = {"lance_4": 4, "lance_16": 16, "lance_64": 64, "lance_sq": 8}[name]
                check(
                    f"minimum_nprobes={probes}," in plan
                    and f"maximum_nprobes=Some({probes})" in plan,
                    "Wrong partition budget",
                )


def calculate(rep, data, matrix, reference):
    pg = read(OUT / f"pg-{rep}.json")
    lance = read(OUT / f"lance-{rep}.json")
    check_plans(pg, lance)
    payload = {k: pg[k] | lance[k] for k in ("ranks", "times")}
    check(set(payload["ranks"]) == set(payload["times"]) == set(NAMES), "Configuration missing")
    results = score(data, matrix, reference, payload)
    save(OUT / f"numeric-{rep}.json", results)
    summary = {}
    for name, rows in results.items():
        summary[name] = {"all": aggregate(rows.values())}
        for scope in SCOPES:
            summary[name][scope] = aggregate(
                item for item in rows.values() if item["label"] == scope
            )
    effect = replay(payload["ranks"])
    report = dict(
        stats=summary,
        hybrid=effect,
        meta=dict(pg=pg["meta"], lance=lance["meta"]),
        ranks=digest(payload["ranks"]),
    )
    save(OUT / f"report-{rep}.json", report)
    for name in NAMES:
        all_rows = summary[name]["all"]
        print(
            rep,
            name,
            all_rows["short"],
            all_rows["severe"],
            round(all_rows["recall"], 4),
            round(all_rows["median"], 3),
            round(all_rows["p95"], 3),
            effect[name]["8"]["found"],
            effect[name]["24"]["found"],
        )
    return report, payload["ranks"]


def main():
    official = read(OUT / "versions.json")
    from pathlib import Path

    check(
        all(
            fingerprint(Path(p) if p != "inputs" else OUT / "material.json") == h
            for p, h in official.items()
        ),
        "Changed experimental code",
    )
    check(
        read(OUT / "material.json") == {p.name: fingerprint(p) for p in DATA.iterdir()},
        "Inputs changed",
    )
    data = Inputs(DATA)
    matrix, expected = reference(data)
    reports = []
    ranks = []
    for rep in (0, 1):
        report, order = calculate(rep, data, matrix, expected)
        reports.append(report)
        ranks.append(order)
    changed = {
        name: sum(ranks[0][name][i] != ranks[1][name][i] for i in expected) for name in NAMES
    }
    outcome = {}
    for name in NAMES:
        accepted = []
        for result in reports:
            scores = result["stats"][name]["all"]
            current = result["stats"]["numpy"]["all"]
            accepted.append(
                dict(
                    full=scores["short"] == 0,
                    numerical=scores["severe"] == 0,
                    targets=all(x["losses"] == 0 for x in result["hybrid"][name].values()),
                    latency=all(scores[k] <= 0.8 * current[k] for k in ("median", "p95")),
                )
            )
        outcome[name] = dict(splits=accepted, eligible=all(all(r.values()) for r in accepted))
    payload = dict(
        rebuild_changes=changed,
        decisions=outcome,
        reference=digest({k: r["keys"] for k, r in expected.items()}),
        versions=digest(official),
    )
    save(OUT / "decision.json", payload)
    print(changed)
    print([name for name, v in outcome.items() if v["eligible"]], digest(payload))


if __name__ == "__main__":
    main()

"""Follow-up endpoints V, conflict avoidance and F with independent reading and stress cuts."""

from __future__ import annotations

from collections import Counter

from ..common import check, digest, read, save, seal
from ..metrics import holm
from . import full_audit, replicate_scores
from .corpus import ROOT
from .full_fit import ARMS, RATINGS, data
from .full_select import SELECTIONS
from .scores import compare

SUMMARY = ROOT / "followup-summary.json"
REPLAY = ROOT / "followup-replay.json"
LITERAL, PLANNED = "review_literal", "review_planned"


def compile_readings():
    docs, tasks, picks = data()
    ratings = read(RATINGS)
    second, analogies = full_audit.ratings()
    unused = set(full_audit.unused())
    results, readings, overlap = {}, [], Counter()
    check(
        set(picks) == set(ratings) == {q for q, t in tasks.items() if t["status"] == "ok"},
        "Missing or unexpected request",
    )
    check(set(second) <= unused, "An earlier reading overlapped the independent sample")
    for q, t in tasks.items():
        selected = picks.get(q, {})
        same = {}
        answers = {}
        for arm in ARMS:
            k = selected.get(arm)
            fit = ratings[q][arm] if selected else "--"
            check((k is None) == (fit == "--"), "Fit and selection disagree")
            other = second[q][k] if k and q in second else "-"
            if k:
                check(same.setdefault(k, fit) == fit, "Contradictory repeated rating")
            answers[arm] = dict(
                grade=fit,
                independent=other,
                key=k,
                role=docs[k]["role"] if k else None,
                app=docs[k]["app"] if k else None,
            )
        for k, code in second.get(q, {}).items():
            overlap[
                ("D" if code == "D" else "other") + "_" + ("D" if same[k] == "DD" else "other")
            ] += 1
        results[q] = dict(
            genre=t["genre"],
            batch=t["batch"],
            status=t["status"],
            unseen=q in unused,
            sampled=q in second,
            routes=answers,
        )
    for i, ((q, k, _), grade) in enumerate(analogies.items(), 1):
        methods = [a for a in (LITERAL, PLANNED) if picks[q][a] == k]
        check(methods, "Analogy points to an unselected item")
        readings.append(
            dict(
                id=i,
                question=q,
                key=k,
                role=docs[k]["role"],
                grade=grade,
                fit=ratings[q][methods[0]],
            )
        )
    choices = read(SELECTIONS)
    count = len(
        {(q, v["key"], v["bridge"]) for q, c in choices.items() for v in c.values() if v["key"]}
    )
    return (
        results,
        readings,
        dict(
            sampled=len(second),
            unique=sum(overlap.values()),
            joint=dict(overlap),
            bridge_pool=count,
            analogies=dict(Counter(x["grade"] for x in readings)),
            on_direct=dict(Counter(x["grade"] for x in readings if x["fit"] == "DD")),
            decisions={
                m: dict(Counter(r[m]["state"] for r in choices.values()))
                for m in ("literal", "planned")
            },
        ),
    )


def arm_summary(items, arm):
    rows = [r["routes"][arm] for r in items]
    chosen = [r for r in rows if r["key"]]
    hits = [r for r in chosen if r["grade"] == "DD"]
    reused = Counter(r["key"] for r in hits)
    return dict(
        n=len(rows),
        chosen=len(chosen),
        direct=len(hits),
        grades=dict(Counter(r["grade"] for r in rows)),
        second=dict(Counter(r["independent"] for r in rows)),
        offered_roles=dict(Counter(r["role"] for r in chosen)),
        direct_roles=dict(Counter(r["role"] for r in hits)),
        unique_sources=len(reused),
        unique_games=len({r["app"] for r in hits}),
        most_reused=max(reused.values(), default=0),
    )


def pairs(results, first, other):
    return [
        dict(
            id=q,
            cluster=r["batch"],
            previous=r["routes"][first]["grade"] == "DD",
            candidate=r["routes"][other]["grade"] == "DD",
        )
        for q, r in results.items()
    ]


def summarize(results):
    rows = list(results.values())
    cuts = dict(
        all=rows,
        unseen=[r for r in rows if r["unseen"]],
        sample=[r for r in rows if r["sampled"]],
        non_idle=[r for r in rows if r["genre"] != "idle"],
    )
    for label in sorted({r["genre"] for r in rows}):
        cuts[label] = [r for r in rows if r["genre"] == label]
    return {group: {m: arm_summary(g, m) for m in ARMS} for group, g in cuts.items()}


def test_endpoints(grouped, verify):
    comparisons = {name: compare(rows) for name, rows in grouped.items()}
    adjusted = holm({k: r["p"] for k, r in comparisons.items()})
    a, b = verify["scope"], verify["coexist"]
    safety = (
        b["false_approvals"] <= a["false_approvals"] and b["correct"] >= a["correct"] - 0.02 * 360
    )
    for name, row in comparisons.items():
        row["corrected"] = adjusted[name]
        row["safety"] = name != "B" or safety
        row["passes"] = all(
            (row["net"] >= 0.10, row["interval"][0] > 0, adjusted[name] < 0.05, row["safety"])
        )
    return comparisons


def main():
    cases, verify, a, b = replicate_scores.evaluate()
    results, readings, audit = compile_readings()
    f = pairs(results, LITERAL, PLANNED)
    check([len(a), len(b), len(f)] == [120, 120, 216], "Unexpected group sizes")
    groups = dict(A=a, B=b, F=f)
    tests = test_endpoints(groups, verify["developer"]["methods"])
    discovery = summarize(results)
    summary = dict(
        tests=tests,
        verification=verify,
        discovery=discovery,
        audit=audit,
        secondary={
            k: compare(pairs(results, m, n))
            for k, m, n in (
                ("role_pool", "updates", LITERAL),
                ("reader", "literal", LITERAL),
                ("first", "literal", "planned"),
            )
        },
    )
    replay = dict(pairs=groups, verification=cases, discovery=results, analogies=readings)
    save(SUMMARY, summary)
    save(REPLAY, replay)
    print(seal("f10-analysis", summary=digest(summary), replay=digest(replay)))
    for label, row in tests.items():
        print(label, row)
    print(audit)
    for name, cut in discovery.items():
        print(name, [(r["direct"], r["chosen"], r["second"].get("D", 0)) for r in cut.values()])
    print(discovery["all"][LITERAL], discovery["all"][PLANNED])
    print(summary["secondary"])


if __name__ == "__main__":
    main()

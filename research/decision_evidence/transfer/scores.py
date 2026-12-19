"""Reconstruct component scores. Each primary unit remains a title or an assigned briefing slot."""

from __future__ import annotations

from collections import Counter

from ..author import TASKS
from ..common import check, digest, read, save, seal
from ..masked import choose
from ..metrics import cluster_interval, holm, sign_test
from . import fit_audit, labels
from .applicability import ARMS, RATINGS
from .corpus import LIB, ROOT
from .retrieve import TOP
from .select import PICKS, ROUTES
from .verify import PROMPTS, RESULTS
from .writers import ASSERTIONS, PROBES

SUMMARY = ROOT / "summary.json"
REPLAY = ROOT / "paired.json"


def compare(rows):
    """Each input has 'previous', 'candidate' and a cluster identifier."""
    n = len(rows)
    effect = [
        dict(cluster=t["cluster"], delta=int(t["candidate"]) - int(t["previous"])) for t in rows
    ]
    counts = Counter(t["delta"] for t in effect)
    return dict(
        n=n,
        previous=sum(r["previous"] for r in rows),
        candidate=sum(r["candidate"] for r in rows),
        gains=counts[1],
        losses=counts[-1],
        unchanged=counts[0],
        net=(counts[1] - counts[-1]) / n,
        interval=cluster_interval(effect, "cluster"),
        p=sign_test(counts[1], counts[-1]),
    )


def retrieval():
    pools, choices, probes, docs = read(TOP), read(PICKS), read(PROBES), read(LIB)
    methods = ("bm25", "dense", "literal", "interaction", "extended", "mixed")
    totals = {m: {k: 0 for k in (1, 4, 8, 12, 32)} for m in methods}
    readers = {m: Counter() for m in ROUTES}
    rows, breakdown = [], {}
    for q, row in probes.items():
        key = row["key"]
        ranks = {}
        for method in methods:
            order = pools.get(q, {}).get(method, [])
            ranks[method] = order.index(key) + 1 if key in order else None
            for size in totals[method]:
                totals[method][size] += int(key in order[:size])
        selected = {}
        for m in ROUTES:
            choice = choices.get(q, {}).get(m, {"state": "absent", "key": None})
            selected[m] = choice["key"] == key
            readers[m]["hit" if selected[m] else choice["state"]] += 1
        rows.append(
            dict(
                id=q,
                cluster=docs[key]["app"],
                previous=(ranks["literal"] or 33) <= 8,
                candidate=(ranks["extended"] or 33) <= 8,
            )
        )
        breakdown[q] = dict(
            genre=docs[key]["genre"], status=row["status"], ranks=ranks, pick=selected
        )
    summary = dict(
        hits=totals,
        selection={m: dict(v) for m, v in readers.items()},
        valid=sum(r["status"] == "ok" for r in probes.values()),
    )
    return rows, summary, breakdown


def confusion(expected, seen):
    hit = Counter()
    for label, value in zip(expected, seen, strict=True):
        hit[f"{label}_{value}"] += 1
    return dict(
        n=len(expected),
        correct=sum(y == v for y, v in zip(expected, seen, strict=True)),
        false_approvals=sum(
            v == "support" and y != "support" for y, v in zip(expected, seen, strict=True)
        ),
        false_conflicts=sum(
            v == "conflict" and y != "conflict" for y, v in zip(expected, seen, strict=True)
        ),
        open_conflict=hit["open_conflict"],
        counts=dict(hit),
    )


def verification(truth, statements, outcomes, docs):
    table, rows = {}, []
    for q, t in statements.items():
        gold = truth[q]
        rows.append(
            dict(
                id=q,
                cluster=docs[t["key"]]["app"],
                previous=gold == outcomes[q]["direct"],
                candidate=gold == outcomes[q]["scope"],
            )
        )
        table[q] = dict(
            expected=gold,
            author=[r["intent"] for r in t["entries"]],
            identical=[r["claim"] == docs[t["key"]]["text"] for r in t["entries"]],
            **outcomes[q],
        )
    return rows, verification_counts(table), table


def verification_counts(table):
    def flat(role, remove=False):
        return [
            item
            for t in table.values()
            for i, item in enumerate(t[role])
            if not remove or not t["identical"][i]
        ]

    summary = {"disputes": confusion(flat("expected"), flat("author"))}
    for method in PROMPTS:
        summary[method] = dict(
            all=confusion(flat("expected"), flat(method)),
            nonidentical=confusion(flat("expected", True), flat(method, True)),
            vs_writer=confusion(flat("author"), flat(method)),
            clean_titles=sum(
                v[method] == v["expected"] for v in table.values() if not any(v["identical"])
            ),
            agrees_with_writer=sum(v[method] == v["author"] for v in table.values()),
        )
    return summary


def fit():
    received = read(RATINGS)
    tasks = {q: dict(row, group="primary") for q, row in read(TASKS).items()}
    first_panel = {q for q, _, _ in choose(tasks)}
    readings = fit_audit.ratings()
    result = {}
    rows = []
    for q, r in tasks.items():
        row = received.get(q, dict.fromkeys(ARMS, "--"))
        result[q] = dict(brief=r["status"], prior=q in first_panel, grades=row)
        rows.append(
            dict(
                id=q,
                cluster=r["batch"],
                previous=row["extended"] == "DD",
                candidate=row["review_extended"] == "DD",
            )
        )

    def counts(keys):
        return {arm: dict(Counter(result[q]["grades"][arm] for q in keys)) for arm in ARMS}

    sample = [q for q, t in tasks.items() if q not in first_panel and t["status"] == "ok"]
    audit, unique = Counter(), Counter()
    for q, label in readings.items():
        checked = set()
        result[q]["independent"] = {}
        for arm, k in label["arms"].items():
            v = label["raw"].get(k, "-")
            result[q]["independent"][arm] = v
            audit[arm] += int(v == "D")
            if k and k not in checked:
                checked.add(k)
                grade = result[q]["grades"][arm]
                unique[
                    ("D" if v == "D" else "other") + "_" + ("D" if grade == "DD" else "other")
                ] += 1
    return (
        rows,
        dict(
            all=counts(tasks),
            unread=counts(sample),
            sensitivity_n=len(sample),
            second_reader=dict(audit),
            checked=len(readings),
            joint=dict(unique),
        ),
        result,
    )


def score(pairs, verify):
    summaries = {code: compare(rows) for code, rows in pairs.items()}
    adj = holm({name: r["p"] for name, r in summaries.items()})
    for tag, row in summaries.items():
        safe = (
            tag != "C"
            or verify["scope"]["all"]["false_approvals"]
            <= verify["direct"]["all"]["false_approvals"]
        )
        row["corrected"] = adj[tag]
        row["passes"] = bool(
            row["net"] >= 0.1 and row["interval"][0] > 0 and adj[tag] < 0.05 and safe
        )
    return summaries


def main():
    r, found, search = retrieval()
    c, facts, verdicts = verification(labels.ratings(), read(ASSERTIONS), read(RESULTS), read(LIB))
    n, graded, rankings = fit()
    check([len(r), len(c), len(n)] == [240, 144, 216], "Assignments changed")
    pairs = {"R": r, "C": c, "N": n}
    result = dict(tests=score(pairs, facts), retrieval=found, verification=facts, fit=graded)
    replay = dict(pairs=pairs, lookup=search, checks=verdicts, fit=rankings)
    save(SUMMARY, result)
    save(REPLAY, replay)
    print(seal("t15-analysis", scores=digest(result), replay=digest(replay)))
    for key, v in result["tests"].items():
        print(key, v)
    print("selected", found["selection"], "fit", graded)


if __name__ == "__main__":
    main()

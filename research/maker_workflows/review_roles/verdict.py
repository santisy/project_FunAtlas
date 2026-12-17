"""Analyze a controlled exposure to a player's account during critique or editing."""

from collections import defaultdict
from itertools import combinations

from research.maker_workflows.architecture import outcomes
from research.maker_workflows.architecture.common import check, digest, read, save

from .roles import ARMS, OUT, SIDES, verify

PRIMARY = ("C_N", "C_W")


def load_votes(side):
    scores = {}
    for suffix in ("practical", "evidence"):
        label = f"{side}-{suffix}"
        data = read(OUT / (label + "-projection.json"))
        verdicts = read(OUT / (label + "-marks.json"))
        for q, m in data.items():
            result = scores.setdefault(q, {})
            for h, slot in m.items():
                answer = verdicts[q][h]
                if suffix == "practical":
                    for i, arms in enumerate(slot["groups"]):
                        for a in arms:
                            result.setdefault(a, {})["ratings"] = {
                                k: int(answer[k][i]) for k in ("legal", "rank", "test")
                            }
                else:
                    for stage, a in slot["advice"]:
                        result.setdefault(a, {})[stage] = dict(
                            support=answer["support"], error=answer["error"]
                        )
    return scores


def assess(votes, critics, editors, tasks):
    rows = {}
    for q, meta in tasks.items():
        result = {}
        for a in ("U", *ARMS):
            reads = [panel[q][a]["ratings"] for panel in votes]
            item = dict(
                ranks=[r["rank"] for r in reads],
                legal=all(r["legal"] for r in reads),
                test=all(r["test"] for r in reads),
            )
            if a != "U":
                item["kept"] = editors[q][a]["response"] == meta["draft"]
                for stage, drafts in (("review", critics), ("edit", editors)):
                    votes_for = outcomes.verified([side[q][a][stage] for side in votes])
                    cited = bool(drafts[q][a]["refs"])
                    item[stage + "_cited"] = cited
                    item[stage + "_useful"] = votes_for["useful"] and cited
                    item[stage + "_flagged"] = votes_for["flagged"]
                item["flagged"] = item["review_flagged"] or item["edit_flagged"]
                item["useful"] = not item["flagged"] and (
                    item["review_useful"] or item["edit_useful"]
                )
            result[a] = item
        rows[q] = result
    return rows


def aggregate(questions, rows):
    details = {}
    for a in ("U", *ARMS):
        keys = set(rows[questions[0]][a]) - {"ranks"}
        details[a] = {k: sum(rows[q][a][k] for q in questions) for k in keys}
    return details


def paired(tasks, rows):
    authors = {q: m["author"] for q, m in tasks.items()}
    breakdown = defaultdict(list)
    for q, t in tasks.items():
        for field in ("genre", "kind"):
            breakdown[t[field]].append(q)
    results = {}
    for a, b in combinations("CNWBU", 2):
        readers = {
            q: [(y > x) - (y < x) for x, y in zip(r[a]["ranks"], r[b]["ranks"], strict=True)]
            for q, r in rows.items()
        }
        deltas = {q: steps[0] if steps[0] == steps[1] else 0 for q, steps in readers.items()}
        summary = outcomes.pair(deltas, authors, interval=True)
        summary["single"] = [
            outcomes.pair({q: r[i] for q, r in readers.items()}, authors) for i in range(2)
        ]
        summary["conditions"] = {
            k: outcomes.pair({q: deltas[q] for q in ids}, authors) for k, ids in breakdown.items()
        }
        omitted = [
            outcomes.pair({q: x for q, x in deltas.items() if authors[q] != name}, authors)[
                "effect"
            ]
            for name in set(authors.values())
        ]
        summary["omit_author"] = [min(omitted), max(omitted)]
        results[a + "_" + b] = summary
    for name, prob in outcomes.holm({k: results[k]["p"] for k in PRIMARY}).items():
        results[name]["adjusted_p"] = prob
    return results


def qualifies(totals, comparisons):
    c = totals["C"]
    checks = dict(
        legal=c["legal"] >= max(285, max(totals["N"]["legal"], totals["W"]["legal"]) - 6),
        claims=c["flagged"] <= min(15, totals["W"]["flagged"] + 6),
    )
    for name in PRIMARY:
        row = comparisons[name]
        checks[name] = (
            row["n"] == 300
            and row["adjusted_p"] < 0.05
            and row["wins"] - row["losses"] >= 30
            and row["by_author"][0] > 0
        )
    return checks


def report():
    key = verify()
    tasks = read(OUT / "input.json")
    critics, editors = [read(OUT / (k + "-output.json")) for k in ("critics", "editors")]
    votes = [load_votes(k) for k in SIDES]
    rows = assess(votes, critics, editors, tasks)
    check(len(rows) == 300 and len({t["author"] for t in tasks.values()}) == 25, "Population")
    totals = aggregate(sorted(tasks), rows)
    comparisons = paired(tasks, rows)
    gates = qualifies(totals, comparisons)
    report = dict(
        registration=key,
        totals=totals,
        comparisons=comparisons,
        gates=gates,
        recommend=all(gates.values()),
    )
    save(OUT / "outcomes.json", rows)
    save(OUT / "decision.json", report)
    print("Recommend", report["recommend"], gates, digest(report))
    print(totals)
    for k in (*PRIMARY, "C_B", "C_U", "N_B", "N_W", "N_U"):
        print(k, {n: v for n, v in comparisons[k].items() if n not in ("single", "conditions")})


if __name__ == "__main__":
    report()

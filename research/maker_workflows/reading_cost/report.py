"""Is the reader's stop signal worth using at the same or a lower mean cost?"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.outcomes import bootstrap
from research.maker_workflows.interaction.reading_trial import AREA, DOCS, cohort, slates

from .policy import costs, routes
from .trials import OUT, TRIAL, verify


def row_delta(rows, field, short, long, chosen):
    return {
        key: int(rows[chosen][field]) - int(rows[method][field])
        for key, method in (("vs_short", short), ("vs_long", long))
    }


def measure(assignment, outcomes, authors, words, policy, field):
    short, long = policy[0] + "24", policy[0] + "96"
    n = len(outcomes)
    records = {}
    for q, row in outcomes.items():
        chosen = assignment[q][policy]
        check(chosen in (short, long), "Invalid arm")
        small = row[short][field]
        large = row[long][field]
        records[q] = dict(
            **row_delta(row, field, short, long, chosen),
            escalated=chosen == long,
            initial=int(small),
            final=int(row[chosen][field]),
            fixed_large=int(large),
            would_have_helped=int(large and not small),
            would_have_hurt=int(small and not large),
            unused_recovery=int(chosen == short and large and not small),
            adverse_expansion=int(chosen == long and small and not large),
            word_cost=words[q][short] + (words[q][long] if chosen == long else 0),
            fixed_word_cost=words[q][long],
            passages=costs(int(chosen[1:])),
            **{
                f: int(row[chosen][f]) for f in ("useful", "flagged", "invalid") if f in row[chosen]
            },
        )
    totals = Counter()
    for r in records.values():
        totals.update(r)
    average = totals["passages"] / n
    share = min(1.0, (average - 24) / 72)
    random_mix = totals["initial"] * (1 - share) + totals["fixed_large"] * share
    neutral = max(totals["initial"], random_mix)
    advantage = totals["final"] - neutral
    by_author = defaultdict(list)
    for q, row in records.items():
        by_author[authors[q]].append(row["vs_long"])
    limit = bootstrap(by_author)
    holdouts = []
    for author in sorted(by_author):
        other = [d for a, items in by_author.items() for d in items if a != author]
        holdouts.append(mean(other))
    acceptable = bool(
        average <= 72
        and totals["word_cost"] <= 0.75 * totals["fixed_word_cost"]
        and advantage > 0
        and limit[0] > -0.03
        and min(holdouts) > -0.03
    )
    if field == "complete":
        acceptable &= totals["useful"] >= sum(
            r[long]["useful"] for r in outcomes.values()
        ) and totals["flagged"] <= sum(r[long]["flagged"] for r in outcomes.values())
    return dict(
        n=n,
        totals=dict(totals),
        mean_passages=average,
        matched_random=random_mix,
        strongest_simple=neutral,
        excess=advantage / n,
        vs_large=totals["vs_long"] / n,
        author_interval=limit,
        worst_omission=min(holdouts),
        eligible=acceptable,
    )


def run():
    commitment = verify()
    test = read(OUT / "decisions.json")
    old = read(AREA / "scores.json")
    sl = slates()
    salience = read(TRIAL / "selected.json")
    info = {
        q: {k: {f: r[k][f] for f in ("keys", "valid", "ready")} for k in ("C24", "M24")}
        for q, r in salience.items()
    }
    check(digest(info) == test["source"], "Changed reader selections")
    decisions = routes(read(TRIAL / "input.json"), info, {k: sl[k] for k in ("C24", "M24")})
    check(decisions == test["assignment"], "The read decision changed")
    notes = read(DOCS)
    plans = cohort()
    authors = {k: r["author"] for k, r in plans.items()}
    costs = {
        q: {
            arm: sum(len(notes[n]["statement"].split()) for n in rows[q])
            for arm, rows in sl.items()
        }
        for q in plans
    }
    data = {}
    policies = sorted(next(iter(decisions.values())))
    for name, field, n in (("natural", "complete", 300), ("controls", "both", 144)):
        results = old["report"][name]["rows"]
        check(len(results) == n, "Missing denominator")
        data[name] = {
            key: measure(decisions, results, authors, costs, key, field) for key in policies
        }
        for key, row in data[name].items():
            print(
                name,
                key,
                row["totals"]["final"],
                round(row["mean_passages"], 2),
                row["author_interval"],
                row["eligible"],
            )
    together = [k for k in policies if all(family[k]["eligible"] for family in data.values())]
    report = dict(commitment=commitment, inputs=digest(test), data=data, both=together)
    save(OUT / "diagnosis.json", report)
    print("Candidates for a new study", together, digest(report))


if __name__ == "__main__":
    run()

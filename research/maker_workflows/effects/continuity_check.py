"""Count actual displacements at fixed capacity. Grade only after restoring the list."""

from collections import Counter

from research.evidence_loop.holdout import sample
from research.evidence_loop.score import paired

from .continuity import Previous, revisit
from .handoff import offer


def replay(packs, windows, selection):
    old, new = packs["v04"], packs["v05"]
    outcomes = {}
    for row in sample("maker", public=True):
        q = row["id"]
        genre, question = row["genre"], row["question"]
        slots = {ed: tuple(windows[ed]["cases"][q]["checked"]) for ed in ("v04", "v05")}
        current = offer(old, question, genre, slots["v04"], excluded=frozenset())
        slot = selection[q]
        prior = Previous("example", genre, question, slots["v04"], current.binding, slot)
        updated = revisit(
            old,
            new,
            prior=prior,
            project="example",
            question=question,
            genre=genre,
            keys=slots["v05"],
            excluded=frozenset(),
        )
        if len(updated) != len(slots["v05"]):
            raise ValueError("Unequal candidate count")
        outcomes[q] = dict(
            before=slots["v05"], after=updated, selected=slots["v04"][slot - 1] if slot else None
        )
    return outcomes


def compare(outcomes, ratings):
    counts = Counter()
    log = {}
    for q, case in outcomes.items():
        record = {}
        for label in ("before", "after"):
            ks = case[label]
            record[label] = dict(
                selected=case["selected"] in ks,
                direct=any(ratings[q, k][1:] == ("direct", "direct") for k in ks),
            )
            for name, flag in record[label].items():
                counts[label + "_" + name] += int(flag)
        if case["after"] != case["before"]:
            k = case["before"][-1]
            record.update(returned=case["selected"], displaced=k)
            counts["displaced"] += 1
            counts["direct_displaced"] += int(ratings[q, k][1:] == ("direct", "direct"))
            counts["related_displaced"] += int(ratings[q, k][1] != "none")
        counts["selections"] += int(case["selected"] is not None)
        log[q] = record

    def flags(stage):
        return {q: d[stage]["direct"] for q, d in log.items()}

    return dict(totals=dict(counts), paired=paired(flags("before"), flags("after")), cases=log)

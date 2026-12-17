"""Paired endpoint with citation, unsupported-claim and author-block checks."""

from __future__ import annotations

from collections import defaultdict

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.observations import agreements
from research.maker_workflows.architecture.outcomes import holm, pair, verified
from research.maker_workflows.change_pairs import link

from .design import BASE, check_lock
from .panels import ARMS

PRIMARY = ("M_J", "M_I")
EXPLORE = ("S_J", "J_I")
METRICS = ("complete", "useful", "flagged", "cited")


def resolve(views, responses, marks):
    outcomes = {}
    labels = []
    for q, options in views.items():
        outcomes[q] = {}
        for h, t in options.items():
            ratings = [side[q][h] for side in marks]
            info = verified(ratings)
            labels.append(tuple(r["support"] for r in ratings))
            cite = responses[q][h]["citations"]
            if cite == "-":
                info.update(complete=False, useful=False)
            else:
                check(cite in t["public"]["reports"], "No such pair")
            for a in t["arms"]:
                check(a not in outcomes[q], "Repeated arm")
                outcomes[q][a] = dict(
                    **info, cited=cite != "-", offered=len(t["public"]["reports"])
                )
        check(set(outcomes[q]) == set(ARMS), "Lost arm")
    return outcomes, agreements(labels)


def count(ids, outcomes):
    return {
        arm: {name: sum(outcomes[q][arm][name] for q in ids) for name in (*METRICS, "offered")}
        for arm in ARMS
    }


def intervals(tasks, outcomes, overlap):
    authors = {q: t["author"] for q, t in tasks.items()}
    result = {}
    for contrast in PRIMARY + EXPLORE:
        a, b = contrast.split("_")
        result[contrast] = {}
        for name in ("complete", "useful", "flagged"):
            deltas = {q: t[a][name] - t[b][name] for q, t in outcomes.items()}
            result[contrast][name] = pair(deltas, authors, interval=name == "complete")
            if name == "complete":
                unaffected = {q: 0 if q in overlap else x for q, x in deltas.items()}
                result[contrast]["overlap_zero"] = pair(unaffected, authors)
    adjusted = holm({k: result[k]["complete"]["p"] for k in PRIMARY})
    for k, p in adjusted.items():
        result[k]["complete"]["adjusted_p"] = p
    return result


def qualifies(rows, counts, *, audit):
    if not audit or counts["M"]["flagged"] > 15:
        return False
    for k in PRIMARY:
        row = rows[k]["complete"]
        if (
            row["n"] != 300
            or row["wins"] - row["losses"] < 30
            or row["adjusted_p"] >= 0.05
            or row["by_author"][0] <= 0
            or counts["M"]["flagged"] - counts[k[-1]]["flagged"] > 6
        ):
            return False
    return True


def main():
    seed = check_lock()
    tasks = read(BASE / "questions.json")
    overlap = read(BASE / "overlap.json")
    conflict = {
        q for q, hits in overlap.items() if any(r["exact"] or r["near"] for r in hits.values())
    }
    views = read(BASE / "memos.json")
    result, agreement = resolve(views, read(BASE / "answers.json"), read(BASE / "votes.json"))
    check(len(result) == 300 and set(result) == set(tasks) == set(overlap), "Question count")
    strata = defaultdict(list)
    for q, t in tasks.items():
        for g in (t["genre"], t["task"]):
            strata[g].append(q)
    groups = {g: dict(n=len(ids), counts=count(ids, result)) for g, ids in strata.items()}
    decision = read(link.OUT / "reliability.json")
    check(decision["commitment"] == link.verify(), "Use the correct link audit")
    audit = decision["recommendation"]
    counts = count(result, result)
    rows = intervals(tasks, result, conflict)
    ok = qualifies(rows, counts, audit=audit)
    report = dict(
        registration=seed,
        n=len(result),
        counts=counts,
        comparisons=rows,
        by_group=groups,
        collisions=len(conflict),
        agreement=agreement,
        quality_gate=audit,
        recommended=ok,
    )
    save(BASE / "outcomes.json", result)
    save(BASE / "decision.json", report)
    print("Use mixed", ok, "Link audit passed", audit, digest(report))
    print(counts)
    for name, c in rows.items():
        print(name, c["complete"])


if __name__ == "__main__":
    main()

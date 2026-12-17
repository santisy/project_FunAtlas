"""Order-sensitive and order-stable judgments on all 300 design requests."""

from collections import Counter
from itertools import combinations
from statistics import mean

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.outcomes import pair

from .order import HOME, LAB, reconstruct, setup, verify


def sign(grades, x, y):
    a, b = grades[x]["rank"], grades[y]["rank"]
    return int(a < b) - int(a > b)


def classify(before, after):
    if before == after:
        return "same" if before else "tie"
    if not before:
        return "gained"
    if not after:
        return "lost"
    return "opposite"


def comparison(before, after, options):
    """Compare unique texts, so equal suggestions do not multiply a vote."""
    reps = [g[0] for g in options]
    counts = Counter(
        classify(sign(before, x, y), sign(after, x, y)) for x, y in combinations(reps, 2)
    )
    later = Counter(sign(after, x, y) for x, y in combinations(reps, 2))
    leaders = [{a for a in reps if grades[a]["rank"] == 1} for grades in (before, after)]
    return dict(
        alternatives=len(reps),
        pairs=sum(counts.values()),
        changes=dict(counts),
        first_wins=later[1],
        later_wins=later[-1],
        stable_top=leaders[0] == leaders[1],
        changed=sum(counts[k] for k in ("opposite", "gained", "lost"))
        / max(1, sum(counts.values())),
        legal=sum(before[k]["legal"] != after[k]["legal"] for k in reps),
        test=sum(before[k]["test"] != after[k]["test"] for k in reps),
    )


def summarize(rows):
    counts = Counter()
    for row in rows.values():
        counts.update(row["changes"])
    return dict(
        questions=len(rows),
        pairs=dict(counts),
        changed=round(mean(d["changed"] for d in rows.values()), 6),
        **{
            col: sum(d[col] for d in rows.values())
            for col in ("first_wins", "later_wins", "alternatives", "stable_top", "legal", "test")
        },
    )


def unanimous(labels):
    return labels[0] if len(set(labels)) == 1 else 0


def measure():
    setup()
    check(
        all(
            (HOME / f"{side}-{stage}-ratings.json").is_file()
            for side in ("left", "right")
            for stage in ("evidence", "practical")
        ),
        "Main trial still open",
    )
    first = read(HOME / "left-practical-ratings.json")
    second = read(HOME / "right-practical-ratings.json")
    references = read(HOME / "left-options.json")
    methods = dict(repeat=reconstruct("repeat"), reverse=reconstruct("reverse"), independent=second)
    measures = {}
    for name, graded in methods.items():
        rows = {
            q: comparison(r, graded[q], next(iter(references[q].values()))["groups"])
            for q, r in first.items()
        }
        measures[name] = dict(summary=summarize(rows), rows=rows)
        print(name, measures[name]["summary"])
    check(len(first) == len(second) == 300, "Incomplete checks")
    effects = {}
    meta = read(HOME / "natural/membership.json")
    authors = {q: meta[q]["author"] for q in first}
    for other in ("A", "U"):
        votes = {
            q: [
                sign(side[q], "D", other)
                for side in (first, second, methods["repeat"], methods["reverse"])
            ]
            for q in first
        }
        effects[other] = {}
        for name, order in {
            "main": [0, 1],
            "same_order": [0, 2],
            "reversed_order": [0, 3],
            "stable": [0, 1, 2, 3],
        }.items():
            scores = {q: unanimous([v[i] for i in order]) for q, v in votes.items()}
            effects[other][name] = pair(scores, authors, interval=True)
        print(other, effects[other])
    data = dict(registration=verify(), grades=measures, effects=effects)
    save(LAB / "stability.json", data)
    print(digest(data))


if __name__ == "__main__":
    measure()

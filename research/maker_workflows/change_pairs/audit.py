"""Reliability of two independent same-operation judgments before using the index."""

from collections import Counter, defaultdict

import numpy as np

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.observations import agreements

from .link import LIMITS, SIDES, category, read_marks, verify
from .records import INPUT, OUT


def by_title(scores, facts):
    if not scores:
        return None
    points = defaultdict(list)
    for (k, _p), x in scores.items():
        points[facts[k]["game"]].append(x)
    games = np.array([(sum(t), len(t)) for _, t in sorted(points.items())], dtype=np.int64)
    rng = np.random.default_rng(819731)
    samples = rng.integers(0, len(games), size=(10000, len(games)))
    paired = games[samples].sum(axis=1)
    return np.quantile(paired[:, 0] / paired[:, 1], [0.025, 0.975]).tolist()


def quality(predicted, sample, votes, facts):
    lengths = Counter(map(category, predicted.values()))
    check(
        set(sample) == set(votes)
        and all(
            sum(x == label for x in sample.values()) == min(n, lengths[label])
            for label, n in LIMITS.items()
        ),
        "Changed assessment sample",
    )
    summary = {}
    for name in LIMITS:
        rolled = {k: v for k, v in votes.items() if sample[k] == name}
        check(all(category(predicted[k]) == name for k in rolled), "Changed stratum")
        agreed = {k: marks == "SS" for k, marks in rolled.items()}
        related = {k: category(marks) in ("strict", "broad") for k, marks in rolled.items()}
        summary[name] = dict(
            total=lengths[name],
            checked=len(rolled),
            same=sum(agreed.values()),
            at_least_related=sum(related.values()),
            account_titles=len({facts[k]["game"] for k, p in rolled}),
            table=dict(Counter(rolled.values())),
            same_interval=by_title(agreed, facts),
            related_interval=by_title(related, facts),
            agreement=agreements([tuple(k) for k in rolled.values()]) if rolled else None,
        )
    co = summary["strict"]
    passed = (
        co["checked"] >= 100
        and 10 * co["same"] >= 9 * co["checked"]
        and co["same_interval"][0] >= 0.80
    )
    return dict(
        recommendation=bool(passed),
        audit=summary,
        coverage=dict(lengths),
        agreement=agreements([tuple(v) for v in predicted.values() if "?" not in v]),
        excluded=lengths["unavailable"],
    )


def main():
    commitment = verify()
    data = read(INPUT)
    predicted = {(k, p): v for k, p, v in read(OUT / "assessment.json")}
    sample = {(k, p): v for k, p, v in read(OUT / "sample.json")}
    first, second = [read_marks(n + "-audit", data, audit=True) for n in SIDES]
    check(set(first) == set(second) == set(sample), "Missing review")
    votes = {t: first[t] + second[t] for t in sample}
    result = quality(predicted, sample, votes, data["facts"])
    save(OUT / "ratings.json", [[k, p, v] for (k, p), v in sorted(votes.items())])
    save(OUT / "reliability.json", dict(commitment=commitment, **result))
    print("Recommendation", result["recommendation"], digest(result))
    for name, details in result["audit"].items():
        print(name, details["total"], details["same"], details["checked"], details["same_interval"])


if __name__ == "__main__":
    main()

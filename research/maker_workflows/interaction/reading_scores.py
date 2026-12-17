"""Compare the same sort across reading budgets and retrieval strategies, once all panels close."""

from collections import Counter

from research.maker_workflows.architecture.common import BASE, check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair

from .reading import DEV, lists


def score():
    answers = read(DEV / "delivery.json")
    old = read(BASE / "dev/client/compare/sources.json")
    truth = {"dev1" + k: t for k, t in items()["pairs"].items()}
    slates = lists()
    check(set(old) == set(truth), "Development set changed")
    metrics = {}
    for name, pool in slates.items():
        for q, keys in pool.items():
            expected = set(truth[q]["keys"])
            response = answers[name][q]
            if name == "static":
                chosen = old[q]["arms"]["A"]["keys"]
                metrics.setdefault("flash", {})[q] = dict(
                    available=expected <= set(keys),
                    both=expected <= set(chosen),
                    one=bool(expected & set(chosen)),
                    first=expected <= set(chosen[:2]),
                    four=expected <= set(chosen[:4]),
                    raw=expected <= set(keys[:8]),
                )
            shown = response["keys"]
            check(set(shown) <= set(keys), "Unseen score")
            metrics.setdefault(name, {})[q] = dict(
                available=expected <= set(keys),
                both=expected <= set(shown),
                one=bool(expected & set(shown)),
                first=expected <= set(shown[:2]),
                four=expected <= set(shown[:4]),
                raw=expected <= set(keys[:8]),
                ready=response["ready"] == "2",
                invalid=len(shown) != 8,
            )
    totals = {}
    for k, rows in metrics.items():
        count = Counter()
        for row in rows.values():
            count.update(row)
        totals[k] = dict(count)
        print(k, totals[k])
    tests = {}
    for a, b in [("flash", "static"), ("static", "token"), ("token", "wide"), ("flash", "wide")]:
        values = {q: int(metrics[b][q]["both"]) - int(r["both"]) for q, r in metrics[a].items()}
        tests[f"{a}-{b}"] = pair(values, {}, details=True)
    corrected = holm({k: v["p"] for k, v in tests.items()})
    for name, s in tests.items():
        s["adjusted"] = corrected[name]
        print(name, s["wins"], s["losses"], s["adjusted"])
    data = dict(totals=totals, paired=tests, decisions=metrics, hash=digest(answers))
    save(DEV / "scores.json", data)
    print("Report", digest(data))


if __name__ == "__main__":
    score()

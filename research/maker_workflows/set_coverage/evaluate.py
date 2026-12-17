"""Score every old comparison at both budgets and report gains, losses and costs together."""

from statistics import median

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair
from research.maker_workflows.interaction.token_index import LAB

from .diagnostic import ROOT


def compare(ranks, targets, baseline="prefix"):
    check(set(targets).issubset(ranks), "Missing query")
    methods = sorted(next(iter(ranks.values())))
    scores = {}
    for n in (8, 24):
        hits = {
            m: {q: expected <= set(ranks[q][m][:n]) for q, expected in targets.items()}
            for m in methods
        }
        for m in methods:
            report = pair(
                {q: int(hit) - int(hits[baseline][q]) for q, hit in hits[m].items()},
                {},
                details=True,
            )
            report["total"] = sum(hits[m].values())
            scores[m + f"@{n}"] = report
    adjusted = holm({k: t["p"] for k, t in scores.items() if not k.startswith(baseline + "@")})
    for key, val in adjusted.items():
        scores[key]["adjusted"] = val
    return scores


def main():
    truth = {"dev1" + q: set(x["keys"]) for q, x in items()["pairs"].items()}
    results = {}
    for variant in ("client", "full"):
        ranks = read(ROOT / variant / "rank.json")
        other = read(LAB / variant / "results.json")
        check(
            all(item["prefix"] == other[q]["whole_plus.combined"] for q, item in ranks.items()),
            "Pool mismatch",
        )
        durations = read(ROOT / variant / "time.json")
        print(
            "Single query median ms for complete sweep",
            variant,
            round(median(durations.values()) * 1000, 2),
        )
        results[variant] = compare(ranks, truth)
        print(variant, sum(x["reference"] != x["prefix"] for x in ranks.values()), "rebuilt shifts")
    methods = list(sorted({k.split("@")[0] for k in results["client"]}))
    for key in methods:
        print(
            key,
            *[results[x][key + "@" + n]["total"] for x in ("client", "full") for n in ("8", "24")],
        )
    save(ROOT / "development.json", results)
    print("Paired", digest(results))


if __name__ == "__main__":
    main()

"""Decompose the historical difference using all matched two-slot plans. Report exclusions."""

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair

from .replay import LAB, OUT, ordered


def summarize(data, truth, keys):
    names = sorted(set.intersection(*(set(data[k]) for k in keys)))
    scores = {}
    tests = {}
    for n in (8, 24, 96):
        scores[n] = {
            label: {k: truth[k] <= set(data[k][label][:n]) for k in keys} for label in names
        }
        comparisons = [("full", "client")]
        if "FF" in names:
            comparisons += [
                ("FF", "MF"),
                ("FM", "MM"),
                ("FF", "FM"),
                ("MF", "MM"),
                ("F0", "M0"),
                ("0F", "0M"),
                ("FF", "MM"),
            ]
        for a, b in comparisons:
            diffs = {q: int(scores[n][b][q]) - int(scores[n][a][q]) for q in keys}
            tests[f"{n}-{a}-{b}"] = pair(diffs, {}, details=True)
    adjusted = holm({k: t["p"] for k, t in tests.items()})
    for k, t in tests.items():
        t["adjusted"] = adjusted[k]
    totals = {name: [sum(table[name].values()) for table in scores.values()] for name in names}
    return dict(n=len(keys), counts=totals, paired=tests)


def main():
    truth = {"dev1" + q: set(v["keys"]) for q, v in items()["pairs"].items()}
    ranks = read(OUT / "replay.json")
    maker, flash = [read(LAB / d / "requests.json") for d in ("client", "full")]
    check(len(ranks) == 96 and set(ranks) == set(maker) == set(truth), "Wrong development bank")
    matched = [k for k, v in ranks.items() if "FF" in v]
    same = [k for k in matched if ordered(maker[k])[0] == ordered(flash[k])[0]]
    results = {}
    for name, keys in [
        ("all", list(truth)),
        ("two", matched),
        ("same", same),
        ("changed", [k for k in matched if k not in same]),
        ("arity", [k for k in truth if k not in matched]),
    ]:
        table = summarize(ranks, truth, keys)
        results[name] = table
        print(name, table["n"], table["counts"])
        if name == "two":
            for key, t in table["paired"].items():
                if key.startswith("8-") or key.startswith("24-"):
                    print(key, t["wins"], t["losses"], round(t["adjusted"], 5))
    save(OUT / "development.json", results)
    print("Summary", digest(results))


if __name__ == "__main__":
    main()

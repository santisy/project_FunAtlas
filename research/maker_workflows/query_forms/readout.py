"""Only score the recorded comparisons after the main study has closed."""

from statistics import mean

from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.outcomes import holm, pair
from research.maker_workflows.architecture.requests import HOME

from .experiment import OUT, verify

TESTS = (("whole", "literal"), ("literal", "original"), ("keywords", "player"))


def assess(target, metadata, pools, forms):
    check(
        set(target) == set(metadata) == set(pools) == set(forms) and len(target) == 144,
        "Missing pair",
    )
    result = {}
    stats = {}
    methods = ("whole", "literal", "original", "keywords", "player")
    for q, entry in pools.items():
        check(
            set(entry) == set(methods) and all(len(v) == len(set(v)) == 96 for v in entry.values()),
            "Incomplete ranks",
        )
        check(len(set(target[q])) == 2, "Not a two-witness task")
    authors = {q: t["author"] for q, t in metadata.items()}
    for n in (4, 8, 24, 96):
        hits = {
            k: {q: set(keys) <= set(pools[q][k][:n]) for q, keys in target.items()} for k in methods
        }
        stats[n] = {m: sum(rows.values()) for m, rows in hits.items()}
        if n not in (8, 24):
            continue
        for a, b in TESTS:
            changes = {q: int(hits[b][q]) - int(hits[a][q]) for q in target}
            detail = pair(changes, authors, interval=True, details=True)
            detail["genres"] = {
                g: pair({q: v for q, v in changes.items() if metadata[q]["genre"] == g}, authors)
                for g in GENRES
            }
            detail["omitted"] = {
                c: pair({q: v for q, v in changes.items() if authors[q] != c}, authors)
                for c in set(authors.values())
            }
            result[f"{n}-{a}-{b}"] = detail
    adjusted = holm({k: v["p"] for k, v in result.items()})
    for k, v in result.items():
        v["adjusted"] = adjusted[k]
        v["large"] = adjusted[k] < 0.05 and v["by_author"][0] > 0 and v["wins"] - v["losses"] >= 15
    meta = {
        k: dict(
            rejected=sum(not r[k]["valid"] for r in forms.values()),
            words=mean(len(t.split()) for r in forms.values() for t in r[k]["terms"]),
        )
        for k in ("keywords", "player")
    }
    return dict(stats=stats, contrasts=result, words=meta)


def main():
    registered = verify()
    check(
        all(
            (HOME / f"{side}-{group}-ratings.json").exists()
            for side in ("left", "right")
            for group in ("evidence", "practical")
        ),
        "Primary review incomplete",
    )
    folder = HOME / "controls"
    report = assess(
        read(folder / "targets.json"),
        read(folder / "membership.json"),
        read(OUT / "lists.json"),
        read(OUT / "forms.json"),
    )
    save(OUT / "reading.json", dict(commitment=registered, report=report))
    print("Question contrasts", digest(report))
    print(report["stats"], report["words"])
    for name, t in report["contrasts"].items():
        print(name, t["wins"], t["losses"], t["adjusted"], t["large"])


if __name__ == "__main__":
    main()

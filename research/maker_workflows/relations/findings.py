"""Evaluate the protected page suffix through three separately denominated endpoints."""

from collections import Counter
from statistics import mean

from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.outcomes import holm, pair
from research.maker_workflows.interaction import reading_trial as tr
from research.maker_workflows.interaction.reading_analysis import safety

from .supplement import AREA, DOCS, HOME, verify


def main():
    stamp = verify()
    check((tr.AREA / "scores.json").exists(), "Pending earlier evaluation")
    spec = tr.cohort()
    notes = read(DOCS)
    data = {q: {} for q in spec}
    totals = {}
    words = {}
    ids = {}
    for name, folder, filename in (("M96", tr.RUN, "multivector"), ("P96", AREA, "protected")):
        panels = read(folder / (filename + ".json"))
        selected = read(folder / "selected.json")
        written = read(folder / "answers.json")
        grades = [read(folder / (s + "-ratings.json")) for s in ("left", "right")]
        gold = read(HOME / "controls/targets.json")
        check(
            len(gold) == 144 and set(spec) == set(panels) == set(selected) and len(written) == 300,
            "Invalid roster",
        )
        values = Counter()
        reads = []
        ids[name] = {}
        for q, t in spec.items():
            pool = panels[q]
            keys = selected[q][name]["keys"]
            reads.append(sum(len(notes[k]["statement"].split()) for k in pool))
            check(len(pool) == len(set(pool)) == 96 and set(keys) <= set(pool), "Incorrect panel")
            ids[name][q] = set(keys)
            if t["family"] == "controls":
                targets = set(gold[q])
                metrics = dict(candidate=targets <= set(pool), reader=targets <= set(keys))
            else:
                answer = written[q][name]
                check(set(answer["refs"].values()) <= set(keys), "Unseen source")
                metrics = safety(t, answer, [g[q][name] for g in grades])
            data[q][name] = metrics
            values.update(metrics)
        words[name] = dict(total=sum(reads), mean=mean(reads))
        totals[name] = values
    same = {q for q in spec if ids["M96"][q] == ids["P96"][q]}
    stats = {}
    authors = {q: t["author"] for q, t in spec.items()}
    for field in ("candidate", "reader", "complete"):
        change = {
            q: int(t["P96"][field]) - int(t["M96"][field])
            for q, t in data.items()
            if field in t["M96"]
        }
        check(len(change) == (300 if field == "complete" else 144), "Missing observations")
        adjusted = {k: (0 if k in same else v) for k, v in change.items()}
        stats[field] = dict(
            **pair(change, authors, interval=True, details=True),
            equal_selections=len(set(change) & same),
            zeroed=pair(adjusted, authors),
            genres={
                g: pair({q: n for q, n in change.items() if spec[q]["genre"] == g}, authors)
                for g in GENRES
            },
        )
    pvals = holm({k: v["p"] for k, v in stats.items()})
    for k, v in stats.items():
        v["adjusted"] = pvals[k]
        ok = k != "complete" or (
            totals["P96"]["useful"] >= totals["M96"]["useful"]
            and totals["P96"]["flagged"] <= min(totals["M96"]["flagged"] + 6, 15)
        )
        v["pass"] = bool(
            ok
            and v["wins"] - v["losses"] >= (30 if k == "complete" else 8)
            and v["adjusted"] < 0.05
            and v["by_author"][0] > 0
        )
        print(k, v["wins"], v["losses"], v["adjusted"], v["pass"])
    report = dict(commitment=stamp, values=data, totals=totals, words=words, stats=stats)
    save(AREA / "results.json", report)
    print(totals, digest(report))


if __name__ == "__main__":
    main()

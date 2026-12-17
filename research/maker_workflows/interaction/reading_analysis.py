"""Fixed paired metrics. Only open after the main and supplementary roles are closed."""

from collections import Counter
from statistics import mean

from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.outcomes import holm, pair, verified
from research.maker_workflows.architecture.requests import HOME

from .reading_trial import AREA, ARMS, DOCS, RUN, cohort, slates, verify

TESTS = (("A", "M96"), ("M24", "M96"), ("C96", "M96"), ("C24", "M24"), ("C24", "C96"), ("A", "C24"))


def table(spec, measures, field):
    authors = {q: spec[q]["author"] for q in measures}
    totals = {
        a: dict(Counter(k for cases in measures.values() for k, v in cases[a].items() if v))
        for a in ARMS
    }
    data = {}
    for a, b in TESTS:
        delta = {q: int(opts[b][field]) - int(opts[a][field]) for q, opts in measures.items()}
        effect = pair(delta, authors, details=True, interval=True)
        effect["genres"] = {
            g: pair({q: d for q, d in delta.items() if spec[q]["genre"] == g}, authors)
            for g in GENRES
        }
        effect["omitting"] = {
            k: pair({q: d for q, d in delta.items() if authors[q] != k}, authors)
            for k in sorted(set(authors.values()))
        }
        data[f"{b} over {a}"] = effect
    adjusted = holm({k: t["p"] for k, t in data.items()})
    for name, t in data.items():
        b, a = name.split(" over ")
        t["adjusted"] = adjusted[name]
        safety = field == "both" or (
            totals[b].get("useful", 0) >= totals[a].get("useful", 0)
            and totals[b].get("flagged", 0) <= min(15, totals[a].get("flagged", 0) + 6)
        )
        t["pass"] = bool(
            safety
            and t["wins"] - t["losses"] >= (15 if field == "both" else 30)
            and t["adjusted"] < 0.05
            and t["by_author"][0] > 0
        )
    return dict(totals=totals, tests=data, rows=measures)


def safety(t, answer, scores):
    result = verified(scores)
    n = len(set(answer["refs"].values()))
    result["complete"] &= n >= (1 if t["kind"] == "personal" else 2)
    result["useful"] &= n >= 1
    return result


def main():
    pin = verify()
    check(
        all(
            (HOME / f"{s}-{stage}-ratings.json").is_file()
            for s in ("left", "right")
            for stage in ("evidence", "practical")
        ),
        "Primary study pending",
    )
    ratings = [read(RUN / f"{s}-ratings.json") for s in ("left", "right")]
    primary = [read(HOME / f"{s}-evidence-ratings.json") for s in ("left", "right")]
    older = read(HOME / "answers.json")
    answers = read(RUN / "answers.json")
    selections = read(RUN / "selected.json")
    spec = cohort()
    options = slates()
    hidden = read(HOME / "controls/targets.json")
    check(
        len(answers) == 300 and len(hidden) == 144 and set(selections) == set(spec),
        "Incomplete cohort",
    )
    notes = read(DOCS)
    report = {}
    costs = {}
    repeat = {}
    for family in ("natural", "controls"):
        measures = {}
        words = {a: [] for a in ARMS}
        for q, t in spec.items():
            if t["family"] != family:
                continue
            measures[q] = {}
            for a in ARMS:
                res = selections[q][a]
                pool = res["seen"] if a == "A" else options[a][q]
                words[a].append(sum(len(notes[k]["statement"].split()) for k in pool))
                shown = res["keys"]
                check(
                    set(shown) <= set(pool) and len(set(shown)) == len(shown) <= 8,
                    "Selection provenance",
                )
                if family == "controls":
                    gold = set(hidden[q])
                    check(len(gold) == 2, "Expected two")
                    r = dict(
                        both=gold <= set(shown),
                        found=gold <= set(pool),
                        two=gold <= set(shown[:2]),
                        four=gold <= set(shown[:4]),
                        any=not gold.isdisjoint(shown),
                    )
                else:
                    answer = answers[q][a]
                    check(set(answer["refs"].values()) <= set(shown), "Citation scope")
                    r = safety(t, answer, [p[q][a] for p in ratings])
                    if a == "A":
                        old = safety(t, older[q][a], [p[q][a] for p in primary])
                        repeat[q] = dict(old=old, new=r)
                measures[q][a] = dict(**r, invalid=not res.get("valid", True))
        costs[family] = {
            a: dict(total=sum(v), mean=round(mean(v), 2), n=len(v)) for a, v in words.items()
        }
        report[family] = table(spec, measures, "both" if family == "controls" else "complete")
        print(family, report[family]["totals"])
        for name, values in report[family]["tests"].items():
            print(name, values["wins"], values["losses"], values["adjusted"], values["pass"])
    output = dict(pin=pin, report=report, repeated_A=repeat, words=costs)
    save(AREA / "scores.json", output)
    print("Supplement", digest(output))


if __name__ == "__main__":
    main()

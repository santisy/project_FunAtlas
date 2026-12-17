"""How often would requiring co-occurrence keep the two desired development reports?"""

from collections import Counter
from statistics import mean, median
from time import perf_counter

from funatlas.studio.player_filters import Concordance, Scan
from funatlas.studio.statement_search import weave
from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.interaction.room import AREA
from research.maker_workflows.interaction.token_index import DOCS, LAB

from .queries import ROOT


def search():
    source = read(DOCS)
    keys = list(source)
    index = Concordance(t["statement"] for t in source.values())
    allowed = {g: [i for i, k in enumerate(keys) if source[k]["genre"] == g] for g in GENRES}
    filters = read(ROOT / "dev/filters.json")
    spec = read(LAB / "client/requests.json")
    hybrid = read(AREA / "dev/conventional.json")
    late = read(AREA / "dev/multivector.json")
    check(set(hybrid) == set(late) == set(spec) == set(filters), "Different tasks")
    stats = {}
    duration = []
    for q, r in spec.items():
        scope = allowed[r["genre"]]
        matches = []
        start = perf_counter()
        for pair in filters[q]:
            try:
                results = index.examine(Scan(conditions=pair), scope).included
            except ValueError:
                results = []
            matches.append([keys[i] for i in results])
        duration.append((perf_counter() - start) * 1000)
        found = set(matches[0]) | set(matches[1])
        outputs = {}
        for a, rows in (("conventional", hybrid[q]), ("multi", late[q])):
            extra = [
                [k for k in rows if k in lane] + [k for k in lane if k not in rows]
                for lane in matches
            ]
            direct = weave(*extra)
            outputs[a] = rows
            outputs[a + "_hard"] = [k for k in rows if k in found]
            outputs[a + "_prefer"] = weave(direct + rows)
            outputs[a + "_alternate"] = weave(rows, direct)
        stats[q] = dict(
            total=len(scope),
            counts=list(map(len, matches)),
            found=sorted(found),
            hits={k: v[:96] for k, v in outputs.items()},
        )
    save(ROOT / "dev/search.json", stats)
    if not (ROOT / "dev/ms.json").exists():
        save(ROOT / "dev/ms.json", duration)
    print("Lookup", len(stats), digest(stats), "median ms", round(median(duration), 3))


def evaluate():
    outcomes = read(ROOT / "dev/search.json")
    truth = {"dev1" + q: set(x["keys"]) for q, x in items()["pairs"].items()}
    check(set(outcomes) == set(truth), "Missing cases")
    result = {}
    for q, t in outcomes.items():
        gold = truth[q]
        result[q] = dict(
            at_least_one=bool(gold.intersection(t["found"])),
            both=gold <= set(t["found"]),
            empty=not t["found"],
            empty_lane=0 in t["counts"],
            scores={
                f"{a}.{n}": gold <= set(lst[:n])
                for a, lst in t["hits"].items()
                for n in (8, 24, 96)
            },
        )
    stats = Counter()
    for row in result.values():
        stats.update(row["scores"])
        stats.update({k: v for k, v in row.items() if k != "scores"})
    totals = dict(stats)
    for title, f in [("all", lambda t: t["total"]), ("joint", lambda t: len(t["found"]))]:
        vals = list(map(f, outcomes.values()))
        totals[title] = dict(
            mean=round(mean(vals), 2), median=median(vals), max=max(vals), min=min(vals)
        )
    save(ROOT / "dev/scores.json", dict(rows=result, totals=totals))
    print(totals)


if __name__ == "__main__":
    search()
    evaluate()

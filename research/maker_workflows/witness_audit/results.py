"""Attribute demonstrated witnesses. Unknown cases are never scored as absence."""

from collections import Counter
from itertools import chain

from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.observations import agreements

from .screen import OUT, cases
from .sources import ARMS
from .verification import verify


def account(witnesses, routes, survey):
    def inside(keys):
        present = set(keys)
        return any(set(w) <= present for w in witnesses)

    contexts = [set(t["pool"]) for t in routes.values()]
    displayed = set(chain.from_iterable(t["shown"] for t in routes.values()))
    stages = {}
    for name, t in routes.items():
        pool, shown, cited = [inside(t[k]) for k in ("pool", "shown", "cited")]
        check(cited <= shown <= pool, "Broken attribution")
        stages[name] = dict(
            pool=pool,
            shown=shown,
            cited=cited,
            answer=t["complete"],
            unavailable=bool(witnesses) and not pool,
            filtered=pool and not shown,
            omitted=shown and not cited,
            later_loss=cited and not t["complete"],
            full_match=cited and t["complete"],
            other_credit=t["complete"] and not cited,
        )
    # Distinguish a set split across pools from a set with a member missing everywhere.
    return dict(
        verified=bool(witnesses),
        independent=inside(survey),
        exposed=inside(displayed),
        any_pool=any(inside(t) for t in contexts),
        all_pools_combined=inside(set.union(*contexts)),
        missing_everywhere=bool(witnesses) and not inside(set.union(*contexts)),
        first_seen_in_survey=inside(survey) and not inside(displayed),
        unseen_sets=sum(not any(set(k) <= t for t in contexts) for k in witnesses),
        sets=len(witnesses),
        stages=stages,
    )


def total(rows):
    checks = {key: sum(int(r[key]) for r in rows) for key in rows[0] if key != "stages"}
    results = {}
    for a in rows[0]["stages"]:
        summary = {key: sum(int(t["stages"][a][key]) for t in rows) for key in rows[0]["stages"][a]}
        check(
            sum(
                summary[k]
                for k in ("unavailable", "filtered", "omitted", "later_loss", "full_match")
            )
            == checks["verified"],
            "Lost diagnosis",
        )
        results[a] = summary
    return dict(n=len(rows), **checks, stages=results)


def calibrated(data):
    summary = {}
    for g in ("all", *GENRES):
        jobs = [r for r in data.values() if g == "all" or r["genre"] == g]
        summary[g] = dict(n=len(jobs), recovered=sum(r["nominated"] for r in jobs))
    pos = Counter(
        (min(3, (t["position"] - 1) * 4 // t["total"]), t["nominated"]) for t in data.values()
    )
    summary["quartiles"] = [
        dict(n=pos[i, True] + pos[i, False], recovered=pos[i, True]) for i in range(4)
    ]
    return summary


def main():
    seal = verify()
    tasks = cases()
    monitoring = read(OUT / "monitor.json")
    nominees = read(OUT / "nominations.json")
    scores = read(OUT / "decisions.json")
    sets = read(OUT / "proposed.json")
    pathways = read(OUT / "routes.json")
    check(set(scores) == set(sets) == set(pathways) == set(nominees) == set(tasks), "Lost question")
    pairs = [tuple(v) for options in scores.values() for v in options.values()]
    reader = agreements(pairs) if pairs else {}
    breakdown = {}
    for name, require in (("both", all), ("either", any)):
        records = {}
        for q, votes in scores.items():
            check(set(votes) == set(sets[q]) and set(pathways[q]) == set(ARMS), "Keys")
            valid = [sets[q][h]["keys"] for h, v in votes.items() if require(v)]
            records[q] = account(valid, pathways[q], nominees[q])
        save(OUT / (name + "-diagnosis.json"), records)
        breakdown[name] = {
            subset: total(
                [
                    r
                    for q, r in records.items()
                    if subset in ("all", tasks[q]["kind"], tasks[q]["genre"])
                ]
            )
            for subset in ("all", "personal", "contrast", *GENRES)
        }
    payload = dict(
        commitment=seal,
        decisions=digest(scores),
        calibration=calibrated(monitoring["probes"]),
        agreement=reader,
        malformed=dict(screen=monitoring["errors"], sets=read(OUT / "invalid.json")),
        nominated=sum(map(len, nominees.values())),
        proposals=len(pairs),
        summary=breakdown,
    )
    save(OUT / "results.json", payload)
    print("Verification", digest(payload), payload["calibration"]["all"])
    for stage, t in breakdown["both"].items():
        print(
            stage, t["n"], t["verified"], t["independent"], t["any_pool"], t["missing_everywhere"]
        )


if __name__ == "__main__":
    main()

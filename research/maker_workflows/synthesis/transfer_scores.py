"""Strict paired counts and per-assessor audit trails for every proposal."""

from .cohort import immutable, require
from .judging import pairs
from .transfer_clients import ARMS, blind, read_table
from .transfer_mcp import exposures
from .transfer_plan import AUTHORS, BASE

MEASURES = ("legal", "behavior", "test", "advice", "one", "two", "flag", "grounded")


def packet_grades(folder, ids, study):
    dims = ("legal", "behavior", "test") if study == "advice" else ("contributions", "flag")
    rows = read_table(folder / "grades.tsv", ["id", *dims, "reason"], ids)
    output = {}
    for r in rows:
        for d in dims:
            require(
                r[d] in ({"0", "1", "2"} if d == "contributions" else {"0", "1"}),
                str(folder.name) + " invalid " + d,
            )
        require(3 <= len(r["reason"].split()) <= 22, "Missing reason " + r["id"])
        output[r["id"]] = {d: int(r[d]) for d in dims}
    return output


def agree(pair):
    legal, behavior, check = (all(r[f] for r in pair) for f in ("legal", "behavior", "test"))
    success = legal and behavior and check
    flag = any(r["flag"] for r in pair)
    least = 0 if flag else min(r["contributions"] for r in pair)
    return dict(
        legal=legal,
        behavior=behavior,
        test=check,
        advice=success,
        one=least >= 1,
        two=least == 2,
        flag=flag,
        grounded=success and least == 2,
    )


def grade(tasks, answers):
    lookups = blind(tasks, answers)
    log = {a: {q: {k: {} for k in ("one", "two")} for q in exposures(tasks)} for a in ARMS}
    for folder, (study, reader, ids) in lookups.items():
        result = packet_grades(folder, ids, study)
        for key, (q, arms) in ids.items():
            for a in arms:
                record = log[a][q][reader]
                require(not set(record) & result[key].keys(), "Repeated read")
                record.update(result[key])
    counts = {a: {} for a in ARMS}
    for a, rows in log.items():
        for q, pair in rows.items():
            for obs in pair.values():
                if not answers[a][q]["cite"]:
                    require("flag" not in obs, "Rated an empty answer")
                    obs.update(flag=0, contributions=0)
                require(
                    set(obs) == {"legal", "behavior", "test", "flag", "contributions"},
                    "Incomplete read",
                )
            counts[a][q] = agree(list(pair.values()))
    immutable(BASE / "readings.json", log)
    immutable(BASE / "metrics.json", counts)
    return counts


def report(tasks, counts):
    study = exposures(tasks)

    def stats(group):
        return {a: {f: sum(counts[a][q][f] for q in group) for f in MEASURES} for a in ARMS}

    paired = {
        a + "P": {f: pairs(counts[a], counts["P"], study, f) for f in MEASURES} for a in "UAB"
    }
    summary = dict(
        counts=stats(study),
        paired=paired,
        authors={a: stats([q for q in study if q.startswith(a[0])]) for a in AUTHORS},
        kinds={
            kind: stats([q for q, t in study.items() if t["kind"] == kind])
            for kind in ("design", "revision")
        },
    )
    immutable(BASE / "summary.json", summary)
    print(summary["counts"])
    print(paired["AP"]["grounded"], paired["UP"]["advice"])

"""Diagnose search and selection on the old two-record development probes in fixed groups."""

from collections import Counter

from .common import BASE, check, digest, read, save
from .development import items
from .outcomes import pair

METHODS = "HABCD"


def stages(t, name):
    if "failed" in t:
        return [], []
    if name == "H":
        return [t["first"][:8]] * 2
    a = t["arms"][name]
    return t["first"] + a["additional"]["keys"], a["keys"]


def compare(kind, data):
    truth = items()["pairs"]
    ids = {q[4:]: t for q, t in data.items() if q.startswith("dev1")}
    check(set(truth) == set(ids), "Incomplete development set")
    all_scores = {}
    for q, t in ids.items():
        need = set(truth[q]["keys"])
        row = {}
        for a in METHODS:
            window, slate = stages(t, a)
            row[a] = dict(
                considered=need <= set(window),
                both=need <= set(slate),
                four=need <= set(slate[:4]),
                any=bool(need & set(slate)),
            )
        all_scores[q] = row
    totals = {a: dict(Counter()) for a in METHODS}
    for a in METHODS:
        totals[a] = {
            k: sum(s[a][k] for s in all_scores.values()) for k in next(iter(all_scores.values()))[a]
        }
    comparisons = {}
    for older, newer in ("HA", "AB", "BC", "CD", "AD", "HD"):
        scores = {q: int(m[newer]["both"]) - int(m[older]["both"]) for q, m in all_scores.items()}
        comparisons[older + newer] = pair(scores, {})
    union = {
        k: sum(any(m[a][k] for a in METHODS) for m in all_scores.values())
        for k in ["considered", "both"]
    }
    print(kind, totals, union)
    print({k: [v["wins"], v["losses"], round(v["p"], 5)] for k, v in comparisons.items()})
    payload = dict(
        source=digest(data),
        ids=all_scores,
        totals=totals,
        contrasts=comparisons,
        envelope=union,
        n=len(ids),
    )
    save(BASE / "dev" / kind / "comparison.json", payload)
    return payload


if __name__ == "__main__":
    for label in ["client", "full"]:
        p = BASE / "dev" / label / "compare/sources.json"
        if p.exists():
            compare(label, read(p))

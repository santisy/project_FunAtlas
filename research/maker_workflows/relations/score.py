"""Paired target recovery by number of inspected reports, with complete overlap accounting."""

from __future__ import annotations

import argparse
from statistics import mean

from research.maker_workflows.architecture.common import GENRES, check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair

from .retrieve import AREA, LAB


def measure(slates, targets, spec):
    methods = sorted(next(iter(slates.values())))
    check(len(methods) == 9 and all(sorted(d) == methods for d in slates.values()), "Missing arm")
    rows = {}
    for k, gold in targets.items():
        check(len(gold) == 2, "Malformed target")
        rows[k] = {}
        for method in methods:
            slate = slates[k][method]
            base = slates[k]["base"]
            rows[k][method] = {}
            for depth in (4, 8, 24, 96):
                chosen = set(slate[:depth])
                rows[k][method][depth] = dict(
                    both=gold <= chosen,
                    either=bool(gold & chosen),
                    overlap=len(chosen & set(base[:depth])) / depth,
                    identical=base[:depth] == slate[:depth],
                )
    totals = {}
    tests = {}
    for method in methods:
        totals[method] = {}
        for depth in (4, 8, 24, 96):
            sample = [u[method][depth] for u in rows.values()]
            totals[method][depth] = dict(
                both=sum(t["both"] for t in sample),
                either=sum(t["either"] for t in sample),
                overlap=round(mean(t["overlap"] for t in sample), 6),
                same=sum(t["identical"] for t in sample),
            )
            if method != "base" and depth != 4:
                delta = {
                    k: int(u[method][depth]["both"]) - int(u["base"][depth]["both"])
                    for k, u in rows.items()
                }
                tests[f"{method}@{depth}"] = dict(
                    **pair(delta, {}, details=True),
                    genre={
                        g: sum(n for k, n in delta.items() if spec[k]["genre"] == g) for g in GENRES
                    },
                )
    adj = holm({k: x["p"] for k, x in tests.items()})
    for k, v in tests.items():
        v["adjusted"] = adj[k]
    return dict(totals=totals, tests=tests, rows=rows)


def run(label):
    spec = read(LAB / label / "requests.json")
    original = read(LAB / label / "results.json")
    slates = read(AREA / label / "slates.json")
    check(set(spec) == set(slates) == set(original), "Cohort mismatch")
    check(
        all(slates[k]["base"][:24] == original[k]["whole_plus.combined"] for k in slates),
        "Baseline drift",
    )
    targets = {"dev1" + k: set(row["keys"]) for k, row in items()["pairs"].items()}
    result = measure(slates, targets, spec)
    for k, v in result["totals"].items():
        print(k, *[v[n]["both"] for n in (4, 8, 24, 96)], v[24]["overlap"])
    print("Tests", len(result["tests"]), min(t["adjusted"] for t in result["tests"].values()))
    save(AREA / label / "scores.json", result)
    print(digest(result))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("label", choices=["client", "full"])
    run(p.parse_args().label)

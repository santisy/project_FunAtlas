"""Keep post-hoc ablations descriptive. Use the sealed eight- and 24-report comparisons."""

from collections import Counter

from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
)
from research.maker_workflows.architecture.outcomes import holm, pair
from research.maker_workflows.architecture.requests import HOME

from .reserve import DEST, verify

TESTS = {
    "display": ("rerank.combined", 8, "initial"),
    "candidates": ("whole_plus.combined", 24, "static"),
}


def order_results(spec, hidden, original, computed):
    check(set(computed) == set(original) == set(hidden), "Incomplete successful submissions")
    check(len(spec) == 144 and set(hidden) <= set(spec), "Missing test assignments")
    labels = sorted(next(iter(computed.values())))
    check(len(labels) == 36, "Lost variant")
    measures = {}
    for k in spec:
        values = {}
        expected = set()
        if k in hidden:
            expected = set(hidden[k])
            check(len(expected) == 2 and sorted(computed[k]) == labels, "Invalid control")
            row = original[k]
            values = dict(computed[k])
            check(all(len(v) == len(set(v)) == 24 for v in values.values()), "Budget mismatch")
            first = row.get("first", [])
            chosen = row.get("arms", {}).get("A", {})
            values["initial"] = first[:8]
            values["static"] = first + chosen.get("additional", {}).get("keys", [])
            values["reader"] = chosen.get("keys", [])
        measures[k] = {
            lane: {
                n: k in hidden and expected <= set(values[lane][:n])
                for n in (4, 8, 24)
                if not (n > 8 and lane in ("reader", "initial"))
            }
            for lane in [*labels, "initial", "static", "reader"]
        }
    return measures


def compare(spec, rows):
    authors = {k: t["author"] for k, t in spec.items()}
    totals = {}
    for r in rows.values():
        for lane, stats in r.items():
            totals.setdefault(lane, Counter()).update(stats)
    info = {}
    for test, (name, n, old) in TESTS.items():
        delta = {k: int(r[name][n]) - int(r[old][n]) for k, r in rows.items()}
        summary = pair(delta, authors, interval=True, details=True)
        summary["genre"] = {
            g: pair({k: d for k, d in delta.items() if spec[k]["genre"] == g}, authors)
            for g in GENRES
        }
        summary["leave_author_out"] = {
            a: pair({k: d for k, d in delta.items() if authors[k] != a}, authors)
            for a in sorted(set(authors.values()))
        }
        info[test] = summary
    adjusted = holm({name: v["p"] for name, v in info.items()})
    for t, v in info.items():
        v["adjusted"] = adjusted[t]
        v["pass"] = v["wins"] - v["losses"] >= 15 and adjusted[t] < 0.05 and v["by_author"][0] > 0
    return dict(tests=info, totals=totals, rows=rows)


def main():
    mark = verify()
    check(
        all(
            (HOME / f"{side}-{stage}-ratings.json").is_file()
            for side in ("left", "right")
            for stage in ("evidence", "practical")
        ),
        "Pending primary assessments",
    )
    pins = read(HOME / "requests.json")
    check(all(fingerprint(HOME / k) == v for k, v in pins.items()), "Changed questions")
    folder = HOME / "controls"
    check(
        read(folder / "verification.json")["result"] == fingerprint(folder / "result/sources.json"),
        "Control changed",
    )
    spec = read(folder / "membership.json")
    computed = read(DEST / "results.json")
    rows = order_results(
        spec, read(folder / "targets.json"), read(folder / "result/sources.json"), computed
    )
    report = dict(lock=mark, measured=digest(computed), **compare(spec, rows))
    save(DEST / "comparison.json", report)
    for k, v in report["tests"].items():
        print(k, v["wins"], v["losses"], v["adjusted"], v["by_author"], v["pass"])
    print("Sealed", digest(report))


if __name__ == "__main__":
    main()

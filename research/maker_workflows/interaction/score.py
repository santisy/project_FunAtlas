"""Record every development alternative, including regressions and costs."""

import argparse
from collections import Counter
from statistics import mean, median

from research.maker_workflows.architecture.common import BASE, check, digest, read, save
from research.maker_workflows.architecture.development import items
from research.maker_workflows.architecture.outcomes import holm, pair

from .token_index import DOCS, LAB


def count(label):
    home = LAB / label
    results = read(home / "results.json")
    methods = sorted(next(iter(results.values())))
    tasks = items()["pairs"]
    previous = read(BASE / "dev" / label / "compare/sources.json")
    ids = {k: "dev1" + k for k in tasks}
    need = {q: set(tasks[q]["keys"]) for q in ids}
    notes = read(DOCS)
    check(set(ids.values()) <= set(results), "Missing cases")
    check(all(set(out) == set(methods) for out in results.values()), "Missing methods")
    data = {}
    for name in [*methods, "baseline", "read"]:
        records = {}
        for q, key in ids.items():
            base = previous[key]
            if name in methods:
                k = results[key][name]
            elif name == "baseline":
                k = base["first"][:8]
            else:
                k = base["arms"]["A"]["keys"]
            check(len(k) == (24 if name in methods else 8) and len(k) == len(set(k)), "Size")
            check(all(notes[x]["genre"] == tasks[q]["genre"] for x in k), "Scope")
            records[q] = dict(
                first=need[q] <= set(k[:4]),
                both=need[q] <= set(k[:8]),
                one=bool(need[q] & set(k[:8])),
                length=mean(len(notes[x]["statement"].split()) for x in k[:8]),
            )
            if name in methods:
                records[q]["pool"] = need[q] <= set(k[:24])
        data[name] = records
    summaries = {}
    for name, rows in data.items():
        diff = {q: int(r["both"]) - int(data["baseline"][q]["both"]) for q, r in rows.items()}
        summary = {col: sum(r[col] for r in rows.values()) for col in ["first", "both", "one"]}
        summary["pool"] = sum(r["pool"] for r in rows.values()) if name in methods else None
        summary["length"] = round(mean(r["length"] for r in rows.values()), 3)
        summary["compare"] = pair(diff, {}, details=True)
        summary["hits"] = dict(Counter(tasks[q]["genre"] for q, r in rows.items() if r["both"]))
        summaries[name] = summary
    corrected = holm({k: summaries[k]["compare"]["p"] for k in methods})
    for k in methods:
        summaries[k]["compare"]["adjusted"] = corrected[k]
    record = dict(digest=digest(results), outcomes=data, summary=summaries)
    save(home / "pairs.json", record)
    print(label, "paired cases", len(ids), "variants", len(methods))
    print("lane,4,8,any,24,length,wins,losses")
    for name in sorted(summaries, key=lambda k: -summaries[k]["both"]):
        s = summaries[name]
        print(
            name,
            s["first"],
            s["both"],
            s["one"],
            s["pool"],
            s["length"],
            s["compare"]["wins"],
            s["compare"]["losses"],
            sep=",",
        )
    times = read(home / "durations.json")
    print(
        "Median ms",
        {
            c: round(1000 * median(t[c] for t in times.values()), 2)
            for c in ("encode", "match", "choose")
        },
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("label", choices=["client", "full"])
    count(ap.parse_args().label)

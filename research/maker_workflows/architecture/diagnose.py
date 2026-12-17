"""Diagnostics on the old prompts. Never promoted into a confirmatory score."""

import argparse
import itertools
from collections import Counter
from pathlib import Path

from .common import BASE, check, read
from .development import items


def stats(rows):
    print(len(rows), "failures", sum("failed" in t for t in rows.values()))
    print(
        "Focus valid",
        sum(t["plan"]["valid"] for t in rows.values()),
        "read valid",
        sum(t.get("read", {}).get("valid", False) for t in rows.values()),
        "selection errors",
        sum("select" in a["failed"] for t in rows.values() for a in t.get("arms", {}).values()),
    )
    print("Initial-only status", Counter(t["read"]["status"] for t in rows.values() if "read" in t))
    names = next((list(t["arms"]) for t in rows.values() if "arms" in t), [])
    for w, a in itertools.pairwise(names):
        b = [t["arms"] for t in rows.values() if "arms" in t]
        differences = [len(set(v[a]["keys"]) - set(v[w]["keys"])) for v in b]
        print(
            w,
            a,
            "changes",
            sum(bool(k) for k in differences),
            "records",
            sum(differences),
            "picks",
            sum(len(v[a]["picked"]) for v in b),
        )


def report(rows):
    stats(rows)
    pairs = items()["pairs"]
    paired = {k[4:]: t for k, t in rows.items() if k.startswith("dev1")}
    check(set(paired) <= set(pairs), "Unknown targets")
    print("Conditioned cases", len(paired))
    for a in next((list(t["arms"]) for t in rows.values() if "arms" in t), []):
        tally = Counter()
        for k, t in paired.items():
            if "arms" not in t:
                continue
            j = t["arms"][a]
            wanted = set(pairs[k]["keys"])
            for label, lst in [
                ("raw8", t["first"][:8]),
                ("raw12", t["first"]),
                ("retained", j["retained"]),
                ("pool24", t["first"] + j["additional"]["keys"]),
                ("first4", j["keys"][:4]),
                ("final", j["keys"]),
            ]:
                if wanted <= set(lst):
                    tally[label] += 1
            tally["one"] += bool(wanted & set(j["keys"]))
        print(a, dict(tally))
    review = read(Path(".cache/work/synthesis/supplement/diagnostic.json"))["study"]["grades"]
    tasks = items()["design"]
    natural = {
        k[4:]: t
        for k, t in rows.items()
        if k.startswith("dev2") and tasks[k[4:]]["kind"] in ("personal", "compare")
    }
    print("Prior blind natural requests", len(natural), "among earlier assessed candidates only")
    for a in next((list(t["arms"]) for t in rows.values() if "arms" in t), []):
        tally = Counter()
        for k, t in natural.items():
            if "arms" not in t:
                continue
            got = [
                {v["grade"] for v in review.get(k, {}).get(key, {}).values()}
                for key in t["arms"][a]["keys"]
            ]
            tally["direct side"] += {"D"} in got
            tally["at least partial"] += any(s and "N" not in s for s in got)
        print(a, dict(tally))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    cfg = ap.parse_args()
    records = {}
    for r in sorted((BASE / "dev" / cfg.source / "bands").glob("*.json")):
        records.update(read(r))
    report(records)

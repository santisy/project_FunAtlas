"""Retrospective comparison of literal spans selected by a remote planner and fresh client contexts."""

from collections import Counter
from pathlib import Path

from .common import BASE, check, read, save
from .development import items

HOME = BASE / "dev/full"
OLD = Path(".cache/work/synthesis/mapping")


def summary(keys, targets):
    return dict(
        first=targets[0] in keys,
        second=targets[1] in keys,
        both=set(targets) <= set(keys),
        any=not set(targets).isdisjoint(keys),
    )


def result(rows):
    pairs = items()["pairs"]
    before = read(OLD / "source.json")
    measurements = {}
    for q, t in rows.items():
        if not q.startswith("dev1"):
            continue
        k = q[4:]
        keys = pairs[k]["keys"]
        check(t.get("arms") is not None or "failed" in t, "Missing response")
        sets = {
            "whole": before[k]["A"]["keys"],
            "maker": before[k]["L"]["keys"],
            "flash": t.get("first", [])[:8],
            "initial": t.get("first", []),
        }
        for a, r in t.get("arms", {}).items():
            sets[a] = r["keys"]
            sets[a + "-24"] = t["first"] + r["additional"]["keys"]
        measurements[k] = {a: summary(z, keys) for a, z in sets.items()}
    totals = {}
    for name in sorted({k for r in measurements.values() for k in r}):
        total = Counter()
        for m in measurements.values():
            total.update(m.get(name, {}))
        totals[name] = dict(total)
    print("Known pairs only", len(measurements), totals)
    return measurements


if __name__ == "__main__":
    rows = {}
    for f in sorted((HOME / "ab/bands").glob("*.json")):
        rows.update(read(f))
    measured = result(rows)
    if len(measured) == 96:
        save(HOME / "focus-check.json", measured)

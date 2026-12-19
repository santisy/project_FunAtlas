"""Prepare source-panel views with model output and identifiers hidden by default."""

from __future__ import annotations

import argparse

from .common import HERE, WORK, check, digest, fingerprint, read, save, seal, sort_key
from .extraction import RESULTS, VIEWS
from .frame import FRAME, STUDY, view

FIRST = HERE / "annotations" / "opportunities.tsv"
SECOND = HERE / "annotations" / "entailment.tsv"


def blind():
    windows = read(FRAME)
    keys = read(STUDY)["audit"]
    rows = [
        {"id": i, "note": windows[k]["note"], **view(windows[k], "window")}
        for i, k in enumerate(keys, 1)
    ]
    save(WORK / "blind" / "source.json", rows)
    seal("read-01-before", method=fingerprint(HERE / "reading.md"), sample=digest(rows))
    return rows


def grades(path, n, codes):
    lines = path.read_text().strip().splitlines()
    check(len(lines) == n, "Missing panel rows")
    out = {}
    for i, line in enumerate(lines, 1):
        number, code, reason = line.split("\t")
        check(int(number) == i and code in codes and len(reason) >= 8, f"Invalid row {i}")
        out[i] = [code, reason]
    return out


def primary():
    raw = blind()
    rows = grades(FIRST, len(raw), ("MS", "MC", "BS", "BC", "PS", "PC", "N-"))
    seal("read-02-opportunities", reviews=digest(rows))
    return rows


def items():
    primary()
    first = blind()
    results = read(RESULTS)
    keys = read(STUDY)["audit"]
    shown, labels = {}, {}
    for i, k in enumerate(keys, 1):
        for mode in VIEWS:
            item = results[k][mode]
            if item["status"] != "supported":
                continue
            claim = [i, item["kind"], item["detail"]]
            tag = sort_key("audit-detail", claim)
            shown[tag] = dict(first[i - 1], claim=item["detail"], kind=item["kind"])
            labels.setdefault(tag, []).append((k, mode))
    rows = [dict(shown[tag], id=i) for i, tag in enumerate(sorted(shown), 1)]
    seal("read-03-details", rows=digest(rows))
    return rows, [labels[tag] for tag in sorted(shown)]


def secondary():
    rows, keys = items()
    votes = grades(SECOND, len(rows), ("yes", "no", "unsure"))
    seal("read-04-entailment", reviews=digest(votes))
    return {pair: votes[i] for i, entry in enumerate(keys, 1) for pair in entry}


def show(rows, start, end):
    for r in rows[start - 1 : end]:
        print(f"\n{r['id']}. {r['note']}")
        print(r.get("before", "") + " || " + r["span"] + " || " + r.get("after", ""))
        if "claim" in r:
            print(">>>", r["kind"], r["claim"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("start", type=int)
    cli.add_argument("end", type=int)
    cli.add_argument("--details", action="store_true")
    args = cli.parse_args()
    show(items()[0] if args.details else blind(), args.start, args.end)

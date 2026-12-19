"""Draw player notes with and without a search hold. No private excerpts or release edits."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from contextlib import closing

from funatlas.studio.genres import LABELS
from research.decision_evidence.lab.library import Released

from .meter import HERE, WORK, digest, save

PANEL = WORK / "quality-masked.json"
KEYS = WORK / "quality-keys.json"
LABELS_PATH = HERE / "audit.tsv"


def sample(book):
    strata = defaultdict(list)
    for key, item in book.docs.items():
        if item["role"] == "player":
            strata[item["genre"], key in book.allowed].append(key)
    chosen = []
    for g in LABELS:
        for released in (True, False):
            used = set()
            keys = sorted(strata[g, released], key=lambda k: digest(["19-player-audit", k]))
            for k in keys:
                app = book.docs[k]["app"]
                if app in used:
                    continue
                chosen.append(k)
                used.add(app)
                if len(used) == 8:
                    break
            if len(used) != 8:
                raise ValueError("Not enough titles in this stratum")
    return sorted(chosen, key=lambda k: digest(["19-audit-order", k]))


def audit(book, keys):
    with LABELS_PATH.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if keys != sample(book) or len(keys) != len(rows):
        raise ValueError("Invalid draw")
    totals = defaultdict(Counter)
    decisions = []
    for i, (key, row) in enumerate(zip(keys, rows, strict=True), 1):
        if int(row["id"]) != i or row["label"] not in {"event", "mechanic", "general"}:
            raise ValueError("Invalid audit rating")
        label = row["label"]
        status = "included" if key in book.allowed else "held"
        totals[status][label] += 1
        decisions.append(dict(id=i, key=key, status=status, label=label))
    return {
        "scope": "Small stratified reading of published paraphrases only. No inference about release safety or population share.",
        "counts": dict(totals),
        "ratings": decisions,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared", action="store_true")
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    with closing(Released(prepared=args.prepared)) as book:
        if args.score:
            report = audit(book, sample(book))
            save(HERE / "audit.json", report)
            print(report["counts"])
        else:
            keys = sample(book)
            save(KEYS, keys)
            save(PANEL, [book.docs[k]["text"] for k in keys])
            print(len(keys), digest(keys))


if __name__ == "__main__":
    main()

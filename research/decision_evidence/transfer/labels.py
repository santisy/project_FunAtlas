"""Prepare a shuffled reading with hidden intended labels and no verifier output."""

from __future__ import annotations

import argparse

from ..common import check, digest, fingerprint, read, save, seal
from ..reading import grades
from .corpus import HERE, LIB, ROOT
from .writers import ASSERTIONS

MARKS = HERE / "claim-labels.tsv"
KEY = {"S": "support", "C": "conflict", "O": "open", "X": "absent"}


def blind():
    docs, tests = read(LIB), read(ASSERTIONS)
    rows = [
        dict(note=docs[t["key"]]["text"], claims=[v["claim"] for v in t["entries"]])
        for t in tests.values()
    ]
    save(ROOT / "blind-claims.json", rows)
    seal("t-read-01", panel=digest(rows), method=fingerprint(HERE / "claim-reading.md"))
    return rows


def ratings():
    rows = blind()
    choices = {a + b + c for a in KEY for b in KEY for c in KEY}
    votes = grades(MARKS, len(rows), choices)
    out = {}
    for i, row in enumerate(rows, 1):
        marks, _ = votes[i]
        check(
            all(
                (code == "X") == (not claim)
                for code, claim in zip(marks, row["claims"], strict=True)
            ),
            "Invalid absence",
        )
        out[f"c{i:03d}"] = [KEY[c] for c in marks]
    seal("t-read-02", labels=digest(votes))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("start", type=int, nargs="?", default=0)
    cli.add_argument("end", type=int, nargs="?", default=0)
    args = cli.parse_args()
    if args.start:
        for i, item in enumerate(blind()[args.start - 1 : args.end], args.start):
            print(i, item["note"], "||", " | ".join(item["claims"]))
    else:
        print(len(ratings()), "labeled titles")

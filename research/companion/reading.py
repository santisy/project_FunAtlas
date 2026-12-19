"""Spot-check a fixed sample of player grades with the condition label and grade hidden."""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict

from funatlas.flash import Completion
from funatlas.studio.genres import LABELS

from .conditional import FACTS, outcome, unpack
from .meter import HERE, WORK, digest, read, save
from .protocol import require


def panel():
    packet = unpack(HERE / "players.json.gz")
    results = read(HERE / "player-results.json")
    records = {r["id"]: r for r in results["per_item"]}
    replies = {
        (e["stage"], e["id"]): Completion.model_validate(e["reply"])
        for e in packet["receipts"]
        if e["reply"]
    }
    all_rows = {}
    selected = set()
    for c in packet["inputs"]["cases"]:
        task = c["task"]
        i = task["id"]
        for arm in FACTS:
            info = records[i]["arms"][arm]
            answer = outcome(replies.get(("player-" + arm, i)))[1]
            if not answer:
                continue
            k = (i, arm)
            all_rows[k] = (
                dict(
                    condition=task["condition"],
                    expected=task["expected"],
                    source=task["source"],
                    candidate=answer,
                ),
                info,
            )
            if info["disagreement"]:
                selected.add(k)
    # Two supplied replies per group per arm plus every disagreement.
    for g in LABELS:
        for arm in FACTS:
            pool = [k for k in all_rows if k[1] == arm and records[k[0]]["genre"] == g]
            selected.update(sorted(pool, key=lambda k: digest(["spot19", k]))[:2])
    return [(k, *all_rows[k]) for k in sorted(selected, key=lambda k: digest(["order19", k]))]


def score(items):
    with (HERE / "reading.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    tally = defaultdict(Counter)
    data = []
    for i, ((key, _, info), row) in enumerate(zip(items, rows, strict=True), 1):
        require(
            row["id"] == str(i) and row["label"] in ("yes", "no", "partial"),
            "Invalid manual label.",
        )
        rated = row["label"]
        cell = "accepted" if info["match"] else "disputed" if info["disagreement"] else "rejected"
        tally[cell][rated] += 1
        data.append(dict(id=i, item=key[0], arm=key[1], automated=cell, reading=rated))
    return dict(comparisons=dict(tally), items=data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    items = panel()
    if args.score:
        out = score(items)
        save(HERE / "reading.json", out)
        print(out["comparisons"])
    else:
        save(WORK / "reading.json", [r for _, r, _ in items])
        print("Rows", len(items))


if __name__ == "__main__":
    main()

"""Evaluate the claim and field checks on the earlier 120 blinded judgments."""

import argparse
from collections import Counter

from research.label_recovery.panel import HERE, PRIVATE, tsv

from .reading import Item
from .receipts import session
from .restore import ROOT
from .run import read_lines, run, save, summary


def calibrate(cache, width, checks, workers):
    panel = PRIVATE / "panel.jsonl"
    items = [Item(r["id"], r["passage"], r["statement"]) for r in read_lines(panel)]
    votes = []
    for name in ["ratings.tsv", "reader-b.tsv"]:
        votes.append(
            {r["id"]: bool(int(r["support"]) and int(r["useful"])) for r in tsv(HERE / name)}
        )
    if len(items) != 120 or any(v.keys() != {r.key for r in items} for v in votes):
        raise ValueError("Unexpected previous panel")
    rows = run(cache, items, workers=workers, draw_width=width, check_width=checks)
    save(ROOT / "private" / f"calibration-{width}-{checks}.jsonl", rows)
    print(summary(rows))
    outcome = {}
    for name in ("proposal", "review", "challenge", "both", "accepted"):
        counts = Counter()
        for r in rows:
            passed = {
                "proposal": bool(r.get("proposal")),
                "review": r.get("review") == "ok",
                "challenge": r.get("challenge") == "ok",
                "both": r.get("review") == r.get("challenge") == "ok",
                "accepted": "entry" in r,
            }[name]
            if passed:
                counts[sum(v[r["key"]] for v in votes)] += 1
        outcome[name] = dict(counts)
    print(outcome, cache.summary())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--width", type=int, default=5)
    parser.add_argument("--checks", type=int, default=4)
    parser.add_argument("--workers", type=int, default=4)
    options = parser.parse_args()
    with session(options.live) as cache:
        calibrate(cache, options.width, options.checks, options.workers)

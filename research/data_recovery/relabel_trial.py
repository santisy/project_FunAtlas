"""Recheck preserved statements in a balanced prefix sample of sparsely covered games."""

import argparse
from collections import Counter, defaultdict
from itertools import islice

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import Ledger
from scripts.studio.field.decision_screen import screen

from .decision_pass import PRIVATE, load
from .paired import classify, pairs
from .queue import file_hash
from .reading import Item
from .receipts import canonical, digest, session
from .restore import FOLDER
from .routing import register, scheduling
from .run import save


def sample():
    cells = defaultdict(list)
    for r in islice(load("recover"), 3200):
        cells[r["genre"], r["source"]["language"]].append(r)
    chosen = []
    for (_, lang), pool in sorted(cells.items()):
        ranked = sorted(pool, key=lambda r: digest(("relabel-pilot/" + r["key"]).encode()))
        chosen.extend(ranked[: 40 if lang == "english" else 20])
    if len(chosen) != 360 or len({r["key"] for r in chosen}) != 360:
        raise ValueError("Invalid recovery draw")
    return chosen


def run(cache, workers):
    register()
    ledger = Ledger()
    chosen = sample()
    path = PRIVATE / "relabel-draw.jsonl"
    draw = []
    items = []
    for r in chosen:
        response = screen(ledger, None, "replay", r["passage"])
        action = scheduling(response)
        draw.append({"key": r["key"], "route": action, **response})
        if action not in {"hold", "defer"}:
            items.append(Item(r["key"], r["passage"], r["statement"]))
    save(path, draw)
    info = {
        "source": file_hash(PRIVATE / "recover.jsonl"),
        "draw": file_hash(path),
        "routing": dict(Counter(x["route"] for x in draw)),
        "games": len({r["app"] for r in chosen}),
        "size": len(draw),
    }
    same_or_new(FOLDER / "audits/relabel-draw.json", canonical(info) + b"\n")
    print(info)
    results = pairs(cache, items, workers)
    out = PRIVATE / "relabel-trial.jsonl"
    save(out, results)
    print(file_hash(out), Counter(classify(r) for r in results), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=12)
    args = cli.parse_args()
    with session(args.live) as cache:
        run(cache, args.workers)

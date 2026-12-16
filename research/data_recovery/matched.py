"""Process the non-priority controls too so a routing strategy can be priced on every row."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from .clauses_trial import inspect
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .reading import Item
from .receipts import session
from .routing import verified
from .run import read_lines, save

TRACE = PRIVATE / "matched-confirm.jsonl"


def run(project, workers):
    ledger = Ledger()
    baseline = PRIVATE / "clauses-new.jsonl"
    if file_hash(baseline) != "0c90f1fb8f092acfa68ec63f9c1648f26c057e27282569f8a9e02b6b2a181b54":
        raise ValueError("Changed priority comparison")
    references = {r["key"]: r for r in read_lines(baseline)}
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def control(pair):
            row, decision = pair
            route = verified(ledger, row, decision)
            if route == "hold":
                raise ValueError("Unusable decision or blocked source")
            record = inspect(ledger, client, cache, Item(row["key"], row["passage"]))
            if route == "prioritize" and references.get(record["key"]) != record:
                raise ValueError("Priority workflow changed")
            return dict(screen=decision["request"], route=route, **record)

        rows = list(
            pool.map(
                control,
                zip(load("confirm"), read_lines(PRIVATE / "decision-confirm.jsonl"), strict=True),
            )
        )
    if {r["key"] for r in rows if r["route"] == "prioritize"} != references.keys() or len(
        rows
    ) != 1080:
        raise ValueError("Wrong inputs")
    save(TRACE, rows)
    print(file_hash(TRACE), Counter(r["route"] for r in rows if "checked" in r), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 36), default=12)
    args = cli.parse_args()
    run(args.live_project, args.workers)

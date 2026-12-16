"""Finish the frozen constraint trial with explicit transport holds, using the original draw."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from time import monotonic

from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import constraint_trial as trial
from .audit_table import export
from .receipts import session
from .run import read_lines, save
from .transport import ReservedDecision, ReservedFlash, assess


def run(rows, project, workers):
    ledger = ReservedDecision(Ledger())
    start = monotonic()
    results = []
    totals = Counter()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        checked = ReservedFlash(cache)

        def one(row):
            return assess(ledger, client, checked, row)

        for result in pool.map(one, rows):
            results.append(result)
            totals[result["outcome"]] += 1
            if len(results) % 180 == 0:
                print(
                    len(results),
                    totals["supported"],
                    totals["transport"],
                    round(monotonic() - start, 1),
                    cache.summary(),
                    flush=True,
                )
    save(trial.OUTPUT, results)
    print(dict(totals))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("run", "packet", "audit"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=8)
    args = cli.parse_args()
    rows = trial.prepare()
    if args.action == "run":
        run(rows, args.live_project, args.workers)
    else:
        run(rows, None, 4)
        trial.packet(rows)
        if args.action == "audit":
            report = export(trial.NAME, rows, read_lines(trial.OUTPUT))
            print(report["qualified"], report["agreement"]["passed"])

"""Measure scheduling changes on a finite, unprocessed slice of a sealed Decision queue."""

import argparse
import json
import time
from contextlib import contextmanager
from hashlib import sha256

from scripts.studio.field import decision_ledger as ledger
from scripts.studio.field.decision_cloud import Decisions

from . import decision_pass
from .receipts import canonical


@contextmanager
def pacing(interval_ms):
    """Set only the two interval parameters for this dedicated process, before threads start."""
    if type(interval_ms) is not int or not 10 <= interval_ms <= 75:
        raise ValueError("Expected a send interval of 10 to 75 milliseconds")
    previous = ledger.INTERVAL_NS, ledger.PER_BYTE_NS
    if previous != (75_000_000, 107_000):
        raise ValueError("Unexpected baseline")
    ledger.INTERVAL_NS = interval_ms * 1_000_000
    ledger.PER_BYTE_NS = (previous[1] * interval_ms + 74) // 75
    try:
        yield
    finally:
        ledger.INTERVAL_NS, ledger.PER_BYTE_NS = previous


def settled(db, start, stop):
    """Count globally settled entries by reservation time. Ignore the boundary in flight."""
    rows = db.execute(
        "SELECT status, count(*),sum(units),sum(elapsed_ms) FROM calls "
        "WHERE ts>=? AND ts<? GROUP BY status",
        (start, stop),
    )
    totals = {s: (n, units, elapsed) for s, n, units, elapsed in rows}
    ok, tokens, ms = totals.get("ok", (0, 0, 0))
    return {
        "ok": ok,
        "input_tokens": tokens,
        "elapsed_ms": ms,
        "seconds": (stop - start) / 1e9,
        "other": {s: n for s, (n, _, _) in totals.items() if s != "ok"},
    }


def run(project, start, take, workers, interval_ms):
    from concurrent.futures import ThreadPoolExecutor
    from itertools import islice

    if not (start >= 130464 and 1 <= take <= 8192 and 1 <= workers <= 48):
        raise ValueError("Choose a bounded sample of the historical continuation")
    decision_pass.verify_policy()
    name = decision_pass.historical_queue(None)
    source = decision_pass.load(name)
    items = list(islice(source, start, start + take))
    if len(items) != take:
        raise ValueError("Incomplete slice")
    keys = [sha256(decision_pass.model.message(r["passage"])).hexdigest() for r in items]
    account = ledger.Ledger()
    with account.db() as db:
        if len(set(keys)) != take or any(
            db.execute("SELECT 1 FROM calls WHERE digest=?", (k,)).fetchone() for k in keys
        ):
            raise ValueError("The trial requires only new requests")
        if db.execute("SELECT slow_until_ns FROM pacing WHERE id=1").fetchone()[0] > time.time_ns():
            raise ValueError("Let the existing jobs finish backing off first")
        anchor = db.execute("SELECT max(id) FROM calls").fetchone()[0]
    print("starting", name, start, take, workers, interval_ms, anchor, flush=True)
    started = time.time_ns()
    with (
        pacing(interval_ms),
        Decisions(project) as client,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(item):
            return decision_pass.classify(account, client, name, item)

        completed = []
        while len(completed) < take:
            with account.db() as db:
                if db.execute(
                    "SELECT 1 FROM calls WHERE id>? AND status='http-429'", (anchor,)
                ).fetchone():
                    break
            group = items[len(completed) : len(completed) + workers * 8]
            completed.extend(pool.map(one, group))
            print("completed", len(completed), flush=True)
    ended = time.time_ns()
    if [x["request"] for x in completed] != keys[: len(completed)]:
        raise ValueError("Receipt binding mismatch")
    with account.db() as db:
        metrics = {
            "start": start,
            "take": take,
            "workers": workers,
            "interval_ms": interval_ms,
            "finished": len(completed),
            "results": sha256(canonical(completed)).hexdigest(),
            "started_ns": started,
            "ended_ns": ended,
            "global_before": settled(db, started - 180_000_000_000, started),
            "global_during": settled(db, started, ended),
        }
    print(json.dumps(metrics, sort_keys=True), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live-project", required=True)
    for k in ("start", "take", "workers", "interval-ms"):
        cli.add_argument("--" + k, required=True, type=int)
    args = cli.parse_args()
    run(args.live_project, args.start, args.take, args.workers, args.interval_ms)

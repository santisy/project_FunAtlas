"""Measure scheduling changes on a finite slice of a sealed Decision queue."""

import argparse
import json
import time
from contextlib import contextmanager
from hashlib import sha256

from scripts.studio.field import decision_ledger as ledger
from scripts.studio.field.decision_cloud import Decisions

from . import decision_pass
from .receipts import canonical


def prepare_transport(client):
    """Refresh operator credentials before the group has reserved any send slots."""
    current = client.auth.token()
    if client.auth.expires < time.monotonic() + 300:
        client.auth.token(prior=current)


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


def verify_slice(db, keys, *, allow_cached):
    """Never duplicate an in-flight request or retry an uncertain one to improve a metric."""
    if len(set(keys)) != len(keys):
        raise ValueError("Repeated request in the input")
    cached = 0
    for key in keys:
        existing = db.execute(
            "SELECT status FROM calls WHERE digest=? ORDER BY id DESC LIMIT 1", (key,)
        ).fetchone()
        if existing:
            if existing[0] != "ok" or not allow_cached:
                raise ValueError("Unexpected request overlap")
            cached += 1
    return cached


def run(
    project, start, take, workers, interval_ms, *, source="older", through=None, allow_cached=False
):
    from concurrent.futures import ThreadPoolExecutor
    from itertools import islice

    if not (start >= 0 and 1 <= take <= 40000 and 1 <= workers <= 48):
        raise ValueError("Choose a bounded sample and a supported number of workers")
    if source not in ("older", "extension") or (through is not None and source != "older"):
        raise ValueError("Unknown screening queue")
    decision_pass.verify_policy()
    name = decision_pass.historical_queue(through) if source == "older" else source
    items = list(islice(decision_pass.load(name), start, start + take))
    if len(items) != take:
        raise ValueError("Incomplete slice")
    keys = [sha256(decision_pass.model.message(r["passage"])).hexdigest() for r in items]
    account = ledger.Ledger()
    with account.db() as db:
        cached = verify_slice(db, keys, allow_cached=allow_cached)
        if db.execute("SELECT slow_until_ns FROM pacing WHERE id=1").fetchone()[0] > time.time_ns():
            raise ValueError("Let the existing jobs finish backing off first")
        anchor = db.execute("SELECT max(id) FROM calls").fetchone()[0]
    print("starting", name, start, take, workers, interval_ms, anchor, flush=True)
    with (
        pacing(interval_ms),
        Decisions(project) as client,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        prepare_transport(client)
        started = time.time_ns()

        def one(item):
            return decision_pass.classify(account, client, name, item)

        completed = []
        while len(completed) < take:
            if completed:
                prepare_transport(client)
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
            "queue": name,
            "cached_at_start": cached,
            "prewarmed": True,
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
    cli.add_argument("--source", choices=("extension", "older"), default="older")
    cli.add_argument("--through", type=int)
    cli.add_argument(
        "--allow-cached", action="store_true", help="Reuse validated survey and prior results"
    )
    for k in ("start", "take", "workers", "interval-ms"):
        cli.add_argument("--" + k, required=True, type=int)
    args = cli.parse_args()
    run(
        args.live_project,
        args.start,
        args.take,
        args.workers,
        args.interval_ms,
        source=args.source,
        through=args.through,
        allow_cached=args.allow_cached,
    )

"""Run or replay bounded portions of the extraction queue. This command never serves data."""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from itertools import batched
from pathlib import Path
from time import monotonic

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import BudgetStop, Ledger

from . import constraint_trial as trial
from . import expansion, transport
from .queue import file_hash
from .receipts import canonical, session
from .run import read_lines, save


def method():
    sealed = json.loads(trial.SEAL.read_bytes())
    if sealed["method"] != trial.policy():
        raise ValueError("Extraction method drift")
    return dict(
        policy=file_hash(trial.SEAL),
        execution=file_hash(Path(__file__)),
        failures=file_hash(Path(transport.__file__)),
    )


def blocks(rows, start=0, take=None):
    n = (len(rows) + expansion.WIDTH - 1) // expansion.WIDTH
    if start < 0 or start >= n or (take is not None and (take < 1 or take > n - start)):
        raise ValueError("Invalid extraction block range")
    stop = (start + take if take else n) * expansion.WIDTH
    return enumerate(batched(rows[start * expansion.WIDTH : stop], expansion.WIDTH), start)


def output(folder, number, first):
    return folder / (("first" if first else "result") + f"-{number:05d}.jsonl")


def check_file(path):
    if (
        path.is_symlink()
        or path.resolve() != path.absolute()
        or (
            path.exists()
            and (
                not path.is_file()
                or path.stat().st_mode & 0o077
                or path.stat().st_uid != os.getuid()
            )
        )
    ):
        raise ValueError("Insecure processing file")


def validate(ref, result, first):
    if (result["key"], result["screen"]) != (ref["item"], ref["request"]):
        raise ValueError("Result belongs to a different source")
    accepted = "checked" in result
    if accepted != (result["outcome"] == "supported") or ("hold" in result) != (
        result["outcome"] == "transport"
    ):
        raise ValueError("Conflicting disposition")
    if not first and result["outcome"] == "review":
        raise ValueError("Missing independent check")
    if accepted and (
        first
        or "final_request" not in result
        or result["proposal"] != result["checked"]
        or result["reread"]["decision"] != "ok"
        or not result["independent"]["scores"]
    ):
        raise ValueError("Missing affirmative reviews")


def require_prefix(early, late):
    if early["outcome"] != "review":
        if early != late:
            raise ValueError("Changed early refusal")
    elif any(late.get(k) != v for k, v in early.items() if k != "outcome"):
        raise ValueError("Changed draft or first review")


def store(folder, block, refs, results, *, first, live):
    path = output(folder, block, first)
    check_file(path)
    for ref, result in zip(refs, results, strict=True):
        validate(ref, result, first)
    earlier = output(folder, block, True)
    if not first and earlier.exists():
        check_file(earlier)
        for draft, result in zip(read_lines(earlier), results, strict=True):
            require_prefix(draft, result)
    if not live and not path.is_file():
        raise ValueError("Missing offline extraction")
    save(path, results)
    return file_hash(path)


def run(wave, kind, *, workers=6, first=False, live=False, project=None, start=0, take=None):
    if (project and (not live or first)) or (live and not first and not project):
        raise ValueError("The full live method requires both providers")
    if not 1 <= workers <= 48:
        raise ValueError("Invalid concurrency")
    groups, plan = expansion.prepare(wave)
    folder = expansion.folder(wave, kind)
    selected = blocks(groups[kind], start, take)
    config = canonical(dict(**method(), batch=plan["groups"][kind]["sha256"])) + b"\n"
    seal = folder / "method.json"
    check_file(seal)
    if live:
        same_or_new(seal, config)
    if seal.read_bytes() != config:
        raise ValueError("Changed worker version")
    begin = monotonic()
    ledger = Ledger()
    safe = transport.ReservedDecision(ledger)
    totals = Counter()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(live) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        flash = transport.ReservedFlash(cache)

        def one(row):
            return transport.assess(safe, client, flash, row, first_only=first)

        for number, batch in selected:
            if live:
                with ledger.db() as account:
                    if account.execute("SELECT stopped FROM account WHERE id=1").fetchone()[0] != 0:
                        raise BudgetStop("Global data job stopped")
            results = list(pool.map(one, batch))
            signature = store(folder, number, batch, results, first=first, live=live)
            totals.update(r["outcome"] for r in results)
            print(
                wave,
                kind,
                number,
                len(batch),
                totals.total(),
                dict(passed=totals["supported"], review=totals["review"], held=totals["transport"]),
                round(monotonic() - begin, 1),
                signature,
                flush=True,
            )
    print(dict(totals), cache.summary(), ledger.summary(), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=expansion.SEGMENTS)
    cli.add_argument("kind", choices=expansion.KINDS)
    cli.add_argument("--workers", type=int, default=6)
    cli.add_argument("--start", type=int, default=0, help="Zero-based block number")
    cli.add_argument("--take", type=int, help="Number of whole blocks")
    cli.add_argument("--first", action="store_true", help="Stop after writing and the first check")
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--project", help="Required for the live independent review")
    run(**vars(cli.parse_args()))

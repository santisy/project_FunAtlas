"""Populate the existing Flash cache for first-person readings that cannot become controls."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import batched

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import BudgetStop, Ledger

from . import (
    expansion,
    inventory,
    personal_audit,
    personal_reader,
    personal_trial,
    single_screen,
    transport,
    verified_account,
)
from .receipts import canonical, digest, session


def stable(rows, excluded):
    """A selected control can leave that role as the pool grows, never the reverse.

    A retained passage is safe to precompute only if a priority document exists
    for the game or a better retained document would be its coverage control.
    Preserve one witness per game to replay before any reading.
    """
    groups, _ = expansion.classify(rows, excluded)
    witnesses = {game: group[0] for game, group in groups["priority"].items()}
    for game, group in groups["control"].items():
        for row in group:
            if row["route"] == "retain":
                check(game not in witnesses, "Unexpected secondary coverage control")
                witnesses[game] = row
    retained = []
    for row in rows:
        if (
            row["pool"] == "recover"
            or row["cohort"] != "candidate"
            or row["route"] != "retain"
            or row["document"] in excluded
        ):
            continue
        witness = witnesses[row["app"]]
        if witness["document"] != row["document"]:
            retained.append(row)
    return retained, witnesses


def identify(selected):
    return digest(
        b"".join(canonical([tag, expansion.identity(ref)]) + b"\n" for tag, ref in selected)
    )


def replay_depth():
    """Check exact assignment and prove subset membership against an already closed wave."""
    wave = "depth"
    masked = personal_trial.diagnostic()
    excluded = expansion.exclusions()
    complete = list(expansion.verified_range(wave))
    original, _ = personal_trial.select(
        personal_trial.player_action.partition(wave)["retained"], masked
    )
    kept, _ = stable(complete, excluded)
    replayed, _ = personal_trial.select(kept, masked)
    check(identify(original) == identify(replayed), "Changed final first-person population")
    valid = {(tag, r["document"]) for tag, r in original}
    done = set()
    for block in batched(complete, 3500):
        retained, _ = stable(block, excluded)
        selected, _ = personal_trial.select(retained, masked)
        for tag, row in selected:
            key = (tag, row["document"])
            check(key in valid and key not in done, "Unsafe or duplicate partial assignment")
            done.add(key)
    check(len(done) > 0, "Empty partial replay")
    print(wave, len(done), len(original), identify(original))


def prefetch(wave, start, end, workers, *, live):
    check(wave in ("tail", "earlier") and 1 <= workers <= 40, "Invalid first-person prefetch")
    check(personal_audit.public("coverage")["full"] >= 12, "Unqualified first-person method")
    pool = "older" if wave == "earlier" else "extension"
    # Reuse the production checks for queue bytes, routing, ordinal bounds and source seals.
    _, boundary = single_screen.frame(wave, pool, start, end)
    with inventory.inventory(older=wave == "earlier") as db:
        rows = db.execute(
            "SELECT * FROM inputs WHERE pool=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",
            (pool, start, end),
        ).fetchall()
    check(
        len(rows) == end - start + 1 and all(r["route"] and r["response"] for r in rows),
        "Unfinished source interval",
    )
    retained, witnesses = stable(rows, expansion.exclusions())
    selected, _ = personal_trial.select(retained, personal_trial.diagnostic())
    print(wave, start, end, len(selected), identify(selected), boundary["inventory"], flush=True)
    account = Ledger()
    for app in {r["app"] for _, r in selected}:
        verified_account.read_screened(account, witnesses[app])
    # No partial proposal file, disposition, grade or release. The full ordered wave must
    # still run through personal_trial with its own manifest and complete cost replay.
    checked = 0
    with session(live) as cache, ThreadPoolExecutor(max_workers=workers) as executor:
        source = transport.ReservedFlash(cache)

        def process(task):
            _, row = task
            item = verified_account.read_screened(account, row)
            result = personal_reader.read(source, item)
            check(result["key"] == item.key, "Changed source during prefetch")

        for block in batched(selected, 512):
            with account.db() as db:
                if live and db.execute("SELECT stopped FROM account WHERE id=1").fetchone()[0]:
                    raise BudgetStop("Decision budget reached")
            list(executor.map(process, block))
            checked += len(block)
            print(wave, checked, len(selected), flush=True)
    check(checked == len(selected), "Incomplete prefetch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wave", choices=("depth", "tail", "earlier"))
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.wave == "depth":
        if args.live or args.start is not None or args.end is not None:
            parser.error("The depth comparison is offline and uses the entire population")
        replay_depth()
    elif args.start is None or args.end is None:
        parser.error("Supply both bounds of a completely screened interval")
    else:
        prefetch(**vars(args))

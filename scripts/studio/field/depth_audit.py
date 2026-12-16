"""Reconstruct the second historical update, publish inactive files or verify a rollback."""

import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio.updates import apply, approve, digest, load

from .audit import require
from .backfill import GENRES, save, verified
from .backfill_audit import amounts, coverage, ledger, reviewed_update, verify_search
from .backfill_audit import audit as first_round
from .depth_round import DEST, LIMIT, confirm
from .replay import read


def report(parent, child, plan, charges, proposals):
    available = Counter(app for app, _ in proposals.values())
    games = []
    for key, packet in plan["packets"].items():
        app = int(key)
        before, old_topics = coverage(parent, app)
        after, topics = coverage(child, app)
        require(
            before <= after and old_topics <= topics and len(after - before) <= available[app],
            "A historical supplement must preserve all parent documents and topics",
        )
        games.append(
            dict(
                app=app,
                genre=parent.genres[app],
                passages=len(packet),
                before=len(before),
                topics=len(old_topics),
                proposed=available[app],
                reviews=len(after - before),
                new_topics=len(topics - old_topics),
                qualifies=len(after) >= 10 and len(topics) >= 3,
            )
        )

    def aggregate(rows):
        return dict(
            games=len(rows),
            **{
                k: sum(r[k] for r in rows)
                for k in ("passages", "proposed", "reviews", "new_topics", "qualifies")
            },
            **amounts([r["app"] for r in rows], charges),
        )

    return dict(
        all=aggregate(games),
        by_group={g: aggregate([r for r in games if r["genre"] == g]) for g in GENRES},
        cases=games,
    )


def audit(private=None, *, original=None):
    base, first, _ = original or first_round()
    parent = apply(base, first)
    plan = confirm(base.pack, parent.pack, verified(base.pack))
    charges, decisions = ledger(parent.pack, plan, directory=DEST)
    delta, child, _, checks = reviewed_update(parent, decisions, DEST, private)
    stats = report(parent.pack, child.pack, plan, charges, decisions)
    require(
        stats["all"]["estimated_cny"] <= LIMIT
        and stats["all"]["reviews"] == len(delta.observations)
        and stats["all"]["proposed"] == len(decisions)
        and stats["all"]["games"] == sum(s["games"] for s in stats["by_group"].values()),
        "Incomplete or over-budget review pass",
    )
    summary = dict(base=base.base, **checks, **stats)
    if private:
        save(DEST / "summary.json", summary)
    require(read(DEST / "summary.json") == summary, "Changed second supplement")
    return base, first, delta, summary


def publish(base, first, second, folder, expected):
    """Both updates stay inactive. Never install either index here."""
    require(
        expected == digest(second) and second.parent == digest(first),
        "Unexpected approval checksum",
    )
    parent = apply(base, first)
    apply(parent, second)
    original = folder / (second.parent + ".json")
    if not original.exists():
        approve(base, first, folder, expected=second.parent)
    # Reopen the on-disk parent before considering the child, including for a resumed approval.
    installed = load(base.pack, original)
    require(installed.pack.revision == parent.pack.revision, "Changed first supplement")
    return approve(installed, second, folder, expected=expected)


def activate(base, first, second, summary):
    from ..v4_activation import exercise

    with TemporaryDirectory() as folder:
        path = publish(base, first, second, Path(folder), summary["update"])
        state = load(base.pack, path)
        queries = {r.note.key: r.note.statement for d in (first, second) for r in d.observations}
        require(
            not state.high_water
            and state.pack.plan.cutoff == base.original_cutoff
            and state.pack.revision == summary["update"]
            and state.pack.apps.keys() - base.pack.apps.keys() == queries.keys(),
            "Unexpected clock or key change after loading the two-step history",
        )
        result = exercise(base.pack, state.pack, queries)
    require(result["ranks"].keys() == queries.keys(), "Missing added passage in the index")
    return dict(
        dataset=summary["update"],
        lookups=len(queries),
        new_vectors=result["new_vectors"],
        parent_restored=result["parent_restored"],
        worst_rank={
            mode: max(r[mode] for r in result["ranks"].values()) for mode in ("lexical", "vector")
        },
    )


def check_activation(record, first, second=None):
    count = len(first.observations)
    if second is not None:
        count += len(second.observations)
    verify_search(record, digest(second if second is not None else first), count)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--score", type=Path, help="Resolve the sealed review against private proposals"
    )
    mode.add_argument("--database", action="store_true", help="Test both additions in one rollback")
    mode.add_argument("--approve", type=Path, help="Private archive for the approved update chain")
    cli.add_argument("--expected", help="Reviewed SHA-256 of the second historical update")
    args = cli.parse_args()
    if bool(args.expected) != bool(args.approve):
        cli.error("--approve and --expected go together")
    base, first, second, summary = audit(args.score)
    if args.approve:
        print(publish(base, first, second, args.approve, args.expected))
    elif args.database:
        result = activate(base, first, second, summary)
        check_activation(result, first, second)
        print(json.dumps(result, indent=2))
    else:
        if not args.score:
            check_activation(read(DEST / "activation.json"), first, second)
        print(summary["update"])
        print(json.dumps(summary["all"], indent=2))


if __name__ == "__main__":
    main()

"""Run all six measured streams through the actual in-process series handler."""

from __future__ import annotations

import argparse
from itertools import batched

from ..common import check, digest, read, save
from ..lab.session import SetBrief
from ..probes.stress import BRIEF, GOAL, sample
from .series import Request, SeriesSession
from .stream import BLOCK, CHECKPOINTS, PRIORITIES, SEEDS, TARGET, corpus, order, solve

RECEIPT = TARGET.with_name("series-check.json")


def slots(p):
    return ["slot" + label for label in p]


def labels(p):
    return tuple(v.removeprefix("slot") for v in p)


def question(session, scope, previous, first, priority, play):
    walk = first
    seen = []
    found = None
    for i in range(1 + CHECKPOINTS[-1]):
        run = dict(sample(walk), path=slots(walk.path), menus=[slots(m) for m in walk.menus])
        run["artifact"] = digest([scope["build_sha256"], run])
        start = dict(priority=priority, extra_runs=CHECKPOINTS[-1]) if i == 0 else None
        req = Request(
            revision=session.version,
            scope=scope,
            action="observe",
            run=run,
            previous=previous,
            start=start,
        )
        reply = session.follow(req)
        current = reply.report
        check(
            reply.state == "active"
            and current.extra_used == i
            and current.remaining == CHECKPOINTS[-1] - i,
            "Question became unavailable",
        )
        previous = reply.head
        if current.fewest and found is None:
            found = i
        step = current.next_run
        if not step:
            break
        check(i < CHECKPOINTS[-1], "Extra reset")
        walk = play(labels(step.prefix), labels(step.try_suffix), None)
        seen.append(walk.path)
    if first.won:
        check(not i and current.status == "already_won", "Ignored success")
        return reply, None, []
    best = getattr(current, priority)
    proof = current.status == "confirmed"
    check(proof == bool(best and best.proven), "Conflicting status")
    outcome = [i, found, proof, "".join(labels(best.path)) if best else None]
    return reply, outcome, seen


def reconcile_block(paths, leaves, play, priority, scope, source):
    s = SeriesSession(None)
    s.set_brief(SetBrief(brief=BRIEF))
    head = None
    receipts = []
    rows = []
    seen = set()
    for p in paths:
        first = leaves[p]
        reply, final, extra = question(s, scope, head, first, priority, play)
        head = reply.head
        if first.won:
            continue
        cold = solve(first, priority, play, ())
        isolated = [r.path for r in cold.tries]
        rows.append(["".join(p), p not in seen, reply.reused_at_start, cold.line(), final])
        receipts.append([p, [isolated, extra]])
        seen.update(isolated + extra)
    check(
        source == dict(rows=rows, unique=reply.distinct, tried=digest(receipts)),
        "MCP and policy diverged",
    )
    check(
        reply.supplied == len(paths) and reply.additional == sum(r[-1][0] for r in rows),
        "Uncharged reset",
    )
    return reply


def run():
    d = read(TARGET)
    games = dict(corpus())
    checks = {}
    for seed in SEEDS:
        for priority in PRIORITIES:
            name = f"{seed}-{priority}"
            groups = d["series"][name]["games"]
            heads = []
            runs = 0
            count = 0
            for key, (leaves, _, _, play, source) in games.items():
                scope = dict(
                    build_sha256=source,
                    reset="start",
                    reset_sha256=digest([source, "start"]),
                    goal=GOAL,
                )
                ordered = batched(order(leaves, seed), BLOCK)
                for paths, expected in zip(ordered, groups[key]["blocks"], strict=True):
                    out = reconcile_block(paths, leaves, play, priority, scope, expected)
                    heads.append(out.head)
                    count += out.supplied
                    runs += out.additional
            checks[name] = dict(
                blocks=len(heads), incoming=count, additional=runs, heads=digest(heads)
            )
            print(name, "matched", count, runs, flush=True)
    return dict(study=digest(d), streams=checks)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    results = run()
    if args.record:
        save(RECEIPT, results)
    check(read(RECEIPT) == results, "Receipt drift")

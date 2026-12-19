"""Exercise bounded and complete replay requests on uneven, generated game trees."""

from __future__ import annotations

import argparse
from collections import Counter
from random import Random

from ..common import check, digest, read, save
from ..lab.session import SetBrief
from ..timing.oracle import Turn
from ..timing.study import NAMES, table
from .assay import BASE, cases, measures
from .oracle import inspect
from .profile import Experiment, ProbeSession

TARGET = BASE / "probe-stress.json"
SEED = 1712202603
BRIEF = dict(
    project="fresh",
    build="sample",
    question="Which button can preserve a winning path?",
    rules=[dict(name="success", text="Finish the task.")],
)
GOAL = dict(field="won", op="eq", value=True)


def generate(rng, i):
    # Split random leaves. Menu sizes and labels may differ after the same number of turns.
    available = [()]
    nodes = {}
    depth = rng.randint(1, 9)
    for _ in range(rng.randint(1, 24)):
        possible = [p for p in available if len(p) < depth]
        if not possible:
            break
        p = rng.choice(possible)
        available.remove(p)
        choices = tuple(rng.sample(list("abcdefg"), rng.randint(1, 4)))
        nodes[p] = Turn(0, choices, None)
        available.extend((*p, a) for a in choices)
    chance = rng.choice([0.05, 0.15, 0.3, 0.5, 0.8])
    for p in available:
        outcome = i % 17 == 0 or (i % 17 != 1 and rng.random() < chance)
        nodes[p] = Turn(0, (), outcome)
    return nodes


def new_session():
    session = ProbeSession(None)
    session.set_brief(SetBrief(brief=BRIEF))
    return session


def sample(walk):
    return dict(
        path=list(walk.path),
        menus=[list(m) for m in walk.menus],
        reset="start",
        terminal={"won": walk.won},
        ended=True,
        deterministic=True,
        control="player",
        complete_menus=True,
    )


def start(session, walk, priority, limit):
    return dict(
        revision=session.version,
        case="h",
        priority=priority,
        setup=dict(reset="start", goal=GOAL, origin="hypothetical", extra_runs=limit),
        run=sample(walk),
    )


def episode(first, priority, limit, leaves, play, totals, receipts):
    s = new_session()
    args = start(s, first, priority, limit)
    visited = {}
    walk = first
    for n in range(limit + 1):
        result = s.probe(Experiment.model_validate(args)).model_dump()
        check(result["extra_used"] == n and n + result["remaining"] == limit, "Budget mismatch")
        check(walk.path not in visited, "Repeat experiment")
        visited[walk.path] = walk
        inspect(first.path, visited, result, leaves)
        receipts.append(result["receipt"])
        totals["reports"] += 1
        for name in ("fewest", "latest"):
            if result[name] and result[name]["proven"]:
                totals[name] += 1
        plan = result["next_run"]
        if not plan:
            totals[result["status"]] += 1
            check(n <= limit, "Spent after limit")
            return
        walk = play(tuple(plan["prefix"]), tuple(plan["try_suffix"]), None)
        args = dict(
            revision=s.version,
            case="h",
            priority=priority,
            previous=result["receipt"],
            run=sample(walk),
        )
    raise AssertionError("Did not stop")


def wins():
    total = 0
    for name in NAMES:
        leaves, _ = cases(table(name)[0])
        s = new_session()
        for path, walk in leaves.items():
            if not walk.won:
                continue
            # Use a fresh brief for each independently supplied winning start.
            if total:
                s.set_brief(SetBrief(brief=BRIEF, previous=s.version))
            args = start(s, walk, "latest", 8)

            def labels(x):
                return ["slot" + v for v in x]

            args["run"].update(path=labels(path), menus=[labels(m) for m in walk.menus])
            response = s.probe(Experiment.model_validate(args))
            check(
                response.status == "already_won" and not response.next_run,
                "Changed original victory",
            )
            total += 1
    return total


def run(trials=1024):
    rng = Random(SEED)
    counts = Counter()
    trace = []
    for i in range(trials):
        nodes = generate(rng, i)
        leaves, play = cases(nodes)
        paths = [p for p, v in leaves.items() if not v.won]
        first = leaves[rng.choice(paths or list(leaves))]
        counts["unequal_lengths"] += int(len({len(p) for p in leaves}) > 1)
        if paths:
            wins = [measures(first.path, p) for p, w in leaves.items() if w.won]
            counts["tied_optimum"] += int(
                bool(wins) and sum(e == min(v for _, v in wins) for _, e in wins) > 1
            )
        for priority in ("fewest", "latest"):
            episode(first, priority, len(leaves) - 1, leaves, play, counts, trace)
        episode(
            first, rng.choice(["fewest", "latest"]), rng.randint(0, 3), leaves, play, counts, trace
        )
        s = new_session()
        missing = start(s, first, "fewest", 1)
        missing["run"]["terminal"] = {}
        out = s.probe(Experiment.model_validate(missing))
        check(out.status == "incomplete" and not out.bound, "Guessed absent goal")
        counts["held"] += 1
    return dict(trials=trials, seed=SEED, checks=dict(counts), trace=digest(trace))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    options = cli.parse_args()
    report = run()
    report["recorded_wins"] = wins()
    if options.record:
        save(TARGET, report)
    check(read(TARGET) == report, "Generated verification changed")
    print(report)

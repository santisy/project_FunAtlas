"""Stress timing, incomplete signals, variable-length branches and one to eight subgoals."""

from __future__ import annotations

import argparse
from collections import Counter
from random import Random

from ..common import check, digest, read, save
from ..lab.linked_acceptance import amount
from ..lab.paths import Paths
from ..lab.session import SetBrief
from ..outcomes.compare import OutcomeSession
from ..questions.study import BASE
from .diagnose import Attempt, diagnose, forecast
from .inputs import keys, setup
from .oracle import Turn, direct
from .verify import check_route, compare_forecast, verify_limits

SEED = 2026121702
TARGET = BASE / "timing-stress.json"


def generated(rng, i):
    tests = [
        dict(name=f"x{k}", test=dict(field=f"x{k}", op="eq", value=True)) for k in range(i % 8 + 1)
    ]
    table = {}
    states = {}

    def walk(path):
        score = rng.randint(-8, 8)
        if len(path) == 4 or (path and rng.randrange(10) < 5):
            flags = {t["name"]: rng.choice([True, True, False]) for t in tests}
            if i % 13 <= 1:
                flags = {k: i % 13 == 0 for k in flags}
            table[path] = Turn(score, (), all(flags.values()))
            states[tuple(keys(path))] = flags
            return
        moves = tuple(str(n + 1) for n in range(rng.randint(1, 4)))
        table[path] = Turn(score, moves, None)
        for action in moves:
            walk((*path, action))

    walk(())
    return tests, table, states


def play(rng, i, counts):
    tests, table, states = generated(rng, i)
    session = OutcomeSession(None)
    version = session.set_brief(SetBrief(brief=setup("neighbors"))).revision
    prefer = rng.choice(["smaller", "larger"])
    horizon = rng.randint(1, 6)

    def position(p, r):
        state = dict(signal=amount(r.score, "credits"))
        if r.won is not None:
            state.update(states[tuple(keys(p))], won=r.won)
        return dict(path=keys(p), actions=keys(r.actions), state=state)

    positions = [position(p, r) for p, r in table.items()]
    rng.shuffle(positions)
    for r in positions:
        rng.shuffle(r["actions"])

    def anchor():
        tree = Paths(
            revision=version,
            origin="hypothetical",
            goal=dict(field="won", op="eq", value=True),
            signal=dict(field="signal", unit="credits", prefer=prefer),
            positions=positions,
        )
        return session.remember(tree).receipt

    first = anchor()
    raw = dict(revision=version, tree=first, horizon=horizon, control="player", requirements=tests)
    points, results = direct(table, horizon, prefer=prefer)
    sample = session.samples[first]
    index = session.trees[first]
    seals = []
    for p, row in points.items():
        prediction = forecast(sample, index, tuple(keys(p)), horizon)
        compare_forecast(prediction, row)
        counts["forecasts"] += 1
    for p, row in results.items():
        attempt = Attempt(path=keys(p), **raw)
        answer = diagnose(session, attempt)
        check_route(answer, row, table)
        counts[answer.status] += 1
        if answer.status == "last_chance":
            compare_forecast(answer.progress, points[row["prefix"]])
        if not row["success"]:
            prefix = tuple(answer.failed_prefix)
            view = {path: r for path, r in states.items() if path[: len(prefix)] == prefix}
            minimal = verify_limits(answer.requirements, view)
            counts["parts"] += 1
            counts["conflicts"] += len(minimal)
            check(answer.requirements.checked_endings == len(states), "Partial goal equivalence")
        seals.append(answer.receipt)
    # Every damaged tree has an unknown part of the game, even when another branch won.
    victim = rng.choice([o for o in positions if not o["actions"]])
    if i % 3 == 0:
        positions.remove(victim)
    elif i % 3 == 1:
        victim["actions"] = None
    else:
        del victim["state"]["won"]
    held = diagnose(session, Attempt(**{**raw, "tree": anchor(), "path": victim["path"]}))
    check(
        held.status == "incomplete"
        and held.next_check == victim["path"]
        and held.move is held.requirements is held.progress is None,
        "Improper diagnosis",
    )
    counts["damaged"] += 1
    seals.append(held.receipt)
    return seals


def run(n=768):
    rng = Random(SEED)
    checks = Counter()
    trace = [play(rng, i, checks) for i in range(n)]
    return dict(seed=SEED, trials=n, checks=dict(checks), trace=digest(trace))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    results = run()
    if opts.record:
        save(TARGET, results)
    check(read(TARGET) == results, "Changed timing stress")
    print(results)

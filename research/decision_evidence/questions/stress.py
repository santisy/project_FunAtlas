"""Compare every synthetic tree with an independent bit-mask calculation and damage one fact."""

from __future__ import annotations

import argparse
from collections import Counter
from random import Random

from ..common import check, digest, read, save
from ..lab.paths import Paths, analyze
from .core import Situation, decision, evidence, strategy
from .observe import Index, Question
from .oracle import STOP, oracle
from .study import BASE

REVISION = "a" * 64
SEED = 20261217


def create(random, n, width, fields):
    menu = tuple(f"act{i}" for i in range(width))
    rows = [
        Situation(
            (f"x{i}",),
            menu,
            frozenset(a for a in menu if random.randrange(3) == 0),
            {f: f"t{random.randrange(3)}" for f in fields},
        )
        for i in range(n)
    ]
    points = [dict(path=[], actions=[r.path[0] for r in rows])]
    for row in rows:
        points.append(dict(path=list(row.path), actions=list(menu), state=row.values))
        for action in menu:
            points.append(
                dict(path=[*row.path, action], actions=[], state=dict(success=action in row.wins))
            )
    random.shuffle(points)
    return rows, dict(
        revision=REVISION,
        origin="hypothetical",
        goal=dict(field="success", op="eq", value=True),
        positions=points,
    )


def prepare(data):
    tree = Paths.model_validate(data)
    return Index.build(tree, analyze(tree, REVISION))


def stress(n=512):
    rng = Random(SEED)
    counts = Counter()
    seals = []
    for trial in range(n):
        fields = tuple(f"flag{i}" for i in range(trial % 7))
        rows, data = create(rng, rng.randrange(1, 13), rng.randrange(1, 6), fields)
        menu = rows[0].menu
        correct, expected = oracle([r.values for r in rows], [r.wins for r in rows], fields)
        policy = strategy(list(reversed(rows)), tuple(reversed(fields)))
        check(policy.score == correct, "Suboptimal questions")
        check(decision(evidence(rows)).shared == decision(rows).shared, "Example changes answer")
        index = prepare(data)
        ask = dict(
            revision=REVISION,
            tree=index.report.receipt,
            menu=list(reversed(menu)),
            askable=list(fields),
        )
        targets = {}
        for i, r in enumerate(rows):
            remaining = list(reversed(fields))
            known = {}
            called = []
            while True:
                request = Question.model_validate(dict(ask, known=known, askable=remaining))
                key = digest(request.model_dump())
                if key not in targets:
                    targets[key] = index.ask(request)
                result = targets[key]
                counts["calls"] += 1
                if result.ask is None:
                    break
                check(result.status == "ask" and not result.common_moves, "Early advice")
                remaining.remove(result.ask)
                known[result.ask] = r.values[result.ask]
                called.append(result.ask)
            answer = (STOP,) if result.status == "closed" else tuple(result.common_moves)
            check((tuple(called), answer) == expected[i], "Different oracle response")
            check(result.status in ("preserve", "closed", "unresolved"), "Invalid stop")
            counts[result.status] += 1
        counts["distinct"] += len(targets)
        seals.append([result.receipt for result in targets.values()])
        chosen = rng.choice([x for x in data["positions"] if not x["actions"]])
        if trial % 3 == 0:
            chosen.pop("state")
        elif trial % 3 == 1:
            chosen.pop("actions")
        else:
            data["positions"].remove(chosen)
        damaged = prepare(data)
        stopped = damaged.ask(Question.model_validate(dict(ask, tree=damaged.report.receipt)))
        check(
            stopped.status == "incomplete"
            and stopped.next_check == chosen["path"]
            and not stopped.common_moves
            and not stopped.examples,
            "Damaged tree suggested a move",
        )
        counts["damaged"] += 1
    return dict(seed=SEED, trials=n, checks=dict(counts), trace=digest(seals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = stress()
    target = BASE / "question-stress.json"
    if args.record:
        save(target, result)
    check(read(target) == result, "Stress trace changed")
    print(result)

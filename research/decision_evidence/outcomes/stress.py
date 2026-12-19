"""Differential test across signed measures, nested choices, duplicates and partial trees."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from random import Random

from ..common import check, digest, read, save
from ..lab.paths import Paths, analyze
from ..questions.study import BASE
from .compare import Comparison, Snapshot
from .oracle import Ending, verify

VERSION = "f" * 64
SEED = 17122026
GOAL = dict(field="ready", op="eq", value=True)
UNITS = dict(yielded="baskets", elapsed="days")
FILE = BASE / "outcome-stress.json"


def sample(rng, i):
    lines = defaultdict(list)
    positions = []
    focus = ["start"] if i % 2 else []
    if focus:
        positions.extend(
            [
                dict(path=[], actions=["start", "leave"]),
                dict(path=["leave"], actions=[], state=dict(ready=False)),
            ]
        )
    menu = [f"choice{j}" for j in range(1 + rng.randrange(1 if i % 23 == 0 else 7))]

    def walk(path, actions):
        positions.append(dict(path=path, actions=actions))
        for a in actions:
            child = [*path, a]
            if len(child) - len(focus) < 3 and rng.randrange(5) < 3:
                walk(child, [f"move{j}" for j in range(rng.randint(1, 4))])
                continue
            won = i % 9 == 0 or (i % 9 != 1 and rng.randrange(4) > 0)
            bound = (0, 1, 4, 99, 2**53 - 1)[i % 5]
            vals = {name: rng.randint(-bound, bound) for name in UNITS}
            lines[child[len(focus)]].append(Ending(tuple(child), won, vals))
            state = {k: dict(value=v, unit=UNITS[k]) for k, v in vals.items()}
            positions.append(dict(path=child, actions=[], state=dict(**state, ready=won)))

    walk(focus, menu.copy())
    rng.shuffle(positions)
    spec = []
    for k, u in UNITS.items():
        field = dict(field=k, unit=u, prefer=rng.choice(["larger", "smaller"]))
        if rng.randrange(2):
            field["target"] = dict(value=rng.randint(-3, 3), unit=u)
        spec.append(field)
    rng.shuffle(spec)
    if i % 4 == 0:
        spec.pop()
    return lines, menu, positions, focus, spec


def prepare(positions):
    tree = Paths(revision=VERSION, origin="hypothetical", goal=GOAL, positions=positions)
    return Snapshot.capture(analyze(tree, VERSION), tree)


def run(trials=1024):
    rng = Random(SEED)
    counts = Counter()
    seals = []
    for i in range(trials):
        lines, menu, positions, focus, metrics = sample(rng, i)
        anchor = prepare(positions)
        q = dict(
            revision=VERSION,
            tree=anchor.report.receipt,
            focus=focus,
            control="player",
            objectives=metrics,
        )
        for pos in positions:
            rng.shuffle(pos["actions"])
        rng.shuffle(positions)
        permuted = prepare(positions)
        check(permuted.report == anchor.report, "Menu order influenced anchor")
        for scope in ("goal", "all"):
            request = Comparison(include=scope, **q)
            report = anchor.compare(request)
            counts["witness_fields"] += verify(
                report.model_dump(), request.model_dump(), menu, lines
            )
            counts["removals"] += len(menu)
            counts[report.status] += 1
            check(permuted.compare(request) == report, "Reordering changed consequences")
            counts["permuted"] += 1
            seals.append(report.receipt)
        item = rng.choice(
            [r for r in positions if not r["actions"] and r["path"][: len(focus)] == focus]
        )
        field = metrics[0]["field"]
        mode = i % 6
        if mode == 0:
            positions.remove(item)
        elif mode == 1:
            item.pop("actions")
        elif mode == 2:
            item["state"].pop("ready")
        elif mode == 3:
            item["state"].pop(field)
        elif mode == 4:
            item["state"][field] = True
        else:
            item["state"][field]["unit"] = "other"
        damaged = prepare(positions)
        stopped = damaged.compare(Comparison(include="all", **dict(q, tree=damaged.report.receipt)))
        check(
            stopped.status == "incomplete"
            and stopped.next_check == item["path"]
            and stopped.missing
            and not stopped.options
            and not stopped.exclusive
            and not stopped.cover_all
            and stopped.efficient is stopped.distinct is None,
            "Damaged scenario was answered",
        )
        seals.append(stopped.receipt)
        counts["damaged"] += 1
    return dict(seed=SEED, trials=trials, checks=dict(counts), trace=digest(seals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = run()
    if args.record:
        save(FILE, result)
    check(result == read(FILE), "Changed outcome stress test")
    print(result)

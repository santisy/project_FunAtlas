"""Compare minimal proof size with exhaustive subsets of small nonuniform game trees."""

from __future__ import annotations

import argparse
import json
from itertools import combinations
from random import Random

from ..secondary import digest, require
from .reduce import basis
from .study import OUTPUT, disprove_after_deletion
from .verify import Invalid, Record, difference, establish, step

TARGET = OUTPUT.with_name("proof-stress.json")
SEED = 1712202604


def generate(rng):
    leaves = {(): ()}
    size = rng.randint(3, 9)
    while len(leaves) < size:
        choice = rng.choice(sorted(leaves))
        history = leaves.pop(choice)
        n = rng.randint(2, min(4, size - len(leaves)))
        controls = tuple(rng.sample("abcde", n))
        for label in controls:
            leaves[(*choice, label)] = (*history, controls)
    winners = set(rng.sample(sorted(leaves), rng.randint(1, len(leaves) - 1)))
    return {p: Record(p, leaves[p], p in winners, digest(p)) for p in sorted(leaves)}


def possible(path, witness, priority, items):
    # A completely separate necessity check. A missing edge admits an arbitrary continuation.
    seen = set()
    controls = {}
    for row in items:
        for i, m in enumerate(row.menus):
            controls[row.path[:i]] = m
            seen.add(row.path[: i + 1])
    for p, options in controls.items():
        for v in options:
            ext = (*p, v)
            if ext not in seen:
                optimistic = (*ext, *path[len(ext) :])
                if priority == "latest":
                    if step(path, optimistic) > step(path, witness):
                        return False
                elif difference(path, optimistic) < difference(path, witness):
                    return False
    return True


def search(records, path, witness, priority):
    others = [v for p, v in records.items() if p not in (path, witness)]
    full = step(path, witness) if priority == "latest" else difference(path, witness)
    sizes = []
    total = 0
    for n in range(len(others) + 1):
        for more in combinations(others, n):
            rows = [records[path], records[witness], *more]
            independent = possible(path, witness, priority, rows)
            try:
                establish(path, witness, priority, full, rows)
                accepted = True
            except Invalid:
                accepted = False
            require(accepted == independent, "Subset acceptance mismatch")
            total += 1
            if accepted:
                sizes.append(len(rows))
    return min(sizes), total


def run():
    rng = Random(SEED)
    checked = []
    depths = cases = subsets = removals = 0
    for _ in range(512):
        records = generate(rng)
        depths += len({len(p) for p in records}) > 1
        for path, loss in records.items():
            if loss.won:
                continue
            wins = [p for p, v in records.items() if v.won]
            for priority in ("latest", "fewest"):
                best = (
                    max(wins, key=lambda w: step(path, w))
                    if priority == "latest"
                    else min(wins, key=lambda w: difference(path, w))
                )
                value, seq = basis(records, path, best, priority)
                optimum, tested = search(records, path, best, priority)
                require(len(seq) == optimum, "Nonminimal certificate")
                obs = [records[p] for p in seq]
                establish(path, best, priority, value, obs)
                disprove_after_deletion(path, best, priority, value, obs)
                checked.append([priority, value, seq])
                subsets += tested
                cases += 1
                removals += len(seq)
    return dict(
        seed=SEED,
        trees=512,
        unequal=depths,
        answers=cases,
        subsets=subsets,
        deletions=removals,
        digest=digest(checked),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    result = run()
    if args.record:
        from ..common import save

        save(TARGET, result)
    require(json.loads(TARGET.read_bytes()) == result, "Different subset results")
    print(result)

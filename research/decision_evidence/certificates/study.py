"""Reconstruct the exact historical inputs for each proof and check every required record."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import batched
from pathlib import Path
from statistics import median

from ..memory.stream import BLOCK, PRIORITIES, SEEDS, TARGET, corpus, order, solve
from ..secondary import digest, file_hash, require
from .reduce import basis
from .verify import Invalid, Record, establish

PLAN = "c9125f20ddab6c3f1095fc7449c471b2ff2d5c1bed6673df401a69527a56b719"
HERE = Path(__file__).parent
OUTPUT = TARGET.with_name("proof-audit.json")
PAIRS = {"spoon": "neighbors", "neighbors": "spoon", "sky-5": "sky-6", "sky-6": "sky-5"}


def stream(game, priority, group):
    leaves, _, _, play, _ = game
    for chunk, expected in zip(
        batched(order(leaves, SEEDS[0]), BLOCK), group["blocks"], strict=True
    ):
        bank = {}
        trace = []
        tried = set()
        rows = []
        for path in chunk:
            sample = leaves[path]
            if sample.won:
                bank[path] = sample
                continue
            fresh = path not in tried
            reference = solve(sample, priority, play, ())
            actual = solve(sample, priority, play, bank.values())
            rows.append(
                [
                    "".join(path),
                    fresh,
                    len(bank) - int(path in bank),
                    reference.line(),
                    actual.line(),
                ]
            )
            attempts = [[r.path for r in agent.tries] for agent in (reference, actual)]
            trace.append([path, attempts])
            for extra in attempts:
                tried.update(extra)
            bank[path] = sample
            bank.update((v.path, v) for v in actual.tries)
            if actual.proved:
                yield path, actual.witness, fresh, bank
        require(
            dict(rows=rows, unique=len(bank), tried=digest(trace)) == expected, "History changed"
        )


def known(game):
    leaves, _, _, _, source = game
    return {
        p: Record(p, w.menus, w.won, digest([source, p, w.menus, w.won])) for p, w in leaves.items()
    }


def disprove_after_deletion(path, winner, priority, bound, rows):
    for i in range(len(rows)):
        try:
            establish(path, winner, priority, bound, rows[:i] + rows[i + 1 :])
        except Invalid:
            continue
        raise ValueError("A recording was unnecessary")


def transfer(path, winner, priority, bound, paths, paired, truth):
    fresh = [paired[k] for k in paths]
    try:
        establish(path, winner, priority, bound, fresh)
        passes = True
    except Invalid:
        passes = False
    if paired[path].won:
        result = "original_now_wins"
    elif not paired[winner].won:
        result = "witness_now_loses"
    else:
        optimum = truth[path][int(priority == "fewest")]
        require(optimum >= bound if priority == "latest" else optimum <= bound, "Broken optimum")
        result = "reproved" if optimum == bound else "better_alternative"
    require((result == "reproved") == passes, "Certificate transfer diverged from current game")
    return result


def analyze(game, alternate, priority, group):
    fixed = known(game)
    paired = known(alternate)
    rows = []
    for path, winner, is_new, hist in stream(game, priority, group):
        bound, seq = basis(hist, path, winner, priority)
        require(bound == game[2][path][int(priority == "fewest")], "Wrong bound")
        subset = [fixed[k] for k in seq]
        establish(path, winner, priority, bound, subset)
        disprove_after_deletion(path, winner, priority, bound, subset)
        changed = transfer(path, winner, priority, bound, seq, paired, alternate[2])
        rows.append(
            [
                "".join(path),
                "".join(winner),
                bound,
                is_new,
                len(hist),
                len(seq),
                digest(seq),
                changed,
            ]
        )
    return rows


def dist(numbers):
    a = sorted(numbers)
    return dict(
        total=sum(a), minimum=a[0], median=median(a), p90=a[(9 * len(a) - 1) // 10], maximum=a[-1]
    )


def describe(rows):
    transfer = dict(sorted(Counter(x[-1] for x in rows).items()))
    stable = transfer.get("reproved", 0) + transfer.get("better_alternative", 0)
    return dict(
        proofs=len(rows),
        known=dist(r[4] for r in rows),
        needed=dist(r[5] for r in rows),
        size=dict(sorted(Counter(str(r[5]) for r in rows).items())),
        two=sum(r[5] == 2 for r in rows),
        stable_pair=stable,
        retest=transfer,
    )


def compute(record=None):
    require(file_hash(HERE / "plan.md") == PLAN, "Different protocol")
    previous = json.loads(TARGET.read_bytes())
    games = dict(corpus())
    studies = {}
    for priority in PRIORITIES:
        base = previous["series"][f"{SEEDS[0]}-{priority}"]["games"]
        merged = []
        sets = {}
        for name, other in PAIRS.items():
            if record is None:
                rows = analyze(games[name], games[other], priority, base[name])
            else:
                rows = record["studies"][priority]["games"][name]["rows"]
            source = [r for b in base[name]["blocks"] for r in b["rows"] if r[4][2]]
            for earlier, now in zip(source, rows, strict=True):
                label, winner, value, is_new, n, k, signature, result = now
                q = tuple(label)
                truth = games[name][2][q]
                require(
                    earlier[0] == label
                    and earlier[1] == is_new
                    and earlier[4][-1] == winner
                    and value == truth[int(priority == "fewest")]
                    and n == 1 + earlier[2] + earlier[4][0]
                    and 2 <= k <= n
                    and len(bytes.fromhex(signature)) == 32,
                    "Report mismatch",
                )
                # Full-depth regular menus make the number of mandatory records independently enumerable.
                require(
                    k
                    == (
                        truth[3] + 1
                        if priority == "latest"
                        else 1
                        + sum(
                            sum(x != y for x, y in zip(q, route, strict=True)) < value
                            for route in games[name][0]
                        )
                    ),
                    "Unnecessary recordings",
                )
                target = games[other]
                expected = (
                    "original_now_wins"
                    if q in target[1]
                    else "witness_now_loses"
                    if tuple(winner) not in target[1]
                    else "reproved"
                    if value == target[2][q][int(priority == "fewest")]
                    else "better_alternative"
                )
                require(expected == result, "Misleading retest")
            sets[name] = dict(paired=other, rows=rows, summary=describe(rows))
            merged.extend(rows)
            if record is None:
                print(name, priority, len(rows), flush=True)
        studies[priority] = dict(
            games=sets, all=describe(merged), unseen=describe([v for v in merged if v[3]])
        )
    return dict(
        studies=studies,
        columns=["original", "witness", "bound", "new", "known", "needed", "trace", "retest"],
        plan=PLAN,
        study=digest(previous),
        trace="SHA-256 of ordered action paths in each minimal proof",
    )


def validate(load):
    data = load("proof-audit")
    require(compute(data) == data, "Changed proof audit")
    return sum(r["all"]["proofs"] for r in data["studies"].values())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    data = compute()
    if args.record:
        from ..common import save

        save(OUTPUT, data)
    require(json.loads(OUTPUT.read_bytes()) == data, "Changed certificate results")
    for label, v in data["studies"].items():
        print(label, v["all"])

"""Measure sequential reuse. A policy observes only earlier complete paths and its own plays."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from itertools import batched
from pathlib import Path

from ..probes.assay import cases, ground, measures
from ..probes.explore import Search, Walk
from ..questions.study import BASE
from ..secondary import digest, file_hash, require
from ..timing.study import NAMES, table

PLAN = "6988116c589a3410844a0fc410135d41efb70a3e92ac805c46742405ff7ea487"
HERE = Path(__file__).parent
SEEDS = (1702, 1703, 1704)
CHECKPOINTS = (0, 4, 8, 16)
BLOCK = 32
PRIORITIES = ("latest", "fewest")
TARGET = BASE / "repeat-questions.json"


@dataclass
class Answer:
    witness: tuple[str, ...] | None
    proved: bool
    first_win: int | None
    tries: list[Walk] = field(repr=False)

    def line(self):
        return [
            len(self.tries),
            self.first_win,
            self.proved,
            "".join(self.witness) if self.witness else None,
        ]


def solve(first, priority, play, past):
    """An earlier observation may prove a result immediately. Charge only new actions here."""
    index = Search(first)
    for observation in past:
        index.add(observation)
        require(not index.conflict, "Stale prior")
    found = 0 if index.best else None
    tried = []
    for step in range(1, CHECKPOINTS[-1] + 1):
        branch = index.next_move(priority)
        if branch is None:
            break
        run = play(*branch, None)
        require(run.path not in index.ends, "Repeated reset")
        index.add(run)
        require(not index.conflict, "Unexpected conflict")
        tried.append(run)
        if run.won and found is None:
            found = step
    witness = index.best[priority].path if index.best else None
    return Answer(witness, index.proved(priority), found, tried)


def order(paths, seed):
    return sorted(paths, key=lambda p: digest(["local-evidence-reuse-v1", seed, p]))


def inspect(first, prior, result, leaves, truth, priority):
    """The post-hoc grader has access to the complete outcome tree."""
    observed = {first.path, *prior}
    first_win = 0 if any(leaves[path].won for path in prior) else None
    for i, walk in enumerate(result.tries, 1):
        require(walk == leaves[walk.path] and walk.path not in observed, "Invalid exploration")
        observed.add(walk.path)
        if first_win is None and walk.won:
            first_win = i
    require(
        first_win == result.first_win and (result.witness is None) == (first_win is None),
        "Witness counter",
    )
    if result.witness is not None:
        require(result.witness in observed and leaves[result.witness].won, "Unobserved win")
    if not result.proved:
        require(len(result.tries) == CHECKPOINTS[-1], "Stopped too early")
        return
    require(result.witness is not None, "Unwitnessed proof")
    last, edits = measures(first.path, result.witness)
    if priority == "latest":
        require(last == truth[0], "Incorrect timing")
        require(
            sum(p[:last] == first.path[:last] for p in observed) == truth[3], "Open continuation"
        )
    else:
        require(edits == truth[1], "Incorrect minimum")
        # The four known trees have fixed depths. Check every closer prefix is excluded
        # using observations alone, without a terminal value from the unobserved set.
        for path in leaves.keys() - observed:
            require(measures(first.path, path)[1] >= edits, "Untried shorter edit")


def block(paths, leaves, play, truth, priority):
    bank = {}
    previously_tried = set()
    ledger = []
    traces = []
    for path in paths:
        sample = leaves[path]
        if not sample.won:
            new = path not in previously_tried
            cold = solve(sample, priority, play, ())
            warm = solve(sample, priority, play, bank.values())
            inspect(sample, {}, cold, leaves, truth[path], priority)
            inspect(sample, bank, warm, leaves, truth[path], priority)
            ledger.append(
                ["".join(path), new, len(bank) - int(path in bank), cold.line(), warm.line()]
            )
            traces.append([path, [[r.path for r in arm.tries] for arm in (cold, warm)]])
            previously_tried.update(row.path for arm in (cold, warm) for row in arm.tries)
            bank[path] = sample
            bank.update((r.path, r) for r in warm.tries)
        else:
            bank[path] = sample
    return dict(rows=ledger, tried=digest(traces), unique=len(bank))


def summarize(rows):
    data = list(rows)

    def arm(i):
        values = [r[i] for r in data]
        return dict(
            cost=sum(v[0] for v in values),
            witnesses=[sum(v[1] is not None and v[1] <= n for v in values) for n in CHECKPOINTS],
            proofs=[sum(v[2] and v[0] <= n for v in values) for n in CHECKPOINTS],
        )

    return dict(
        losses=len(data),
        isolated=arm(3),
        retained=arm(4),
        gains=sum(r[4][2] and not r[3][2] for r in data),
        regressions=sum(r[3][2] and not r[4][2] for r in data),
        history_reports=sum(r[2] for r in data),
        more_starts=sum(r[4][0] > r[3][0] for r in data),
    )


def totals(indexed):
    rows = [r for _, r in indexed]
    return dict(
        all=summarize(rows),
        unseen=summarize(r for r in rows if r[1]),
        stage=[summarize(r for pos, r in indexed if pos // 8 == g) for g in range(4)],
    )


def checked_rows(records, leaves, seed):
    """Coverage, units, route identities and sensible cumulative counts."""
    for data, paths in zip(records, batched(order(leaves, seed), BLOCK), strict=True):
        require(
            len(data["tried"]) == 64 and len(paths) <= data["unique"] <= len(leaves),
            "Missing trace",
        )
        prior = 0
        n = 0
        for pos, path in enumerate(paths):
            if leaves[path].won:
                continue
            row = data["rows"][n]
            n += 1
            label, fresh, history, cold, warm = row
            require(label == "".join(path) and type(fresh) is bool, "Wrong question")
            require(prior <= history <= pos * (1 + CHECKPOINTS[-1]), "Invalid prior count")
            require(pos or (fresh and cold == warm), "Information crossed a block")
            for cost, found, proved, route in (cold, warm):
                require(
                    type(cost) is int and 0 <= cost <= CHECKPOINTS[-1] and type(proved) is bool,
                    "Cost",
                )
                require(proved or cost == CHECKPOINTS[-1], "Budget")
                require((found is None) == (route is None) and (not proved or route), "Witness")
                if route is not None:
                    require(
                        type(found) is int and 0 <= found <= cost and leaves[tuple(route)].won,
                        "Unverified route",
                    )
            require(cold[1] != 0 and cold[0] > 0, "Cold leak")
            prior = history + warm[0]
            yield pos, row
        require(len(data["rows"]) == n and prior <= data["unique"], "Broken block")


def corpus():
    for name in NAMES:
        board, ref = table(name)
        leaves, play = cases(board)
        wins = {p for p, r in leaves.items() if r.won}
        truth = {p: ground(p, wins, leaves) for p in leaves if p not in wins}
        yield name, (leaves, wins, truth, play, ref["source"])


def drift(a, b):
    """Control only. No transfer or altered inputs in the sequential study."""
    leaves_a, wa, ta, _, _ = a
    leaves_b, wb, tb, _, _ = b
    require(leaves_a.keys() == leaves_b.keys(), "Incomparable routes")
    common = ta.keys() & tb.keys()
    changed = [sum(ta[p][i] != tb[p][i] for p in common) for i in range(2)]
    return dict(
        paths=len(leaves_a),
        first_wins=len(wa),
        second_wins=len(wb),
        lost=len(wa - wb),
        gained=len(wb - wa),
        different=len(wa ^ wb),
        common_losses=len(common),
        latest=changed[0],
        fewest=changed[1],
    )


def compute(record=None):
    require(file_hash(HERE / "plan.md") == PLAN, "Plan changed")
    games = dict(corpus())
    controls = {a + " to " + b: drift(games[a], games[b]) for a, b in batched(NAMES, 2)}
    series = {}
    for seed in SEEDS:
        for priority in PRIORITIES:
            key = f"{seed}-{priority}"
            groups = {}
            combined = []
            for name, (leaves, _, truth, play, source) in games.items():
                if record is None:
                    blocks = [
                        block(paths, leaves, play, truth, priority)
                        for paths in batched(order(leaves, seed), BLOCK)
                    ]
                else:
                    blocks = record["series"][key]["games"][name]["blocks"]
                rows = list(checked_rows(blocks, leaves, seed))
                groups[name] = dict(
                    source=source, incoming=len(leaves), blocks=blocks, counts=totals(rows)
                )
                combined.extend(rows)
            series[key] = dict(games=groups, counts=totals(combined))
            if record is None:
                m = series[key]["counts"]["all"]
                print(
                    key, m["losses"], m["isolated"]["proofs"], m["retained"]["proofs"], flush=True
                )
    return dict(
        plan=PLAN,
        block=BLOCK,
        checkpoints=list(CHECKPOINTS),
        control=controls,
        series=series,
        columns=["path", "unseen_by_both", "reused", "isolated", "retained"],
        arm=["additional_runs", "first_known_win", "proved", "witness"],
        trace="SHA-256 of supplied loss and both arrays of additional paths per question",
    )


def validate(load):
    data = load("repeat-questions")
    require(compute(data) == data, "Different aggregate")
    return len(data["series"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    options = ap.parse_args()
    data = compute()
    if options.record:
        from ..common import save

        save(TARGET, data)
    require(json.loads(TARGET.read_bytes()) == data, "Mismatched replay")
    print("Matched all six streams")

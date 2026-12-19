"""Compare replay priorities, disclosing only menus reached and terminal results."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import zip_longest
from pathlib import Path
from random import Random
from statistics import median

from ..questions.study import BASE
from ..secondary import digest, file_hash, require
from ..timing.study import NAMES, table
from .explore import Search, Walk

HERE = Path(__file__).parent
PLAN = "fa6a4b1fad21628eb76c5bd0fb4f29caf0d7aca92864a43c8a59d966c950c73c"
BUDGETS = (0, 1, 4, 8, 16, 32, 64)
OBJECTIVES = ("found", "latest", "fewest")
POLICIES = ("latest", "fewest", "ordered", "random1702", "random1703", "random1704")
TARGET = BASE / "probe-costs.json"


def replay(read, prefix, suffix=(), rand=None):
    """A complete reset. Each next menu becomes available only after reaching it."""
    path = ()
    menus = []
    commands = prefix + suffix
    while True:
        menu, outcome = read(path)
        if not menu:
            require(len(path) >= len(prefix) and type(outcome) is bool, "Missing goal result")
            return Walk(path, tuple(menus), outcome)
        require(outcome is None, "Exposed result before the ending")
        menu = tuple(sorted(menu))
        i = len(path)
        if i < len(prefix):
            require(commands[i] in menu, "Unreachable query")
            action = commands[i]
        elif rand:
            action = rand.choice(menu)
        elif i < len(commands) and commands[i] in menu:
            action = commands[i]
        else:
            action = menu[0]
        menus.append(menu)
        path += (action,)


def seek(first: Walk, policy, play):
    """No game identifier, archive, goal function or counts are passed to the searcher."""
    index = Search(first)
    rng = Random(int(policy[6:])) if policy.startswith("random") else None
    when = dict.fromkeys(OBJECTIVES)
    witnesses = {}
    walked = []
    while index.open:
        if len(walked) >= BUDGETS[-1] and (policy not in when or when[policy] is not None):
            break
        if policy == "ordered":
            edge, suffix = min(index.open), ()
        elif rng:
            edge, suffix = rng.choice(sorted(index.open)), ()
        else:
            priority = (
                policy
                if not index.proved(policy)
                else ("fewest" if policy == "latest" else "latest")
            )
            edge, suffix = index.next_move(priority)
        row = play(edge, suffix, rng)
        require(row.path not in index.ends, "Repeated query")
        walked.append(row.path)
        index.add(row)
        require(not index.conflict, "Contradictory observation")
        if row.won and when["found"] is None:
            when["found"] = len(walked)
            witnesses["found"] = row.path
        if index.best:
            for name in ("latest", "fewest"):
                if when[name] is None and index.proved(name):
                    when[name] = len(walked)
                    witnesses[name] = index.best[name].path
            if all(v is not None for v in when.values()):
                break
    return when, witnesses, walked


def measures(original, route):
    """Independent left-aligned difference, including unmatched trailing labels."""
    diff = [i for i, (a, b) in enumerate(zip_longest(original, route), 1) if a != b]
    return diff[0], len(diff)


def ground(failed, wins, leaves):
    possible = [measures(failed, path) for path in wins]
    last = max(k for k, _ in possible)
    edits = min(n for _, n in possible)
    at_last = min(n for k, n in possible if k == last)
    forced = sum(p[:last] == failed[:last] for p in leaves)
    return last, edits, at_last, forced


def verify(failed, wins, truth, when, witnesses, walked):
    """Post-search proof checks against every win."""
    last, edits, _, forced = truth
    for key, step in when.items():
        if step is None:
            continue
        path = witnesses[key]
        require(
            0 < step <= len(walked) and path in wins and path in walked[:step], "Unknown solution"
        )
        actual = measures(failed, path)
        if key == "latest":
            require(actual[0] == last and step >= forced, "Wrong final point")
            losing_paths = [row for row in walked[:step] if row[:last] == failed[:last]]
            require(
                len(losing_paths) == forced - 1 and not set(losing_paths) & wins, "Incomplete proof"
            )
        if key == "fewest":
            require(actual[1] == edits, "Incorrect edit count")
    require(len(set(walked)) == len(walked), "Duplicate outcome")


def cases(board):
    def visible(prefix):
        turn = board[prefix]
        return turn.actions, turn.won

    def play(edge, suffix, rng):
        return replay(visible, edge, suffix, rng)

    return {path: replay(visible, path) for path, r in board.items() if r.won is not None}, play


def compare(board):
    leaves, play = cases(board)
    wins = {p for p, w in leaves.items() if w.won}
    rows = {}
    for path, first in sorted(leaves.items()):
        if first.won:
            continue
        pending = {rule: seek(first, rule, play) for rule in POLICIES}
        truth = ground(path, wins, leaves)
        result = [list(truth)]
        for policy, (when, witnesses, walked) in pending.items():
            verify(path, wins, truth, when, witnesses, walked)
            if policy in ("latest", "fewest"):
                require(when[policy] is not None, "Unresolved primary objective")
            result.append([*(when[k] for k in OBJECTIVES), digest([walked, witnesses])])
        rows["".join(path)] = result
    return rows


def distribution(x):
    return dict(
        total=sum(x), median=median(x), p90=sorted(x)[(9 * len(x) - 1) // 10], maximum=max(x)
    )


def describe(rows):
    data = list(rows)
    by_policy = {}
    for i, name in enumerate(POLICIES, 1):
        times = [r[i] for r in data]
        rate = {
            key: [sum(x[j] is not None and x[j] <= n for x in times) for n in BUDGETS]
            for j, key in enumerate(OBJECTIVES)
        }
        row = dict(counts=rate)
        if name in ("latest", "fewest"):
            j = OBJECTIVES.index(name)
            row["cost"] = distribution([x[j] for x in times])
        by_policy[name] = row
    return dict(
        failures=len(data),
        one_change=sum(r[0][1] == 1 for r in data),
        one_at_latest=sum(r[0][2] == 1 for r in data),
        conflict=sum(r[0][2] > r[0][1] for r in data),
        required=distribution([r[0][3] for r in data]),
        changes=dict(sorted(Counter(str(r[0][1]) for r in data).items())),
        policies=by_policy,
    )


def run():
    require(file_hash(HERE / "plan.md") == PLAN, "Unexpected protocol")
    outputs = {}
    combined = []
    for key in NAMES:
        board, ref = table(key)
        rows = compare(board)
        outputs[key] = dict(**describe(rows.values()), source=ref["source"], rows=rows)
        combined.extend(rows.values())
        print("Verified", key, len(rows), flush=True)
    return dict(
        plan=PLAN,
        budgets=list(BUDGETS),
        objectives=list(OBJECTIVES),
        policies=list(POLICIES),
        truth=["last", "fewest", "fewest_at_last", "proof_floor"],
        trace="SHA-256 over replayed paths and witnesses",
        tables=outputs,
        all=describe(combined),
    )


def validate(load):
    """Recompute coverage and validate truth columns independently of the budget search."""
    record = load("probe-costs")
    require(
        record["plan"] == file_hash(HERE / "plan.md") == PLAN
        and record["policies"] == list(POLICIES)
        and record["objectives"] == list(OBJECTIVES)
        and record["budgets"] == list(BUDGETS)
        and set(record["tables"]) == set(NAMES),
        "Wrong study labels",
    )
    merged = []
    for key in NAMES:
        board, ref = table(key)
        leaves = {p for p, t in board.items() if t.won is not None}
        wins = {p for p in leaves if board[p].won}
        result = record["tables"][key]
        rows = result["rows"]
        require(set(rows) == {"".join(p) for p in leaves - wins}, "Dropped failure")
        for p, row in rows.items():
            truth = ground(tuple(p), wins, leaves)
            require(list(truth) == row[0] and len(row) == len(POLICIES) + 1, "Ground truth")
            for i, line in enumerate(row[1:]):
                found, latest, fewest, proof = line
                require(
                    len(proof) == 64
                    and all(v in "0123456789abcdef" for v in proof)
                    and all(
                        x is None or (type(x) is int and 1 <= x < len(leaves))
                        for x in (found, latest, fewest)
                    ),
                    "Invalid costs",
                )
                require(
                    latest is None or (found and latest >= max(found, truth[3])),
                    "Unjustified timing",
                )
                require(fewest is None or (found and found <= fewest), "Early edit claim")
                require(POLICIES[i] != "latest" or latest, "Missing cost")
                require(POLICIES[i] != "fewest" or fewest, "Missing cost")
        require(
            result == dict(**describe(rows.values()), source=ref["source"], rows=rows),
            "Per-game aggregation",
        )
        merged.extend(rows.values())
    require(record["all"] == describe(merged), "Pooled aggregation")
    return record["all"]["failures"]


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    options = parser.parse_args()
    result = run()
    if options.record:
        from ..common import save

        save(TARGET, result)
    require(json.loads(TARGET.read_bytes()) == result, "Changed search results")
    print("Replayed", result["all"]["failures"], "losses")

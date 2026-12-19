"""Evaluate every recorded attempt and peak progress comparison through the maker profile."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations

from ..common import check, digest, read, save
from ..lab.paths import Paths
from ..lab.session import SetBrief
from ..outcomes.compare import OutcomeSession
from ..questions.study import BASE
from .capture import VARIANTS
from .diagnose import Attempt, diagnose, forecast
from .inputs import PARTS, buttons, keys, setup, submit
from .oracle import direct
from .study import NAMES, table

TARGET = BASE / "timing-traces.json"


def verify_limits(limits, subgoals):
    """Enumerate every subset directly. Require actual receipts for each removal witness."""
    check(limits.status == "verified_on_tree", "Missing goal check")
    check(limits.branch_endings == len(subgoals) and limits.conflicts, "Missing branch")
    names = sorted(next(iter(subgoals.values())))
    minimal = set()
    for n in range(1, len(names) + 1):
        for subset in combinations(names, n):
            if any(all(row[k] for k in subset) for row in subgoals.values()):
                continue
            if not any(m <= set(subset) for m in minimal):
                minimal.add(frozenset(subset))
    actual = {frozenset(c.requirements) for c in limits.conflicts}
    check(len(actual) == len(limits.conflicts) and actual == minimal, "Wrong conflict sets")
    examples = limits.examples
    used = set()
    for item in limits.conflicts:
        check(set(item.requirements) == item.without.keys(), "Missing omissions")
        for removed, index in item.without.items():
            check(0 <= index < len(examples), "Unknown attestation")
            used.add(index)
            case = examples[index]
            path = tuple(case.path)
            check(path in subgoals, "Wrong branch")
            observed = {k for k, v in subgoals[path].items() if v}
            check(
                observed == set(case.satisfied) and removed not in observed, "Wrong witness scope"
            )
            check(set(item.requirements) - {removed} <= observed, "Invalid demonstration")
    check(used == set(range(len(examples))), "Unused example")
    return minimal


def compare_forecast(response, expected):
    check(
        response.status == expected["status"]
        and response.live == keys(expected["live"])
        and response.leaders == keys(expected["leaders"])
        and response.ties_across_outcomes == expected["equal"]
        and {k[-1]: v.value for k, v in response.scores.items()} == expected["scores"],
        "Incorrect best attainable progression",
    )


def check_route(result, row, turns):
    if row["success"]:
        check(
            result.status == "success" and result.move is result.winning_example is None,
            "Win mislabeled",
        )
        return
    if "move" not in row:
        check(result.status == "closed_at_start" and result.move is None, "No win available")
        return
    moves = sorted({v[row["move"] - 1] for v in row["unchanged"]})
    expected = sorted(
        {
            p[len(row["prefix"])]
            for p, r in turns.items()
            if r.won and p[: len(row["prefix"])] == row["prefix"]
        }
    )
    check(
        result.status == "last_chance"
        and result.move == row["move"]
        and buttons(result.decision) == row["prefix"]
        and buttons(result.failed_prefix) == row["failed"]
        and result.alternative_wins == row["alternatives"]
        and result.closed_endings == row["doomed"]
        and buttons(result.winning_example) == row["winning"]
        and result.same_suffix_moves == keys(moves)
        and result.possible_moves == keys(expected),
        "Wrong intervention point",
    )


def verify(name):
    turns, source = table(name)
    session = OutcomeSession(None)
    revision = session.set_brief(SetBrief(brief=setup(name))).revision
    data = submit(name, revision)
    report = session.remember(Paths.model_validate(data))
    sample = session.samples[report.receipt]
    index = session.trees[report.receipt]
    check(not report.root.gaps and report.artifact == source["source"], "Unbound run")
    counts = Counter()
    stamps = {}
    for horizon in range(max(map(len, turns)), 0, -1):
        observations, traces = direct(turns, horizon)
        for prefix, ref in observations.items():
            response = forecast(sample, index, tuple(keys(prefix)), horizon)
            compare_forecast(response, ref)
            counts["forecasts"] += 1
    expected = read(BASE / "conflicts.json")["tables"].get(name, {}).get("rows")
    checks = {}
    examples = {}
    for path, truth in traces.items():
        attempt = Attempt(
            revision=revision,
            tree=report.receipt,
            path=keys(path),
            control="player",
            requirements=PARTS if name in VARIANTS else [],
        )
        result = diagnose(session, attempt)
        check(
            result.artifact == source["source"] and result.goal == report.goal,
            "Source or goal mismatch",
        )
        check_route(result, truth, turns)
        counts["attempts"] += 1
        counts[result.status] += 1
        stamps["".join(path)] = result.receipt
        if truth["success"]:
            continue
        prefix = "".join(truth["failed"])
        compare_forecast(result.progress, observations[truth["prefix"]])
        if expected:
            check(result.requirements.checked_endings == len(traces), "Incomplete goal check")
            if prefix not in checks:
                group = {
                    k: {n: values[n].value == 0 for n in ("miso", "nori")}
                    for k, (_, values) in sample.endings.items()
                    if k[: len(prefix)] == tuple(keys(prefix))
                }
                ids = verify_limits(result.requirements, group)
                label = expected[prefix]["cause"]
                match = {
                    "together": [["miso", "nori"]],
                    "miso": [["miso"]],
                    "nori": [["nori"]],
                    "both": [["miso"], ["nori"]],
                }
                check({frozenset(x) for x in match[label]} == ids, "Unexpected conflict type")
                checks[prefix] = result.requirements
            check(checks[prefix] == result.requirements, "Changed conflict for the same branch")
            counts["conjunctions"] += 1
        else:
            check(result.requirements is None, "Invented requirements")
        if (
            result.progress.status in ("all_leaders_close", "mixed_leaders")
            and path[result.move - 1] in observations[truth["prefix"]]["leaders"]
        ):
            examples.setdefault(result.progress.status, result.model_dump())
    if expected:
        check(set(expected) == set(checks), "Missing first closure")
    return dict(
        tree=report.receipt,
        attempts=digest(stamps),
        counts=dict(counts),
        conflicts=len(checks),
        examples=examples,
    )


def run():
    return {name: verify(name) for name in NAMES}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    results = run()
    if args.record:
        save(TARGET, results)
    check(read(TARGET) == results, "Changed timing traces")
    for name, r in results.items():
        print(name, r["counts"], r["conflicts"])

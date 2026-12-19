"""Negative and stability checks for the local playtest assistant."""

import pytest

from .path_stress import GOAL, REVISION, stress
from .paths import Paths, analyze


def node(path, actions=None, score=None, unit="stars"):
    return dict(
        path=list(path),
        actions=actions,
        state={} if score is None else {"score": dict(value=score, unit=unit)},
    )


def request(*nodes, **kwargs):
    return Paths(
        revision=REVISION, origin="maker_report", goal=GOAL, positions=list(nodes), **kwargs
    )


@pytest.mark.parametrize(
    "nodes",
    [
        [node("a", [])],
        [node("", ["a"]), node("aa", [])],
        [node("", ["a"]), node("b", [])],
        [node("", []), node("a", [])],
        [node("", []), node("", [])],
        [node("", ["a", "a"])],
        [node("a" * 25, [])],
    ],
)
def test_malformed_trees(nodes):
    with pytest.raises(ValueError):
        analyze(request(*nodes), REVISION)


def test_undeclared_alternatives_cannot_be_lost():
    report = analyze(request(node(""), node("a", [], 0)), REVISION)
    assert report.root.missed == 1
    assert report.root.status == "unknown" and report.root.next_check == []
    report = analyze(request(node("", ["a", "b"]), node("a", [], 4)), REVISION)
    assert report.root.status == "reachable" and report.root.witness == ["a"]
    assert report.root.gaps == 1 and report.root.next_check == ["b"]
    missing = analyze(request(node("", [])), REVISION)
    assert missing.root.status == "unknown" and missing.root.gaps == 1
    wrong = analyze(request(node("", [], 99, "hours")), REVISION)
    assert wrong.root.missing == "unit mismatch for score" and not wrong.root.reached
    terminal = analyze(request(node("", [], 4)), REVISION)
    assert terminal.root.witness == [] and terminal.root.next_check is None


def test_invariant_aggregation_and_bound_focus():
    signal = dict(field="score", unit="stars", prefer="larger")
    nodes = [node("", ["b", "a"]), node("b", [], 5), node("a", ["x"], 7), node("ax", [], 3)]
    one = request(*nodes, signal=signal)
    changed = list(reversed(nodes))
    changed[-1] = node("", ["a", "b"])
    base = analyze(one, REVISION)
    assert base == analyze(request(*changed, signal=signal), REVISION)
    assert base.example.closed_despite_alternative == ["a"]
    assert base.example.result.witness == ["b"]
    assert base.unique_best_closes == base.ranked_decisions == 1
    assert analyze(request(*nodes, focus=["a"]), REVISION).focus.result.status == "closed"
    with pytest.raises(ValueError, match="Focus"):
        analyze(request(*nodes, focus=["b", "z"]), REVISION)
    with pytest.raises(ValueError, match="revision"):
        analyze(one, "a" * 64)
    with pytest.raises(ValueError, match="digest"):
        request(*nodes, artifact="a" * 64)
    with pytest.raises(ValueError, match="fixed"):
        Paths(
            revision=REVISION,
            origin="hypothetical",
            goal=dict(GOAL, value={"given": "x"}),
            positions=nodes,
        )


def test_deterministic_worlds_against_flat_enumeration():
    stats = stress()["counts"]
    assert stats["trees"] == 1000
    assert stats["prefixes"] == sum(stats[k] for k in ("closed", "reachable", "unknown"))
    assert all(stats[k] > 5 for k in ("sole", "mixed", "ties", "unknown"))

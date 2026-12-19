"""Cases for which progress, a winning suffix and causal interpretation can differ."""

import copy
from itertools import combinations

import pytest
from pydantic import ValidationError

from ..lab.linked_acceptance import amount
from ..lab.paths import Paths
from ..lab.session import SetBrief
from ..outcomes.compare import OutcomeSession
from .capture import check_tape, read_tape
from .diagnose import Attempt, diagnose
from .inputs import PARTS, keys, setup, submit
from .stress import run
from .verify import verify_limits


def trials():
    session = OutcomeSession(None)
    rev = session.set_brief(SetBrief(brief=setup("spoon"))).revision
    return session, rev


def attempt(s, tree, path, **changes):
    t = s.remember(Paths.model_validate(tree))
    return diagnose(
        s, Attempt(tree=t.receipt, revision=s.version, control="player", path=path, **changes)
    )


def test_two_plausible_orders_are_jointly_impossible():
    s, v = trials()
    # Use a matching build label when giving a caller's chart.
    v = s.set_brief(SetBrief(brief=setup("neighbors"), previous=v)).revision
    chart = submit("neighbors", v)
    result = attempt(s, chart, keys("22111"), requirements=PARTS)
    assert result.status == "last_chance"
    assert result.move == 3 and result.closed_endings == 16
    assert result.progress.leaders == ["card1"]
    assert result.possible_moves == ["card4"]
    assert not result.same_suffix_moves
    assert result.winning_example == keys("22441")
    assert len(result.requirements.conflicts) == 1
    assert result.requirements.conflicts[0].requirements == ["miso", "nori"]
    assert result.requirements.examples[0].satisfied == ["nori"]
    assert result.requirements.examples[1].satisfied == ["miso"]


def puzzle(version):
    def position(p, moves, score, won=None):
        state = dict(score=amount(score, "points"))
        if won is not None:
            state.update(won=won, result=won)
        return dict(path=list(p), actions=list(moves), state=state)

    return dict(
        revision=version,
        origin="hypothetical",
        goal=dict(field="won", op="eq", value=True),
        signal=dict(field="score", unit="points", prefer="larger"),
        positions=[
            position("", "abc", 0),
            position("a", "de", 4),
            position("ad", "", 2, False),
            position("ae", "", 1, False),
            position("b", "ef", 1),
            position("be", "", 9, True),
            position("bf", "", 5, False),
            position("c", "", 3, True),
        ],
    )


def test_different_lengths_and_unchanged_buttons():
    s, v = trials()
    data = puzzle(v)
    r = attempt(s, data, ["a", "e"], horizon=24)
    assert r.move == 1 and r.decision == []
    assert r.same_suffix_moves == ["b"] and r.winning_example == ["c"]
    assert r.progress.leaders == ["b"] and r.progress.scores["c"].value == 3
    q = attempt(s, data, ["a", "d"])
    assert q.progress.status == "all_leaders_close" and not q.same_suffix_moves
    last = attempt(s, data, ["b", "f"])
    assert last.move == 2 and last.same_suffix_moves == ["e"]
    assert attempt(s, data, ["c"]).status == "success"


def test_unavailable_signal_still_allows_timing():
    s, v = trials()
    data = puzzle(v)
    data["positions"][1]["state"]["score"]["unit"] = "rounds"
    q = attempt(s, data, ["a", "e"])
    assert q.move == 1 and q.progress.status == "incomplete"
    assert q.progress.next_check == ["a"] and q.progress.scores is None
    data.pop("signal")
    assert attempt(s, data, ["a", "e"]).progress is None


def test_wrong_decomposition_outside_the_branch():
    s, v = trials()
    data = puzzle(v)
    tests = [dict(name="goal", test=dict(field="result", op="eq", value=True))]
    q = attempt(s, data, ["a", "e"], requirements=tests)
    assert q.requirements.status == "verified_on_tree"
    data["positions"][-1]["state"]["result"] = False
    q = attempt(s, data, ["a", "e"], requirements=tests)
    assert q.requirements.status == "goal_mismatch" and q.requirements.next_check == ["c"]
    assert q.move == 1 and q.requirements.conflicts is None
    data["positions"][-1]["state"].pop("result")
    q = attempt(s, data, ["a", "e"], requirements=tests)
    assert q.requirements.status == "incomplete" and q.requirements.conflicts is None


def test_competing_constraints_with_every_three_achievable():
    s, v = trials()
    keys = [f"x{i}" for i in range(8)]
    subgoals = [dict(name=k, test=dict(field=k, op="eq", value=True)) for k in keys]
    assignments = list(combinations(keys, 3))
    positions = [dict(path=[], actions=["a", "b", "c", "d"])]
    table = {}
    for i, a in enumerate("abcd"):
        actions = [f"k{j}" for j in range(14)]
        positions.append(dict(path=[a], actions=actions))
        for j, b in enumerate(actions):
            state = {k: k in assignments[14 * i + j] for k in keys}
            table[(a, b)] = state
            positions.append(dict(path=[a, b], actions=[], state=dict(**state, won=False)))
    tree = dict(
        revision=v,
        origin="hypothetical",
        goal=dict(field="won", op="eq", value=True),
        positions=positions,
    )
    r = attempt(s, tree, ["b", "k4"], requirements=subgoals)
    assert r.status == "closed_at_start" and r.move is None and r.failed_prefix == []
    found = verify_limits(r.requirements, table)
    assert len(found) == 70 and all(len(c) == 4 for c in found)
    assert len(r.requirements.examples) == 56


def test_observation_controls_and_stale_briefs():
    s, v = trials()
    r = attempt(s, puzzle(v), ["a", "d"])
    raw = r.attempt.model_dump()
    with pytest.raises(ValueError, match="completed observed route"):
        diagnose(s, Attempt(**dict(raw, path=["b"])))
    for kind in ("unknown", "chance_or_opponent"):
        refused = diagnose(s, Attempt(**dict(raw, control=kind)))
        assert refused.status == "unconfirmed_control" and refused.move is None
    s.set_brief(SetBrief(brief=setup("neighbors"), previous=v))
    with pytest.raises(ValueError, match="latest brief"):
        diagnose(s, r.attempt)
    with pytest.raises(ValueError, match="Unknown playtest"):
        diagnose(s, Attempt(**dict(raw, revision=s.version)))


@pytest.mark.parametrize(
    "changes",
    [
        dict(horizon=0),
        dict(horizon=25),
        dict(horizon=False),
        dict(horizon=1.0),
        dict(url="invalid"),
        dict(requirements=PARTS + PARTS),
        dict(requirements=[dict(name="x", test=dict(field="g", op="eq", value=dict(given="x")))]),
        dict(requirements=[dict(PARTS[0], name=f"part{i}") for i in range(9)]),
    ],
)
def test_invalid_query(changes):
    with pytest.raises(ValidationError):
        Attempt(revision="b" * 64, tree="c" * 64, path=[], control="player", **changes)


def test_damaged_captures_are_detected():
    for rule in ("neighbors", "spoon"):
        sample = read_tape(rule, "webkit", True)
        check_tape(sample, rule, partial=True)
        first = copy.deepcopy(sample)
        first["nodes"][""]["menu"][0]["label"] = "unverified"
        with pytest.raises(ValueError):
            check_tape(first, rule, partial=True)
        sample["nodes"]["11111"]["result"] = "Two happy cats!"
        with pytest.raises(ValueError, match="Receipt"):
            check_tape(sample, rule, partial=True)


def test_random_differential_smoke():
    assert run(16)["checks"]["damaged"] == 16

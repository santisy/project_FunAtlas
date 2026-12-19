"""Edge and adversarial cases independent of the reference game."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ..lab.linked_acceptance import amount
from ..lab.paths import Paths
from ..lab.session import SetBrief
from ..questions.observe import Question
from .compare import Comparison, OutcomeSession, efficient
from .garden import DAYS, HARVEST, brief, garden, question
from .stress import run


def setup(name="extra"):
    session = OutcomeSession(None)
    version = session.set_brief(SetBrief(brief=brief(name))).revision
    tree = Paths.model_validate(garden(version, name))
    report = session.remember(tree)
    q = question(version, report.receipt, "both")
    return session, tree, q


def ask(s, q, **changes):
    return s.compare(Comparison.model_validate({**q, **changes}))


def play(lines):
    """Variable numbers of endings. Each action maps to (baskets, days) pairs."""
    s, tree, q = setup()
    positions = [dict(path=[], actions=list(lines))]
    for action, endings in lines.items():
        names = [f"next{x}" for x in range(len(endings))]
        positions.append(dict(path=[action], actions=names))
        for name, (baskets, days) in zip(names, endings, strict=True):
            positions.append(
                dict(
                    path=[action, name],
                    actions=[],
                    state=dict(harvest=amount(baskets, "baskets"), elapsed=amount(days, "days")),
                )
            )
    tree = Paths.model_validate(dict(tree.model_dump(), positions=positions))
    report = s.remember(tree)
    return s, dict(q, tree=report.receipt)


def test_same_count_different_frontier():
    s, tree, q = setup()
    r = ask(s, q)
    assert r.status == "split" and r.cover_all == []
    assert r.exclusive == ["radish", "squash"]
    assert r.options[0].lost_if_removed == 1 and r.options[0].unavailable.path == ["squash"]
    capped = ask(s, q, objectives=[dict(HARVEST, target=amount(4, "baskets")), DAYS])
    assert capped.status == "partial_cover" and capped.cover_all == ["radish"]
    example = capped.options[1].example
    assert example.actual["harvest"].value == 6 and example.counted["harvest"].value == 4
    assert r.receipt != capped.receipt
    # External tree and reply mutations must not taint the saved snapshot.
    tree.positions[-1].state.clear()
    example.actual.clear()
    assert ask(s, q).receipt == r.receipt


def test_exclusive_is_not_required_for_a_split():
    a, b, c = (4, 1), (5, 2), (6, 3)
    s, q = play({"x": [a, b], "y": [b, c], "z": [a, c]})
    r = ask(s, q)
    assert r.status == "split" and r.efficient == 3
    assert r.cover_all == r.exclusive == []
    assert all(p.lost_if_removed == 0 and p.unavailable for p in r.options)


def test_one_owner_may_cover_everything():
    a, b = (4, 1), (6, 3)
    s, q = play({"x": [a, b], "y": [a], "z": [b]})
    r = ask(s, q)
    assert r.status == "partial_cover" and r.cover_all == ["x"]
    assert not r.exclusive
    assert not r.options[0].unavailable and r.options[1].unavailable


def test_equal_fronts_hide_dominated_results():
    s, q = play({"x": [(5, 1), (4, 2)], "y": [(5, 1)]})
    r = ask(s, q)
    assert r.status == "same_frontier" and not r.exclusive
    assert (r.distinct, r.efficient) == (2, 1)


def test_equal_vectors_can_hide_failure():
    s, q = play({"x": [(4, 1), (4, 1), (2, 1)], "y": [(4, 1)]})
    r = ask(s, q)
    assert r.status == "same_outcomes" and r.cover_all == ["x", "y"]
    a, b = r.options
    assert a.eligible == 2 and a.distinct == b.distinct == 1 and a.missed == 1
    assert a.failure_path == ["x", "next2"] and b.failure_path is None
    assert ask(s, q, include="all").status == "same_frontier"


def test_cap_can_be_floor_when_smaller_is_better():
    s, q = play({"x": [(4, -2)], "y": [(4, -5)]})
    assert ask(s, q).exclusive == ["y"]
    r = ask(s, q, objectives=[dict(DAYS, target=amount(-1, "days"))])
    assert r.status == "same_outcomes"
    assert r.options[0].example.actual["elapsed"].value == -2
    assert r.options[0].example.counted["elapsed"].value == -1


def test_no_eligible_forced_and_terminal():
    s, q = play({"x": [(2, 1)], "y": [(3, 4)]})
    r = ask(s, q)
    assert r.status == "no_eligible" and r.distinct == r.efficient == 0
    assert all(not row.example and not row.unavailable for row in r.options)
    assert ask(s, q, include="all").status == "split"
    assert ask(s, q, focus=["x", "next0"]).status == "terminal"
    assert ask(s, q, focus=["x"]).status == "single_action"
    s, q = play({"x": [(4, 1)], "y": [(2, 4)]})
    r = ask(s, q)
    assert r.status == "one_eligible" and r.options[1].eligible == 0
    assert r.options[1].unavailable.path == ["x", "next0"]


def test_focus_cannot_import_a_better_sibling():
    s, q = play({"x": [(4, 1), (6, 3)], "y": [(9, 1)]})
    assert ask(s, q).cover_all == ["y"]
    r = ask(s, q, focus=["x"])
    assert r.status == "split" and r.exclusive == ["next0", "next1"]


@pytest.mark.parametrize("control", ["unknown", "chance_or_opponent"])
def test_decline_unconfirmed_control(control):
    s, _, q = setup()
    r = ask(s, q, control=control)
    assert r.status == "unconfirmed_control" and r.distinct is None and not r.options


@pytest.mark.parametrize(
    "change",
    [
        {"control": "bot"},
        {"control": True},
        {"focus": "left"},
        {"url": "file"},
        {"objectives": []},
        {"objectives": [HARVEST, HARVEST]},
        {"objectives": [dict(HARVEST, target=amount(1, "days"))]},
        {"objectives": [dict(DAYS, target=amount(True, "days"))]},
        {"objectives": [dict(DAYS, target=amount(1.0, "days"))]},
        {"objectives": [dict(DAYS, target=amount(-(2**53), "days"))]},
        {"objectives": [HARVEST, DAYS, dict(DAYS, field="late")]},
    ],
)
def test_reject_ambiguous_queries(change):
    with pytest.raises(ValidationError):
        Comparison.model_validate({**question("a" * 64, "b" * 64, "both"), **change})


def test_holds_on_an_unobserved_action_or_menu():
    s, tree, q = setup("unknown")
    result = ask(s, q)
    assert result.status == "incomplete" and result.next_check == ["squash"]
    assert result.missing == "untried action" and not result.options
    raw = tree.model_dump()
    raw["positions"][0].pop("actions")
    tree = s.remember(Paths.model_validate(raw))
    result = ask(s, q, tree=tree.receipt)
    assert result.status == "incomplete" and result.next_check == []
    assert result.missing == "unconfirmed action set"


def test_required_measurement_scope():
    s, tree, q = setup()
    raw = tree.model_dump()
    state = raw["positions"][-1]["state"]
    state["harvest"]["value"] = 3
    del state["elapsed"]
    q["tree"] = s.remember(Paths.model_validate(raw)).receipt
    assert ask(s, q).status == "one_eligible"
    assert ask(s, q, include="all").missing == "missing elapsed"
    assert ask(s, q, include="all", objectives=[HARVEST]).status == "partial_cover"
    state["elapsed"] = False
    newer = s.remember(Paths.model_validate(raw)).receipt
    r = ask(s, q, tree=newer, include="all")
    assert r.missing == "type mismatch for elapsed" and r.next_check == ["squash"]


def test_four_receipts_and_changed_build():
    s, tree, q = setup()
    raw = tree.model_dump()
    for n in range(7, 11):
        raw["positions"][2]["state"]["harvest"]["value"] = n
        receipt = s.remember(Paths.model_validate(raw)).receipt
    assert s.trees.keys() == s.samples.keys() and len(s.samples) == 4
    with pytest.raises(ValueError, match="Unknown playtest"):
        ask(s, q)
    with pytest.raises(ValueError, match="Unknown playtest"):
        s.ask(Question(revision=s.version, tree=q["tree"], menu=["radish", "squash"]))
    assert ask(s, q, tree=receipt).status == "split"
    with pytest.raises(ValueError, match="Focus must"):
        ask(s, q, tree=receipt, focus=["tomato"])
    s.set_brief(SetBrief(brief=brief("new"), previous=s.version))
    assert not s.samples and not s.trees
    with pytest.raises(ValueError, match="latest brief"):
        ask(s, q, tree=receipt)


def test_long_frontier_and_unsupported_weighted_optimum():
    points = {(i, -i) for i in range(2048)}
    assert efficient(points) == points
    # A strictly interior point no positive linear weight can select.
    assert efficient({(0, 4), (1, 1), (4, 0), (1, 0)}) == {(0, 4), (1, 1), (4, 0)}
    assert efficient({(1,), (2,)}) == {(2,)}
    assert not efficient(set())


def test_differential_smoke():
    assert run(16)["checks"]["permuted"] == 32

"""Compare the controller with policy enumeration and inspect edits by trace, never node IDs."""

import asyncio
from itertools import product

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio.bounded_choice import bounded
from funatlas.studio.choice_tree import ChoiceStudy, Node, Scenario, explore
from funatlas.studio.decision_changes import Edit, Impact, compare
from funatlas.studio.investigation_mcp import server
from research.maker_workflows.decisions.enumerate_policies import certify, enumerate_actions, mixed
from tests.studio import test_evidence_brief as source

dataset = source.dataset
setup = source.setup


def switches(delay=1, visible=False, alter=False):
    def build(signal):
        def observe(path):
            if len(path) < delay:
                return (signal if not path else "walk", ("next",))
            if len(path) == delay:
                return (signal if visible else "gate", ("left", "right"))
            return "win" if path[-1] == signal or alter else "loss"

        return explore(signal, observe)

    return ChoiceStudy(scenarios=[build("left"), build("right")])


@pytest.mark.parametrize("delay", [1, 2, 7, 31])
def test_history_gap(delay):
    study = switches(delay)
    for i in {0, delay - 1, delay, 32}:
        answer = bounded(study, i)
        assert answer.full_history.lower == 2
        expected = 2 if i >= delay else 1
        assert answer.restricted.lower == answer.restricted.upper == expected
        assert answer.cost_of_forgetting.lower == 2 - expected
        assert bool(answer.example) == (expected == 1)
        assert certify(study, answer, (expected, expected))
        if i == 0:
            limited = bounded(study, i, budget=1)
            assert not limited.demonstrated.solved and limited.restricted.upper == 2
        edit = Edit(
            before=study, after=switches(delay, True), previous=i, preserve=["menus", "outcomes"]
        )
        diff = compare(edit)
        assert diff.changes == dict(menus=0, signals=2, outcomes=0)
        assert diff.first_change["signals"].prefix.moves == ["next"] * delay
        assert not diff.violations
        assert diff.change_in_restricted.lower == 2 - expected
        assert (
            compare(Edit(before=edit.after, after=study, previous=i)).change_in_restricted.upper
            == expected - 2
        )


def test_repeated_information_can_prevent_winning_in_a_single_game():
    game = Scenario(
        name="stairs",
        nodes=[
            Node(seen="landing", moves={"go": 1, "leave": 2}),
            Node(seen="landing", moves={"go": 3, "leave": 4}),
            Node(outcome="loss"),
            Node(outcome="loss"),
            Node(outcome="win"),
        ],
    )
    study = ChoiceStudy(scenarios=[game])
    r = bounded(study)
    assert r.full_history.lower == 1 and r.restricted.upper == 0
    assert r.example.first == r.example.second
    assert (r.example.first_step, r.example.second_step) == (1, 2)
    assert bounded(study, 1).restricted.lower == 1


def test_unknown_branch_cannot_establish_a_benefit():
    def ending(outcome):
        return ChoiceStudy(scenarios=[Scenario(name="r", nodes=[Node(outcome=outcome)])])

    outcome = compare(Edit(before=ending("loss"), after=ending("unknown")))
    assert outcome.result == "uncertain"
    assert outcome.after.unknown == 1
    assert outcome.change_in_restricted.lower == 0 and outcome.change_in_restricted.upper == 1
    assert outcome.after.search_complete
    assert (
        compare(Edit(before=ending("loss"), after=ending("win"), preserve=["outcomes"])).result
        == "protected_change"
    )


def test_reorder_and_protect():
    a = switches()
    permuted = ChoiceStudy(scenarios=list(reversed(a.scenarios)))
    r = compare(Edit(before=a, after=permuted, preserve=["menus", "outcomes", "signals"]))
    assert not r.violations and not r.first_change and r.result == "unchanged"
    moves = switches()
    flip = moves.scenarios[0].nodes[1].moves
    flip["other"] = flip.pop("right")
    r = compare(Edit(before=a, after=moves, preserve=["menus", "outcomes"]))
    assert r.violations == ["menus", "outcomes"] and r.result == "protected_change"
    assert r.changes == dict(menus=1, outcomes=2, signals=0)
    assert r.after.restricted.lower == 2
    r = compare(Edit(before=a, after=switches(alter=True), preserve=["outcomes"]))
    assert r.violations == ["outcomes"]
    assert r.change_in_restricted.lower == 1


def test_validate_edit_and_policy_limit():
    a = switches()
    with pytest.raises(ValidationError):
        Edit(before=a, after=ChoiceStudy(scenarios=a.scenarios[:1]))
    with pytest.raises(ValidationError):
        Edit(before=a, after=a, preserve=["menus", "menus"])
    for args in (dict(previous=33), dict(previous=True), dict(budget=0), dict(budget=99999)):
        with pytest.raises(ValueError):
            bounded(a, **args)
    invalid = Edit(before=a, after=switches(visible=True))
    invalid.after.scenarios[0].nodes[1].moves.clear()
    with pytest.raises(ValidationError):
        compare(invalid)


def test_enumerated_controllers_and_budget():
    for sample in mixed(65, seed=26031):
        for k, b in product((0, 1, 4), (1, 512)):
            goal, policies = enumerate_actions(sample, k)
            report = bounded(sample, k, budget=b)
            assert policies >= 1
            solved = certify(sample, report, goal)
            if b == 512:
                assert solved


def test_tool_smoke(setup):
    finder, path = setup
    edit = Edit(before=switches(), after=switches(visible=True), preserve=["menus", "outcomes"])

    async def probe():
        async with Client(server(finder.lib, path)) as client:
            request = {"edit": edit.model_dump()}
            result = await client.call_tool("compare_decision_paths", request)
            assert not result.is_error
            assert Impact.model_validate(result.structured_content) == compare(edit)
            for payload in (
                dict(request, extra=True),
                {"edit": dict(edit.model_dump(), filename="bad")},
            ):
                invalid = await client.call_tool("compare_decision_paths", payload)
                assert invalid.is_error

    asyncio.run(probe())

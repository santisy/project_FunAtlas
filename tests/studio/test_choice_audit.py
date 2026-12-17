"""Conditional proofs must not infer a player's observations from hidden game state."""

import asyncio

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio import choice_mcp, gateway
from funatlas.studio.choice_audit import Bounds, inspect
from funatlas.studio.choice_tree import ChoiceStudy, Node, Route, Scenario, explore
from research.maker_workflows.synthesis.choice_oracle import check, study
from tests.studio import test_evidence_brief as sources

dataset = sources.dataset
setup = sources.setup


def gate(name, opening="closed", unknown=False):
    def walk(path):
        if not path:
            return opening, ["west", "east"]
        if path[0] == name:
            return "win"
        return "unknown" if unknown else "loss"

    return explore(name, walk)


def test_no_omniscient_advice_or_unearned_rescue():
    request = ChoiceStudy(
        scenarios=[gate("west"), gate("east")], follow=Route(scenario="west", moves=["east"])
    )
    result = inspect(request)
    assert result.visible == Bounds(lower=1, upper=1)
    assert result.hindsight == Bounds(lower=2, upper=2)
    assert result.conflict.prefix == []
    assert result.conflict.ruled_out == {"west": ["east"], "east": ["west"]}
    assert result.replay.lost_opportunity == 1
    assert result.replay.winning_line.moves == ["west"]
    check(request, result)
    change = ChoiceStudy(scenarios=[gate("west", "blue"), gate("east", "gold")])
    better = inspect(change)
    assert better.visible.lower == 2 and not better.conflict and better.identity != result.identity
    check(change, better)


def test_observable_state_includes_prior_information_and_available_actions():
    games = []
    for name in ("west", "east"):

        def observe(path, target=name):
            if not path:
                return target, ["advance"]
            if len(path) == 1:
                return "gate", ["west", "east"]
            return "win" if path[1] == target else "loss"

        games.append(explore(name, observe))
    result = inspect(ChoiceStudy(scenarios=games))
    assert result.visible.lower == 2 and result.conflict is None
    other = explore("other", lambda p: "win" if p else ("closed", ["wait"]))
    assert inspect(ChoiceStudy(scenarios=[gate("west"), other])).visible.lower == 2


def test_a_local_conflict_can_be_avoided():
    games = []
    for name in ("west", "east"):

        def observe(path, target=name):
            if not path:
                return "start", ["wait", "rush"]
            if path == ("rush",):
                return "blind", ["west", "east"]
            return "win" if path[0] == "wait" or path[-1] == target else "loss"

        games.append(explore(name, observe))
    request = ChoiceStudy(scenarios=games)
    result = inspect(request)
    assert result.conflict.prefix == ["rush"]
    assert result.visibility_cost.upper == 0 and result.visible.lower == 2
    check(request, result)


def test_unknown_leaves_cannot_prove_a_loss_or_contradiction():
    data = ChoiceStudy(
        scenarios=[gate("west"), gate("east", unknown=True)],
        follow=Route(scenario="east", moves=["west"]),
    )
    out = inspect(data)
    assert out.unknown == 1 and out.visible == Bounds(lower=1, upper=2)
    assert out.replay.possible == Bounds(lower=0, upper=1)
    assert not out.conflict and not out.replay.lost_opportunity
    check(data, out)


def test_unreachable_initial_goal_is_not_a_player_mistake():
    dead = explore("one", lambda p: "loss" if p else ("start", ["advance"]))
    out = inspect(ChoiceStudy(scenarios=[dead], follow=Route(scenario="one", moves=["advance"])))
    assert out.visible.upper == 0 and not out.replay.winning_line
    assert out.replay.lost_opportunity is None


@pytest.mark.parametrize(
    "nodes",
    [
        [dict(outcome="loss"), dict(outcome="win")],
        [dict(seen="root", moves={"a": 1, "b": 1}), dict(outcome="win")],
        [dict(seen="root", moves={"a": 2}), dict(outcome="win")],
        [dict(seen="root", moves={"a": 1}), dict(seen="loop", moves={"b": 1})],
        [dict(seen="x", moves={"a": True}), dict(outcome="win")],
        [dict(moves={"a": 1}), dict(outcome="win")],
        [dict(seen="x", outcome="loss", moves={"a": 1}), dict(outcome="win")],
        [dict(seen="")],
        [dict(seen="untrusted\ncontent", moves={"a": 1}), dict(outcome="win")],
        [dict(outcome="win", source="bad")],
    ],
)
def test_malformed_tree(nodes):
    with pytest.raises(ValidationError):
        Scenario(name="bad", nodes=nodes)


def test_malformed_scenario_and_budget():
    x = gate("west")
    with pytest.raises(ValueError):
        ChoiceStudy(scenarios=[x, x])
    for scenario, action in (("west", "bad"), ("east", "west")):
        with pytest.raises(ValueError):
            ChoiceStudy(scenarios=[x], follow=Route(scenario=scenario, moves=[action]))
    for moves in ("left", ["x", "x"], ["a", "b"], ["x"]):
        with pytest.raises(ValueError):
            explore("bad", lambda _, m=moves: ("start", m), budget=2)
    with pytest.raises(ValueError):
        explore("bad", lambda _: ("start", ["x"]))
    s = ChoiceStudy(scenarios=[x])
    x.nodes.append(Node(outcome="loss"))
    with pytest.raises(ValueError):
        inspect(s)


def test_synthetic_exhaustive_reference():
    for seed in range(128):
        sample = study(seed)
        check(sample, inspect(sample))


def test_mcp_rejects_scripts_and_conflicting_replays(setup):
    finder, _ = setup
    server = gateway.server(finder.lib, None)
    choice_mcp.register(server)
    request = ChoiceStudy(scenarios=[gate("west"), gate("east")])

    async def use():
        async with Client(server) as client:
            args = request.model_dump()
            for item in (
                dict(study=args, script="bad"),
                dict(study={**args, "script": "bad"}),
                dict(study={**args, "follow": dict(scenario="west", moves=["jump"])}),
            ):
                failed = await client.call_tool("inspect_choice_space", item)
                assert failed.is_error
            got = await client.call_tool("inspect_choice_space", {"study": args})
            assert not got.is_error
            assert got.structured_content == inspect(request).model_dump()

    asyncio.run(use())

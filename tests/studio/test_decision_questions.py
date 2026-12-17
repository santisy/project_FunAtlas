"""Distinguish a decision that can wait from a safe common edit and an impossible test."""

import asyncio
from copy import deepcopy

import pytest
from mcp import Client
from mcp.server import MCPServer
from pydantic import ValidationError

from funatlas.studio import probe_mcp
from funatlas.studio.design_probes import Request
from funatlas.studio.probe_choice import advise

TABLE = dict(
    goal="Restore a missing confirmation without charging twice.",
    build="barge-two",
    edits={
        "defer": "Return only after saving.",
        "block": "Block the second click.",
        "refresh": "Refresh after sleep.",
    },
    scenarios={
        "wake": dict(assumption="The saved order hides when waking.", acceptable=["refresh"]),
        "write": dict(assumption="The order never reaches storage.", acceptable=["defer"]),
        "repeat": dict(assumption="The second click undoes the order.", acceptable=["block"]),
    },
    budget=3,
    probes={
        "trace": dict(
            instruction="Capture the full event trace.",
            cost=5,
            possible={"wake": ["stale"], "write": ["missing"], "repeat": ["two"]},
        ),
        "offline": dict(
            instruction="Retry in airplane mode.",
            cost=1,
            possible={"wake": ["ok", "late"], "write": ["ok", "late"], "repeat": ["ok"]},
        ),
        "reload": dict(
            instruction="Read the saved order on disk.",
            cost=1,
            possible={"wake": ["present"], "write": ["empty"], "repeat": ["empty"]},
        ),
        "count": dict(
            instruction="Count accepted input events.",
            cost=2,
            possible={"wake": ["one", "two"], "write": ["one"], "repeat": ["two"]},
        ),
    },
)


def test_cheaper_first_step_breaks_a_worst_case_tie_with_overlapping_results():
    first = advise(Request(plan=TABLE))
    assert first.status == "test" and first.required_budget == 3
    assert first.next_step.probe == "reload"
    assert first.next_step.outcomes["present"].compatible_edits == ["refresh"]
    assert first.next_step.outcomes["empty"].next_probe == "count"
    retry = dict(
        plan=TABLE, identity=first.identity, observed=[dict(probe="reload", outcome="empty")]
    )
    second = advise(Request(**retry))
    assert second.remaining_budget == 2 and second.next_step.probe == "count"
    retry["observed"].append(dict(probe="count", outcome="two"))
    final = advise(Request(**retry))
    assert final.status == "ready" and final.compatible_edits == ["block"]
    assert final.remaining_budget == final.required_budget == 0
    retry["observed"][-1]["outcome"] = "unseen"
    invalid = advise(Request(**retry))
    assert invalid.status == "contradiction" and not invalid.surviving
    assert invalid.compatible_edits == [] and invalid.next_step is None


def test_budget_and_three_way_irreducible_witness():
    plan = deepcopy(TABLE)
    plan["budget"] = 2
    result = advise(Request(plan=plan))
    assert (
        result.status == "over_budget" and result.required_budget == 3 and result.next_step is None
    )
    plan["probes"] = {"offline": plan["probes"]["offline"]}
    for key, name in zip(("wake", "write", "repeat"), ("defer", "block", "refresh"), strict=True):
        plan["scenarios"][key]["acceptable"].append(name)
    result = advise(Request(plan=plan))
    assert result.status == "indistinguishable" and sorted(result.conflict) == sorted(
        plan["scenarios"]
    )
    plan["scenarios"]["wake"]["acceptable"].append("block")
    result = advise(Request(plan=plan))
    assert result.status == "ready" and result.compatible_edits == ["block"]
    assert result.next_step is None


def test_input_guard_and_identity_change():
    expected = advise(Request(plan=TABLE)).identity
    for patch in (
        {"build": "barge-three"},
        {"budget": 5},
        {"edits": {**TABLE["edits"], "block": "Ignore every click."}},
    ):
        with pytest.raises(ValidationError):
            Request(plan={**TABLE, **patch}, identity=expected)
    record = dict(probe="count", outcome="one")
    for observations in (
        [record, record],
        [dict(probe="trace", outcome="two")],
        [dict(probe="missing", outcome="two")],
    ):
        with pytest.raises(ValidationError):
            Request(plan=TABLE, identity=expected, observed=observations)
    with pytest.raises(ValidationError):
        Request(plan=TABLE, observed=[record])
    for override in (dict(cost=0), dict(cost=True), dict(possible={"wake": ["late"]})):
        changed = deepcopy(TABLE)
        changed["probes"]["trace"].update(override)
        with pytest.raises(ValidationError):
            Request(plan=changed)


def test_mcp_replays_only_explicit_observations():
    async def run():
        server = MCPServer("diagnostic")
        probe_mcp.register(server)
        tool = "choose_design_probe"
        async with Client(server) as client:
            args = dict(request=dict(plan=TABLE))
            x = await client.call_tool(tool, args)
            assert x.structured_content["next_step"]["probe"] == "reload"
            assert (await client.call_tool(tool, dict(**args, unknown=1))).is_error
            step = dict(
                plan=TABLE,
                identity=x.structured_content["identity"],
                observed=[{"probe": "reload", "outcome": "present"}],
            )
            y = await client.call_tool(tool, {"request": step})
            assert y.structured_content["compatible_edits"] == ["refresh"]
            assert (await client.call_tool(tool, args)).structured_content == x.structured_content

    asyncio.run(run())

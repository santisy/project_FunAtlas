"""Dominance, ties, hidden circumstances and the live local MCP schema."""

import asyncio
from fractions import Fraction

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio.action_tradeoffs import Tradeoff, inspect_tradeoffs
from funatlas.studio.investigation_mcp import server
from tests.studio import test_evidence_brief as source

dataset = source.dataset
setup = source.setup
PARAMS = dict(axes=["mail", "fuel"], horizon="one turn")
SAMPLE = dict(name="lake", seen="junction", options=dict(red=[4, 0], blue=[0, 4], gray=[1, 1]))


def lookup(*rows):
    study = Tradeoff.model_validate(dict(**PARAMS, samples=rows))
    report = inspect_tradeoffs(study)
    assert len(report.menus) == 1
    return {r.action: r for r in report.menus[0].options}


def test_nondominated_never_best_and_a_single_point_tie():
    options = dict(SAMPLE["options"], same=[2, 2], worse=[0, 1])
    result = lookup(dict(SAMPLE, options=options))
    assert not result["gray"].possible_mean and "same" in result["gray"].dominated_by
    assert result["red"].guaranteed_each.lower == "1/2"
    assert result["blue"].guaranteed_each.upper == "1/2"
    assert result["same"].possible_each.lower == result["same"].possible_each.upper == "1/2"
    assert not result["same"].possible_each.strict_witness
    assert not result["worse"].possible_each and "blue" in result["worse"].dominated_by
    assert not lookup(SAMPLE)["gray"].possible_mean and not lookup(SAMPLE)["gray"].dominated_by


def test_visible_and_hindsight_optima():
    rain = dict(name="rain", seen="sky", options=dict(go=[3, 3], stop=[1, 1]))
    sun = dict(name="sun", seen="sky", options=dict(go=[0, 0], stop=[1, 1]))
    result = lookup(rain, sun)
    assert result["go"].guaranteed_mean.strict_witness == "1/2"
    assert result["stop"].strict_in_one_case.scenario == "sun"
    assert not result["go"].possible_each and not result["stop"].possible_mean
    extra = dict(sun, name="third", options={**sun["options"], "rest": [2, -3]})
    req = Tradeoff.model_validate(dict(**PARAMS, samples=[rain, dict(sun, seen="clear"), extra]))
    assert len(inspect_tradeoffs(req).menus) == 3
    assert inspect_tradeoffs(req) == inspect_tradeoffs(
        req.model_copy(update={"samples": list(reversed(req.samples))})
    )


def test_uncertain_bounds_exact_fractions_and_identical_actions():
    opts = dict(calm=[-2, 9], rush=dict(low=[3, -5], high=[6, 1]), equal=[-2, 9])
    results = lookup(dict(SAMPLE, options=opts))
    assert results["rush"].possible_each.lower == "1/2"
    assert Fraction(results["rush"].guaranteed_mean.lower) == Fraction(14, 19)
    assert not results["equal"].guaranteed_mean.strict_witness
    assert not results["calm"].strict_in_one_case
    assert not results["calm"].dominated_by


@pytest.mark.parametrize(
    "invalid",
    [
        dict(samples=[]),
        dict(axes=["mail", "mail"]),
        dict(horizon=" "),
        dict(samples=[SAMPLE, SAMPLE]),
        dict(samples=[dict(SAMPLE, seen=" ")]),
        dict(samples=[dict(SAMPLE, options={"red": [1, 2]})]),
        dict(samples=[dict(SAMPLE, options={"red": [True, 1], "blue": [0, 2]})]),
        dict(
            samples=[dict(SAMPLE, options={"red": {"low": [0, 1], "high": [2, 0]}, "blue": [0, 2]})]
        ),
        dict(samples=[dict(SAMPLE, name=str(i), seen=str(i)) for i in range(22)]),
    ],
)
def test_reject_bad_cases(invalid):
    with pytest.raises(ValidationError):
        Tradeoff.model_validate({**PARAMS, "samples": [SAMPLE], **invalid})


def test_actual_tool_output(setup):
    finder, path = setup

    async def run():
        async with Client(server(finder.lib, path)) as client:
            api = {t.name: t for t in (await client.list_tools()).tools}
            item = api["inspect_tradeoffs"]
            assert item.annotations.read_only_hint and not item.annotations.open_world_hint
            request = dict(study=dict(**PARAMS, samples=[SAMPLE]))
            result = await client.call_tool("inspect_tradeoffs", request)
            assert not result.is_error, result.content
            expected = inspect_tradeoffs(Tradeoff.model_validate(request["study"]))
            assert result.structured_content == expected.model_dump(mode="json")
            assert (
                await client.call_tool("inspect_tradeoffs", dict(**request, aim="fake"))
            ).is_error

    asyncio.run(run())

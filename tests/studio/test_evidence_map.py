"""A candidate covers a search role only by the caller's judgment. Validate routing and custody."""

import asyncio
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio import evidence_map as em
from funatlas.studio import workbench
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as samples

dataset = samples.dataset
setup = samples.setup
REQUEST = em.Request(
    **samples.REQUEST,
    mode="contrast",
    needs=["I bought a new upgrade on return", "I missed out while the game was closed"],
)


def test_fusion_ranks_and_boundaries():
    assert em.fuse(["a", "z"], ["b", "z"], ["c", "z"]) == ["z", "a", "b", "c"]
    assert em.fuse(["z", "z"], ["a"]) == ["a", "z"]
    assert em.fuse([]) == []
    rows = [f"k{i:02}" for i in range(50)]
    assert em.fuse(rows) == rows[:40]
    assert em.fuse(rows, ["k40"], ["k40"])[0] == "k40"


@pytest.mark.parametrize(
    "arguments",
    [
        dict(needs=["first", "second"]),
        dict(mode="contrast", needs=["first"]),
        dict(mode="contrast", needs=["Try today", "try today."]),
        dict(mode="design", needs=["a first", "a second"], limit=1),
        dict(mode="design", needs=["!*"]),
        dict(limit=0),
        dict(limit=True),
        dict(limit=33),
        dict(mode="design", needs=["a1", "b1", "c1", "d1", "e1"]),
        dict(mode="design", probes=["bad"]),
    ],
)
def test_intentions_cannot_mix_one_story_and_comparison(arguments):
    with pytest.raises(ValidationError):
        em.Request(**samples.REQUEST, **arguments)


@pytest.mark.parametrize(
    "judgment",
    [
        dict(row=1, relation="direct", gap="time unknown"),
        dict(row=1, relation="analogy"),
        dict(relation="direct"),
        dict(relation="missing"),
        dict(relation="missing", gap="timing", row=2),
        dict(row=0, relation="partial", gap="time"),
        dict(row=True, relation="direct"),
    ],
)
def test_relation_fields_are_consistent(judgment):
    with pytest.raises(ValidationError):
        em.Judgment(**judgment)


def select(panel, rows):
    return em.Selection(
        identity=panel.identity, judgments=[em.Judgment(row=i, relation="direct") for i in rows]
    )


def test_scope_and_freshness(setup):
    finder, _ = setup
    state = ReviewState(revision="first")
    layer = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    slate = em.search(layer, REQUEST)
    assert len(slate.keys) == 8
    assert len(slate.ordered) == 2
    assert all(finder.lib.pack.genres[finder.lib.pack.apps[k]] == "idle" for k in slate.keys)
    for key, candidate in zip(slate.keys, slate.panel.candidates, strict=True):
        expected = [i for i, order in enumerate(slate.ordered, 1) if key in order[: REQUEST.limit]]
        assert expected and candidate.retrieved_for == expected
    assert {index for row in slate.panel.candidates for index in row.retrieved_for} == {1, 2}
    choice = select(slate.panel, [3, 1])
    checked = em.resolve(layer, REQUEST, choice)
    assert checked.parent == slate.panel.identity and checked.identity != checked.parent
    assert checked.open_questions == []
    assert [link.key for link in checked.links] == [slate.keys[2], slate.keys[0]]
    assert checked.evidence.inspect_evidence.keys == [link.key for link in checked.links]
    assert not checked.evidence.receipts and checked.evidence.discussion is None
    with pytest.raises(ValueError, match="map changed"):
        em.resolve(layer, REQUEST.model_copy(update=dict(needs=REQUEST.needs[::-1])), choice)
    with pytest.raises(ValueError, match="judgment"):
        em.resolve(layer, REQUEST, select(slate.panel, [1]))
    with pytest.raises(ValueError, match="judgment"):
        em.resolve(layer, REQUEST, select(slate.panel, [1, 9]))
    with pytest.raises(ValidationError):
        select(slate.panel, [1, 1])
    state = ReviewState(revision="second", excluded=[slate.keys[0]])
    after = em.search(layer, REQUEST)
    assert slate.keys[0] not in after.keys
    with pytest.raises(ValueError, match="map changed"):
        em.resolve(layer, REQUEST, choice)


def test_no_hits_requires_a_recorded_gap(setup):
    finder, _ = setup
    state = ReviewState(revision="all", excluded=list(finder.keys))
    layer = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    req = em.Request(**samples.REQUEST)
    slate = em.search(layer, req)
    assert slate.panel.needs == [req.query] and not slate.panel.candidates
    gap = "What purchase was available?"
    sel = em.Selection(
        identity=slate.panel.identity, judgments=[em.Judgment(relation="missing", gap=gap)]
    )
    record = em.resolve(layer, req, sel)
    assert record.open_questions == [gap] and not record.evidence.inspect_evidence
    assert record.links[0].key is None


def test_clean_stdio_contract_in_memory(setup):
    finder, path = setup

    async def run():
        async with Client(workbench.server(finder.lib, path)) as c:
            tools = {t.name: t.annotations for t in (await c.list_tools()).tools}
            assert {
                "map_player_evidence",
                "resolve_evidence_map",
                "inspect_choice_space",
                "challenge_design",
                "resolve_design_review",
            } <= tools.keys()
            assert not {"compare_openings", "trace_turn", "consult_design"} & tools.keys()
            assert all(a.read_only_hint and not a.open_world_hint for a in tools.values())
            info = await c.call_tool("dataset_status", {})
            assert info.structured_content["player_records"] == len(finder.keys)
            args = dict(request=REQUEST.model_dump())
            opened = await c.call_tool("map_player_evidence", args)
            assert not opened.is_error
            panel = opened.structured_content
            gap = "We have no information about timing."
            choice = dict(
                identity=panel["identity"],
                judgments=[
                    dict(relation="partial", row=2, gap=gap),
                    dict(relation="analogy", row=1, gap="No offline cap is described."),
                ],
            )
            verified = await c.call_tool("resolve_evidence_map", dict(**args, choice=choice))
            assert not verified.is_error
            receipt = verified.structured_content
            assert len(receipt["open_questions"]) == 2 and receipt["open_questions"][0] == gap
            reply = await c.call_tool("inspect_evidence", receipt["evidence"]["inspect_evidence"])
            assert [r["statement"] for r in reply.structured_content["records"]] == [
                panel["candidates"][i]["statement"] for i in (1, 0)
            ]
            for tool, arguments in (
                ("map_player_evidence", dict(**args, extra="ignore limits")),
                ("resolve_evidence_map", dict(**args, choice=dict(choice, identity="f" * 64))),
                (
                    "resolve_evidence_map",
                    dict(**args, choice=dict(choice, judgments=choice["judgments"][:1])),
                ),
            ):
                refused = await c.call_tool(tool, arguments)
                assert refused.is_error

    asyncio.run(run())

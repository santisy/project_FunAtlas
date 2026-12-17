"""Citations require visible rows, a current scope and an unmodified request."""

import asyncio
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio import player_panel as panel
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import ReviewNote, ReviewState
from tests.studio import test_evidence_brief as samples

REQUEST = samples.REQUEST
dataset = samples.dataset
setup = samples.setup


@pytest.mark.parametrize("probes", [[], ["short"], ["long break", "active evening"]])
def test_observations_are_addressable_and_ordered(setup, probes):
    finder, _ = setup
    req = panel.Request(**REQUEST, probes=probes)
    preview = panel.read(finder, req)
    assert 2 < len(preview.entries) <= 32
    chosen = [len(preview.entries), 1]
    result = panel.choose(
        finder, req, panel.Choice(identity=preview.identity, mode="design", rows=chosen)
    )
    assert not result.receipts and result.discussion is None
    assert all(row.selected for row in result.observations)
    assert len({row.document for row in result.observations}) == 2
    assert [obs.statement for obs in result.observations] == [
        preview.entries[i - 1].statement for i in chosen
    ]
    assert [row.key for row in result.observations] == result.inspect_evidence.keys
    assert all(r.genre == "idle" for r in result.observations)
    assert all(r.row == i + 1 for i, r in enumerate(preview.entries))


def test_session_snapshot_and_reranked_rows_cannot_be_substituted(setup):
    finder, _ = setup
    state = ReviewState(revision="first")
    active = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    req = panel.Request(**REQUEST, limit=3)
    initial = panel.read(active, req)
    choice = panel.Choice(identity=initial.identity, mode="contrast", rows=[1])
    partial = panel.choose(active, req, choice)
    assert "missing" in partial.limitations[-1]
    for edit in (
        {"limit": 2},
        {"query": "what about the other choice?"},
        {"probes": ["apply pressure"]},
    ):
        with pytest.raises(ValueError, match="panel changed"):
            panel.choose(active, req.model_copy(update=edit), choice)
    with pytest.raises(ValueError, match="panel changed"):
        panel.choose(active, req, choice.model_copy(update={"rows": [4]}))
    k = partial.observations[0].key
    state = ReviewState(
        revision="second",
        excluded=[k],
        notes={k: [ReviewNote(id="one", text="Hidden playtest note")]},
    )
    later = panel.read(active, req)
    assert initial.identity != later.identity
    assert "Hidden playtest" not in later.model_dump_json()
    assert initial.entries[0].statement not in {r.statement for r in later.entries}
    with pytest.raises(ValueError, match="panel changed"):
        panel.choose(active, req, choice)


@pytest.mark.parametrize(
    ("rows", "mode"),
    [
        ([0], "design"),
        ([33], "design"),
        ([True], "account"),
        (["2"], "contrast"),
        ([1, 1], "design"),
        ([1, 2], "account"),
        ([1, 2, 3], "contrast"),
        ([1], "fact"),
    ],
)
def test_rows_are_small_typed_and_distinct(rows, mode):
    with pytest.raises(ValidationError):
        panel.Choice(identity="f" * 64, mode=mode, rows=rows)


def test_no_live_tools_no_repeated_sources_and_no_state_on_abstention(setup):
    finder, path = setup
    req = panel.Request(**REQUEST)
    opened = panel.read(finder, req)
    choice = panel.Choice(identity=opened.identity, mode="account", rows=[])
    abstained = panel.choose(finder, req, choice)
    assert not abstained.observations and not abstained.inspect_evidence
    assert "No report" in abstained.limitations[-1]

    async def run():
        async with Client(panel.server(finder.lib, path)) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            assert (
                not {"prepare_player_brief", "consult_player_evidence", "consult_design"}
                & tools.keys()
            )
            for name in ("open_player_panel", "cite_player_reports"):
                assert tools[name].read_only_hint
                assert not tools[name].open_world_hint
            a = await client.call_tool("open_player_panel", {"request": REQUEST})
            assert not a.is_error
            assert a.structured_content["identity"] == opened.identity
            b = await client.call_tool(
                "cite_player_reports",
                {
                    "request": REQUEST,
                    "choice": dict(identity=opened.identity, mode="account", rows=[1]),
                },
            )
            assert not b.is_error and b.structured_content["observations"][0]["selected"]
            for data in (
                dict(request=REQUEST, bypass=True),
                dict(request=dict(**REQUEST, limit=0)),
            ):
                invalid = await client.call_tool("open_player_panel", data)
                assert invalid.is_error

    asyncio.run(run())

"""The maker may delegate selection but has to inspect and interpret the evidence."""

import asyncio
import json
from dataclasses import replace

import pytest
from mcp import Client

from funatlas.studio import player_desk
from funatlas.studio.evidence_search import Finder, Question
from funatlas.studio.revision_types import ReviewNote, ReviewState
from tests.studio import test_evidence_brief as samples

setup = samples.setup
dataset = samples.dataset
REQUEST = samples.REQUEST


def test_delegate_selects_only_once(setup):
    finder, _ = setup
    model = samples.Recorded({"brief-locate": {"keep": [5, 3], "gap": "a new query"}})
    q = Question(**REQUEST)
    brief = player_desk.shortlist(finder, q, model)
    local = player_desk.local(finder, player_desk.Local(**REQUEST))
    assert [x.key for x in brief.observations[:2]] == [local.observations[i].key for i in (4, 2)]
    assert [x.selected for x in brief.observations] == [True, True] + [False] * 6
    assert len(brief.receipts) == len(model.inputs) == 1
    assert len(brief.observations) == len({o.document for o in brief.observations}) == 8
    assert not brief.discussion and not brief.supplement


@pytest.mark.parametrize("keep", [[0], [1, 1], [33], ["3"], [1, 2, 3, 4, 5, 6, 7]])
def test_unverified_selection_never_changes_order(setup, keep):
    finder, _ = setup
    model = samples.Recorded({"brief-locate": {"keep": keep, "gap": None}})
    page = player_desk.shortlist(finder, Question(**REQUEST), model)
    local = player_desk.local(finder, player_desk.Local(**REQUEST))
    assert page.inspect_evidence == local.inspect_evidence
    assert not any(o.selected for o in page.observations) and "failed" in page.limitations[0]
    assert len(page.receipts) == len(model.inputs) == 1


def test_exclusions_before_dispatch_and_no_private_notes_in_input(setup):
    finder, _ = setup
    req = Question(**REQUEST)
    original = player_desk.local(finder, player_desk.Local(**REQUEST))
    r0, r1 = original.observations[:2]
    state = ReviewState(
        revision="changed",
        excluded=[r0.key],
        notes={
            r1.key: [ReviewNote(id="one", text="Sensitive project evidence", share_with_model=True)]
        },
    )
    current = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    model = samples.Recorded({"brief-locate": {"keep": [1], "gap": None}})
    page = player_desk.shortlist(current, req, model)
    assert len(model.inputs) == 1 and all(o.key != r0.key for o in page.observations)
    message = json.dumps(model.inputs)
    assert "Sensitive project evidence" not in message and r0.statement not in message
    state = ReviewState(excluded=list(finder.lib.pack.notes))
    assert not player_desk.shortlist(current, req, model).observations
    assert len(model.inputs) == 1


def test_registration_requires_explicit_provider(setup):
    finder, path = setup
    model = samples.Recorded({"brief-locate": {"keep": [1], "gap": None}})

    async def run():
        for handler in (None, model):
            async with Client(player_desk.server(finder.lib, path, handler)) as client:
                tools = {r.name: r for r in (await client.list_tools()).tools}
                assert not {"consult_design", "consult_player_evidence"} & tools.keys()
                assert {
                    "open_player_panel",
                    "gather_player_evidence",
                    "cite_player_reports",
                    "inspect_evidence",
                } <= tools.keys()
                assert ("locate_player_reports" in tools) == bool(handler)
                if not handler:
                    continue
                for bad in (
                    dict(question=REQUEST, debug=True),
                    dict(question=dict(**REQUEST, proposal="secret")),
                ):
                    reply = await client.call_tool("locate_player_reports", bad)
                    assert reply.is_error
                assert not model.inputs
                selected = await client.call_tool("locate_player_reports", {"question": REQUEST})
                assert not selected.is_error and len(model.inputs) == 1
                assert selected.structured_content["discussion"] is None

    asyncio.run(run())

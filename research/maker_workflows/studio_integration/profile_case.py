"""Exercise mandatory and optional tools together. Loaded only in the candidate workspace."""

import asyncio

import pytest
from mcp import Client

from funatlas.studio import compact_search, investigation_mcp
from tests.studio import test_case_search as cases
from tests.studio.test_decision_questions import TABLE

dataset = cases.dataset
setup = cases.setup
search = cases.search


def test_capabilities_match_tool_availability(setup, search, monkeypatch):
    finder, path = setup
    _, index, changes = search
    monkeypatch.setattr(compact_search, "load_context", lambda finder: finder.matrix)

    async def run():
        for scoped, enable in ((False, False), (False, True), (True, True), (True, False)):
            app = investigation_mcp.server(
                finder.lib, path, announcements=changes if enable else None, scoped=scoped
            )
            async with Client(app) as client:
                status = (await client.call_tool("dataset_status", {})).structured_content
                names = {x.name for x in (await client.list_tools()).tools}
                assert status["contextual_search"] == ("scoped" if scoped else "database")
                assert (status["announcement_records"] == len(index.keys)) == enable
                assert ("find_change_examples" in names) == enable
                assert "investigate_player_reports" not in names
                assert "compare_openings" not in names
                result = await client.call_tool(
                    "choose_design_probe", dict(request=dict(plan=TABLE))
                )
                assert result.structured_content["next_step"]["probe"] == "reload"
                if enable:
                    result = await client.call_tool(
                        "find_change_examples", dict(request=dict(query=cases.TOPIC))
                    )
                    page = result.structured_content
                    assert page["results"] and page["tag_procedure"] is None
                    assert page["inspect_evidence"]["edition"] == status["edition"]
                    assert len(page["inspect_evidence"]["keys"]) == 2 * len(page["results"])
                    assert all(
                        r["announcement"]["app"] == r["player"]["app"] for r in page["results"]
                    )

    asyncio.run(run())
    with pytest.raises(ValueError):
        investigation_mcp.server(finder.lib, path, announcements=path)

"""The optional research profile identifies its exact scope without consulting a model."""

import asyncio
from dataclasses import replace

from mcp import Client

from funatlas.studio.investigation_mcp import server
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_architecture_service as reference

dataset = reference.dataset
setup = reference.setup


def test_current_release_counts_and_revisions(setup):
    finder, path = setup
    current = [ReviewState()]
    lib = replace(finder.lib, reviews=lambda: current[-1])
    reader = reference.Reader()

    async def run():
        async with Client(server(lib, path)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert tools["dataset_status"].annotations.read_only_hint
            assert not tools["dataset_status"].annotations.open_world_hint
            initial = (await client.call_tool("dataset_status", {})).structured_content
            assert (
                initial["player_records"] == initial["available_player_records"] == len(finder.keys)
            )
            assert initial["hosted_route"] is None
            assert not initial["hosted_reader"] and not initial["token_search"]
            assert initial["edition"] == lib.edition and initial["dataset"] == lib.pack.revision
            current.append(ReviewState(revision="second", excluded=[finder.keys[0]] * 2))
            update = (await client.call_tool("dataset_status", {})).structured_content
            assert update["review_revision"] == "second"
            assert update["available_player_records"] == len(finder.keys) - 1
            assert update["excluded_player_records"] == 1
            assert (await client.call_tool("dataset_status", dict(query="extra"))).is_error
        async with Client(server(lib, path, route="follow", call=reader)) as client:
            hosted = (await client.call_tool("dataset_status", {})).structured_content
            assert hosted["hosted_reader"] and hosted["hosted_route"] == "follow"
            assert not reader.bodies

    asyncio.run(run())

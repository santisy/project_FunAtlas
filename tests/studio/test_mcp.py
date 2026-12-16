"""Validate real stdio serialization and the optional local feedback surface."""

import asyncio
import sys

import pytest
from mcp import Client, StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError

from funatlas.studio.mcp import TOOLS, checked_input, server
from funatlas.studio.notices import INPUT
from funatlas.studio.review import tickets

pytestmark = pytest.mark.db


def test_recoverable_tool_errors_never_echo_input():
    @checked_input
    def reject(value: str) -> None:
        raise ValueError(value)

    with pytest.raises(ToolError) as error:
        reject("Private note unrelated to a known validation rule")
    assert str(error.value) == INPUT


def test_read_only_stdio_surface(store):
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "funatlas.studio.mcp"],
            env={
                "FUNATLAS_SCHEMA": store.schema,
                "FUNATLAS_DB": store.dsn,
                "FUNATLAS_CACHE": str(store.cache),
            },
        )
        async with Client(params, read_timeout_seconds=30) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == TOOLS
            assert all(
                t.annotations.read_only_hint and not t.annotations.open_world_hint for t in tools
            )
            assert all(t.output_schema and t.input_schema for t in tools)
            result = await client.call_tool("browse_games", {"filters": {"title": "Wildfrost"}})
            assert not result.is_error
            item = result.structured_content
            assert item["games"][0]["app"] == 1811990
            query = await client.call_tool(
                "consult_design", {"question": {"query": "Unplayable opening hand and energy"}}
            )
            assert query.structured_content["plan"]["study"] == "opening"
            invalid = await client.call_tool(
                "inspect_evidence", {"keys": ["missing"], "edition": item["edition"]}
            )
            assert invalid.is_error
            assert "find_examples" in invalid.content[0].text
            wrong = await client.call_tool(
                "inspect_evidence", {"keys": ["missing"], "edition": "a" * 64}
            )
            assert wrong.is_error and "distinct keys" in wrong.content[0].text
            bad = await client.call_tool(
                "analyze_refresh", {"shop": {"pool": 1, "slots": 2, "cash": 0}}
            )
            assert bad.is_error
            impossible = {
                "energy": 0,
                "capacity": 2,
                "hand": [{"id": "sample", "cost": 2}],
                "goal": ["sample"],
            }
            valid = await client.call_tool("trace_turn", {"turn": impossible})
            assert not valid.is_error and valid.structured_content["extra_starting_energy"] == 2
            context = await client.call_tool(
                "consult_design",
                {
                    "question": {
                        "query": "My card",
                        "context": {"project": "secret", "build": "alpha", "cohort": "a"},
                    }
                },
            )
            assert context.is_error

    asyncio.run(check())


def test_feedback_session_has_no_operator_rights(library):
    async def check():
        async with Client(server(library, feedback=True)) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == TOOLS | {"submit_objection"}
            assert {t.name for t in tools if not t.annotations.read_only_hint} == {
                "submit_objection"
            }
            request = dict(
                edition=library.edition,
                study="opening",
                note="grid-patch05-c",
                concern="measurement",
                scope=dict(project="demo", build="alpha", cohort="other"),
            )
            ticket = await client.call_tool("submit_objection", {"objection": request})
            assert ticket.structured_content["status"] == "pending"
            assert ticket.structured_content["id"] in {t.id for t in tickets(library)}
            bad = await client.call_tool(
                "submit_objection", {"objection": request | {"status": "accepted"}}
            )
            assert bad.is_error

    asyncio.run(check())

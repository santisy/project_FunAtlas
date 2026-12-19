"""Start the real MCP module under a fresh home with no API keys, database or active edition."""

import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


def client(home, *args):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=["-m", "scripts.companion", *args],
            cwd=Path(__file__).resolve().parents[2],
            env={"HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"},
        ),
        read_timeout_seconds=90,
    )


async def use(c, name, **args):
    result = await c.call_tool(name, args)
    assert not result.is_error, result.content
    data = result.structured_content
    assert isinstance(data, dict)
    return data


def test_keyfree_profile_has_no_project_or_browser_access(tmp_path):
    async def steps():
        async with client(tmp_path) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert names == {
                "reference_guide",
                "read_design_question",
                "find_game",
                "inspect_evidence",
                "consult_design",
                "challenge_reference",
            }

    asyncio.run(steps())
    assert not list(tmp_path.rglob("*.sqlite3"))


def test_private_mcp_round_trip(tmp_path):
    async def steps():
        async with client(tmp_path, "--project", "seed") as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert {"project_history", "set_project_brief", "record_decision"} <= names
            assert "approve" not in names
            assert (
                await c.call_tool("consult_design", dict(question="example", project="red"))
            ).is_error
            guide = await use(c, "reference_guide")
            assert guide["references"] == 19329 and not guide["hosted_enabled"]
            assert (
                await c.call_tool(
                    "consult_design", dict(question="A public brief", send_to_flash=True)
                )
            ).is_error
            assert (
                await c.call_tool(
                    "consult_design", dict(question="A public brief", send_to_flash=1)
                )
            ).is_error
            start = await use(c, "project_history")
            fixed = {"goal": "Keep a planning choice", "rules": ["Do not speed up the harvest."]}
            await use(c, "set_project_brief", brief=fixed, revision=start["revision"])
            exact = await use(c, "find_game", title="Rusty's Retirement")
            assert exact["matches"][0]["app"] == 2666510
            a = await use(
                c,
                "consult_design",
                question="What changes after automatic sowing?",
                scope={"app": 2666510},
            )
            assert a["project_rules"]["rules"] == fixed["rules"]
            r = a["references"][0]
            opened = await use(c, "inspect_evidence", key=r["key"], receipt=r["receipt"])
            assert opened["evidence"]["statement"] == r["statement"]
            b = await use(
                c, "consult_design", previous=a["turn"], question="What about manual work?"
            )
            assert b["scope"]["app"] == 2666510 and b["previous"] == a["turn"]
            draft = dict(
                change="Show when a field becomes empty.",
                rationale="Explain the sowing trigger.",
                test="Predict whether the next order runs.",
                reconsider_if="More players mispredict.",
                references=[r["key"]],
            )
            saved = await use(c, "record_decision", decision=draft, turn=a["turn"])
            assert saved["status"] == "maker proposal"
            response = await use(
                c,
                "challenge_reference",
                challenge=dict(
                    turn=a["turn"],
                    key=r["key"],
                    observation="The new farm has no harvesting bots.",
                    category="scope",
                ),
            )
            assert response["review"]["status"] == "pending"
            assert r["key"] not in {v["key"] for v in response["reconsider"]["references"]}
            assert (await c.call_tool("inspect_evidence", dict(key=r["key"]))).is_error
            h = await use(c, "project_history")
            assert h["invalidated"] == 1 and h["maker_proposals"] == []

    asyncio.run(steps())


def test_terminal_example_uses_local_results_and_an_ephemeral_objection(capsys):
    from scripts.companion.ask import EXAMPLE, display, example

    demo = asyncio.run(example(EXAMPLE, objection=(3, "My prototype has only one field.")))
    initial = demo["initial"]
    key = initial["references"][2]["key"]
    assert not initial["writer"] and initial["project_revision"] is None
    assert demo["inspection"]["reference"]["key"] == key
    after = demo["challenge"]["reconsider"]
    assert key in after["dropped_keys"] and not demo["challenge"]["review"]
    display(after)
    assert key not in capsys.readouterr().out

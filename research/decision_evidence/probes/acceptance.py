"""Replay live requests against fresh MCP processes and challenge the session boundaries."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import HERE, check, read, save
from .live import TARGET as LIVE
from .live import TOOL
from .private_server import profile, stage

TARGET = HERE / "evidence" / "mcp-probes.json"


async def exercise(folder, runtime):
    calls = []

    async def send(client, op, request, *, rejected=False, **extra):
        args = dict(request=request, **extra)
        response = await client.call_tool(op, args)
        check(bool(response.is_error) == rejected, "Unexpected MCP status")
        result = dict(error=True) if rejected else response.structured_content
        check(type(result) is dict, "No structured evidence")
        calls.append(dict(client=1 if client is one else 2, tool=op, arguments=args, result=result))
        return result

    async with profile(runtime, folder / "a") as one, profile(runtime, folder / "b") as two:
        tools = (await one.list_tools()).tools
        check(
            len(tools) == 14
            and all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in tools
            ),
            "Invalid profile",
        )
        origin = dict(
            project="independent",
            build="opening",
            question="When could this route end differently?",
            rules=[dict(name="seen", text="Finish both tasks.")],
        )
        start = await send(one, "set_design_brief", dict(brief=origin))
        rev = start["revision"]
        scenario = dict(
            reset="fixed",
            origin="hypothetical",
            goal=dict(field="won", op="eq", value=True),
            extra_runs=4,
        )
        loss = dict(
            reset="fixed",
            deterministic=True,
            complete_menus=True,
            control="player",
            path=["a", "b"],
            menus=[["a", "b"], ["a", "b"]],
            ended=True,
            terminal=dict(won=False),
        )
        request = dict(case="test", revision=rev, priority="latest", setup=scenario, run=loss)
        for args in (
            dict(request, run=dict(loss, menus=[])),
            dict(request, run=dict(loss, artifact="1" * 64)),
            dict(request, run=dict(loss, ended=1)),
            dict(request, setup=dict(scenario, extra_runs=-1)),
            dict(request, run=dict(loss, script="invalid")),
        ):
            await send(one, TOOL, args, rejected=True)
        await send(one, TOOL, request, rejected=True, filename="inert")
        out = await send(one, TOOL, request)
        check(
            out["status"] == "next" and out["next_run"] == dict(prefix=["a", "a"], try_suffix=[]),
            "Unexpected next",
        )
        win = dict(loss, path=["a", "a"], terminal=dict(won=True))
        next_call = dict(
            case="test", revision=rev, previous=out["receipt"], priority="latest", run=win
        )
        check(
            (await send(two, "set_design_brief", dict(brief=origin)))["revision"] == rev,
            "Typing drift",
        )
        await send(two, TOOL, next_call, rejected=True)
        await send(one, TOOL, dict(next_call, previous="0" * 64), rejected=True)
        answer = await send(one, TOOL, next_call)
        check(
            answer["status"] == "confirmed"
            and answer["latest"]["first_change"] == 2
            and answer["fewest"]["changes"] == 1
            and answer["bound"]["failed_endings"] == 1,
            "Missed recovery",
        )
        await send(one, TOOL, next_call, rejected=True)
        changed = await send(
            one,
            TOOL,
            dict(next_call, previous=answer["receipt"], run=dict(win, terminal=dict(won=False))),
        )
        check(
            changed["status"] == "inconsistent"
            and changed["reason"] == "outcome_changed"
            and not changed["latest"]
            and not changed["bound"],
            "Failed to withdraw",
        )
        await send(one, TOOL, dict(next_call, previous=changed["receipt"]), rejected=True)
        for name, patch, status in (
            ("chance", dict(control="chance_or_opponent"), "unconfirmed"),
            ("missing", dict(terminal={}), "incomplete"),
            ("open", dict(complete_menus=False), "unconfirmed"),
        ):
            held = await send(one, TOOL, dict(request, case=name, run=dict(loss, **patch)))
            check(
                held["status"] == status and not held["bound"] and not held["next_run"],
                "Unjustified bound",
            )
        await send(one, TOOL, dict(request, case="fifth"), rejected=True)
        revised = await send(
            one, "set_design_brief", dict(previous=rev, brief=dict(origin, build="changed"))
        )
        check(revised["revision"] != rev, "Missing new revision")
        await send(one, TOOL, request, rejected=True)
        await send(one, TOOL, dict(next_call, revision=revised["revision"]), rejected=True)
        stopped = await send(
            one,
            TOOL,
            dict(request, revision=revised["revision"], setup=dict(scenario, extra_runs=0)),
        )
        check(
            stopped["status"] == "budget_exhausted"
            and not stopped["latest"]
            and not stopped["next_run"],
            "Overspent",
        )
    return dict(tools=sorted(t.name for t in tools), calls=calls)


async def run():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        runtime = root / "runtime"
        stage(runtime)
        # Each live fixture starts with a new process and does not receive any reference result.
        count = 0
        for i, test in enumerate(read(LIVE)["runs"]):
            async with profile(runtime, root / f"replay-{i}") as client:
                for entry in test["calls"]:
                    response = await client.call_tool(entry["tool"], entry["arguments"])
                    check(
                        not response.is_error and response.structured_content == entry["result"],
                        "Changed live response",
                    )
                    count += 1
        print("Replayed", count, "calls in separate clients", flush=True)
        return await exercise(root, runtime)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    options = cli.parse_args()
    report = asyncio.run(run())
    if options.record:
        save(TARGET, report)
    check(read(TARGET) == report, "Changed interaction")
    print(
        len(report["calls"]),
        "session calls",
        sum(bool(c["result"].get("error")) for c in report["calls"]),
        "deliberate rejections",
    )

"""Replay two fixed sets of questions against a clean MCP process, optionally from Chromium."""

from __future__ import annotations

import argparse
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import HERE, check, digest, read, save
from ..probes.live import game, receive
from ..probes.private_server import profile, stage
from .verify import ARMS, SELECTION, SETS, TOOL, reset, validate

TARGET = HERE / "evidence" / "series-browser.json"


@asynccontextmanager
async def driver(folder, mechanic, reference):
    if reference is not None:

        async def replay(plan):
            request = next(reference["samples"])
            raw = request["run"]
            check(raw["path"] == plan["prefix"] + plan["try_suffix"], "Unexpected requested path")
            return dict(
                path=raw["path"],
                menus=raw["menus"],
                end="Two happy cats!" if raw["terminal"]["won"] else "Order incomplete",
            )

        yield reference["header"], replay
        return

    process = await game(folder, mechanic)
    try:
        header = await receive(process)

        async def play(plan):
            process.stdin.write(json.dumps(plan).encode() + b"\n")
            await process.stdin.drain()
            return await receive(process)

        yield header, play
    finally:
        process.stdin.close()
        try:
            code = await asyncio.wait_for(process.wait(), timeout=15)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
        check(code == 0, "Game driver error")


async def run_case(runtime, folder, mechanic, arm, prior):
    folder.mkdir(mode=0o700)
    calls = []
    results = []
    reference = None
    if prior:
        reference = dict(
            header=prior["header"],
            samples=iter(
                entry["arguments"]["request"]
                for entry in prior["calls"]
                if entry["tool"] == TOOL and entry["arguments"]["request"]["action"] == "observe"
            ),
        )
    async with profile(runtime, folder / "mcp", series=True) as client:
        tools = (await client.list_tools()).tools
        check(len(tools) == 15 and TOOL in {t.name for t in tools}, "Tool unavailable")

        async def ask(op, **request):
            answer = await client.call_tool(op, dict(request=request))
            check(not answer.is_error and answer.structured_content, f"Invalid response from {op}")
            calls.append(
                dict(tool=op, arguments=dict(request=request), result=answer.structured_content)
            )
            return answer.structured_content

        header = revision = previous = None
        for first in SETS[mechanic]:
            async with driver(folder, mechanic, reference) as (current, play):
                check(
                    (not header or header == current) and current["mechanic"] == mechanic,
                    "Driver changed",
                )
                header = current
                if arm == "isolated" or not revision:
                    brief = dict(
                        project="private",
                        build="fixed",
                        question="What is the fewest button changes that can recover this loss?",
                        rules=[dict(name="target", text="The game must end in a win.")],
                    )
                    response = await ask(
                        "set_design_brief",
                        brief=brief,
                        **(dict(previous=revision) if revision else {}),
                    )
                    revision = response["revision"]
                    previous = None
                    tried = set()
                fixed = dict(revision=revision, scope=reset(header))
                plan = dict(prefix=["slot" + x for x in first], try_suffix=[])
                known = tuple(plan["prefix"]) in tried
                for i in range(17):
                    sample = await play(plan)
                    tried.add(tuple(sample["path"]))
                    run = dict(
                        reset="fixed",
                        artifact=digest([header, sample]),
                        control="player",
                        complete_menus=True,
                        deterministic=True,
                        ended=True,
                        path=sample["path"],
                        menus=sample["menus"],
                        terminal=dict(won=sample["end"] == "Two happy cats!"),
                    )
                    args = dict(**fixed, action="observe", run=run)
                    if previous:
                        args["previous"] = previous
                    if not i:
                        args["start"] = dict(priority="fewest", extra_runs=16)
                    result = await ask(TOOL, **args)
                    check(result["state"] == "active", "Series unexpectedly closed")
                    report = result["report"]
                    previous = result["head"]
                    plan = report["next_run"]
                    if not plan:
                        break
                check(not plan, "Limit exceeded")
                results.append([first, i, known, result["reused_at_start"], report["status"]])
                message = f"{arm:8} {mechanic:9} {first}  prior runs {result['reused_at_start']:2}  extra starts {i:2}  {report['status']}"
                if report["fewest"]:
                    message += "  " + "".join(k[-1] for k in report["fewest"]["path"])
                print(message, flush=True)
        check(await ask(TOOL, **fixed, action="read") == result, "Read drift")
        removed = await ask(
            TOOL, **fixed, action="withdraw", previous=previous, concern="check-reset"
        )
        check(removed["state"] == "withdrawn" and not removed["report"], "Not withdrawn")
        check(
            await ask(TOOL, **fixed, action="read", question=1) == removed, "Earlier answer leaked"
        )
        return dict(header=header, arm=arm, costs=results, calls=calls)


async def run(live):
    reference = None if live else read(TARGET)["runs"]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        runtime = root / "runtime"
        stage_info = stage(runtime, series=True)
        rows = []
        for mechanic in SETS:
            for arm in ARMS:
                prior = reference[len(rows)] if reference else None
                rows.append(
                    await run_case(runtime, root / f"client-{len(rows)}", mechanic, arm, prior)
                )
        return dict(selection=SELECTION, runs=rows, staged=stage_info)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    if opts.record and not opts.live:
        cli.error("Record only live browser runs")
    data = asyncio.run(run(opts.live))
    total = validate(data)
    if opts.record:
        save(TARGET, data)
    check(read(TARGET) == data, "Unexpected client results")
    print("Checked", total, "observations, plus reads and withdrawals.")

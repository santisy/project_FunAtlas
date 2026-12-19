"""Run a real, offline playtest from public controls. The driver never opens the archive."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import HERE, WORK, check, digest, fingerprint, read, save
from .private_server import profile, stage

BASE = Path(__file__).parent
BUILD = WORK / "timing" / "noodle.html"
TOOL = "plan_playtest_replay"
TARGET = HERE / "evidence" / "probe-browser.json"
CASES = (
    ("main", "neighbors", "22111"),
    ("main", "spoon", "22111"),
    ("extra", "neighbors", "11211"),
    ("extra", "spoon", "13124"),
)


async def game(directory, mechanic):
    node = shutil.which("node")
    check(
        node and BUILD.is_file() and not BUILD.is_symlink(), "Prepare the pinned game and Node.js"
    )
    env = dict(
        HOME=str(directory),
        PATH="/usr/bin:/bin",
        LANG="C.UTF-8",
        NODE_PATH=os.environ.get("NODE_PATH", str(Path("eval/v02/node_modules").resolve())),
        PLAYWRIGHT_BROWSERS_PATH=os.environ.get(
            "PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright")
        ),
    )
    return await asyncio.create_subprocess_exec(
        node,
        str(BASE / "driver.cjs"),
        str(BUILD.resolve()),
        mechanic,
        cwd=directory,
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )


async def receive(driver):
    line = await asyncio.wait_for(driver.stdout.readline(), timeout=30)
    check(line, "Driver stopped")
    return json.loads(line)


async def case(folder, runtime, suite, mechanic, first, priority):
    folder.mkdir(mode=0o700)
    calls = []
    observations = []
    process = await game(folder, mechanic)

    async def invoke(op, request):
        answer = await client.call_tool(op, {"request": request})
        check(not answer.is_error and answer.structured_content, "MCP error: " + op)
        result = answer.structured_content
        calls.append(dict(tool=op, arguments=dict(request=request), result=result))
        return result

    try:
        header = await receive(process)
        check(header["mechanic"] == mechanic, "Unexpected reset")
        # The planner receives opaque fixed labels. No difficulty, progress or outcomes are supplied in advance.
        reset = "fixed-" + digest(header)[:16]
        brief = dict(
            project="trial",
            build=reset,
            question="How can a losing sequence still be changed to reach the recorded goal?",
            rules=[dict(name="target", text="The end screen must signal success.")],
        )
        setup = dict(
            reset=reset,
            origin="replay_reference",
            extra_runs=32,
            goal=dict(field="won", op="eq", value=True),
        )
        plan = dict(prefix=["slot" + x for x in first], try_suffix=[])
        previous = None
        async with profile(runtime, folder / "mcp") as client:
            tools = (await client.list_tools()).tools
            check(len(tools) == 14 and TOOL in {t.name for t in tools}, "Wrong tool set")
            revision = (await invoke("set_design_brief", dict(brief=brief)))["revision"]
            while plan:
                check(len(observations) <= 32, "Trial budget exceeded")
                process.stdin.write(json.dumps(plan).encode() + b"\n")
                await process.stdin.drain()
                run = await receive(process)
                observations.append(run)
                check(run["path"][: len(plan["prefix"])] == plan["prefix"], "Wrong input sequence")
                sample = dict(
                    reset=reset,
                    control="player",
                    deterministic=True,
                    complete_menus=True,
                    ended=True,
                    path=run["path"],
                    menus=run["menus"],
                    terminal=dict(won=run["end"] == "Two happy cats!"),
                    artifact=digest([header, run]),
                )
                args = dict(revision=revision, case="trial-run", priority=priority, run=sample)
                if previous:
                    args.update(previous=previous)
                else:
                    args.update(setup=setup)
                result = await invoke(TOOL, args)
                check(result["extra_used"] == len(observations) - 1, "Wrong count")
                plan = result["next_run"]
                previous = result["receipt"]
                if not plan:
                    check(
                        result["status"] in {"confirmed", "budget_exhausted"},
                        "Unexpected completion",
                    )
                    break
        print(suite, mechanic, first, priority, len(observations) - 1, result["status"], flush=True)
        return dict(
            suite=suite,
            start=first,
            priority=priority,
            header=header,
            observations=observations,
            calls=calls,
        )
    finally:
        process.stdin.close()
        try:
            code = await asyncio.wait_for(process.wait(), timeout=15)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
        check(code == 0, "Browser driver failed")


async def run():
    with TemporaryDirectory() as root:
        folder = Path(root)
        runtime = folder / "runtime"
        staged = stage(runtime)
        rows = []
        for suite, mechanic, first in CASES:
            for priority in ("latest", "fewest"):
                rows.append(
                    await case(
                        folder / f"test-{len(rows)}", runtime, suite, mechanic, first, priority
                    )
                )
        check(all(x.is_dir() or x.suffix == ".py" for x in runtime.rglob("*")), "Runtime drift")
        return dict(
            protocol=fingerprint(BASE / "plan.md"),
            selection=fingerprint(BASE / "extension.md"),
            staged=staged,
            runs=rows,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    options = cli.parse_args()
    record = asyncio.run(run())
    if options.record:
        save(TARGET, record)
    check(read(TARGET) == record, "Live comparison mismatch")
    print("Checked live cases", len(record["runs"]))

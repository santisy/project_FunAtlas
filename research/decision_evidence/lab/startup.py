"""Measure five pairs of new stdio clients with the same public requests and empty homes."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from mcp import Client

from ..common import HERE, check, fingerprint
from .acceptance import PROFILE, TOOLS, parameters
from .startup_receipt import PLAN, QUESTIONS, checksum, summarize

PROFILE_TOOLS = TOOLS | {
    "find_rule_experiences",
    "check_linked_change",
    "clarify_playtest_decision",
    "compare_plan_outcomes",
    "diagnose_playtest_loss",
    "plan_playtest_replay",
    "manage_playtest_series",
}


def say(*words):
    print(*words, file=sys.stderr, flush=True)


async def trial(cwd, home, mode):
    params = parameters(home, False, prepared=mode == "prepared")
    params.args.extend(["--linked", "--series"])
    params.cwd = cwd
    records = []
    times = []
    home.mkdir(mode=0o700)
    start = perf_counter_ns()
    async with Client(params, read_timeout_seconds=90) as client:
        tools = (await client.list_tools()).tools
        listed = perf_counter_ns()
        check({t.name for t in tools} == PROFILE_TOOLS, "Unexpected local tool set")
        for text in QUESTIONS:
            before = perf_counter_ns()
            result = await client.call_tool("find_design_sources", {"request": {"question": text}})
            times.append(perf_counter_ns() - before)
            check(not result.is_error and result.structured_content, "Incomplete search")
            records.append(result.structured_content)
    check(records[0] == records[-1], "First response changed on repeat")
    return dict(
        mode=mode,
        list_ns=listed - start,
        query_ns=times,
        counts=[len(r["candidates"]) for r in records],
        responses=[checksum(r) for r in records],
    )


async def experiment(root):
    from .prepared import FILE

    check(fingerprint(HERE / "lab/startup-plan.md") == PLAN, "Timing plan changed")
    cwd = root / "workspace"
    cwd.mkdir()
    home = root / "build"
    home.mkdir()
    params = parameters(home, False)
    check(params.args[-1] == PROFILE, "Unexpected server parameters")
    params.args[-1] += ".prepared"
    before = perf_counter_ns()
    subprocess.run(
        [params.command, *params.args], cwd=cwd, check=True, stdout=subprocess.DEVNULL, timeout=180
    )
    elapsed = perf_counter_ns() - before
    say("Preparation, seconds", elapsed / 1e9)
    live = cwd / FILE
    sha = fingerprint(live)
    trials = []
    for i in range(5):
        order = ["full", "prepared"] if i % 2 == 0 else ["prepared", "full"]
        for method in order:
            row = await trial(cwd, root / f"client-{i}-{method}", method)
            say("Pair", i + 1, method, "total seconds", (row["list_ns"] + row["query_ns"][0]) / 1e9)
            trials.append(row)
    check(fingerprint(live) == sha, "Projection changed after the experiment")
    data = dict(
        plan=PLAN,
        unit="ns",
        scope="new-stdio-processes",
        questions=QUESTIONS,
        projection=sha,
        nbytes=live.stat().st_size,
        prepare_ns=elapsed,
        trials=trials,
    )
    return dict(**data, summary=summarize(data))


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(json.dumps(asyncio.run(experiment(Path(tmp))), sort_keys=True, indent=2))

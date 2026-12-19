"""Exercise the optional ledger through two fresh MCP clients with controlled corruptions."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import HERE, check, read, save
from ..probes.private_server import profile, stage
from .verify import TOOL

TARGET = HERE / "evidence" / "series-guards.json"


async def exercise(runtime, home):
    example = read(HERE / "evidence" / "series-browser.json")["runs"][-1]["calls"]
    original = example[0]["arguments"]["request"]
    loss = example[1]["arguments"]["request"]
    last = next(
        x["arguments"]["request"]
        for x in example[1:]
        if x["result"].get("report", {}).get("status") == "confirmed"
    )
    scope = loss["scope"]
    records = []
    async with (
        profile(runtime, home / "one", series=True) as one,
        profile(runtime, home / "two", series=True) as two,
    ):
        tools = (await one.list_tools()).tools
        check(
            len(tools) == 15
            and all(
                x.input_schema and x.output_schema and not x.annotations.open_world_hint
                for x in tools
            ),
            "Unexpected service",
        )

        async def ask(client, args, error=False, op=TOOL, **extra):
            response = await client.call_tool(op, dict(request=args, **extra))
            check(bool(response.is_error) == error, "Unexpected tool status")
            out = {"error": True} if error else response.structured_content
            check(type(out) is dict, "Missing structured response")
            records.append(
                dict(client=1 if client is one else 2, tool=op, args=args, extra=extra, reply=out)
            )
            return out

        async def start(c, previous=None):
            data = dict(original)
            if previous:
                data["previous"] = previous
            return (await ask(c, data, op="set_design_brief"))["revision"]

        v = await start(one)
        check(v == await start(two) == loss["revision"], "Incompatible revisions")
        see = dict(revision=v, scope=scope, action="read")
        known = dict(last, previous=None, start=dict(priority="fewest", extra_runs=0))
        run = known["run"]
        for change in [dict(artifact=None), dict(artifact="!"), dict(controls=[]), dict(ended=1)]:
            await ask(one, dict(known, run=dict(run, **change)), True)
        await ask(one, known, True, source="inert")
        await ask(one, see, True)
        winner = await ask(one, known)
        check(winner["report"]["status"] == "already_won", "Original should be a win")
        await ask(two, see, True)
        newcomer = next(
            x["arguments"]["request"]
            for x in example[1:]
            if x["result"].get("question") == 3 and x["arguments"]["request"].get("start")
        )
        submit = dict(
            newcomer, previous=winner["head"], start=dict(priority="fewest", extra_runs=0)
        )
        await ask(two, submit, True)
        for altered in [
            dict(reset="other"),
            dict(reset_sha256="1" * 64),
            dict(build_sha256="2" * 64),
            dict(goal=dict(scope["goal"], value=False)),
        ]:
            await ask(one, dict(submit, scope=dict(scope, **altered)), True)
            await ask(one, dict(see, scope=dict(scope, **altered)), True)
        await ask(one, dict(submit, previous=winner["report"]["receipt"]), True)
        answer = await ask(one, submit)
        check(
            answer["supplied"] == 2
            and answer["additional"] == 0
            and answer["report"]["fewest"]["proven"]
            and answer["report"]["fewest"]["changes"] == 1,
            "Missing retained witness",
        )
        await ask(one, submit, True)
        check(
            (await ask(one, dict(see, question=1)))["report"] == winner["report"],
            "Missing original",
        )
        # Deliberately flip the terminal bit on the same path under the same declared scope.
        damaged = dict(
            known,
            previous=answer["head"],
            run=dict(run, terminal=dict(won=False), artifact="c" * 64),
        )
        stop = await ask(one, damaged)
        check(
            stop["state"] == "withdrawn"
            and stop["reason"] == "outcome_changed"
            and not stop["report"],
            "False acceptance",
        )
        for i in (1, 2):
            check(await ask(one, dict(see, question=i)) == stop, "Reused invalid answer")
        await ask(one, dict(known, previous=stop["head"]), True)
        fresh = await ask(two, dict(submit, previous=None))
        check(
            fresh["report"]["status"] == "budget_exhausted"
            and fresh["distinct"] == 1
            and not fresh["report"]["fewest"],
            "Shared another client's win",
        )
        new = await start(one, v)
        await ask(one, known, True)
        await ask(one, dict(see, revision=new), True)
        independent = await ask(one, dict(submit, previous=None, revision=new))
        check(
            independent["report"]["status"] == "budget_exhausted"
            and independent["reused_at_start"] == 0,
            "Crossed revision",
        )
        return dict(tools=sorted(x.name for x in tools), calls=records)


async def run():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage(root / "code", series=True)
        return await exercise(root / "code", root)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opt = cli.parse_args()
    record = asyncio.run(run())
    if opt.record:
        save(TARGET, record)
    check(read(TARGET) == record, "Changed guard responses")
    print(
        len(record["calls"]),
        "calls",
        sum(bool(r["reply"].get("error")) for r in record["calls"]),
        "expected errors",
    )

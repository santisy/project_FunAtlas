"""Exercise the local question tool in two separate stdio clients without credentials."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from ..common import check, digest, read, save
from ..lab.acceptance import TOOLS, parameters
from .study import BASE, FIELDS, inputs
from .verify import BRIEF, state, tree

TOOL = "clarify_playtest_decision"
PACK = BASE / "mcp-questions.json"


async def exercise(home):
    calls = []

    def profile():
        args = parameters(home, False)
        args.args.extend(["--linked", "--clarify"])
        return Client(args, read_timeout_seconds=90)

    async def call(client, name, args, error=False):
        reply = await client.call_tool(name, args)
        check(bool(reply.is_error) == error, f"Unexpected reply to {name}")
        result = {"error": True} if error else reply.structured_content
        check(isinstance(result, dict), "Untyped result")
        if "tree" in args:
            positions = args["tree"]["positions"]
            args = dict(
                tree={
                    **args["tree"],
                    "positions": dict(count=len(positions), sha256=digest(positions)),
                }
            )
        calls.append(
            dict(
                session="one" if client is first else "two",
                tool=name,
                arguments=args,
                result=result,
            )
        )
        return result

    async with profile() as first:
        tools = (await first.list_tools()).tools
        check(
            {t.name for t in tools}
            == TOOLS | {"find_rule_experiences", "check_linked_change", TOOL},
            "Wrong profile",
        )
        check(
            all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in tools
            ),
            "Tool metadata",
        )
        setup = {"request": {"brief": BRIEF}}
        version = (await call(first, "set_design_brief", setup))["revision"]
        example = read(BASE / "history.json")["examples"]["ambiguity"]
        name = example["title"]
        chart = inputs()[name]
        complete = tree(name, chart, version)
        report = await call(first, "analyze_decision_paths", dict(tree=complete))
        check(report["observed"] == 733 and report["root"]["gaps"] == 0, "Missing positions")
        row = chart[example["sides"][0]["prefix"]]
        known = {k: state(row)[k] for k in FIELDS}
        query = dict(revision=version, tree=report["receipt"], menu=list(row.cards), known=known)
        stop = await call(first, TOOL, dict(question=query))
        check(
            stop["status"] == "unresolved"
            and stop["reason"] == "mixed"
            and not stop["common_moves"],
            "Guess despite ambiguity",
        )
        ask = dict(query, askable=["previous"])
        next_step = await call(first, TOOL, dict(question=ask))
        check(
            next_step["ask"] == "previous"
            and next_step["matches"] == next_step["resolved_after_questions"] == 6
            and next_step["max_questions"] == 1
            and not next_step["common_moves"],
            "Missing question",
        )
        for idx, outcome in enumerate(("closed", "preserve")):
            side = example["sides"][idx]
            values = dict(known, previous=side["state"]["previous"])
            result = await call(first, TOOL, dict(question=dict(query, known=values)))
            check(
                result["matches"] == 3
                and result["status"] == outcome
                and result["common_moves"] == side["wins"],
                "Incorrect decision",
            )
        unseen = await call(
            first, TOOL, dict(question=dict(query, known=dict(known, previous="glide")))
        )
        check(unseen["status"] == "unseen" and not unseen["examples"], "Invented history")
        escaped = await call(
            first,
            TOOL,
            dict(question=dict(query, known=dict(known, distance=dict(value=16, unit="m")))),
        )
        check(
            escaped["status"] == "incomplete" and escaped["reason"] == "unknown_field",
            "Mixed units",
        )
        await call(first, TOOL, dict(question=ask, file="external"), True)
        await call(first, TOOL, dict(question=dict(ask, url="example.invalid")), True)
        async with profile() as other:
            again = await call(other, "set_design_brief", setup)
            check(again["revision"] == version, "Different setup")
            await call(other, TOOL, dict(question=ask), True)
        check((await call(first, TOOL, dict(question=ask))) == next_step, "Session interference")
        partial = dict(complete, origin="maker_report", artifact=None, positions=[dict(path=[])])
        previous = await call(first, "analyze_decision_paths", dict(tree=partial))
        gaps = await call(first, TOOL, dict(question=dict(ask, tree=previous["receipt"])))
        check(
            gaps["status"] == "incomplete"
            and gaps["next_check"] == []
            and not gaps["common_moves"],
            "Incomplete tree accepted",
        )
        fresh = await call(
            first,
            "set_design_brief",
            dict(request=dict(brief=dict(BRIEF, build="retry"), previous=version)),
        )
        await call(first, TOOL, dict(question=ask), True)
        await call(first, TOOL, dict(question=dict(ask, revision=fresh["revision"])), True)
    return dict(chart=name, tools=sorted(t.name for t in tools), calls=calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as root:
        output = asyncio.run(exercise(Path(root)))
    if args.record:
        save(PACK, output)
    check(read(PACK) == output, "MCP trace changed")
    print(
        "Tools",
        len(output["tools"]),
        "calls",
        len(output["calls"]),
        "deliberate errors",
        sum(bool(c["result"].get("error")) for c in output["calls"]),
    )

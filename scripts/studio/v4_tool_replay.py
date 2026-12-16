"""Replay failed trial inputs against a clean stdio session without changing any maker trace."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import Client

from .agent_example import call, stdio
from .field.audit import lines, require
from .host import digest
from .isolation import ROOT


def inputs():
    cases = []
    for pair in ("creation", "revision"):
        directory = ROOT / "eval/v04/trials" / pair
        for path in sorted(directory.glob("slot-*/final/events.jsonl")):
            for event in lines(path):
                if event.get("server") == "funatlas" and event.get("status") == "failed":
                    require(
                        event["tool"] in {"find_examples", "inspect_evidence"},
                        "Unexpected failed operation",
                    )
                    cases.append((pair, event["tool"], event["arguments"]))
    require(len(cases) == 4, "Trial transcript changed")
    return cases


async def exercise():
    outcomes = []
    async with Client(stdio(), read_timeout_seconds=90) as client:
        for pair, tool, args in inputs():
            row = dict(comparison=pair, tool=tool, arguments=args, original="failed")
            if tool == "inspect_evidence":
                require(set(args) == {"edition"}, "Expected no keys")
                error = await client.call_tool(tool, args)
                require(
                    error.is_error and "keys" in error.content[0].text,
                    "Missing keys must be rejected",
                )
                outcomes.append(dict(**row, replay="keys required"))
                continue
            result = await call(client, tool, **args)
            request = result["inspect_evidence"]
            require(
                request and request["keys"] == [r["key"] for r in result["results"][:8]],
                "Missing inspection arguments",
            )
            proof = await call(client, "inspect_evidence", **request)
            rows = proof["records"]
            require([r["key"] for r in rows] == request["keys"], "Unexpected keys")
            require(
                all(
                    r["source"] in {"review", "discussion"}
                    and r["app"] == args["filters"].get("app", r["app"])
                    for r in rows
                ),
                "Escaped channel or title",
            )
            outcomes.append(
                dict(
                    **row,
                    replay="inspected",
                    request=request,
                    sources=[r["source"] for r in rows],
                    response_sha256=digest(proof),
                )
            )
    return outcomes


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--save", type=Path, help="Write a new result file")
    args = cli.parse_args()
    observed = asyncio.run(exercise())
    if args.save:
        with args.save.open("x") as f:
            print(json.dumps(observed, indent=2), file=f)
    else:
        expected = ROOT / "docs/v04/agent-queries.json"
        require(
            json.loads(expected.read_bytes()) == observed, "Replay differs from archived results"
        )
    print([(x["replay"], len(x.get("sources", []))) for x in observed])


if __name__ == "__main__":
    main()

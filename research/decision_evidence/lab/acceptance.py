"""Exercise real MCP serialization in two isolated processes without model credentials."""

from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from ..common import HERE, REVISION, WORK, check, digest, read, save

PROFILE = "research.decision_evidence.lab"
TOOLS = {
    "find_design_sources",
    "open_design_source",
    "analyze_decision_paths",
    "set_design_brief",
    "check_design_change",
    "design_review_status",
    "read_design_check",
    "challenge_design_source",
}
SOURCE = "g3561900-na32223925c192b-073a717fbc"
BRIEF = dict(
    project="private-coffee",
    build="draft-a",
    question="Should the last order terminal be allowed to go dark while a guest is ordering?",
    rules=[
        dict(
            name="no-lost-order",
            text="Guests must still be able to order during service.",
            event="guest-arrives",
            when=[dict(field="serving", op="eq", value=True)],
            expect=dict(field="enabled", op="ge", value=dict(value=1, unit="terminals")),
            required=["last-terminal"],
        )
    ],
)


def example(version, source, count):
    return dict(
        revision=version,
        idea=dict(
            name="handover",
            change="Enable a replacement before switching off the last terminal.",
            prediction="The order queue stays accessible during a handover.",
            reverse_if="A customer cannot order despite an active counter.",
            analogies=[
                dict(
                    source=source,
                    parallel="Both designs let staff switch off a terminal.",
                    difference="This stall promises uninterrupted service. The source only gives a prerequisite.",
                )
            ],
        ),
        examples=dict(
            origin="hypothetical",
            observations=[
                dict(
                    case="last-terminal",
                    event="guest-arrives",
                    given=dict(serving=True),
                    baseline=dict(enabled=dict(value=1, unit="terminals")),
                    candidate=dict(enabled=dict(value=count, unit="terminals")),
                )
            ],
        ),
    )


def parameters(home, hybrid, *, prepared=False):
    # Empty environment in the child, with only a private home and the local checkout.
    root = Path.cwd().resolve()
    env = dict(
        HOME=str(home),
        LANG="C.UTF-8",
        PATH="/usr/bin:/bin",
        OPENBLAS_NUM_THREADS="1",
        PYTHONNOUSERSITE="1",
        PYTHONPATH=os.pathsep.join((str(root), str(root / "src"))),
    )
    if hybrid:
        env["FUNATLAS_CACHE"] = str(root / ".cache")
    args = ["-i", *(f"{k}={v}" for k, v in env.items()), sys.executable, "-m", PROFILE]
    if hybrid:
        args.append("--hybrid")
    if prepared:
        args.append("--prepared")
    return StdioServerParameters(command="/usr/bin/env", args=args)


async def exercise(directory, hybrid=False, *, prepared=False):
    calls = []

    async def call(client, name, arguments=None, *, error=False):
        reply = await client.call_tool(name, arguments or {})
        check(bool(reply.is_error) == error, f"Unexpected MCP outcome on {name}")
        result = reply.structured_content if not error else {"error": True}
        check(isinstance(result, dict), "Expected a typed response")
        calls.append(dict(tool=name, arguments=arguments or {}, result=result))
        return result

    async def inspect_tools(client):
        tools = (await client.list_tools()).tools
        check({t.name for t in tools} == TOOLS, "Wrong profile")
        check(
            all(
                t.input_schema and t.output_schema and not t.annotations.open_world_hint
                for t in tools
            ),
            "Missing local tool schema",
        )

    started = perf_counter()
    async with Client(
        parameters(directory, hybrid, prepared=prepared), read_timeout_seconds=75
    ) as first:
        await inspect_tools(first)
        print("Tool list in seconds", round(perf_counter() - started, 2), flush=True)
        initial = await call(first, "set_design_brief", {"request": {"brief": BRIEF}})
        revision = initial["revision"]
        check(initial["dataset"] == REVISION and len(revision) == 64, "Missed pin")
        await call(first, "set_design_brief", {"request": {"brief": BRIEF}}, error=True)
        await call(first, "design_review_status", {"hidden": True}, error=True)
        pool = await call(
            first,
            "find_design_sources",
            {
                "request": dict(
                    question="Does a customer need an active order terminal to place an order?",
                    app=3561900,
                    role="developer",
                    with_context=True,
                )
            },
        )
        check([c["source"]["key"] for c in pool["candidates"]] == [SOURCE], "Wrong evidence")
        print("First lookup in seconds", round(perf_counter() - started, 2), flush=True)
        source = pool["candidates"][0]["source"]
        broken = example(revision, source, 0)
        await call(first, "check_design_change", {"submission": broken}, error=True)
        await call(
            first, "open_design_source", {"source": dict(source, receipt="1" * 64)}, error=True
        )
        record = await call(first, "open_design_source", {"source": source})
        check(
            record["context"]["kind"] == "boundary" and record["link"].startswith("https://"),
            "Lost provenance",
        )
        bad = await call(first, "check_design_change", {"submission": broken})
        check(
            bad["status"] == "counterexample"
            and not bad.get("maker_hypothesis")
            and bad["checks"]["rules"][0]["example"]["observed"]["value"] == 0,
            "Wrong counterexample",
        )
        fix = dict(example(revision, source, 1), replaces=bad["receipt"])
        verified = await call(first, "check_design_change", {"submission": fix})
        check(
            verified["status"] == "within_sample" and verified["maker_hypothesis"], "Lost proposal"
        )
        await call(first, "check_design_change", {"submission": fix}, error=True)
        other = example(revision, source, 1)
        other["idea"].update(name="standalone", analogies=[])
        await call(first, "check_design_change", {"submission": other})
        await call(
            first,
            "challenge_design_source",
            {
                "challenge": dict(
                    revision=revision,
                    source=source,
                    objection="The terminals may have different operating modes in the new build.",
                )
            },
        )
        await call(first, "open_design_source", {"source": source}, error=True)
        held = await call(first, "read_design_check", {"name": "handover"})
        check(
            held["status"] == "withheld"
            and not held.get("maker_hypothesis")
            and not held["records"]
            and held["checks"],
            "Unsafe reuse",
        )
        independent = await call(first, "read_design_check", {"name": "standalone"})
        check(independent["status"] == "within_sample", "Unrelated proposal was hidden")
        edited = await call(
            first,
            "set_design_brief",
            {"request": dict(brief=dict(BRIEF, build="draft-b"), previous=revision)},
        )
        check(
            edited["revision"] != revision
            and all(x["status"] == "withheld" for x in edited["reports"]),
            "Stale build reuse",
        )
        await call(first, "check_design_change", {"submission": broken}, error=True)
        async with Client(
            parameters(directory, False, prepared=prepared), read_timeout_seconds=60
        ) as second:
            await inspect_tools(second)
            current = await call(second, "design_review_status")
            check(
                not current["reports"] and not current["challenged"] and not current.get("brief"),
                "Session leak",
            )
            await call(second, "read_design_check", {"name": "handover"}, error=True)
            same = await call(second, "open_design_source", {"source": source})
            check(same == record, "Publication changed across sessions")
        after = await call(first, "design_review_status")
        check(after == edited, "Second session changed the first")
    return calls


async def accept(hybrid=False):
    with TemporaryDirectory() as tmp:
        calls = await exercise(Path(tmp), hybrid)
    print(
        len(calls),
        "exchanges",
        sum(t["result"].get("error", False) for t in calls),
        "expected errors",
        digest(calls),
    )
    return calls


async def path_checks():
    """Send complete observed histories, then a truncated sample and two malformed requests."""
    from .paths import analyze
    from .trajectory import build_request

    receipts = []
    revision = None
    with TemporaryDirectory() as tmp:
        async with Client(parameters(Path(tmp), False), read_timeout_seconds=60) as client:
            for opening in [5, 6]:
                brief = dict(
                    project="sky-post",
                    build=f"opening-{opening}",
                    question="Can a bigger immediate move close every remaining route?",
                    rules=[dict(name="delivery", text="Deliver by reaching at least 22 km.")],
                )
                args = {"brief": brief}
                if receipts:
                    args["previous"] = revision
                reply = await client.call_tool("set_design_brief", {"request": args})
                check(not reply.is_error, "Revision rejected")
                revision = reply.structured_content["revision"]
                raw = gzip.decompress((HERE / "evidence" / f"sky-{opening}.json.gz").read_bytes())
                data = json.loads(raw)
                check(data["opening"] == opening, "Wrong replay")
                request = build_request(data, sha256(raw).hexdigest(), revision)
                result = analyze(request, revision)
                tree = request.model_dump()
                response = await client.call_tool("analyze_decision_paths", {"tree": tree})
                check(
                    not response.is_error and response.structured_content == result.model_dump(),
                    "Observed tree mismatch across transport",
                )
                partial = dict(tree, positions=[p for p in tree["positions"] if not p["path"]])
                check_result = await client.call_tool("analyze_decision_paths", {"tree": partial})
                root = check_result.structured_content["root"]
                check(root["status"] == "unknown" and root["gaps"] == 3, "False closure")
                for invalid in (
                    dict(partial, revision="a" * 64),
                    dict(partial, positions=partial["positions"] * 2),
                ):
                    refused = await client.call_tool("analyze_decision_paths", {"tree": invalid})
                    check(refused.is_error, "Malformed or stale tree accepted")
                receipts.append(
                    dict(
                        opening=opening,
                        revision=revision,
                        input_digest=digest(tree),
                        response=result.model_dump(),
                        partial=root,
                        rejected=2,
                    )
                )
    print("Path checks", [r["opening"] for r in receipts], digest(receipts))
    return receipts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--hybrid", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--paths", action="store_true")
    args = cli.parse_args()
    if args.paths and args.hybrid:
        cli.error("The path check requires no search")
    rows = asyncio.run(path_checks() if args.paths else accept(args.hybrid))
    name = "mcp-hybrid" if args.hybrid else "mcp-lexical"
    if args.paths:
        name = "mcp-paths"
    if args.record:
        save(WORK / "lab" / (name + ".json"), rows)
    else:
        check(rows == read(HERE / "evidence" / (name + ".json")), "Changed MCP interaction")

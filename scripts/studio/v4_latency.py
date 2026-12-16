"""Time read-only tools over a real stdio connection. The child has no provider key."""

import argparse
import asyncio
import csv
import json
import os
from collections import defaultdict
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from mcp import Client

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.indexing import edition_id
from funatlas.studio.service import select_pack

from .agent_example import stdio
from .field.audit import require

QUERIES = Path(__file__).resolve().parents[2] / "eval/v02/evidence.tsv"
# Pair each session with the other edition. Alternate the launch order within consecutive pairs.
ORDER = ("v03", "v04", "v04", "v03", "v03", "v04")
KINDS = {
    "browse_games": "games",
    "find_examples": "results",
    "inspect_evidence": "records",
    "compare_player_views": "comparisons",
    "inspect_change_context": "links",
}


def elapsed(start):
    return round((perf_counter_ns() - start) / 1_000_000, 3)


def timing(times):
    return dict(
        n=len(times),
        median_ms=round(median(times), 3),
        p95_ms=sorted(times)[ceil(len(times) * 0.95) - 1],
        max_ms=max(times),
    )


def workload(version, edition):
    with QUERIES.open() as file:
        cases = list(csv.DictReader(file, delimiter="\t"))
    for i, case in enumerate(cases):
        filters = {"query": case["query"], "match": "semantic", "limit": 5}
        yield "find_examples", {"filters": filters}
        yield "inspect_evidence", {"edition": edition, "keys": [case["key"]]}
        yield "browse_games", {"filters": {"limit": 6, "offset": i * 6}}
        if version == "v04" and i % 4 == 0:
            yield "compare_player_views", {"filters": {}}
            yield "inspect_change_context", {"filters": {}}


async def run_one(version, edition):
    params = stdio(version)
    total = sha256()
    calls = []
    start = perf_counter_ns()
    async with Client(params, read_timeout_seconds=90) as client:
        handshake = elapsed(start)
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        inventory = elapsed(start)
        require(
            client.server_info.version == {"v03": "0.3.0", "v04": "0.4.0"}[version]
            and {"consult_design", "find_examples", "inspect_evidence"} <= set(tools)
            and not {"submit_feedback", "playtest_report"}.intersection(tools),
            "Unexpected MCP configuration",
        )
        for tool, args in workload(version, edition):
            when = perf_counter_ns()
            reply = await client.call_tool(tool, args)
            ms = elapsed(when)
            obj = reply.structured_content
            require(not reply.is_error and obj and obj["edition"] == edition, "Wrong edition")
            data = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
            total.update(sha256(data).digest())
            count = len(obj[KINDS[tool]])
            require(count or tool == "find_examples", "Missing expected rows")
            if tool == "inspect_evidence":
                require([r["key"] for r in obj["records"]] == args["keys"], "Wrong inspection")
            calls.append({"tool": tool, "ms": ms, "count": count, "structured_bytes": len(data)})
    return {
        "version": version,
        "edition": edition,
        "handshake_ms": handshake,
        "inventory_ms": inventory,
        "tools": tools,
        "responses_sha256": total.hexdigest(),
        "calls": calls,
    }


def summarize(results):
    require(tuple(row["version"] for row in results) == ORDER, "Unexpected process order")
    summary = {}
    for version in sorted(set(ORDER)):
        sessions = [r for r in results if r["version"] == version]
        require(len({r["responses_sha256"] for r in sessions}) == 1, "Responses changed")
        edition = sessions[0]["edition"]
        samples = defaultdict(list)
        expected = [tool for tool, _ in workload(version, edition)]
        for session in sessions:
            require(
                session["edition"] == edition
                and session["tools"] == sessions[0]["tools"]
                and 0 < session["handshake_ms"] <= session["inventory_ms"]
                and [c["tool"] for c in session["calls"]] == expected,
                "Changed workload",
            )
            for call in session["calls"]:
                require(call["ms"] >= 0 and call["structured_bytes"] > 0, "Invalid timing")
                samples[call["tool"]].append(call)
        summary[version] = {
            "edition": edition,
            "startup": timing([r["handshake_ms"] for r in sessions]),
            "inventory": timing([r["inventory_ms"] for r in sessions]),
            "tools": {
                name: {
                    **timing([v["ms"] for v in data]),
                    "empty": sum(v["count"] == 0 for v in data),
                    "bytes_max": max(v["structured_bytes"] for v in data),
                }
                for name, data in samples.items()
            },
        }
    return summary


async def benchmark():
    ids = {
        v: edition_id(select_pack(current=v == "v03", expanded=v == "v04"), MODEL_REV)
        for v in sorted(set(ORDER))
    }
    results = []
    for version in ORDER:
        run = await run_one(version, ids[version])
        results.append(run)
        print(version, run["handshake_ms"], run["responses_sha256"][:12], flush=True)
    return {
        "queries_sha256": sha256(QUERIES.read_bytes()).hexdigest(),
        "summary": summarize(results),
        "runs": results,
    }


def verify_record(result, *, expanded=None):
    require(
        result["queries_sha256"] == sha256(QUERIES.read_bytes()).hexdigest()
        and result["summary"] == summarize(result["runs"]),
        "Changed latency record",
    )
    for version, summary in result["summary"].items():
        if version == "v04" and expanded is not None:
            pack = expanded
        else:
            pack = select_pack(current=version == "v03", expanded=version == "v04")
        require(summary["edition"] == edition_id(pack, MODEL_REV), "Latency edition changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--out", type=Path)
    options.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.out:
        if args.out.exists() or os.environ.get("FUNATLAS_UPDATE"):
            parser.error("Choose a fresh path and the bundled edition")
        result = asyncio.run(benchmark())
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x") as file:
            print(json.dumps(result, indent=2), file=file)
    else:
        result = json.loads(args.verify.read_bytes())
        verify_record(result)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()

"""Replay observed research requests without a model and compare the CLI result digests."""

import argparse
import asyncio
import json
import tempfile
from pathlib import Path

from funatlas.config import Settings
from funatlas.studio.mcp import TOOLS

from .arena_site import SLOTS, calls, read
from .arms import prepare
from .bridge import bridge
from .host import connect, digest, verify


def details(name, body):
    if name == "compare_openings":
        return {
            k: {key: body[k][key] for key in ("equally_likely_hands", "payable_hands", "playable")}
            for k in ("before", "after")
        }
    if name == "trace_turn":
        return {
            k: body[k]
            for k in ("possible", "observation", "first_invalid", "first_lost_opportunity")
        }
    if name == "consult_design":
        return {k: body[k] for k in ("study", "edition", "route") if isinstance(body.get(k), str)}
    return {}


def observed(pair):
    protocol = read(pair / "protocol.json")
    treatment = []
    for slot, arm in zip(SLOTS, protocol["arms"], strict=True):
        event_file = pair / slot / "events.jsonl"
        records = [json.loads(line) for line in event_file.read_text().splitlines()]
        calls(records, bool(arm["tools"]))
        if arm["tools"]:
            treatment.append([row for row in records if row.get("server") == "funatlas"])
    verify(len(treatment) == 1, "Expected one research session")
    return treatment[0]


async def replay(client, event):
    name = event["tool"]
    verify(name in TOOLS, "Unsupported research request")
    params = {
        "threadId": client.key,
        "server": "funatlas",
        "tool": name,
        "arguments": event["arguments"],
    }
    value = await client.send("mcpServer/tool/call", params)
    success = not value.get("isError")
    original = event["status"] == "completed" and not event["error"]
    verify(success == original, "Changed tool status for " + name)
    # ThreadItem.McpToolCallResult stores these three fields for successful calls.
    # The direct-call response also has isError, which is checked separately.
    result = {k: value.get(k) for k in ("content", "structuredContent", "_meta")}
    item = {
        "tool": name,
        "args_sha256": digest(event["arguments"]),
        "success": success,
        "reply_sha256": event["reply_sha256"],
    }
    if success:
        item.update(
            identical=digest(result) == event["reply_sha256"],
            replay_sha256=digest(result),
            summary=details(name, value["structuredContent"]),
        )
    return item


async def verify_replay(pair):
    events = observed(pair)
    with tempfile.TemporaryDirectory() as tmp:
        async with bridge(Settings()) as channel:
            prefix, _ = prepare(Path(tmp), channel)
            async with connect(prefix) as client:
                await client.start()
                entries = [await replay(client, event) for event in events]
                verify("turn/start" not in client.history, "Unexpected model turn")
    return {
        "model_turns": 0,
        "requests": len(entries),
        "successful": sum(entry["success"] for entry in entries),
        "identical_successes": sum(entry.get("identical", False) for entry in entries),
        "calls": entries,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(verify_replay(args.pair))
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(result["requests"], result["successful"], result["identical_successes"])
    verify(result["successful"] == result["identical_successes"], "Drift in replayed responses")

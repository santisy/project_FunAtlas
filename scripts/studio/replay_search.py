"""Replay the seven actual lookup calls which preceded the Wispwood build."""

import argparse
import asyncio
from pathlib import Path

from mcp import Client

from funatlas.config import Settings
from funatlas.studio.design_mcp import server
from funatlas.studio.service import open_library

from .arena_run import save
from .host import digest, verify
from .revision import TRIAL, exchanges, lines


async def audit(path: Path):
    root = TRIAL / "slot-2"
    records = exchanges(root, lines(root / "events.jsonl"))
    result = []
    with open_library(Settings(), current=True) as lib:
        async with Client(server(lib, None)) as client:
            for entry in records:
                if entry["tool"] != "find_examples":
                    continue
                reply = await client.call_tool("find_examples", entry["arguments"])
                verify(not reply.is_error, str(reply.content)[:350])
                body = reply.structured_content
                old = entry["reply"].get("structuredContent") or {}
                result.append(
                    {
                        "filters": entry["arguments"]["filters"],
                        "args_sha256": digest(entry["arguments"]),
                        "previous": "failed"
                        if not entry["success"]
                        else [e["key"] for e in old["results"]],
                        "status": body["status"],
                        "matching": [e["key"] for e in body["results"]],
                        "related": body["related"],
                        "guidance": body["guidance"],
                    }
                )
                print(
                    body["status"],
                    result[-1]["matching"],
                    [r["citation"]["key"] for r in body["related"]],
                )
    verify(len(result) == 7, "Missing requests")
    save(path, {"edition": lib.edition, "rows": result})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    asyncio.run(audit(cli.parse_args().out))

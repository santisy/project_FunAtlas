"""Run independent remaining cases once after a tool failure. Keep diagnostics private."""

import argparse
import asyncio
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_mcp import server
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.service import open_library

from . import v4_dialogue_live as live
from .host import verify
from .v4_dialogue_blind import mask
from .v4_dialogue_collect import EDITION, read, receipt, registration


class Meter(DesignModel):
    """The same billed request and completion. Never release this private diagnostic log."""

    def __init__(self, client, journal):
        super().__init__(client)
        self.journal = journal

    def __call__(self, stage, body):
        reply = super().__call__(stage, body)
        with self.journal.open("a") as stream:
            item = {
                "receipt": receipt(stage, reply),
                "data": json.loads(body["messages"][1]["content"]),
                "reply": reply.content,
            }
            print(json.dumps(item, separators=(",", ":")), file=stream)
        return reply


def stdio(directory):
    settings = Settings()
    env = {
        "FUNATLAS_EDITION": "v04",
        "FUNATLAS_SCHEMA": settings.schema,
        "FUNATLAS_DB": settings.dsn,
        "FUNATLAS_CACHE": str(settings.cache),
    }
    for key in ("HOME", "PATH", "DEEPSEEK_API_KEY", "FUNATLAS_DAILY_CNY"):
        if key in os.environ:
            env[key] = os.environ[key]
    return StdioServerParameters(
        command=sys.executable,
        args=["-B", "-m", "scripts.studio.v4_dialogue_resume", "--serve", str(directory)],
        env=env,
    )


class Trace:
    def __init__(self, client, journal):
        self.client = client
        self.journal = journal
        self.failure = None

    async def call_tool(self, tool, args):
        offset = self.journal.stat().st_size if self.journal.exists() else 0
        result = await self.client.call_tool(tool, args)
        if tool == "consult_design" and result.is_error:
            with self.journal.open("rb") as stream:
                stream.seek(offset)
                rows = [json.loads(line)["receipt"] for line in stream]
            self.failure = {
                "request": {k: v for k, v in args.items() if k != "new_project"},
                "reset": args["new_project"],
                "failed": {"type": "mcp_error", "receipts": rows},
            }
        return result


def remaining(scenarios, records):
    """Only resume between independent scenarios. Preserve the original reset flags."""
    verify(list(records) == list(scenarios)[: len(records)], "Unexpected study prefix")
    for label, rows in records.items():
        verify(
            rows
            and (len(rows) == len(scenarios[label]) or "failed" in rows[-1])
            and [r["request"] for r in rows] == scenarios[label][: len(rows)],
            "Incomplete study prefix",
        )
    for group in live.sessions(scenarios):
        labels = [k for k in group if k not in records]
        if labels:
            yield group[0], labels


async def run(directory, prefix):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    journal = directory / "private.jsonl"
    pack = expanded_pack()
    verify(pack.revision == registration()["dataset"], "Changed study edition")
    scenarios = live.cases(pack)
    records = read(prefix / "turns.json") if prefix else {}
    transport = read(prefix / "transport.json") if prefix else []
    with Flash() as flash:
        model = Meter(flash, journal)
        for first, labels in remaining(scenarios, records):
            async with Client(stdio(directory), read_timeout_seconds=360) as client:
                tools = sorted(tool.name for tool in (await client.list_tools()).tools)
                verify(not live.PROJECT_TOOLS.intersection(tools), "Private project enabled")
                transport.append(
                    {
                        "name": client.server_info.name,
                        "version": client.server_info.version,
                        "protocol": client.protocol_version,
                        "transport": "stdio",
                        "tools": tools,
                        "scenarios": labels,
                    }
                )
                live.save(directory / "transport.json", transport)
                for label in labels:
                    rows = records[label] = []
                    trace = Trace(client, journal)
                    try:
                        await live.run_case(
                            trace, model, pack, label, scenarios[label], rows, label != first
                        )
                    except ValueError as error:
                        if str(error) != "Failed consult_design" or not trace.failure:
                            raise
                        rows.append(trace.failure)
                        print("Recorded tool failure", label, len(rows), flush=True)
                    finally:
                        live.save(directory / "turns.json", records)
    mask(directory, records)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="Meter this run in a fresh private directory")
    mode.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    cli.add_argument("--prefix", type=Path, help="Previous attempted turns and transport")
    args = cli.parse_args()
    os.umask(0o077)
    if args.serve:
        with open_library(Settings(), expanded=True) as lib, Flash() as flash:
            verify(lib.edition == EDITION and lib.reviews is None, "Wrong study index")
            frozen = replace(lib, registered_dialogue=True)
            server(frozen, Meter(flash, args.serve / "private.jsonl")).run(transport="stdio")
    else:
        asyncio.run(run(args.live, args.prefix))


if __name__ == "__main__":
    main()

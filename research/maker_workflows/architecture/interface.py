"""Exercise the shipped local stdio profile from an empty working directory with no credentials."""

import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from mcp import Client, StdioServerParameters

from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.synthesis.transport import inspection

from .common import BASE, GENRES, INDEX, check, digest, read, save
from .resources import quantities


def process(home):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=[
                "-B",
                "-I",
                "-m",
                "funatlas.studio.investigation_mcp",
                "--index",
                str(INDEX.resolve()),
            ],
            cwd=home,
            env={
                "HOME": str(home),
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "DEEPSEEK_API_KEY": "",
                "OPENBLAS_NUM_THREADS": "1",
            },
        ),
        read_timeout_seconds=120,
    )


async def run():
    records = {}
    times = []
    # Old questions, no visibility into the blind test. Only the original question goes to MCP.
    bank = read(BASE / "dev/client/inputs.json")
    with TemporaryDirectory(prefix="funatlas-interface-probe-") as home:
        async with process(Path(home)) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            name = "locate_player_reports"
            check(
                "investigate_player_reports" not in tools and tools[name].read_only_hint,
                "Cost boundary",
            )
            for genre in GENRES:
                inputs = [(q, t) for q, t in bank.items() if t["genre"] == genre]
                for q, spec in inputs:
                    start = perf_counter()
                    result = await call(client, name, request=spec)
                    times.append(round(1000 * (perf_counter() - start), 3))
                    check(
                        result["route"] == "literal" and result["planned_by"] == "literal",
                        "Unexpected network path",
                    )
                    ids = await inspection(client, result["evidence"], spec)
                    check(len(ids) == 8, "Missing development result")
                    records[q] = ids
                print(genre, len(inputs), flush=True)
        check(not list(Path(home).glob("*.sqlite*")), "Unexpected state")
    check(len(records) == 96, "Incomplete probe")
    save(BASE / "interface/local.json", records)
    if not (BASE / "interface/latency.json").exists():
        save(BASE / "interface/latency.json", times)
    print("Unlabeled test", len(records), digest(records), quantities(times))


if __name__ == "__main__":
    asyncio.run(run())

"""Repeat the original two opening questions in a new, ordinary stdio session."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings
from funatlas.studio.depth import current_pack

from .design_eval import CASES
from .diner_audit import answer
from .host import verify


def validate(rows, pack):
    verify([r["request"] for r in rows] == CASES["opening"], "Different questions")
    first, second = (row["response"] for row in rows)
    for i, body in enumerate((first, second), 1):
        answer(body, pack)
        verify(body["turn"] == i and body["transfer_questions"], "Different conversation")
    verify(first["answer"] != second["answer"] and second["revision"], "Missing revision")
    odds = second["calculation"]
    verify(
        odds and odds["payable_hands"] == "146" and odds["equally_likely_hands"] == "252",
        "Missing exact baseline",
    )
    verify(first["calculation"] is None, "Invented baseline")


async def exercise(out):
    settings = Settings()
    params = StdioServerParameters(
        command=sys.executable,
        args=["-B", "-m", "funatlas.studio.design_mcp"],
        env={
            "FUNATLAS_EDITION": "v03",
            "FUNATLAS_SCHEMA": settings.schema,
            "FUNATLAS_DB": settings.dsn,
            "FUNATLAS_CACHE": str(settings.cache),
            "DEEPSEEK_API_KEY": os.environ["DEEPSEEK_API_KEY"],
            "PATH": os.environ["PATH"],
            "HOME": str(Path.home()),
        },
    )
    rows = []
    verify(not out.exists(), "Select a new output path")
    async with Client(params, read_timeout_seconds=75) as client:
        for request in CASES["opening"]:
            result = await client.call_tool("consult_design", request)
            verify(
                not result.is_error and result.structured_content is not None, "Consultation failed"
            )
            rows.append(dict(request=request, response=result.structured_content))
            print("Consultation", len(rows), result.structured_content["answer"], flush=True)
    with out.open("x") as stream:
        json.dump(rows, stream, indent=2)
        stream.write("\n")
    validate(rows, current_pack())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    asyncio.run(exercise(args.out))

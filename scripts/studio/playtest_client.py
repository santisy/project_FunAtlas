"""Use the post-build MCP profile for exactly one immutable local game and save its result."""

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings

from .arena_site import read, sha
from .game_player import public_critique
from .host import digest, verify
from .revision import verified_run


async def exercise(game: Path, output: Path, assets: Path | None, *, sky=False):
    """Use a hash-bound grant. No arbitrary game path exists in the MCP tool schema."""
    settings = Settings()
    actor = [
        "-B",
        "-m",
        "scripts.studio.game_review",
        "--allow-game",
        str(game),
        "--out",
        str(output),
    ]
    if assets:
        actor.extend(["--assets", str(assets)])
    if sky:
        actor.extend(["--sky", "--limit", "6"])
    params = StdioServerParameters(
        command=sys.executable,
        args=actor,
        env={
            "FUNATLAS_SCHEMA": settings.schema,
            "FUNATLAS_DB": settings.dsn,
            "FUNATLAS_CACHE": str(settings.cache),
            "DEEPSEEK_API_KEY": os.environ["DEEPSEEK_API_KEY"],
            "PATH": os.environ["PATH"],
            "HOME": str(Path.home()),
            **{
                k: os.environ[k]
                for k in ("FUNATLAS_EDITION", "FUNATLAS_DAILY_CNY")
                if k in os.environ
            },
        },
    )
    expected = sha((game / "index.html").read_bytes())
    started = datetime.now(UTC)
    async with Client(params, read_timeout_seconds=90) as client:

        async def call(tool, arguments):
            response = await client.call_tool(tool, arguments)
            verify(
                not response.is_error and response.structured_content is not None,
                "Player MCP call failed",
            )
            row = response.structured_content
            verify(row["build"] == expected, "Playtest build changed")
            return row

        before = await call("playtest_report", {})
        verify(before["status"] == "ready" and before["clicks"] == 0, "Workspace reused")
        status = await call("start_playtest", {"build": expected})
        print("Playtest started", expected, flush=True)
        last = -1
        while status["status"] == "running":
            if status["clicks"] != last:
                last = status["clicks"]
                print(last, status["stage"], status["phase"], flush=True)
            await asyncio.sleep(2)
            status = await call("playtest_report", {})
        verify(status["status"] == "complete", "Playtest failed. Inspect the protected trace.")
        steps = list(status["moves"])
        page = status
        while page["next_offset"] is not None:
            page = await call("playtest_report", {"offset": page["next_offset"]})
            steps.extend(page["moves"])
    saved = verified_run(output, expected)
    if sky:
        verify(
            status.get("decision") and status["decision"] == saved["decision"],
            "Decision record mismatch",
        )
    verify(
        saved["moves"] == steps and public_critique(saved) == status["critique"],
        "MCP delivery mismatch",
    )
    header = {
        "started": started.isoformat(),
        "ended": datetime.now(UTC).isoformat(),
        "request": {"tool": "start_playtest", "build": expected},
        "delivery": "playtest_report",
        "report_sha256": digest(read(output / "report.json")),
        "returned_moves": len(steps),
        "traceHash": status["traceHash"],
        "outcome": status["outcome"],
        "replayed": status["replayed"],
    }
    (output / "delivery.json").write_text(json.dumps(header, indent=2) + "\n")
    return header


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-game", type=Path, required=True)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    print(asyncio.run(exercise(args.allow_game, args.out, args.assets)))

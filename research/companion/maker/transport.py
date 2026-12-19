"""Use the existing isolated Codex CLI experiment host. Only the local companion is new."""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.studio.arena_host import LAUNCH, command, encrypted_route
from scripts.studio.arena_run import save
from scripts.studio.bridge import close, copy
from scripts.studio.host import verify
from scripts.studio.isolation import ROOT, binary
from scripts.studio.trial4.study import SkyMaker

LIMITS = dict(seconds=1000, output_tokens=28000, command_calls=150, agent_turns=2)
NAMES = {
    "consult_design",
    "find_game",
    "inspect_evidence",
    "reference_guide",
    "challenge_reference",
    "read_design_question",
    "record_decision",
    "set_project_brief",
    "project_history",
    "playtest_game",
}


class Maker(SkyMaker):
    limits = LIMITS
    toolset = frozenset(NAMES)


@asynccontextmanager
async def companion(folder: Path, game: Path):
    """A key-free stdio server with one fixed game grant, outside both maker workspaces."""
    jobs: set[asyncio.Task[object]] = set()
    failures = []
    args = [
        sys.executable,
        "-B",
        "-m",
        "scripts.companion",
        "--game",
        str(game),
        "--project",
        "garden",
        "--root",
        str(folder / "memory"),
        "--starts",
        "6",
        "--depth",
        "3",
    ]
    env = {
        "PATH": str(binary("node").parent) + ":/usr/bin:/bin",
        "HOME": str(Path.home()),
        "LANG": "C.UTF-8",
    }

    async def serve(reader, writer):
        job = asyncio.current_task()
        if job is None:
            writer.close()
            failures.append("The CLI connection did not run in a task.")
            return
        if len(jobs) >= 3:
            failures.append("Too many CLI clients.")
            writer.close()
            return
        jobs.add(job)
        child = None
        transfers = []
        try:
            child = await asyncio.create_subprocess_exec(
                *args,
                cwd=ROOT,
                env=env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            transfers = [
                asyncio.create_task(copy(reader, child.stdin)),
                asyncio.create_task(copy(child.stdout, writer)),
            ]
            await asyncio.wait(transfers, return_when=asyncio.FIRST_COMPLETED)
        except OSError:
            failures.append("Failed to attach the private reference service.")
        finally:
            for t in transfers:
                t.cancel()
            await asyncio.gather(*transfers, return_exceptions=True)
            writer.close()
            if child is not None:
                await close(child)
                if child.returncode:
                    failures.append("Service exited with code " + str(child.returncode))
            jobs.discard(job)

    addr = folder / "mcp.sock"
    async with await asyncio.start_unix_server(serve, path=addr) as listener:
        addr.chmod(0o600)
        try:
            yield addr
        finally:
            listener.close()
            await listener.wait_closed()
            if jobs:
                _, unclosed = await asyncio.wait(list(jobs), timeout=8)
                for job in unclosed:
                    job.cancel()
                await asyncio.gather(*unclosed, return_exceptions=True)
    verify(not failures, ", ".join(failures))


@asynccontextmanager
async def host(game: Path, enabled: bool):
    with TemporaryDirectory(dir="/tmp") as temp:
        folder = Path(temp)
        async with (
            encrypted_route(folder) as (transport, requests),
            companion(folder, game) if enabled else nullcontext() as sock,
        ):
            prefix = command(folder, game, transport, sock)
            child = await asyncio.create_subprocess_exec(
                *prefix,
                "/bin/sh",
                "-c",
                LAUNCH,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd="/",
                env={},
                limit=32 * 1024 * 1024,
            )
            try:
                yield Maker(child, game.parent), requests
            finally:
                await close(child)


async def probe():
    """No game inputs, turn, previous history, paid inference or private project are needed here."""
    with TemporaryDirectory(dir="/tmp") as tmp:
        results = []
        for name, enabled in (("left", False), ("right", True)):
            game = Path(tmp) / name / "game"
            game.mkdir(parents=True)
            async with host(game, enabled) as (cli, _):
                checks = await cli.check(enabled)
                results.append(checks)
                print("Verified clean CLI and tools", name, checks["tools"], flush=True)
        verify(results[0]["common"] == results[1]["common"], "Different CLI permissions or models.")
        save(Path(".cache/work/preview19/cli-check.json"), results)


if __name__ == "__main__":
    asyncio.run(probe())

"""Open disposable native hosts without a model turn. Verify a non-game canary handoff."""

import argparse
import asyncio
import os
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from ..arena_host import host
from ..arena_run import clock, save
from ..arena_site import SLOTS
from ..diner_run import Maker
from ..host import digest, verify
from ..isolation import manifest
from .study import SkyMaker, prepare

# The maker sees only its own materials, never the meter or the test handoff file.
SCOPE = """import os
assert not any(k in os.environ for k in ('FUNATLAS_DB', 'FUNATLAS_CACHE', 'FUNATLAS_DAILY_CNY',
 'FUNATLAS_EDITION','FUNATLAS_AUTHORIZED_REPORT','DEEPSEEK_API_KEY')), 'exposed service'
assert not os.access('/home/runner/.codex/auth.json',os.R_OK), 'auth descriptor'
# The CLI namespace may insert empty, protected mount points at these names.
files = set(os.listdir('/game'))
expected = {'index.html','route.js','check.cjs','assets'}
assert files >= expected and files - expected <= {'.aws','.agents','.git','.codex'}, 'unexpected files'
for name in files - expected:
 try: assert not os.listdir('/game/'+name), 'nonempty CLI mount'
 except PermissionError: pass
assert not os.access('/handoff.json',os.R_OK), 'handoff readable'
print('clean')
"""


async def report(maker):
    reply = await maker.send(
        "mcpServer/tool/call",
        {
            "threadId": maker.thread,
            "server": "funatlas",
            "tool": "playtest_report",
            "arguments": {},
        },
    )
    verify(not reply.get("isError"), "Read-only report unavailable")
    return reply["structuredContent"]


async def check(folder):
    verify(os.getenv("FUNATLAS_DAILY_CNY") == "0", "The canary requires zero spending authority")
    async with AsyncExitStack() as stack:
        hosts = []
        for slot, connected in zip(SLOTS, (False, True), strict=True):
            root = folder / slot
            game = root / "game"
            prepare(game, "revision")
            proc, _ = await stack.enter_async_context(
                host(
                    game,
                    connected,
                    design=True,
                    handoff=root / "handoff.json" if connected else None,
                )
            )
            client = SkyMaker if os.environ["FUNATLAS_EDITION"] == "v04" else Maker
            hosts.append(client(proc, root))
        clean = await asyncio.gather(hosts[0].check(False), hosts[1].check(True))
        verify(clean[0]["common"] == clean[1]["common"], "Different starting environments")
        verify(clean[0]["thread_sha256"] != clean[1]["thread_sha256"], "Reused thread")
        for client in hosts:
            result = await client.send(
                "command/exec",
                {
                    "command": ["python3", "-c", SCOPE],
                    "cwd": "/game",
                    "permissionProfile": "maker",
                    "timeoutMs": 9000,
                },
            )
            verify(
                result["exitCode"] == 0 and result["stdout"].strip() == "clean",
                "Unclean grant " + result.get("stderr", "")[-120:],
            )
        verify(
            await report(hosts[1]) == {"status": "waiting_for_first_delivery"}, "Premature access"
        )
        example = {"status": "complete", "canary": "Transport probe only. No game or model turn."}
        save(hosts[1].root / "handoff.json", example)
        verify(await report(hosts[1]) == example, "MCP handoff did not reach its intended session")
        shared = [manifest(client.root / "game") for client in hosts]
        verify(shared[0] == shared[1], "Different game files")
        verify(all(not client.usage for client in hosts), "Unexpected inference")
        return {
            "observed": clock(),
            "edition": os.environ["FUNATLAS_EDITION"],
            "common": clean[0]["common"],
            "revisionFiles": digest(shared[0]),
            "tools": [c["tools"] for c in clean],
            "independentThreads": True,
            "isolatedShell": True,
            "canaryRead": True,
            "makerTurns": 0,
            "dailyAllowanceCNY": 0,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--edition", choices=("v03", "v04"), required=True)
    args = cli.parse_args()
    os.umask(0o077)
    os.environ["FUNATLAS_EDITION"] = args.edition
    os.environ["FUNATLAS_DAILY_CNY"] = "0"
    with TemporaryDirectory() as tmp:
        receipt = asyncio.run(check(Path(tmp)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save(args.out, receipt)
    print("Preflight passed", receipt["edition"], receipt["common"]["cli"])

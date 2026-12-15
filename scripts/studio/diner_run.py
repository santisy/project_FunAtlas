"""Two fresh makers, two matched turns and a single scoped report handoff.

Only the treatment process sees the real MCP service. Neither game grants its
maker access to the other project or the external network.
"""

import argparse
import asyncio
import os
import secrets
import shutil
from contextlib import AsyncExitStack
from pathlib import Path

from funatlas.studio.mcp import TOOLS

from .arena_host import CONSULTATION, host
from .arena_run import Client, author, clock, prepare, save
from .arena_site import FILES, sha
from .game_player import public_critique
from .host import digest, verify
from .isolation import ROOT, manifest
from .playtest_client import exercise
from .revision import verified_run

INPUT = ROOT / "eval/diner"
QUICK = ROOT / "eval/quick"
BUDGET = {"seconds": 1800, "output_tokens": 64000, "command_calls": 230, "agent_turns": 2}


class Maker(Client):
    limits = BUDGET
    toolset = TOOLS | {"playtest_report"}

    def record(self, item):
        super().record(item)
        if (
            item["type"] == "mcpToolCall"
            and item["server"] == "funatlas"
            and item["tool"] in self.toolset
        ):
            if item.get("error"):
                print("Client error", str(item["error"])[:250], flush=True)
            folder = self.root / "responses"
            folder.mkdir(exist_ok=True, mode=0o700)
            save(folder / f"{len(list(folder.glob('*.json'))) + 1:03}.json", item.get("result"))

    def snapshot(self, round_name, assets):
        root = self.root
        target = root / round_name
        (target / "game").mkdir(parents=True)
        output = manifest(root / "game", max_bytes=36 * 1024 * 1024)
        verify(
            [r for r in output if r["path"].startswith("assets/")] == assets,
            "Input artwork changed",
        )
        for name in FILES:
            item = root / "game" / name
            verify(item.is_file(), "Incomplete game")
            shutil.copyfile(item, target / "game" / name)
        for name in ["receipt.json", "summary.md", "events.jsonl"]:
            shutil.copyfile(root / name, target / name)
        save(target / "output.json", output)
        print(root.name, round_name, sha((target / "game/index.html").read_bytes()), flush=True)
        self.done.clear()
        self.final.clear()
        self.user_input.clear()


def second_turn(prompts=INPUT):
    return [{"type": "text", "text": (prompts / "review.txt").read_text(), "text_elements": []}]


def handoff(report):
    # Make the independent observations and critique available without exposing credentials,
    # command history, other games, human votes or test solutions.
    choice = report.get("branch")
    critique = public_critique(report)
    return dict(
        status="complete",
        build=report["files"]["index.html"],
        seed=report["seed"],
        outcome=report["outcome"],
        stage=report["stage"],
        clicks=report["clicks"],
        replayed=report["replayed"],
        traceHash=report["traceHash"],
        branch=choice,
        observations=report["reviewInput"],
        feedback={
            k: critique[k]
            for k in ("answer", "mechanism", "experiment", "references", "sources", "question")
        },
        actions=[
            {"step": r["step"], "action": r["action"], "label": r["label"], "result": r["result"]}
            for r in report["moves"]
        ],
    )


async def run_player(folder, assets):
    game = folder / "game"
    result = folder / "player"
    delivery = await exercise(game, result, assets)
    report = verified_run(result, sha((game / "index.html").read_bytes()))
    verify(
        report["outcome"] in {"won", "lost"} and delivery["returned_moves"] == report["clicks"],
        "Incomplete player",
    )
    return report


async def build(out, live, *, prompts=INPUT):
    os.umask(0o077)
    out.mkdir(parents=True, exist_ok=False)
    order = [True, False]
    secrets.SystemRandom().shuffle(order)
    workers = []
    async with AsyncExitStack() as stack:
        for i, enabled in enumerate(order, 1):
            root = out / f"slot-{i}"
            game = root / "game"
            frames = prepare(game, INPUT, prompts=prompts)
            proc, requests = await stack.enter_async_context(
                host(game, enabled, design=True, handoff=root / "handoff.json" if enabled else None)
            )
            workers.append((Maker(proc, root), frames, enabled, requests))
        checks = await asyncio.gather(*(c.check(enabled) for c, _, enabled, _ in workers))
        verify(checks[0]["common"] == checks[1]["common"], "Different hosts")
        verify(checks[0]["thread_sha256"] != checks[1]["thread_sha256"], "Reused thread")
        verify(workers[0][1] == workers[1][1], "Unequal input")
        files = [manifest(c.root / "game") for c, *_ in workers]
        verify(files[0] == files[1] and len(files[0]) == 3, "Different starting art")
        contract = {
            "protocol": "two-pass-independent-makers/1",
            "created": clock(),
            "common": checks[0]["common"],
            "assets": files[0],
            "order_randomized": True,
            "input_sha256": digest(workers[0][1]),
            "approved_tool": CONSULTATION.strip(),
            "instruction_sha256": digest(workers[0][1][0]["text"]),
            "review_sha256": digest(second_turn(prompts)),
            "arms": [{k: v[k] for k in ["tools", "thread_sha256"]} for v in checks],
            "policy": "A service, when present, must be consulted and challenged. Only the connected maker may read an independent trial of its own draft. Both may revise. Vote order is randomized independently.",
        }
        save(out / "protocol.json", contract)
        print("Two isolated contexts. Matched assets and prompts. No previous turns.", flush=True)
        if not live:
            return
        barrier = asyncio.Barrier(2)

        async def produce(i):
            client, frames, enabled, requests = workers[i]
            root = client.root
            done = await author(client, frames, checks[i], requests, barrier)
            verify(done, "First authoring turn did not finish")
            client.snapshot("draft", files[i])
            if enabled:
                report = await run_player(root / "draft", root / "game/assets")
                save(root / "handoff.json", handoff(report))
            done = await author(
                client, second_turn(prompts), checks[i], requests, asyncio.Barrier(1)
            )
            verify(done, "Revision turn did not finish")
            client.snapshot("final", files[i])
            if enabled:
                await run_player(root / "final", root / "game/assets")

        outcomes = await asyncio.gather(*(produce(i) for i in range(2)), return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, BaseException):
                raise outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--quick", action="store_true", help="Use the single-round brief")
    args = parser.parse_args()
    asyncio.run(build(args.out, args.live, prompts=QUICK if args.quick else INPUT))

"""One two-turn comparison. The same prompt, artwork, rule interface and checks reach both authors."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import subprocess
from contextlib import AsyncExitStack
from pathlib import Path

from scripts.studio.arena_run import author, save
from scripts.studio.host import digest, verify
from scripts.studio.isolation import binary, inside, isolate, manifest, materialize

from .transport import host

HERE = Path(__file__).resolve().parent
RULES = "assets/garden.js"
SLOTS = ("slot-1", "slot-2")
PHASES = ("draft", "final")


def inputs(phase):
    prompt = "draft.txt" if phase == "draft" else "revise.txt"
    frames = [dict(type="text", text=(HERE / prompt).read_text(), text_elements=[])]
    if phase == "draft":
        frames.append(dict(type="localImage", path="/game/reference.png"))
    return frames


def files(game):
    return {r["path"]: r["sha256"] for r in manifest(game)}


def runtime_check(game):
    """Run even the public file contract in a separate, unprivileged network namespace."""
    locked = isolate([(game, "/game"), (binary("node"), "/opt/bin/node")])
    try:
        result = inside(locked, "node", "check.cjs", timeout=20)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {"status": "failed"}
    counts = json.loads(result.stdout)
    verify(
        counts["prefixes"] == 40 and counts["won"] + counts["lost"] == 27,
        "The three-visit game is incomplete.",
    )
    return counts


def capture(client, phase, base):
    folder = client.root / phase
    folder.mkdir(mode=0o700)
    game = client.root / "game"
    materialize(game, folder / "game")
    rows = files(folder / "game")
    verify(
        set(rows) == set(base) and all(v == base[k] for k, v in rows.items() if k != RULES),
        "An author changed shared material.",
    )
    for name in ("events.jsonl", "summary.md", "receipt.json"):
        shutil.copyfile(client.root / name, folder / name)
    contract = {
        "phase": phase,
        "files": rows,
        "submitted": digest(inputs(phase)),
        "reported": digest(client.user_input),
        "public_tests": runtime_check(folder / "game"),
    }
    # The CLI can expand a local image reference in its own event representation.
    # Record both hashes and compare matching representations across the two arms.
    verify(
        client.user_input
        and any(
            item.get("type") == "text" and item.get("text") == inputs(phase)[0]["text"]
            for item in client.user_input
        ),
        "Different prompt text.",
    )
    save(folder / "evidence.json", contract)
    client.done.clear()
    client.final.clear()
    client.user_input.clear()
    print("Captured", client.root.name, phase, rows[RULES], flush=True)


async def run(target, *, live):
    os.umask(0o077)
    target = target.resolve()
    target.mkdir(parents=True, mode=0o700)
    base = files(HERE / "game")
    order = [False, True]
    secrets.SystemRandom().shuffle(order)
    async with AsyncExitStack() as stack:
        agents = []
        for name, enabled in zip(SLOTS, order, strict=True):
            work = target / name / "game"
            work.parent.mkdir(mode=0o700)
            materialize(HERE / "game", work)
            for path in base:
                if path != RULES:
                    (work / path).chmod(0o444)
            verify(files(work) == base, "Different starter files.")
            agents.append(await stack.enter_async_context(host(work, enabled)))
        checks = await asyncio.gather(
            *(client.check(use) for (client, _), use in zip(agents, order, strict=True))
        )
        verify(checks[0]["common"] == checks[1]["common"], "Unequal CLI configuration.")
        verify(
            manifest(agents[0][0].root / "game") == manifest(agents[1][0].root / "game"),
            "Unequal initial materials.",
        )
        save(
            target / "protocol.json",
            dict(
                access=dict(zip(SLOTS, order, strict=True)),
                checks=checks,
                base=base,
                author_inputs={p: digest(inputs(p)) for p in PHASES},
            ),
        )
        print("Verified matching isolated workspaces, tool profiles and prompts.", flush=True)
        if not live:
            return
        for phase in PHASES:
            barrier = asyncio.Barrier(2)

            async def turn(index: int, phase=phase, barrier=barrier):
                cli, requests = agents[index]
                ok = await author(cli, inputs(phase), checks[index], requests, barrier)
                verify(ok, "A maker did not complete this turn.")
                await asyncio.to_thread(capture, cli, phase, base)

            outcomes = await asyncio.gather(turn(0), turn(1), return_exceptions=True)
            for result in outcomes:
                if isinstance(result, BaseException):
                    raise result
            receipts = [
                json.loads((client.root / phase / "evidence.json").read_bytes())
                for client, _ in agents
            ]
            for name in ("submitted", "reported"):
                verify(receipts[0][name] == receipts[1][name], "Unmatched actual prompts.")
    print("Both independent maker sessions ended.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, required=True, help="A fresh private results directory."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument(
        "--live", action="store_true", help="Submit one matched pair to the logged-in Codex CLI."
    )
    args = parser.parse_args()
    asyncio.run(run(args.out, live=args.live))


if __name__ == "__main__":
    main()

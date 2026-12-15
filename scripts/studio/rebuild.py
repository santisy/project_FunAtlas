"""Rebuild only Test A with the live advisor. Reuse the pilot brief, images and maker budget."""

import argparse
import asyncio
import os
from pathlib import Path

from funatlas.studio.mcp import TOOLS

from .arena_exchange import PILOT
from .arena_host import host
from .arena_run import Client, author, clock, prepare, save
from .arena_site import read
from .host import digest, verify
from .isolation import manifest


class Recorder(Client):
    def record(self, item):
        super().record(item)
        if item["type"] == "mcpToolCall" and item["server"] == "funatlas" and item["tool"] in TOOLS:
            folder = self.root / "responses"
            folder.mkdir(exist_ok=True, mode=0o700)
            target = folder / f"{len(list(folder.glob('*.json'))) + 1:03}.json"
            save(target, item.get("result"))


async def build(out: Path, *, live: bool):
    os.umask(0o077)
    old = read(PILOT / "protocol.json")
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    root = out / "slot-2"
    game = root / "game"
    frames = prepare(game)
    verify(old["assets"] == manifest(game), "Changed starting assets")
    verify(old["input_sha256"] == digest(frames), "Different user input")
    verify(old["instruction_sha256"] == digest(frames[0]["text"]), "Different brief")
    async with host(game, True, design=True) as (proc, requests):
        client = Recorder(proc, root)
        check = await client.check(True)
        old_fields = old["common"]
        differences = [name for name in old_fields if old_fields[name] != check["common"].get(name)]
        verify(not differences, "Changed maker settings " + str(differences))
        verify(
            check["thread_sha256"] not in {v["thread_sha256"] for v in old["arms"]}, "Reused thread"
        )
        verify(old["assets"] == manifest(game), "Preflight modified starting files")
        verify(check["tools"] == old["arms"][1]["tools"], "Changed maker tools")
        save(
            out / "protocol.json",
            {
                "protocol": "independent-treatment-refresh/1",
                "created": clock(),
                "previous": digest(old),
                "common": check["common"],
                "input_sha256": digest(frames),
                "instruction_sha256": digest(frames[0]["text"]),
                "assets": manifest(game),
                "arms": [
                    old["arms"][0],
                    {"thread_sha256": check["thread_sha256"], "tools": check["tools"]},
                ],
                "order_randomized": False,
                "reused": "slot-1",
            },
        )
        print(
            "Identical inputs, isolated host, zero prior messages, same settings and tool names.",
            flush=True,
        )
        if not live:
            return
        complete = await author(client, frames, check, requests, asyncio.Barrier(1))
        verify(complete, "The author did not complete the build")
    files = manifest(game, max_bytes=50 * 1024 * 1024)
    verify(
        [row for row in files if row["path"].startswith("assets/")] == old["assets"],
        "Changed artwork",
    )
    save(root / "output.json", files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="Verify isolation only. No model turn.")
    group.add_argument("--live", action="store_true", help="Use one independent Codex CLI turn.")
    args = parser.parse_args()
    asyncio.run(build(args.out, live=args.live))

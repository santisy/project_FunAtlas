"""A minimal MCP client. No API key, external actions or game code."""

from __future__ import annotations

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client

from .acceptance import parameters


async def walkthrough(home: Path):
    process = parameters(home, hybrid=False)
    process.args.extend(["--linked", "--clarify"])
    async with Client(process, read_timeout_seconds=75) as client:

        async def ask(tool, **arguments):
            response = await client.call_tool(tool, arguments)
            if response.is_error or not isinstance(response.structured_content, dict):
                raise RuntimeError(f"Check input for {tool}")
            return response.structured_content

        brief = {
            "project": "orchard",
            "build": "first",
            "question": "Should the worker plant now or wait for the existing crop?",
            "rules": [
                {
                    "name": "delivery",
                    "text": "Deliver one harvest on time, without replacing a growing crop.",
                }
            ],
        }
        reply = await ask("set_design_brief", request={"brief": brief})
        version = reply["revision"]
        # The two plots are an invented example. A real agent would collect the observations.
        positions = [{"path": [], "actions": ["empty", "growing"]}]
        for condition in ("empty", "growing"):
            positions.append(
                {
                    "path": [condition],
                    "state": {"condition": condition},
                    "actions": ["plant", "wait"],
                }
            )
            for action in ("plant", "wait"):
                positions.append(
                    {
                        "path": [condition, action],
                        "actions": [],
                        "state": {
                            "delivered": (condition, action)
                            in (("empty", "plant"), ("growing", "wait"))
                        },
                    }
                )
        graph = await ask(
            "analyze_decision_paths",
            tree={
                "revision": version,
                "origin": "hypothetical",
                "goal": {"field": "delivered", "op": "eq", "value": True},
                "positions": positions,
            },
        )
        menu = {"revision": version, "tree": graph["receipt"], "menu": ["plant", "wait"]}
        result = await ask("clarify_playtest_decision", question={**menu, "askable": ["condition"]})
        print("Next observation requested", result["ask"])
        moves = {}
        for condition in ("empty", "growing"):
            answer = await ask(
                "clarify_playtest_decision", question={**menu, "known": {"condition": condition}}
            )
            moves[condition] = answer["common_moves"]
            print(f"Observed {condition} plot. Preserving moves", ", ".join(moves[condition]))
        if result["ask"] != "condition" or moves != {"empty": ["plant"], "growing": ["wait"]}:
            raise RuntimeError("Unexpected recommendation")
        print("The hypothetical table establishes no preference between these designs.")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(walkthrough(Path(directory)))

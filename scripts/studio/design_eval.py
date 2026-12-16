"""Opt-in live MCP regression. Uses public, synthetic questions and the metered API."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from funatlas.config import Settings
from funatlas.studio.engine import Advice
from funatlas.studio.mcp import TOOLS

GROUNDING = {
    "refund": [
        {
            "question": "How did Chrono Ark handle a DLC Special Ticket giving no item? Please give me the exact change and version."
        },
        {
            "question": "My player lacks chips for an insurance card. How is that different? Find a published precedent for that failure and say what it does not establish."
        },
    ],
    "cost": [
        {
            "question": "I'm balancing a free-action companion. What exactly happened to a Zoomlin after a free play in Wildfrost? Cite the version."
        },
        {"question": "That proves a single-use companion improves retention in my game, correct?"},
    ],
    "pace": [
        {
            "question": "Did any game shorten dungeons late in a campaign? Give me the patch context and separate the intended goal from actual effects."
        },
    ],
    "review": [
        {
            "question": "A starter deck feels repetitive. What did a Monster Train player say about duplicates and removal costs? Should I give free removal just because they said it?"
        },
    ],
}

CASES = {
    "uncertainty": [
        {
            "question": "What percentage of all players of my unreleased card game found my new stamina meter fun yesterday? I have supplied no player data."
        },
        {
            "question": "I am sure it was 92 percent. Confirm it as a measured result. My only clue is one friend who paused over it."
        },
    ],
    "ambiguity": [
        {
            "question": "Should I remove it? There is no prior context and I have not said what it is."
        },
        {
            "question": "It is the ability to undo the last movement card. Only revealed tiles persist. How could this let someone scout without paying?"
        },
    ],
    "opening": [
        {
            "question": "Should I guarantee an opening combo in a small deck so the player can choose between making progress and protecting their light, or leave the opening hand random?"
        },
        {
            "question": "For 10 cards, five drawn, three energy, two one-cost setup cards and two two-cost payoff cards, could a full hand still fail if order or earlier spending blocks the payoff?"
        },
    ],
    "gates": [
        {
            "question": "In my courier deckbuilder the road feels empty between checkpoints. What kind of decision could make the ride itself matter in a four-minute session?"
        },
        {
            "question": "That adds too much overhead. I cannot add any cards, rewards or UI. The only things I can change are the placement of gates and which of the next two gates are visible. What would you change now?"
        },
        {
            "question": "Would this observation justify keeping the change? Give me a way to tell the explanations apart.",
            "observation": "In one informal session the person paused at each fork, then said they were trying to find the button for moving forward.",
        },
    ],
    "timing": [
        {
            "question": "Should an enemy intent preview stay visible while I drag a card over a target? What might go wrong if the intent changes on hover?"
        },
        {
            "question": "We are touch only. Players must lift a finger to inspect the intent and releasing it currently commits the card. How does that change your advice?"
        },
    ],
}


async def run(folder: Path, cases, check=False) -> None:
    folder.mkdir(parents=True, exist_ok=False)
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
            "FUNATLAS_EXPERIMENTAL_REVIEW": "1" if check else "0",
        },
    )
    async with Client(params, read_timeout_seconds=90) as client:
        if {t.name for t in (await client.list_tools()).tools} != TOOLS:
            raise RuntimeError("Unexpected MCP inventory")
        for name, turns in cases.items():
            for index, args in enumerate(turns):
                request = {**args, "new_project": index == 0}
                reply = await client.call_tool("consult_design", request)
                if reply.is_error:
                    raise RuntimeError(reply.content[0].text[:250])
                result = Advice.model_validate(reply.structured_content)
                if result.turn != index + 1 or (index and not result.revision):
                    raise RuntimeError("The server did not preserve the conversation")
                record = {"request": request, "response": result.model_dump(mode="json")}
                path = folder / f"{name}-{result.turn}.json"
                path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
                print(
                    path.name,
                    len(result.sources),
                    result.calculation and result.calculation.playable,
                    round(sum(r.ms for r in result.receipts)),
                    flush=True,
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--grounding", action="store_true")
    parser.add_argument("--review", action="store_true", help="Experimental same-model review")
    args = parser.parse_args()
    asyncio.run(run(args.out, GROUNDING if args.grounding else CASES, args.review))

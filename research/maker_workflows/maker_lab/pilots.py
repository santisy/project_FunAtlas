"""Exercise every tool path on retired fixtures before allocating randomized tasks."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from research.maker_workflows.architecture.common import check, digest

from .access import ask, identity, numbers, outcomes, process, translate
from .criteria import compare
from .games import CODES, GENRES, TURNS, board
from .play import card, choice_study, point_study


async def run():
    reports = []
    with TemporaryDirectory(prefix="fa-pilot-") as temp:
        async with process(Path(temp), "hybrid") as client:
            await identity(client)
            for genre in GENRES:
                game = board("pilot", genre, 0)
                for ver in TURNS:
                    row = card(game, ver, "sample")
                    facts, trace = await numbers(client, row)
                    if game.signals:
                        check(
                            all(translate(row, b) == choice_study(game, ver, b) for b in CODES),
                            "Replay",
                        )
                        scores, _ = compare(game, ver)
                        check(
                            all(
                                (v["current_only"], v["remember_start"]) == scores[k]
                                for k, v in facts.items()
                            ),
                            "Solver disagreement",
                        )
                    else:
                        check(
                            all(outcomes(row, b) == point_study(game, ver, b) for b in CODES),
                            "Rewards",
                        )
                    reports.append(trace)
                    print(genre, ver, len(facts), flush=True)
    asks = await ask({g: dict(genre=g, query=board("pilot", g, 0).system.concern) for g in GENRES})
    print({k: len(v["reports"]) for k, v in asks.items()})
    print("Pilot checks", digest([reports, asks]))


if __name__ == "__main__":
    asyncio.run(run())

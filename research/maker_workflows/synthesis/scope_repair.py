"""Exercise the repaired title resolver after the trial. Keep the scored trial untouched."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from research.maker_workflows.engine.agent_cases import call

from .cohort import immutable, read, require
from .confirmation_run import PUBLIC, questions
from .transport import inspection, process


async def verify_scope():
    trial = questions()
    stored = read(PUBLIC / "windows.json")
    failed = read(PUBLIC / "failed.json")
    require(set(failed) == {"e24"}, "Wrong historical exception")
    witness = {}
    elapsed = []
    with TemporaryDirectory() as home:
        async with process(Path(home)) as client:
            for q, t in trial.items():
                args = dict(genre=t["genre"], query=t["question"])
                t0 = perf_counter()
                page = await call(client, "gather_player_evidence", question=args)
                elapsed.append(1000 * (perf_counter() - t0))
                visible = await inspection(client, page, t)
                require(len(visible) == 8 and not page["apps"], "Changed scope")
                old = await call(
                    client, "find_examples", filters=dict(**args, channel="players", limit=8)
                )
                keys = [r["key"] for r in old["results"]]
                require(len(keys) == 8, "Wrong number of hits")
                if q not in failed:
                    require(
                        visible == stored["B"][q] and keys == stored["A"][q],
                        "Unrelated result changed",
                    )
                else:
                    require(not stored["A"][q] and not stored["B"][q], "Old result overwritten")
                witness[q] = {"A": keys, "B": visible, "repaired": q in failed}
            for query in ('playing "against" tonight', "playing AGAINST after work"):
                resp = await client.call_tool(
                    "gather_player_evidence", {"question": {"genre": "tabletop", "query": query}}
                )
                require(resp.is_error, "Explicit scope conflict bypassed")
    immutable(PUBLIC / "after-scope.json", witness)
    if not (PUBLIC / "after-ms.json").exists():
        immutable(PUBLIC / "after-ms.json", elapsed)
    print(
        "Local calls checked",
        len(elapsed),
        "unchanged",
        len(trial) - len(failed),
        "fixed",
        len(failed),
        "warm median/p95",
        np.quantile(elapsed, [0.5, 0.95]),
    )


if __name__ == "__main__":
    asyncio.run(verify_scope())

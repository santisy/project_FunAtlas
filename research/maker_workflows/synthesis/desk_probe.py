"""Exercise the combined research server from an empty client home with no API keys."""

import argparse
import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from mcp import Client, StdioServerParameters

from funatlas.studio.genres import LABELS
from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import ROOT, immutable, require
from .transport import inspection

QUESTION = "Could an early mistake teach me to change my next attempt?"
GAP = "Changed an approach after failing an early attempt"


def connect(home, index):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=["-B", "-I", "-m", "funatlas.studio.player_desk", "--index", str(index.resolve())],
            cwd=home,
            env={
                "HOME": str(home),
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "DEEPSEEK_API_KEY": "",
                "OPENBLAS_NUM_THREADS": "1",
            },
        ),
        read_timeout_seconds=120,
    )


async def probe(client, genre):
    request = dict(query=QUESTION, genre=genre)
    ticks = []

    async def measure(name, **kwargs):
        started = perf_counter()
        reply = await call(client, name, **kwargs)
        ticks.append(round(1000 * (perf_counter() - started), 3))
        return reply

    panel = await measure("open_player_panel", request=request)
    require(len(panel["entries"]) == 32 and panel["edition"] == EDITION, "Unexpected panel")
    choice = dict(rows=[1, 32], mode="design", identity=panel["identity"])
    cited = await measure("cite_player_reports", request=request, choice=choice)
    selected = await inspection(client, cited, request)
    require(
        [row["statement"] for row in cited["observations"]]
        == [panel["entries"][i - 1]["statement"] for i in choice["rows"]],
        "Changed selection",
    )
    first = await measure("gather_player_evidence", question=request)
    keys = await inspection(client, first, request)
    require(len(keys) == 8 and keys[0] == selected[0], "Local ranking mismatch")
    revised = await measure(
        "gather_player_evidence",
        question=dict(**request, previous=first["inspect_evidence"], gap=GAP),
    )
    other = await inspection(client, revised, request)
    require(len(other) == 8 and not (set(keys) & set(other)), "Bad continuation")
    require(
        {r["document"] for r in first["observations"]}.isdisjoint(
            r["document"] for r in revised["observations"]
        ),
        "Source was repeated",
    )
    for req, chosen in (
        (dict(request, limit=8), choice),
        (request, dict(choice, mode="account")),
        (request, dict(choice, identity="0" * 64)),
    ):
        refusal = await client.call_tool("cite_player_reports", {"request": req, "choice": chosen})
        require(refusal.is_error, "Invalid selection was accepted")
    return dict(selected=selected, first=keys, second=other), ticks


async def smoke(index):
    captures = {}
    timing = []
    with TemporaryDirectory(prefix="funatlas-desk-") as home:
        started = perf_counter()
        async with connect(Path(home), index) as client:
            status = await call(client, "dataset_status")
            require(
                status["edition"] == EDITION and status["retrieval"] == "vectors_and_text",
                "Stale snapshot",
            )
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            cold = perf_counter() - started
            require(
                {
                    "locate_player_reports",
                    "consult_design",
                    "consult_player_evidence",
                    "prepare_player_brief",
                }.isdisjoint(tools),
                "Unexpected external route",
            )
            for name in ("open_player_panel", "cite_player_reports", "gather_player_evidence"):
                require(
                    tools[name].read_only_hint and not tools[name].open_world_hint,
                    "Unexpected access",
                )
            for genre in LABELS:
                captures[genre], ticks = await probe(client, genre)
                timing.append(ticks)
    metrics = dict(
        cold=round(cold, 3),
        timing=timing,
        legend=["open", "cite", "gather", "next"],
        median_p95_ms=np.quantile(timing, [0.5, 0.95], axis=0).round(3).tolist(),
    )
    immutable(
        ROOT / "desk/verified.json", dict(edition=EDITION, tools=sorted(tools), captures=captures)
    )
    if not (ROOT / "desk/timing.json").exists():
        immutable(ROOT / "desk/timing.json", metrics)
    print("Passed", len(captures), "genres", metrics)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", type=Path, default=ROOT / "notes.f32")
    asyncio.run(smoke(p.parse_args().index))

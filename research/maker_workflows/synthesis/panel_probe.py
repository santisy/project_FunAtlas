"""Get the real public stdio panel and verify selected rows against their source documents."""

import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from mcp import Client, StdioServerParameters

from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import ROOT, immutable, read, require
from .confirmation_run import PUBLIC, questions
from .transport import inspection


def connect(home):
    return Client(
        StdioServerParameters(
            command=sys.executable,
            args=[
                "-B",
                "-I",
                "-m",
                "funatlas.studio.player_panel",
                "--index",
                str((ROOT / "notes.f32").resolve()),
            ],
            cwd=home,
            env={
                "HOME": str(home),
                "FUNATLAS_EDITION": "v05",
                "FUNATLAS_DB": "postgresql:///funatlas",
                "FUNATLAS_SCHEMA": "funatlas",
                "FUNATLAS_CACHE": str(Path(".cache").resolve()),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "DEEPSEEK_API_KEY": "",
            },
        ),
        read_timeout_seconds=120,
    )


async def gather(root, tasks, *, expected=None, probes=None):
    duration = {}
    data = {}
    with TemporaryDirectory() as home:
        start = perf_counter()
        async with connect(Path(home)) as client:
            status = await call(client, "dataset_status")
            require(
                status["edition"] == EDITION and status["retrieval"] == "vectors_and_text",
                "Edition error",
            )
            tools = {r.name: r.annotations for r in (await client.list_tools()).tools}
            require(
                "consult_design" not in tools and "prepare_evidence" not in tools,
                "Hosted tool in local profile",
            )
            for key in ("open_player_panel", "cite_player_reports"):
                require(
                    tools[key].read_only_hint and not tools[key].open_world_hint,
                    "Unexpected access",
                )
            print("Launch", round(perf_counter() - start, 3))
            for q, t in tasks.items():
                req = dict(query=t["question"], genre=t["genre"])
                if probes:
                    req["probes"] = probes[q]
                start = perf_counter()
                page = await call(client, "open_player_panel", request=req)
                opened = (perf_counter() - start) * 1000
                entries = page["entries"]
                require(page["edition"] == EDITION and len(entries) == 32, "Unexpected panel")
                require([row["row"] for row in entries] == list(range(1, 33)), "Order mismatch")
                require(
                    len(set(x["statement"] for x in entries)) == len(entries),
                    "Duplicated statement",
                )
                check = [1, 32]
                pick = dict(identity=page["identity"], mode="contrast", rows=check)
                start = perf_counter()
                response = await call(client, "cite_player_reports", request=req, choice=pick)
                paid = (perf_counter() - start) * 1000
                ids = await inspection(client, response, t)
                require(
                    all(
                        r["selected"]
                        and (r["game"], r["statement"])
                        == (entries[i - 1]["game"], entries[i - 1]["statement"])
                        for i, r in zip(check, response["observations"], strict=True)
                    ),
                    "Returned row differs",
                )
                if expected:
                    require(ids[0] == expected[q][0], "First item differs")
                data[q] = dict(
                    request=req,
                    identity=page["identity"],
                    entries=[{"game": r["game"], "statement": r["statement"]} for r in entries],
                )
                duration[q] = [round(opened, 3), round(paid, 3)]
            wrong = await client.call_tool(
                "cite_player_reports",
                {"request": {**req, "limit": 16}, "choice": {**pick, "rows": [1]}},
            )
            require(wrong.is_error, "Accepted a changed query")
    immutable(root / "stdio.json", data)
    if not (root / "ms.json").exists():
        immutable(root / "ms.json", duration)
    print(
        "Verified",
        len(data),
        "questions",
        sum(len(x["entries"]) for x in data.values()),
        "slots",
        "warm p50 p95",
        np.quantile(list(duration.values()), [0.5, 0.95], axis=0).tolist(),
    )


async def verify_choices(root, tasks, choices):
    data = read(root / "stdio.json")
    checked = {}
    with TemporaryDirectory() as home:
        async with connect(Path(home)) as client:
            for q, t in tasks.items():
                got = data[q]
                selected = [int(v) for v in choices[q]]
                mode = {
                    "action": "account",
                    "reaction": "account",
                    "account": "account",
                    "contrast": "contrast",
                    "synthesis": "design",
                    "design": "design",
                }[t["kind"]]
                req = got["request"]
                reply = await call(
                    client,
                    "cite_player_reports",
                    request=req,
                    choice=dict(identity=got["identity"], mode=mode, rows=selected),
                )
                keys = await inspection(client, reply, t)
                for i, r in zip(selected, reply["observations"], strict=True):
                    require(
                        dict(game=r["game"], statement=r["statement"]) == got["entries"][i - 1],
                        "Mismatch",
                    )
                checked[q] = dict(rows=selected, keys=keys, identity=reply["identity"])
    immutable(root / "checks.json", checked)
    print("Maker resolutions", len(checked), sum(len(r["keys"]) for r in checked.values()))


if __name__ == "__main__":
    asyncio.run(
        gather(
            ROOT / "panel/pilot",
            questions(),
            expected={q: r["B"] for q, r in read(PUBLIC / "after-scope.json").items()},
        )
    )

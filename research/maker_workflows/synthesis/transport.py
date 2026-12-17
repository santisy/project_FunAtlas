"""Test the actual stdio tool and scoped continuation from a clean, keyless home."""

import asyncio
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import numpy as np
from mcp import Client, StdioServerParameters

from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import ROOT, development, immutable, read, require
from .practice import tasks


def process(home):
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-I",
            "-B",
            "-m",
            "funatlas.studio.evidence_gateway",
            "--index",
            str((ROOT / "notes.f32").resolve()),
        ],
        cwd=home,
        env={
            "HOME": str(home),
            "FUNATLAS_EDITION": "v05",
            "FUNATLAS_SCHEMA": "funatlas",
            "FUNATLAS_DB": "postgresql:///funatlas",
            "FUNATLAS_CACHE": str(Path(".cache").resolve()),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "DEEPSEEK_API_KEY": "",
        },
    )
    return Client(params, read_timeout_seconds=120)


async def inspection(client, page, task):
    rows = page["observations"]
    keys = [r["key"] for r in rows]
    require(page["edition"] == EDITION and len(keys) == len(set(keys)) <= 8, "Invalid local page")
    require(
        not page["receipts"] and page["discussion"] is None, "Local path must never call a model"
    )
    if not keys:
        require(not page["inspect_evidence"], "Bad empty inspection")
        return []
    request = page["inspect_evidence"]
    require(request == dict(edition=EDITION, keys=keys), "Wrong inspection request")
    data = await call(client, "inspect_evidence", **request)
    require(len(data["records"]) == len(rows), "Missing inspection")
    for r, original in zip(rows, data["records"], strict=True):
        require(
            r["genre"] == task["genre"] and r["channel"] in {"review", "discussion"},
            "Incorrect source scope",
        )
        require(
            all(
                original[name] == r[name]
                for name in ("key", "game", "genre", "app", "statement", "limit")
            )
            and original["source"] == r["channel"]
            and original["digest"] == r["document"],
            "Record mismatch",
        )
    return keys


async def local_trial():
    cases = {**development(), **tasks()}
    timing = []
    traces = {}
    plan = read(ROOT / "pilot/challenge/plans.json")
    expected = read(ROOT / "pilot/challenge/windows.json")
    with tempfile.TemporaryDirectory(prefix="atlas-research-") as home:
        start = perf_counter()
        async with process(Path(home)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            tool = tools["gather_player_evidence"]
            require(
                tool.annotations
                and tool.annotations.read_only_hint
                and not tool.annotations.open_world_hint
                and "consult_player_evidence" not in tools,
                "Unsafe registration",
            )
            status = await call(client, "dataset_status")
            require(status["edition"] == EDITION, "Wrong edition")
            print("Startup seconds", round(perf_counter() - start, 3), flush=True)
            for q, t in cases.items():
                args = dict(genre=t["genre"], query=t["question"])
                start = perf_counter()
                first = await call(client, tool.name, question=args)
                ms = (perf_counter() - start) * 1e3
                keys = await inspection(client, first, t)
                require(keys == expected["B"][q], "First page changed")
                later = dict(**args, previous=first["inspect_evidence"], gap=plan[q]["probes"][1])
                start = perf_counter()
                reply = await call(client, tool.name, question=later)
                ms2 = (perf_counter() - start) * 1e3
                other = await inspection(client, reply, t)
                require(not set(keys) & set(other), "Repeated document")
                require(
                    {r["document"] for r in first["observations"]}.isdisjoint(
                        r["document"] for r in reply["observations"]
                    ),
                    "Duplicate source",
                )
                timing.append([ms, ms2])
                traces[q] = dict(
                    original=keys, supplement=other, first=first["identity"], next=reply["identity"]
                )
            bad = {**later, "previous": dict(edition="0" * 64, keys=keys)}
            refused = await client.call_tool(tool.name, {"question": bad})
            require(refused.is_error, "Old edition was accepted")
            print(
                "Verified calls",
                len(traces) * 2,
                "records",
                sum(len(t["original"]) + len(t["supplement"]) for t in traces.values()),
                "warm median/p95 ms",
                np.quantile(timing[1:], [0.5, 0.95], axis=0).tolist(),
            )
    immutable(ROOT / "pilot/transport.json", traces)
    if not (ROOT / "pilot/transport-ms.json").exists():
        immutable(ROOT / "pilot/transport-ms.json", timing)


if __name__ == "__main__":
    asyncio.run(local_trial())

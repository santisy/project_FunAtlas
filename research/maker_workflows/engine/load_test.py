"""Replay fixed vector searches through one private stdio client, including inspection."""

import argparse
import asyncio
import math
import tempfile
from collections import Counter
from pathlib import Path
from random import Random
from time import perf_counter

from .agent_cases import ARMS, OUT, call, cases, first, stdio, verify
from .bench import ROOT, read, write
from .panels import fingerprint


def percentile(values, p):
    return round(sorted(values)[math.ceil(p * len(values)) - 1], 2) if values else None


async def one(client, method, item, proof):
    started = perf_counter()
    page = await call(
        client,
        ARMS[method],
        filters=dict(query=item["question"], channel="players", genre=item["genre"], limit=8),
    )
    searched = perf_counter()
    if fingerprint(page) != proof["digest"] or page["edition"] != first.EDITION:
        raise ValueError("Changed search reply")
    keys = proof["keys"]
    count = 0
    if keys:
        inspected = await call(client, "inspect_evidence", **page["inspect_evidence"])
        rows = inspected["records"]
        if [r["key"] for r in rows] != keys or [r["statement"] for r in rows] != [
            r["statement"] for r in proof["cards"]
        ]:
            raise ValueError("Changed source")
        count = len(keys)
    return dict(
        search=round((searched - started) * 1000, 3),
        total=round((perf_counter() - started) * 1000, 3),
        records=count,
    )


async def block(client, n, items, proof, repeat):
    limit = asyncio.Semaphore(n)

    async def task(i, q, a):
        async with limit:
            result = dict(repeat=i, q=q, arm=a)
            try:
                result.update(await one(client, a, items[q], proof[q][a]))
            except Exception as exc:
                result["error"] = type(exc).__name__
            return result

    work = [(i, q, a) for i in range(repeat) for q in items for a in ARMS]
    Random(f"funatlas-{n}").shuffle(work)
    start = perf_counter()
    rows = await asyncio.gather(*(task(*args) for args in work))
    elapsed = perf_counter() - start
    return dict(
        workers=n,
        elapsed=round(elapsed, 3),
        attempts=len(rows),
        records=sum(r.get("records", 0) for r in rows),
        errors=dict(Counter(r["error"] for r in rows if "error" in r)),
        rows=rows,
        latency_ms={
            a: {
                field: {
                    str(p): percentile([r[field] for r in rows if r["arm"] == a and field in r], p)
                    for p in (0.5, 0.95, 0.99)
                }
                for field in ("search", "total")
            }
            for a in ARMS
        },
    )


async def run(repeat):
    verify()
    proof = read(OUT / "results.json")
    items = cases()
    with tempfile.TemporaryDirectory(prefix="funatlas-perf-") as home:
        start = perf_counter()
        async with stdio(Path(home)) as client:
            status = await call(client, "dataset_status")
            if status["edition"] != first.EDITION or status["retrieval"] != "vectors_and_text":
                raise ValueError("Wrong index")
            data = dict(
                ready_ms=round((perf_counter() - start) * 1000, 3),
                edition=first.EDITION,
                corpus=fingerprint(proof),
                blocks=[],
            )
            print("Cold start", data["ready_ms"], flush=True)
            for n in (1, 4, 8):
                group = await block(client, n, items, proof, repeat)
                print({k: v for k, v in group.items() if k != "rows"}, flush=True)
                data["blocks"].append(group)
    write(ROOT / "load-test.json", data)
    if any(b["errors"] for b in data["blocks"]):
        raise ValueError("Missing or changed MCP replies")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, choices=(1, 2, 3), default=2)
    asyncio.run(run(ap.parse_args().repeat))

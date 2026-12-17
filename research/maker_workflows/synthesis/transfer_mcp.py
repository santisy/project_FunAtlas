"""Relay a task to keyless MCP. Match each displayed string against a verified note."""

import tempfile
from pathlib import Path
from time import perf_counter

from research.maker_workflows.engine.agent_cases import call
from research.maker_workflows.engine.confirm_hosted import EDITION

from .cohort import immutable, read, require
from .panel_probe import connect
from .transfer_plan import BASE
from .transport import inspection

SOURCES = BASE / "sources.json"


def exposures(t):
    return {q: r for q, r in t.items() if r["kind"] in ("design", "revision")}


def fields(records):
    return [{k: r[k] for k in ("game", "statement")} for r in records]


async def checked(client, keys, genre):
    if not keys:
        return []
    records = await call(client, "inspect_evidence", edition=EDITION, keys=keys)
    data = records["records"]
    require(
        [n["key"] for n in data] == keys
        and all(r["genre"] == genre and r["source"] in {"review", "discussion"} for r in data),
        "Changed evidence",
    )
    return data


async def fetch(t):
    source = {}
    latency = {}
    with tempfile.TemporaryDirectory() as home:
        async with connect(Path(home)) as client:
            status = await call(client, "dataset_status")
            require(
                status["edition"] == EDITION and status["retrieval"] == "vectors_and_text",
                "Wrong release",
            )
            for q, item in exposures(t).items():
                req = dict(query=item["question"], genre=item["genre"])
                latency[q] = {}
                start = perf_counter()
                ref = await client.call_tool(
                    "find_examples", {"filters": dict(**req, channel="players", limit=8)}
                )
                latency[q]["A"] = round((perf_counter() - start) * 1000, 3)
                a = [] if ref.is_error else ref.structured_content["results"]
                keys = [r["key"] for r in a]
                got = await checked(client, keys, item["genre"])
                require(fields(got) == fields(a), "Baseline inspection failed")
                source[q] = {
                    "A": dict(keys=keys, failed=ref.is_error, records=fields(a)),
                    "U": dict(records=[]),
                }
                for name, limit in (("B", 8), ("P", 32)):
                    request = dict(req, limit=limit)
                    start = perf_counter()
                    reply = await client.call_tool("open_player_panel", {"request": request})
                    latency[q][name] = round((perf_counter() - start) * 1000, 3)
                    page = None if reply.is_error else reply.structured_content
                    rows = page["entries"] if page else []
                    require(not page or page["edition"] == EDITION, "Edition drift")
                    require(
                        [r["row"] for r in rows] == list(range(1, len(rows) + 1))
                        and len(rows) <= limit,
                        "Wrong row numbers",
                    )
                    source[q][name] = dict(
                        request=request,
                        failed=reply.is_error,
                        identity=page["identity"] if page else None,
                        records=fields(rows),
                    )
                require(
                    source[q]["B"]["records"] == source[q]["P"]["records"][:8],
                    "Budget changed the order",
                )
    require(len(source) == 36, "Incomplete study")
    immutable(SOURCES, source)
    if not (BASE / "latency.json").exists():
        immutable(BASE / "latency.json", latency)
    for a in ("A", "B", "P"):
        print(
            a,
            "entries",
            sum(len(r[a]["records"]) for r in source.values()),
            "errors",
            sum(r[a]["failed"] for r in source.values()),
        )


async def inspections(t, choices):
    shown = read(SOURCES)
    result = {}
    elapsed = {}
    with tempfile.TemporaryDirectory() as home:
        async with connect(Path(home)) as client:
            for q, r in exposures(t).items():
                result[q] = {}
                elapsed[q] = {}
                for arm in ("U", "A", "B", "P"):
                    row = shown[q][arm]
                    ranks = choices[arm][q]["cite"]
                    require(not (arm == "U" or row.get("failed")) or not ranks, "Not a valid panel")
                    expected = [row["records"][n - 1] for n in ranks]
                    t0 = perf_counter()
                    if arm in ("B", "P") and row["identity"]:
                        receipt = await call(
                            client,
                            "cite_player_reports",
                            request=row["request"],
                            choice=dict(identity=row["identity"], mode="design", rows=ranks),
                        )
                        elapsed[q][arm] = round(1000 * (perf_counter() - t0), 3)
                        keys = await inspection(client, receipt, r)
                        got = receipt["observations"]
                        require(all(n["selected"] for n in got), "Unverified selection")
                    else:
                        keys = [row["keys"][i - 1] for i in ranks]
                        got = await checked(client, keys, r["genre"])
                    require(fields(got) == expected, "Mismatched client citations")
                    result[q][arm] = keys
    immutable(BASE / "checked.json", result)
    if not (BASE / "verify-ms.json").exists():
        immutable(BASE / "verify-ms.json", elapsed)
    print("Verified selections", sum(len(ids) for row in result.values() for ids in row.values()))
